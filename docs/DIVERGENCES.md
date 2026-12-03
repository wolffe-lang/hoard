# Where hoard differs from GNU tar 1.35

hoard's default is byte-identical behaviour with GNU tar 1.35 built from its
signed release tarball (`hoard-oracle.toml`): archive bytes, standard output,
standard error and the exit status. Where the pinned build contradicts its own
manual or POSIX, writes a damaged archive, or reports a failure and acts
anyway, hoard does the correct thing instead and the difference is published
here. Every entry keeps hoard's contract separate from pinned oracle
observations. Entry 7 is a narrowly scoped scheduling-dependent diagnostic,
not a claim that GNU tar is wrong.

Behaviour that is merely surprising but documented or consistent is matched,
not listed here. Examples: an unknown option exits 64; records are padded to
the full blocking factor even through a pipe; default pax archives carry the
real access and change times; a 100-byte name fills its field with no NUL;
a forward hard link fails and is not retried; verbose names move to standard
error when the archive is standard output; an archive-created relative
symbolic link into an existing directory is followed, while absolute and
`..` targets wait behind a placeholder unless `-P` is given.

## 1. A ustar symbolic link whose target is longer than 100 bytes

Command (generated fixture `link101 -> s` repeated 101 times):

    tar --format=ustar -cf - --owner=0 --group=0 --numeric-owner \
        --mtime=@1700000000 link101

**Oracle.** Standard error is

    tar: sss…s: link name is too long; not dumped
    tar: Exiting with failure status due to previous errors

with the 101-byte target spelled out, and the status is 2. The archive is
nevertheless 10240 bytes holding a type `2` header named `link101` whose link
field is the first 100 bytes of the target, with a valid checksum
(`035464\0 `), followed by the end blocks. SHA-256 of the archive:
`c66518c6f6224e6a0db3f74c4ce297295b4027a78bbf035dfa8508a16efd3b20`.

**hoard.** The same two lines on standard error and status 2, and no entry
for the member: the archive is the end blocks only, 10240 zero bytes, SHA-256
`84ff92691f909a05b224e1c56abb4864f01b4f8e3c854e4bb4c7baf1d3f6d652`.

**Why.** POSIX.1-2024, pax, ustar Header Block: "If the name does not fit in
the space provided, pax shall notify the user of the error, and shall not
attempt to store the link on the medium." GNU's manual (Formats) states the
same 100-character limit and the oracle's own message says "not dumped", yet
it stores a link that points somewhere else. A script that ignores the status
and extracts the archive would get a wrong symbolic link; with hoard it gets
none. Scripts that check the status see 2 from both.

**Rows.** `tests/ustar_overflow.py`: `oracle-ustar-overlong-link-partial-entry`
pins the oracle's exact archive, standard error and status;
`hoard-ustar-overlong-link-no-entry` holds hoard's.

## 2. An archive that ends inside member data

Command: any `-t` or `-x` of an archive cut short inside a member's data or
the padding after it, read from a file or from standard input. The rows cut
oracle-made GNU, ustar and pax archives of a 123456-byte member at its first
data byte, inside a block, on a block edge, one byte before its end, and
inside its padding.

**Oracle.** Status 2 and one of four texts, chosen by how the archive is
read and where the cut falls rather than by what went wrong:

    tar: rmtlseek not stopped at a record boundary
    tar: Error is not recoverable: exiting now

from a file with `-t` when the cut lies beyond the record being read;

    tar: Unexpected EOF in archive
    tar: rmtlseek not stopped at a record boundary
    tar: Error is not recoverable: exiting now

from a file with `-x` in the same place; `tar: Unexpected EOF in archive`
once before the last line when the archive is a pipe with `-t`, or a file
with `-t` and the cut in the last record; and twice before it with `-x` in
those places. Extraction keeps only the whole 512-byte blocks of the cut
member, leaves it mode 0600 with the time of extraction, and still settles
the directories extracted before it.

**hoard.** Every form prints

    tar: Unexpected EOF in archive
    tar: Error is not recoverable: exiting now

with status 2. Standard output and the extracted tree are the oracle's,
including the whole-block rule and the settled directories.

**Why.** The archive is merely short. A message about seeking on a remote
tape is not what happened, and one condition should have one message, the
same whether the archive is a file or a pipe. The status is unchanged.

**Rows.** `tests/truncated_archive.py`: `oracle-truncated-CASE` pins the
oracle's status, standard error, standard output and tree for every case
(`tests/truncated-archive.json`); `hoard-truncated-CASE` holds hoard's.

## 3. An archive that ends inside a header or a long-name record

Command: `-t` or `-x` of an archive whose last member header, GNU long-name
record or pax extended header is cut short, that ends in fewer than 512
trailing bytes holding a nonzero byte, after at least one whole member, or
that ends after a whole GNU long-name or long-link record or pax extended
header, before the member header it describes, whatever follows the
record: nothing, two zero blocks, one zero block, fewer than 512 zero
bytes or zero padding to the end of the record, with `-i` or without.

**Oracle.** A cut header block is ignored: the members before it are
listed or extracted, nothing is printed on standard error and the status is
0, so the lost member is reported nowhere. A cut inside a GNU long-name
record prints

    tar: Unexpected EOF in archive
    tar: Exiting with failure status due to previous errors

with status 2. A cut inside a pax extended header's data already prints the
two lines below, and hoard matches it there. An archive that ends right
after a whole long-name record or pax extended header is treated like a
cut header: the record is dropped, nothing is printed and the status is 0.
So is one that ends with zero blocks or zero bytes after such a record,
except that a single zero block prints `tar: A lone zero block at N`, still
with status 0; under `-i` that block is read past and nothing is printed.

**hoard.** The members before the cut are listed or extracted as the oracle
does, then

    tar: Unexpected EOF in archive
    tar: Error is not recoverable: exiting now

with status 2. Member names given as operands are not reported missing
after a cut, as the oracle does not report them after a cut inside data.

**Why.** A partial header holding data is the start of a member the archive
lost; succeeding silently hides that from every script that checks the
status. The long-name text is a third message for the same condition.
An extension record is written only in front of the member it describes,
so an archive that stops after one has lost that member too, and an end
marker after the record does not bring the member back. A lone zero block
there prints the two lines alone, as every other cut does, not the lone
zero block warning. A partial first block still prints the oracle's `This
does not look like a tar archive`, and fewer than 512 zero bytes after the
last member, or a lone zero block, are still a normal end, as in the oracle.

**Rows.** As for entry 2, in the same file. The oracle's silence after a
whole extension record is pinned by the `oracle-truncated-*-after-x-*` and
`oracle-truncated-*-after-long-*` rows, and its bytes when zero blocks or
zero bytes follow the record by the `oracle-truncated-*-ext-*` rows, so a
change in the oracle is noticed.

## 4. Concatenated quoted or variable parts in option and filter words

Command: any command with `TAR_OPTIONS` holding a word with a quote after its
first character, such as `--owner="a b":7`, `--owner=a"b"c:7` or
`"--owner=a b":7`, for example `-cvvf - one`.

**Oracle.** It aborts. Standard error is

    *** buffer overflow detected ***: terminated

the process is killed by signal 6, and nothing is written. A word that is
quoted whole, or holds a quote only through a backslash escape, is read
normally.

**hoard.** It joins the quoted and unquoted parts of the word as a shell does,
so `--owner="a b":7` is `--owner=a b:7`, and runs the command as the oracle
runs that word written without the inner quotes.

**Why.** A crash is not behaviour to match. The oracle's own handling of the
same word quoted whole shows what the option means.

**Rows.** `tests/tar_options_quotes.py`: `oracle-tar-options-inner-quote-FORM`
pins the oracle's abort for six forms; `hoard-tar-options-inner-quote-FORM`
requires hoard's run of each form to equal the oracle's run of the same word
without its inner quotes.

### Read-side external filter commands

The same rule covers `-I` words on read. With the generated argument-recording
filter `probe-filter` and `HOARD_FILTER_ARG=fixture value`, these two forms
were each observed 20 times with identical complete outcomes:

| Filter command text | Oracle observation | Observation SHA-256 |
| --- | --- | --- |
| `probe-filter pre${HOARD_FILTER_ARG}post` | The filter child aborts with signal 6 after the checked-buffer message; tar reports the child signal and exits 2, with no standard output | `a36a0e10741a03cc0c236a79e43fed00f7588a54e842245fb72d1ddd52a93891` |
| `probe-filter "$HOARD_FILTER_ARG"x` | The filter receives an empty argument, then `-d`, rather than the concatenated value; listing still exits 0 | `6e4a0f3e0fee0822d7218dbfa2686e6c6b7091beece5fb6836b7a133cec561f4` |

hoard concatenates the first word as `prefixture valuepost` and the second as
`fixture valuex`, preserving each as one argument, then appends `-d`. The
comparison uses GNU tar with that complete argument safely quoted as one word.
It neither reproduces the memory failure nor treats the empty value as correct.

`tests/filter_read_concat.py` keeps separate `oracle-filter-read-concat-brace`
and `oracle-filter-read-concat-quote` observations and compares the corresponding
`hoard-filter-read-concat-*` rows against the safe equivalents. The full status,
standard output and standard error are pinned in
`tests/filter-read-concat-oracle.json`; the digests above bind each canonical
observation, not a claim about hoard's status. Every other filter word remains
an exact comparison unless separately documented.

## 5. A remote archive name

Command: `-f` or `TAPE` naming `HOST:FILE` or `USER@HOST:FILE`, with the colon
before any slash and no newline in the name, without `--force-local`; for
example `-tf backup.invalid:/x`.

**Oracle.** It resolves the host. When the host does not resolve it prints

    tar: Cannot connect to HOST: resolve failed

with status 128 and nothing else (after creating an `--index-file`, and
after the `--mtime` note under `-v`). When the host resolves, it starts a
remote shell to reach an `rmt` program there, and what follows depends on the
network, the remote shell and the remote host.

**hoard.** It has no remote transport. Every such name ends with the
oracle's text for a host that does not resolve, the host as the oracle
takes it (after the first `@`), and status 128.

**Why.** Reaching another host through a remote shell is outside what hoard
builds. Refusing in the oracle's words, with its status, keeps scripts that
test for the failure working, and never writes a local file named like a
host.

**Rows.** `tools/oracle`: the `read-rem-*` rows hold both programs to the
same bytes for hosts that do not resolve, including empty hosts, users, a
second colon and the names that stay local (a slash before the colon, a
leading colon, a newline anywhere, `--force-local`). A host that resolves is
not rowed: the oracle's behaviour then depends on the machine it runs on.

## 6. The verbose listing of a create with `--mtime`

Command: a create whose verbose listing is long (`-cvv`, or `-cv` with
`--utc`) and that stores another modification time than the file's own, by
`--mtime` alone or with `--clamp-mtime`; for example
`-cvvf out.tar --mtime=@0 one`.

**Oracle.** It stores the time `--mtime` gives, and lists each file with its
own modification time, as though `--mtime` had not been given. Listing the
archive afterwards with `-tv` shows the stored time. Ownership given by
`--owner` and `--group` is listed as stored.

**hoard.** It stores the same bytes and lists the stored time, the time a
later `-tv` of the archive shows. The status and the archive are the
oracle's.

**Why.** The listing of a create describes what was written. Listing one
time while storing another, for the time alone among the fields an option
can override, misleads whoever reads the listing to check the archive.

**Rows.** `tests/vv_mtime.py`: `oracle-vv-stored-time-FORM` pins that the
oracle lists the same times with and without the time options while the
archive differs; `hoard-vv-stored-time-FORM` requires hoard's archive and
status to equal the oracle's, and its listing to be the oracle's own `-tv`
listing of that archive. Seven forms: `--mtime` in gnu and pax, under
`--utc`, and `--clamp-mtime` four ways.

## 7. The short-write count when a creation filter exits without reading

Three failed-create fixtures use an empty `-I` command, the quoted whole word
`"gzip -1"`, or `compression-row-no-such-filter`, with a 10240-byte record.
Both programs exit 2, produce an empty archive and no standard output, and
print the same diagnostics except for `N` in this one line:

    tar: ARCHIVE: Wrote only N of 10240 bytes

The pinned GNU observations report 4096. hoard reports the actual acknowledged
remainder of the failed record; the observed values are 0 and 4096. A writer
can fill the pipe before the helper closes, or encounter the closed reader
before starting another record. Compiler optimization and scheduling change
which happens. Neither program's count is substituted for the other's, and
hoard's helper launch order is unchanged.

Only `N` in that one line is an exception for these three fixtures. The file
name, denominator 10240, status 2, empty archive and standard output, shell and
child diagnostics, line order and every other standard-error byte remain
exact. Other commands and short-write diagnostics get no such exception.
These rows are reported as `EXCEPTION`, separately from byte-exact agreements.

The 180 raw GNU observations are retained unchanged in
`tests/failed-create-oracle.json`, SHA-256
`6eadf27756f5a4cfcf6853ce9b44046e26b295b8f1ecc5c3944d36b62092c6e4`.
`tests/test_compression_runtime.py` rejects changes outside the count token.
`tests/partial_progress.py` independently drives the production write,
progress accounting and diagnostic against a measured pipe state: the reader
is held open, the nonblocking pipe is filled, and a known number of bytes is
drained. It checks exact remainders rather than comparing two races. Capacity
and page size are read at runtime; an unsupported host reports a named skip,
not a pass, and Linux must execute the rows.

## Own text

`--help` and `--version` print hoard's own text, since hoard is not GNU tar.
Their streams and status (standard output, 0) follow the oracle. Apart from
entry 7's count token, diagnostics follow the oracle byte for byte, with the
program name taken from argv[0].
`--usage` inside `TAR_OPTIONS` makes the oracle print its usage text and go on
to read the command line; hoard prints its own usage text and stops there, as
it does for `--usage` on the command line. `--show-defaults` prints hoard's own
defaults, `--format=gnu -f- -b20 --quoting-style=escape`; the oracle adds the
path of an `rmt` program hoard does not have.
