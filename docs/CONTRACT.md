# The initial tar contract

hoard aims to match GNU tar 1.35 for uncompressed ustar and pax archives.
This is the first compatibility slice to hold to that standard, not a list
of everything hoard supports today. The [README](../README.md) describes the
wider implementation. A failing row in this slice is work still to do.

## What is in the slice

| Operation | Required behavior |
| --- | --- |
| Create (`-c`, `--create`) | Write `--format=ustar` or `--format=pax` (`-H`, or `--format=posix` for pax). Archive regular files, directories and their descendants, symbolic links and hard links. Keep operand order; honor `--sort=name` for directory entries. Store file mode, numeric owner and group IDs, and modification time, with the numeric `--owner`, `--group`, `--numeric-owner` and `--mtime=@SECONDS[.FRACTION]` controls. In pax, per-member extended records may carry names, link targets and metadata that do not fit ustar. |
| List (`-t`, `--list`) | Read either format without a format flag. With no member operands, list in archive order; with literal member operands, list the selected names. Match the short and `-v` listings, including quoting, and report missing members as GNU tar does. |
| Extract (`-x`, `--extract`, `--get`) | Read either format, all members or literal selections. Restore file contents, directories, safe relative symbolic links and hard-link relationships. Apply the umask by default for an ordinary user; honor `-p`/`--same-permissions` and `--no-same-owner`. Support `--strip-components=N`, `-O`/`--to-stdout` (no extracted files), and `-k`/`--keep-old-files` (do not replace existing files; match GNU's diagnostics and status). |

In all three operations, support `-f FILE` and its long form, and `-f -`
for archive bytes on stdin or stdout. Honor positional `-C DIR` and
`--directory=DIR`, `-b N`/`--blocking-factor=N` (512-byte blocks; default
20 blocks per record), `-v`/`--verbose`, old-style option words such as
`tvf`, short clusters such as `-cf`, and `--`. Text must go to the same
stream GNU tar uses; verbose create must not contaminate an archive on
stdout. This slice uses explicit `-f`, an ordinary user's fresh working
tree, and relative UTF-8 names; it does not change hoard's default format
or promise every combination of flags, host privileges, or metadata.

The format references are POSIX.1-2024's `pax` sections on
[ustar](https://pubs.opengroup.org/onlinepubs/9799919799/utilities/pax.html#tag_20_94_13_06)
and [pax](https://pubs.opengroup.org/onlinepubs/9799919799/utilities/pax.html#tag_20_94_13_01).
POSIX describes the interchange bytes, not the GNU tar command line. GNU
tar's manual and observed behavior describe the command line. No tar
implementation's source is a reference; the signed GNU release is a build
input only. [Published divergences](DIVERGENCES.md) remain in force, rather
than silently weakening an exact comparison.

## Refuse before opening anything

For a syntactically valid request using an unsupported operation or flag,
name it on stderr, write nothing to stdout, and exit 2. Decide this from
arguments and environment before opening, creating or truncating an archive,
consuming a stream or name list, inspecting source or date-sample paths,
changing directories, starting a filter or remote helper, or touching an
extraction destination. Syntax diagnostics are separate: unknown options and
missing option arguments retain GNU tar's status 64 and wording. Help and
version remain hoard's own text.

The early-refusal set includes archive mutation (`-r`, `-u`, `-A`, `--delete`),
comparison (`-d`), incremental and multi-volume requests, `--sparse` and
`--sparse-version`, ACLs, xattrs, SELinux and `--atime-preserve=system`.
`--pax-option=KEY=VALUE` requests a global header on write and is also an
early refusal; per-member pax extensions are not global headers. Remote
archive names retain their separate, documented status 128 refusal without
network access. These are hoard refusals even when GNU tar accepts the
request. Dedicated compression flags not listed in the README stay out of
this slice; existing gzip and external-filter support is not removed.

A command-line refusal cannot depend on bytes not yet read. Global headers
on input, device-node extraction, malformed input and other archive-dependent
cases are not part of this first row set. Default extraction must not write
outside the destination; `-P` is outside this slice. Existing safety and
malformed-archive rows remain separate and are not replaced by this runner.

## The oracle

Use GNU tar **1.35**, not the system `tar`. The source is
[`tar-1.35.tar.xz`](https://ftp.gnu.org/gnu/tar/tar-1.35.tar.xz) with its
[detached signature](https://ftp.gnu.org/gnu/tar/tar-1.35.tar.xz.sig). Require
SHA-256 `4d62ff37342ec7aed748535323930c7cf94acf71c3591882b26a7ea50f3edc16`
and a good signature from the exact signing fingerprint
`325F650C4C2B6AD58807327A3602B07F55D0C732` in the GNU keyring. Verify both
before unpacking. Use a scratch keyring home, separate download, unpack and
build directories, and a private build directory; do not install system-wide.
Record the source and resulting executable digests and the version line.

- **Linux x86-64 is authoritative.** The existing `tools/fetch-oracle` builds
  under the Ubuntu 24.04 image and package closure pinned in
  [`hoard-oracle.toml`](../hoard-oracle.toml) and `ci/oracle-inputs.lock`.
  It verifies the executable digest and `tar (GNU tar) 1.35` version line.
  No oracle pin, image or existing gate changes for this slice.
- **macOS arm64 is a correctness witness.** Build the same signed release
  locally with `--disable-nls` using `tests/build-contract-oracle DEST`.
  The build receipt binds the signed source and actual executable to this
  host's take; the Linux executable digest is not a macOS pin. Keep the
  receipt and use `--field-oracle DEST` for the comparison. No speed or
  memory gate is inferred from macOS.
- **Linux and PAX follow in separate cards.** Linux runs parity against the
  pinned executable, then the performance and memory gates below. PAX runs
  correctness on its own target filesystem and pipe paths with the same
  fixture and comparison rules. Use a signature-verified native GNU tar 1.35
  build if PAX can run it; otherwise compare with a pinned Linux oracle take
  carried in from the same row inputs. Report the oracle placement and any
  unmeasured host-specific rows. There is no PAX or Linux result in the
  initial macOS record.

## How a row earns agreement

`tests/contract-rows --list` names the initial rows. Run the suite with
`tests/contract-rows --bin PATH --work DIR` in the pinned Linux environment,
or add `--field-oracle DEST` on macOS. `DIR` must be new. Each candidate
and oracle runs as `tar` with the same arguments, explicit stdin, scratch
HOME and working tree, `SHELL=/bin/sh`, `LC_ALL=C`, `TZ=UTC`, umask 022,
and no inherited `TAR_OPTIONS` or `TAPE`. Run these rows as an ordinary user;
use the existing corpus for privileged metadata and device behavior.

- Compare exit status, raw stdout and raw stderr, without sorting, trimming
  or rewriting diagnostics. A timeout, signal or failed fixture build is
  not agreement. Generate each read-side archive once with GNU tar and give
  identical bytes to both sides from a file or stdin. A candidate's own
  reader cannot excuse a defect in its writer.
- For create, compare the entire archive (including checksum, padding, end
  blocks and record fill). Use explicit operand or sorted directory order,
  fixed modes, IDs and mtimes. Use pax `delete=atime,delete=ctime` and a
  fixed `exthdr.name` in deterministic rows. If a future row cannot make
  the bytes deterministic, name the variable fields and compare a
  GNU-read listing and extracted tree instead. Never count that as archive
  byte equality.
- For extract, compare relative names, types, regular-file contents, modes,
  mtime, owners, symlink targets and the sets of names that share an inode.
  Do not compare raw inode numbers, atime, ctime or a symlink's mode and
  timestamps. The initial rows do not compare anonymous intermediate
  directories' timestamps or filesystem-specific attributes. Refusal rows
  assert hoard's own bytes and unchanged outputs separately from the oracle's
  behavior; they do not count as parity.

The runner prints each disagreement by name and exits 1 for candidate
mismatches, 2 for an invalid setup or oracle failure, and 0 only when every
selected comparison or refusal check holds. Initially this is a standalone
red suite, not part of the existing passing CI gate. Keep pass counts,
refusals and failures separate and retain the evidence for each red row.

## Memory and speed bars

These are Linux release targets, not results from this slice. Compare the
release hoard and pinned GNU tar as the same user on the same quiet machine,
with an isolated CPU, identical inputs and a cap on the measurement process.
Check correctness and both process statuses before using a measurement.

- **Memory:** extend the existing 4 GiB plain create/extract pipe row to
  measure each program on the same stream and record a small launcher's
  peak RSS floor. For each hoard phase require peak RSS below 32 MiB and at
  most `max(8 MiB, 2 × GNU peak RSS)`. Confirm with a smaller member that
  payload size does not set the resident size. The bound is for bounded
  records and the streaming fixture, not arbitrarily large `-b`, any number
  of member names, or compressed streams.
- **Speed:** separately take `-c`, `-t` and `-x` over ustar and pax on one
  deterministic large-file workload (at least 64 MiB) and one many-small-file
  workload (at least 10,000 files). Use a named warmed archive for reading
  and an empty destination per extraction. Verify output outside the timed
  interval, warm inputs once, and alternate five takes per side. Report the
  median child user+system CPU and median elapsed time for each operation and
  fixture; require both ratios to be at most 2.0. Grow or batch a fixture if
  its GNU median does not reach 0.1 s, keeping setup out of timed work. Report
  host, executable digests, commands, raw samples and output checks. No
  cross-host ratios and no missing measurement counted as a pass.
