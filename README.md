# hoard

A `tar` written in [wolf](https://github.com/wolffe-lang/wolf-lang), compared
byte for byte with GNU tar 1.35 built from its signed release tarball.

| Platform | Coverage |
| --- | --- |
| Linux x86-64 | Ubuntu 24.04 oracle container; native, release and reproducible static builds; the command corpus, the memory row and the hosted root device job |
| macOS arm64 | Native and release builds and the unit rows; macOS's own tar is never the oracle |

## Status

This is the first light. `-c`, `-t` and `-x` work over files, directories,
symbolic links, hard links and FIFOs in the GNU (default), ustar and pax
formats, with `-f FILE`, `-f -` (standard input or output), `-C DIR`, `-v` and
`-vv`, `-b`, `-H`/`--format`, `-P`, `-p`, `--same-owner`/`--no-same-owner`,
`--numeric-owner`, `--owner`, `--group`, `--mtime` with every date form GNU
tar reads, `--newer`/`--after-date`/`-N`, `--newer-mtime`, `--clamp-mtime` and the
`--pax-option` (extended header names and times, `delete=` patterns and
`KEY:=VALUE` records; `KEY=VALUE`, which writes a global header, is refused
by name), with `TAR_OPTIONS` and
`TAPE` read as GNU tar reads them, and the listing controls: the quoting
styles, local time with `--utc` and `--full-time`, `-R`, `--totals`,
`--index-file`, `--show-omitted-dirs`, `--show-stored-names` and `--warning`,
and the read controls: `-i`, `--record-size`, `--occurrence`, `-K`, `-s`,
`--force-local`, `-B`, `-n`/`--seek`, `--no-seek` and `--restrict`,
and the create controls: `-h`,
`--hard-dereference`, `-l`, `--recursion`/`--no-recursion`, `--sort`,
`--ignore-failed-read`, `--atime-preserve`, `--add-file`, `--mode`,
`--one-file-system` and `--unquote`/`--no-unquote`, with operands unquoted as
GNU tar unquotes them, and the patterns: `--exclude`, `-X`, the
version-control, backup, ignore-file, cache and tag families, and member
names on `-t` and `-x` with `--wildcards`, `--anchored`,
`--wildcards-match-slash` and `--ignore-case` and their negations, all
positional as in GNU tar, and the name lists: `-T` with its lines kept as
written, the options a list may hold, `--null` and `--verbatim-files-from`.
Extraction supports `--strip-components=N`, `-O`/`--to-stdout`, and
`-k`/`--keep-old-files`. Listing or skipping a member on a regular,
uncompressed archive seeks past its payload if the file contains the whole
padded member. `--no-seek`, pipes and filtered inputs read those bytes
instead.
A remote archive name (`HOST:FILE`) is refused as GNU
tar refuses a host that does not resolve. Character and block devices are
archived; creating device nodes on extraction is not yet supported. Other
options, and `--atime-preserve=system`, are refused by name.

Gzip uses an outside program: `-z`, `--gzip`, `--gunzip` and `--ungzip` work
for creation and reading, and `-I`/`--use-compress-program` selects a filter.
Creation runs `/bin/sh -c PROG`; reading splits the measured quote, escape and
environment-variable syntax into arguments and appends `-d`, without running
a shell. A seekable gzip file is detected by its signature; a compressed pipe
needs an explicit filter option. Updating, concatenating or using multiple
volumes with compression is refused. Dedicated bzip2, xz, lzma and zstd flags,
and suffix-based selection, are not implemented yet.

The separate 96-row gzip/filter corpus has 93 passing reference comparisons
and three published short-write-count exceptions. The passing comparisons
include the safe-equivalent filter words documented in divergence 4; they are
not all comparisons of identical original command text. The count-only
exception is [documented separately](docs/DIVERGENCES.md#7-the-short-write-count-when-a-creation-filter-exits-without-reading).

The command corpus (`tools/oracle`) runs **2733 cases** against the pinned
build and all agree: nine generated fixture trees in each of the three formats
under four creation, four listing and five extraction forms, plus the option
grammar (every ambiguous prefix, old-style words, `TAR_OPTIONS`, `TAPE` and
argp's hidden options), the listing controls (quoting styles, time zones,
block numbers, totals, warnings), the read controls (zero blocks, record
sizes, occurrences, starting members, names in archive order, remote names),
the create controls (links, recursion, sorting, unreadable files, modes,
file systems, unquoting), the date grammar (every measured date string,
file dates, `--newer`, `--clamp-mtime`), the patterns (exclusion and its
families on create and read, wildcard member names), the name lists,
statuses, malformed archives, extraction
safety (`..`, absolute names, symbolic-link traversal, hard links, `-P`) and
permissions as root and as an ordinary user. Each case compares the exit
status, standard output, standard error, every archive written and the
extracted tree. Rows that read the wall clock run on a frozen clock and are
reported as not measured on the static binary; the `--one-file-system` rows
need two tmpfs mounts the gate's container is given. `tests/atime_preserve.py`
compares the access and change times each program leaves. The families not yet covered
are printed at the end of every run.

hoard does the correct thing where GNU tar contradicts POSIX or its own
manual, and publishes each such case in [docs/DIVERGENCES.md](docs/DIVERGENCES.md).
One of them is the archive that ends too soon: hoard reports every cut after
the first member with one message and status 2, where the oracle prints one
of four texts or, for a cut header or an archive that stops after an
extension record, with an end marker or without, nothing about the loss
(`tests/truncated_archive.py`, 1038 cases).

Member data is never held whole. The uncompressed 4 GiB create/extract pipe
row peaks near 2.3 MiB resident (`tools/memory`, gated at 32 MiB). Compressed
large-stream memory has not yet been measured; no equivalent claim is made.
Listing and extraction release scratch after each member. The Linux gate
checks retained memory for many small files in both ustar and pax and
checks the listing and extracted tree (`tests/read_memory_ledger.py`).

A create whose archive cannot be written exits 2 with GNU tar's message.
The Linux gate caps the archive's size and closes its pipe on the native and
release builds, and compares status, message and bytes with the oracle
(`tests/create_write_errors.py`).

## Building

    tools/fetch-toolchain        # the pinned wolf compiler, std and lupin
    tools/build --all            # target/native/hoard and target/release/hoard
    tools/mkhoard target/dist    # static x86-64 Linux, built twice, digests compared

## Testing

The oracle runs in the pinned Ubuntu container (`ci/oracle.Containerfile`,
dated package snapshot):

    tools/fetch-oracle           # build GNU tar and gzip, check their digests
    tools/gate                   # every acceptance leaf, one END line each

`tools/oracle --only NAME` runs one case; `tools/check-test` runs the unit
rows on the native, checked and reference engines. The command gate counts
archive payload reads on files and pipes without a timing threshold and
checks that the chunk readers do not request a second copy.

The [initial ustar and pax contract](docs/CONTRACT.md) defines the smaller
standalone slice run by `tests/contract-rows`. It covers extraction controls
and early refusal separately from the CI corpus. The
[Linux measurement protocol](docs/LINUX-MEASUREMENTS.md) specifies the
native and release parity runs and the release speed and memory comparisons.

CI builds that image with no network: every package it installs is a file of
`ci/oracle-inputs.lock`, named by its size and SHA512 from Ubuntu's signed
package indexes. `ci/oracle-inputs` fetches the files first and takes each
from the first source that gives exactly those bytes: the Actions cache; the
archive's pool, which holds every version still current, is mirrored apart
from the others and says at once when it has a file no more; Launchpad's
librarian, which keeps every version ever published; and Ubuntu's snapshot
archive. The pool goes first because it stayed fast and whole through the
snapshot archive's outage of December 2026, when the librarian was slow too. A
source that fails two files in a row is asked last until it gives one again;
one that answers that it has no such file has not failed. A file no source
gives ends the step with `FETCH-FAILURE`, exit 75: a fetch failure, not a
verdict.

`tools/compression-oracle` checks 90 oracle-only observations: GNU tar with
gzip, bzip2, xz, lzma and zstd, in three archive formats, over files and
standard input/output. Each creation is decompressed and compared with the
complete plain archive; listings, diagnostics, statuses and extracted trees
are checked as well. The signed gzip 1.13 build comes first on PATH; the
other filters come from the dated package snapshot. Every executable digest,
including `/bin/sh` and the probe interpreter, is checked before a row runs.
These 90 observations remain oracle-only and do not add to hoard's agreement
count. `--record PATH` captures them for review and never updates the committed
observations during a normal check.

`tools/compression-runtime --bin PATH --label native` checks the 96 separate
runtime rows, retaining raw observations and reporting `EXCEPTION` apart from
exact comparisons. `tests/filter_read_concat.py` keeps the original GNU
concatenation outcomes pinned while checking hoard against safe equivalents.
`tests/partial_progress.py --tier native` (also `release` and `static`) checks
real progress and diagnostics against a nonblocking pipe with measured page
size, capacity and occupancy. Unsupported hosts report named skips; Linux must
execute these rows. A constant short-write count fails those tests.

## Sources

POSIX.1-2024 (`pax`, the ustar and pax interchange formats), GNU tar's
installed manual and `--help`, and black-box runs of the pinned build. No GNU
tar, gnulib, paxutils, libarchive or busybox source is read; the release
tarballs are build inputs only. The module map is [docs/MAP.md](docs/MAP.md).

## Licence

GPL-3.0 (`LICENSE`), with the training-data permission in
`LICENSE-TRAINING-DATA`.
