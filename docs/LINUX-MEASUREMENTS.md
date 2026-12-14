# Linux contract measurements

This protocol extends the [initial contract](CONTRACT.md#memory-and-speed-bars).
It sets the fixtures, gates and record format before taking measurements. It
is not a result. It does not change the tar, compiler or CI pins.

## Builds and parity

Use Linux x86-64, an ordinary user, and hoard's existing Ubuntu base digest,
locked package closure, and signature- and digest-verified GNU tar 1.35
executable. Build both native and release with the repository's pinned Wolf
and Lupin. Use a committed snapshot for the builds, scratch HOME and
`SHELL=/bin/sh`; do not use a system tar for any oracle observation. Record
the source head, derived image identity, the three binary digests and the GNU
version. Run all 18 `tests/contract-rows` rows independently against each
build. Expect 16 exact agreements and two named refusals on each, not 18
agreements. Keep raw observations and statuses even when a build disagrees.

## Speed, release only

Take `-c`, `-t` and `-x` for both ustar and pax, for each of these two trees:

| Fixture | Shape | Payload |
| --- | --- | --- |
| `large` | One regular file in `tree/`. The pax basename is 105 ASCII bytes. | 128 MiB of repeated bytes 0–255, written in full. |
| `small-files` | `tree/` with 128 subdirectories, each with 80 files. One basename in each directory is 105 ASCII bytes in pax. | 4 KiB per file, a repeated byte pattern rotated by the file's index (40 MiB total). |

Use fixed source modes and mtime; create with `--sort=name --owner=0
--group=0 --numeric-owner`, and `--pax-option=delete=atime,delete=ctime,exthdr.name=PaxHeaders/entry`
for pax. Create to a named file; reuse the same named, warmed GNU archive for
all list and extract invocations. Extract into a new empty directory each
time with `--no-same-owner`. Verify every sample outside its timed interval:
create archive SHA-256 against the GNU fixture, list bytes against the GNU
listing, and extracted paths, types, modes, mtimes, and content hashes
against the source tree. A nonzero exit, unexpected output or failed check
invalidates that workload. This is warmed, buffered local filesystem I/O;
there is no fsync or machine-wide cache eviction.

Pin the two programs to the same single CPU from a held performance block.
Warm both sides once per operation. Calibrate with five GNU invocations;
choose a power-of-two batch size from 1 through 512 targeting at least 0.15 s
for both GNU metrics. Take five matched batches per side, alternating which
side runs first in each pair across the batches. Sum the per-invocation CPU
and elapsed samples in each batch (fixture preparation, verification and
cleanup are not timed). Compare the medians of the five sums. If either GNU
median is below 0.1 s, repeat with twice the batch size, through 512; if still
below the timer floor, mark that workload not measured. Record the
calibration, raw samples and batch size. Report both programs' median
user+system CPU and median elapsed, and each program's maximum observed RSS
for context. CPU and elapsed each pass only if hoard is at most 2.0 times GNU.

## Streaming memory, release only

Use one regular zero-filled sparse source, first 64 MiB then 4 GiB, with
fixed mode and mtime. With default blocking, pass uncompressed ustar bytes
from `-cf -` to `-xf - --no-same-owner`, without a file archive or payload
buffer in either program. Hash through the pipe in bounded chunks, compare
the two archive stream hashes at each size, and check both programs' create
and extract statuses plus the length, digest, mode and mtime of the
extracted member. Use three matched GNU and hoard pairs at each size with
alternating order. For each size and phase compare the maximum measured
peak RSS over the three valid takes. Hoard passes only with RSS strictly
below 32 MiB and at most `max(8 MiB, 2 × GNU RSS)`. Report the smaller member
beside the 4 GiB result so payload growth is visible; both sizes must pass.

For both measurement arms, launch each measured child from a small C
parent, start a monotonic clock just before fork, and read the child's
user/system time and peak RSS from Linux `wait4`. Retain the raw RSS in KiB;
do not subtract the parent's floor. Measure and record the floor with three
`/bin/true` runs before benchmarking. Give each measured child a 512 MiB
address-space cap, and bound the enclosing container's memory and run time.

## Required evidence

Use exact whole-line checks for the fixed lines below; a missing line is
never a pass. Keep stage, dry and run logs and atomic exit markers. In the
patterns below, uppercase words are fields, not literal values.

- Stage: `HOARD-LINUX-STAGE ok head=HEAD sums=HASH` and
  `HOARD-LINUX-NO-CONTAINER-LEFT phase=stage`.
- Dry: `HOARD-LINUX-PREFLIGHT phase=dry block=BLOCK`,
  `HOARD-LINUX-IMAGE id=ID`, `HOARD-LINUX-TOOLS ok`,
  `HOARD-LINUX-ORACLE sha256=HASH`, `PASS build-native`,
  `PASS create-ustar-file`, `ROWS total=1 agree=1 refusals=0 fail=0`,
  `HOARD-LINUX-DRY-PARENT ok`, `HOARD-LINUX-NO-CONTAINER-LEFT phase=dry`,
  and `HOARD-LINUX-DRY-END exit=0`. The oracle hash must equal the pin.
- Launch: `HOARD-LINUX-NO-CONTAINER-LEFT phase=launch` for the dispatcher,
  then `HOARD-LINUX-LAUNCHED block=BLOCK pid=PID marker=PATH`. Launch requires
  the successful dry for the same head, digests, and block.
- Run: `HOARD-LINUX-PREFLIGHT phase=run block=BLOCK`, the same image, tool
  and oracle lines, `PASS build-native`, `PASS build-release`,
  `END contract-native exit=N`, `END contract-release exit=N`,
  `END speed exit=N`, `END streaming exit=N`,
  `HOARD-LINUX-NO-CONTAINER-LEFT phase=run`, and `HOARD-LINUX-RUN-END exit=N`.
  Each arm's output must match its separate log between `START ARM` and
  its corresponding `END`. Each contract arm has its own named outcomes
  and `ROWS` summary.
  Success requires exactly the 16 expected `PASS` lines and two expected
  `REFUSAL` lines per build, with `ROWS total=18 agree=16 refusals=2 fail=0`.
- Measurements: a `PARENT-FLOOR` line for each measurement arm, 12 `SPEED`
  lines keyed by fixture, format and operation, four `STREAM` lines keyed by
  size and phase, and one `LARGEST-GAP` per arm. Report `PASS`, `FAIL` or
  `NOT-MEASURED` per row and per bar. For failing numeric bars, rank the
  distance by measured value divided by its unchanged limit. Include
  comparisons outside the timed interval and the raw logs needed to check
  the table. A missing measurement is not a pass or a numeric gap.
- Return: before the marker, `no marker yet`; after it, print the four `END`
  lines for a completed measurement, `HOARD-LINUX-NO-CONTAINER-LEFT phase=return`
  and `HOARD-LINUX-RETURNED verdict-exit=N`. Refusals or interrupted phases
  may lack measurements or arm verdicts; keep what exists and return nonzero.

The dry must demonstrate a real native build, GNU identity, one contract row,
and the small measurement parent. Before taking the full record, rehearse
phase dispatch and the line checks without running the Linux build. In
particular, deliberately fail a verdict check for each omitted required
line; a green marker by itself is insufficient. A bar failure is a result
at the published limit, not a reason to move the limit.
