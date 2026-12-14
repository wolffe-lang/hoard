# Linux contract measurements

This protocol extends the [initial contract](CONTRACT.md#memory-and-speed-bars).
The fixtures, gates and record format were set before taking measurements.
The recorded run below uses those limits without changing the tar, compiler
or CI pins.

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
for context. CPU and elapsed each pass only if hoard is at most 2.0 times GNU. A repeat can increase
the number of matched batches with `--batches`. For an A/A control,
pass the same executable as `--compare base=PATH --compare aa=PATH`;
the two labels rotate separately and are timed and verified independently.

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

## Comparing read-path changes

Use the same fixtures, verification, warmups, batch floor, resource caps,
and 2.0× candidate bars for a follow-up. Pass `--compare trunk=PATH`,
`--compare base=PATH`, and `--compare seek=PATH` to the `speed` arm to
interleave the branch point, the prior measured version, and a build with
only the seek change with the candidate and GNU. Each program is pinned to
the same CPU; rotate which program goes first. Every comparison build must
pass the same out-of-interval output checks. Report its limits as measured
without using the baseline's failure as a candidate failure. Keep separate
median user and system batch sums; the median of their sums need not equal
the sum of their medians.

The baseline `wait4` samples show that user CPU accounts for almost all of
the large create/extract gap. For large ustar creation, the median user time
was 276,502 µs for hoard and 6,937 µs for GNU per four calls; system time
was 136,739 µs and 172,452 µs, respectively. For extraction the respective
values were 276,794/7,926 µs user and 131,992/190,492 µs system. Small ustar
listing was 550,782/70,477 µs user and 215,171/141,816 µs system per 16
calls. These are process-level measurements, not an attribution to any
single function. Use separate user CPU samples to find hot symbols in
create, extract and small-file listing; never preload a profiler for the
speed or memory verdicts. Keep unassigned samples visible.

## Recorded Linux result

On 2026-12-14, the tested head `16659fe8000bc18ec2320dab431f83fcf7d3847c`
ran on Linux x86-64 (kernel 7.2.4, one CPU on an Intel Core i7-12700KF) against
pinned GNU tar 1.35. Native and release each returned 16 exact agreements
and two named refusals, with no differences in the measured parity rows.
Streaming memory passed all four checks. **Speed failed 11 of 12 rows;
only large pax extraction passed.** The overall record exited 1. The
limits are unchanged.

### Speed

Each CPU or elapsed value is the median total for one batch of the stated
size. Each pair of values is GNU first, hoard second. In every failing row,
both CPU and elapsed exceeded the 2.0× limit. Speed RSS is included for
context, not tested against the separate streaming-memory limits.

| Fixture | Format | Operation | Batch | CPU (µs), GNU / hoard | Elapsed (ns), GNU / hoard | CPU ratio | Elapsed ratio | Peak RSS (KiB), GNU / hoard | Verdict |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| large | ustar | create | 4 | 178759 / 413241 | 180347471 / 415509973 | 2.311721× | 2.303941× | 2520 / 3200 | FAIL |
| large | ustar | list | 512 | 221960 / 41395862 | 272225006 / 41621119231 | 186.501451× | 152.892344× | 2432 / 2872 | FAIL |
| large | ustar | extract | 4 | 196886 / 406465 | 198569940 / 408910593 | 2.064469× | 2.059277× | 2360 / 3032 | FAIL |
| large | pax | create | 4 | 186092 / 415035 | 187710245 / 417385104 | 2.230268× | 2.223561× | 2576 / 3348 | FAIL |
| large | pax | list | 512 | 230752 / 42090397 | 280522038 / 42321934623 | 182.405340× | 150.868484× | 2548 / 2872 | FAIL |
| large | pax | extract | 4 | 208385 / 415445 | 210293614 / 417805349 | 1.993642× | 1.986771× | 2588 / 3032 | PASS |
| small-files | ustar | create | 4 | 157624 / 502937 | 159032046 / 505614855 | 3.190739× | 3.179327× | 2360 / 67512 | FAIL |
| small-files | ustar | list | 16 | 213346 / 765104 | 216902173 / 770901547 | 3.586212× | 3.554144× | 2376 / 16632 | FAIL |
| small-files | ustar | extract | 4 | 295461 / 654234 | 300739851 / 661068721 | 2.214282× | 2.198141× | 2520 / 46068 | FAIL |
| small-files | pax | create | 4 | 163253 / 531069 | 164760404 / 534603507 | 3.253043× | 3.244733× | 2596 / 77432 | FAIL |
| small-files | pax | list | 16 | 215651 / 778364 | 219567037 / 783594080 | 3.609369× | 3.568815× | 2528 / 17432 | FAIL |
| small-files | pax | extract | 4 | 295487 / 656738 | 299659145 / 663059506 | 2.222561× | 2.212712× | 2548 / 46872 | FAIL |

The largest gap was large ustar listing: 41.395862 s of CPU for hoard and
0.221960 s for GNU per 512 invocations, or **186.501451× GNU and 93.250725×
the allowed CPU time**. The elapsed ratio was 152.892344× GNU. Large pax
listing was 182.405340× GNU on CPU and 150.868484× elapsed.

At the measured head, [the archive reader](../src/archive/archive.lu)
printed the member name from its header and called `skip_data` for a regular
payload. The skip path did not consult the reader's seekable flag: it read
the entire padded payload into a scratch buffer and discarded it. Hoard did
not decode the 128 MiB of file data, but it read all of it on every listing. GNU tar's
sub-millisecond CPU time per call is consistent with skipping that work on a
seekable file; the take did not trace its syscalls. Full extraction is
unlike listing: both tools must read and write the selected payload. Hoard
uses `write_data` for that copy, and the measured CPU cost was about 2× GNU.

### Streaming memory

The same archive stream and payload checks passed on both tools at both
sizes. The parent floor was 1132 KiB for streaming (1260 KiB for speed).
The relative cap was 8192 KiB in each streaming row; every row also passed
the strict 32768 KiB cap.

| Payload | Operation | GNU peak RSS (KiB) | hoard peak RSS (KiB) | Relative cap (KiB) | Verdict |
| --- | --- | ---: | ---: | ---: | --- |
| 64 MiB | create | 2356 | 3188 | 8192 | PASS |
| 64 MiB | extract | 2516 | 3016 | 8192 | PASS |
| 4 GiB | create | 2476 | 3188 | 8192 | PASS |
| 4 GiB | extract | 2356 | 3024 | 8192 | PASS |

### Evidence identities

The dry exited 0. The run's four arms exited `contract-native=0`,
`contract-release=0`, `speed=1`, and `streaming=0`. The derived Linux image
was `sha256:2f738820347c467f3a93fb13bc972e28acb277360366fdb0a11b831e6070ed09`.

| Binary | SHA-256 |
| --- | --- |
| `target/native/hoard` | `22504c49963759db9dda6fd2a3e2187d4831ddacee9f006ef94ce60c6fb717df` |
| `target/release/hoard` | `ddaafd1741ca0a3f0c0b8f3be601ec7e2204fd516fb1518207b3a3b4a59adb4d` |
| `target/measurement-parent` | `73c5ff4495547a9c60ee4b9db268b2688c8e5277df3b261c3b3298ec05873604` |
| `.oracle/tar` | `04e9c2e4d03d48b56e853e482d6420d50a70d933dc0d7750d36b66d18fb93ca2` |

| Record file | SHA-256 |
| --- | --- |
| `dry.log` | `fbddc379a85e1185b39df9431769eb05eeadcdc38386d2ed90931b9108532620` |
| `run.log` | `66749aae03564b941f31a0b6b15ecff72a0e9bdf23ff388dcf3ae772b130f52d` |
| `contract-native.log` | `61d9518d51cebbeb1b299c4e6a12c30b4f268fb4e8d54e8cbd54403d1c56f0c7` |
| `contract-release.log` | `1962cd5bfa419e61a8ca7db08bc75daaf5bc4736aa9f46b88dfbbdf4d994d5dd` |
| `speed.jsonl` | `8a32b73ef69f8172516a31aed66d71c3607401869fca8a581e2e762c2ca3dd58` |
| `streaming.jsonl` | `2237dbe4a1d61cbb1d3de26cd52efab552bd5dd964e4bfb1c3c7d3c98f62ca57` |

## Comparing small-file creation

Interleave the previous release builds, the candidate and GNU on the same
single CPU for all 12 speed rows and all four streaming-memory rows. The
previous builds are comparisons, not candidate gates. Use the same archive,
listing, extraction and stream checks for every side. The speed and RSS
limits, fixtures, timer floors and sample counts remain unchanged.

In separate small-file create runs, count the executed Linux syscalls and
successful read and write bytes for each tool, with three rotating trials of
each format. Report counts and ranges per invocation and normalize by the
10,240 regular files. The trace includes directory work and startup, so
these rates are amortized, not a claim that every file made the same calls.
The trace is not timed. The untraced speed samples account for total user
and system CPU; the separate user CPU sampler estimates the share of
header and buffer work and keeps unmapped samples visible. Neither tracing
nor sampling is active during a speed or RSS verdict.
