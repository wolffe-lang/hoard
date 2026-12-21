"""Build a release-only create probe; do not change the installed command."""
import os
from pathlib import Path
import re
import shutil
import subprocess

ROOT = Path(__file__).resolve().parents[1]


def replace_one(text, old, new):
    if text.count(old) != 1:
        raise ValueError(f'ledger anchor must occur once: {old!r}')
    return text.replace(old, new)


def overlay(source):
    archive = source / 'archive/archive.lu'
    text = archive.read_text()
    text = replace_one(text, 'pub struct Run {\n', '''pub struct Run {
    enumeration: int,
    sorting: int,
    joins: int,
    stat_bytes: int,
    header_bytes: int,
    headers: int,
    stats: int,
    enumerated: int,
    directories: int,
''')
    text = replace_one(text, '    Run {\n', '''    Run {
        enumeration: 0,
        sorting: 0,
        joins: 0,
        stat_bytes: 0,
        header_bytes: 0,
        headers: 0,
        stats: 0,
        enumerated: 0,
        directories: 0,
''')
    text = replace_one(text, 'pub fn create(mut r: Run)', 'pub fn create(ledger: region, mut r: Run)')
    text = replace_one(text, 'fn dump(\n', 'fn dump(\n    ledger: region,\n')
    text, n = re.subn(r'(?<!fn )\bdump\((\s*)mut r,', r'dump(\1ledger, mut r,', text)
    if n not in (3, 4):
        raise ValueError('expected top, tag and ordinary recursive dumps')
    # On the old path, layout and encoding are separate sites. On the scoped
    # path, take one delta across the entire member writer, outside its region.
    if 'fn write_member(' in text:
        text, count = re.subn(r'(?<!fn )\bwrite_member\(', 'write_member(ledger, ', text)
        if count == 0:
            raise ValueError('missing member writer calls')
        text = replace_one(text, 'fn write_member(\n', 'fn write_member(\n    ledger: region,\n')
        text = replace_one(text, '    var written = false\n',
                           '    let header_start = region_bytes(ledger)\n    var written = false\n')
        text = replace_one(text, '    written\n}\n', '''    r.header_bytes += region_bytes(ledger) - header_start
    r.headers += 1
    written
}
''')
    else:
        text, count = re.subn(r'(?<!fn )\bwrite_header\(', 'write_header(ledger, ', text)
        if count == 0:
            raise ValueError('missing header writer calls')
        text = replace_one(text, 'fn write_header(\n', 'fn write_header(\n    ledger: region,\n')
        text = replace_one(text, '    var h = header.regular(copy member)\n', '''    let header_start = region_bytes(ledger)
    var h = header.regular(copy member)
    r.header_bytes += region_bytes(ledger) - header_start
''')
        text = replace_one(text, '    let bytes = header.member_in_record(\n',
                           '    let header_start = region_bytes(ledger)\n    let bytes = header.member_in_record(\n')
        text = replace_one(text, '    // --show-stored-names lists the name as stored, its prefix removed.\n', '''    r.header_bytes += region_bytes(ledger) - header_start
    r.headers += 1
    // --show-stored-names lists the name as stored, its prefix removed.
''')

    # Measure what survives in the enclosing region, not cumulative scratch.
    text = replace_one(text, '    let fs_path = path_text(path)\n',
                       '    let fs_path = path_text(path)\n'
                       '    let stat_start = region_bytes(ledger)\n')
    text = replace_one(text, '    if info.dev == r.archive_dev && info.ino == r.archive_ino && info.kind == 0 {',
                       '    r.stat_bytes += region_bytes(ledger) - stat_start\n'
                       '    r.stats += 1\n'
                       '    if info.dev == r.archive_dev && info.ino == r.archive_ino && info.kind == 0 {')
    text = replace_one(text, '        let listed = fs.entries(fs_path) else |_| {',
                       '        let enumeration_start = region_bytes(ledger)\n'
                       '        let listed = fs.entries(fs_path) else |_| {')
    text = replace_one(text, '        restore_atime(r, path, info)\n        let ', '''        r.enumeration += region_bytes(ledger) - enumeration_start
        r.enumerated += listed.len
        r.directories += 1
        restore_atime(r, path, info)
        let sorting_start = region_bytes(ledger)
        let ''')
    text, n = re.subn(r'^(        let \w+ = sorted_entries\([^\n]+\)\n)',
                      r'\1        r.sorting += region_bytes(ledger) - sorting_start\n', text, flags=re.M)
    if n != 1:
        raise ValueError('expected one sort site')
    # These are the two joins immediately before normal child recursion.
    # Sorting (including its inode keys) remains a separate exclusive bucket.
    if 'let child_path = join(path, listed[at].name)' in text:
        text, n = re.subn(
            r'^( +)(let child_path = join\(path, listed\[at\]\.name\)\n'
            r' +let child_member = join\(member, listed\[at\]\.name\)\n)',
            r'\1let joins_start = region_bytes(ledger)\n\1\2'
            r'\1r.joins += region_bytes(ledger) - joins_start\n', text, flags=re.M)
    else:
        text, n = re.subn(
            r'^( +)dump\(\s*ledger,\s*mut r,\s*mut w,\s*join\(path, ([^\n,()]+)\),'
            r'\s*join\(member, \2\),\s*prefix,\s*false,?\s*\)$',
            r'\1let joins_start = region_bytes(ledger)\n\1let child_path = join(path, \2)\n'
            r'\1let child_member = join(member, \2)\n\1r.joins += region_bytes(ledger) - joins_start\n'
            r'\1dump(ledger, mut r, mut w, child_path, child_member, prefix, false)', text, flags=re.M)
    if n != 1:
        raise ValueError('expected one ordinary child join pair')
    text += '''
/// Report retained arena charges; read the total before formatting this line.
pub fn create_ledger(r: Run, ledger: region) {
    let total = region_bytes(ledger)
    eprint("CREATE-LEDGER {r.enumerated} {r.directories} {r.enumeration} {r.sorting} {r.joins} {r.stats} {r.stat_bytes} {r.headers} {r.header_bytes} {total}")
}
'''
    archive.write_text(text)
    entry = source / 'hoard.lu'
    text = replace_one(entry.read_text(), 'fn main() {', 'fn scoped_main(ledger: region) {')
    text = replace_one(text, '        archive.create(mut r)\n', '''        archive.create(ledger, mut r)
        archive.create_ledger(r, ledger)
''')
    entry.write_text(text + '''
fn main() {
    region ledger {
        scoped_main(ledger)
    }
}
''')


def build(work):
    tree = work / 'probe'
    shutil.copytree(ROOT / 'src', tree / 'src')
    overlay(tree / 'src')
    probe = work / 'hoard-probe'
    env = dict(os.environ, HOME=str(work), TMPDIR=str(work), SHELL='/bin/sh',
               WOLF_STD=str(ROOT / '.wolf-bin/std'), CARGO_BUILD_JOBS='2', RAYON_NUM_THREADS='2')
    subprocess.run([ROOT / '.wolf-bin/wolf', 'build', '--release', '--no-cache', '--deny-warnings',
                    'src/hoard.lu', '-o', probe], cwd=tree, env=env, check=True, timeout=300)
    return probe
