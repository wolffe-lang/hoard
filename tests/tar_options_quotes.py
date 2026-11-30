#!/usr/bin/env python3
"""TAR_OPTIONS words with a quote after their first character
(docs/DIVERGENCES.md, entry 4).

For each form, two rows:

- oracle-tar-options-inner-quote-NAME: the oracle aborts. It is killed by
  signal 6 after printing `*** buffer overflow detected ***: terminated`,
  with nothing on standard output, so a later oracle that stops crashing is
  noticed;
- hoard-tar-options-inner-quote-NAME: hoard joins the quoted and unquoted
  parts as a shell does. Its run of the form equals the oracle's run of
  the same word written without the inner quotes: status, standard output
  (the archive) and standard error (the listing).

    tests/tar_options_quotes.py [--bin PATH]
"""
import argparse
import hashlib
import os
import pathlib
import resource
import subprocess
import tempfile
import tomllib

ROOT = pathlib.Path(__file__).resolve().parents[1]
ABORT = b'*** buffer overflow detected ***: terminated\n'
ARGV = ['tar', '-cvvf', '-', 'one']
# (name, the word as written, the same word without inner quotes)
FORMS = [
    ('quoted-tail', '--owner="a b":7', '"--owner=a b:7"'),
    ('quoted-middle', '--owner=a"b"c:7', '--owner=abc:7'),
    ('quoted-then-text', '--owner="a"b:7', '--owner=ab:7'),
    ('single-middle', "--owner=a'b'c:7", '--owner=abc:7'),
    ('whole-then-text', '"--owner=a b":7', '"--owner=a b:7"'),
    ('two-quoted', '"--owner=a""b:7"', '--owner=ab:7'),
]


def run(binary, options, root):
    env = dict(PATH=str(root / 'bin') + ':/usr/bin:/bin', LC_ALL='C', TZ='UTC', SHELL='/bin/sh',
               HOME=str(root / 'home'), TMPDIR=str(root / 'home'), TAR_OPTIONS=options)
    link = root / 'bin/tar'
    link.unlink(missing_ok=True)
    link.symlink_to(binary)

    def pre():
        os.umask(0o022)
        resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    p = subprocess.run(ARGV, executable=str(link), cwd=root / 'work', env=env, capture_output=True,
                       preexec_fn=pre, timeout=60)
    return p.returncode, p.stdout, p.stderr


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--bin', type=pathlib.Path, default=ROOT / 'target/release/hoard')
    args = parser.parse_args()
    oracle = ROOT / '.oracle/tar'
    pin = tomllib.loads((ROOT / 'hoard-oracle.toml').read_text())['tar']
    if hashlib.sha256(oracle.read_bytes()).hexdigest() != pin['binary_sha256']:
        raise ValueError('oracle binary identity mismatch')
    if not args.bin.is_file():
        raise ValueError('hoard binary not built: %s' % args.bin)
    base = ROOT / 'target/tar-options-cases'
    base.mkdir(parents=True, exist_ok=True)
    failed = []
    with tempfile.TemporaryDirectory(dir=base, prefix='case-') as name:
        root = pathlib.Path(name)
        for sub in ('bin', 'home', 'work'):
            (root / sub).mkdir()
        (root / 'work/one').write_bytes(b'1')
        os.utime(root / 'work/one', (1700000000, 1700000000))
        for label, written, plain in FORMS:
            row = 'oracle-tar-options-inner-quote-' + label
            got = run(oracle, written, root)
            if got != (-6, b'', ABORT):
                failed.append(row)
                print('FAIL %s (oracle %r %r)' % (row, got[0], got[2][:120]), flush=True)
            else:
                print('PASS ' + row, flush=True)
            row = 'hoard-tar-options-inner-quote-' + label
            want = run(oracle, plain, root)
            got = run(args.bin.resolve(), written, root)
            if want[0] != 0 or got != want:
                failed.append(row)
                print('FAIL %s (hoard %r %r; want %r %r)' % (row, got[0], got[2][:120], want[0], want[2][:120]),
                      flush=True)
            else:
                print('PASS ' + row, flush=True)
    if failed:
        print('FAIL tar-options-inner-quote %d of %d rows' % (len(failed), 2 * len(FORMS)), flush=True)
        return 1
    print('PASS tar-options-inner-quote %d rows' % (2 * len(FORMS)))
    return 0


if __name__ == '__main__':
    try:
        raise SystemExit(main())
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        print('FAIL tar-options-inner-quote: ' + str(error), flush=True)
        raise SystemExit(1)
