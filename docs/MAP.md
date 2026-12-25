# hoard module map

The process edge in `src/hoard.lu` turns argv into `opts.Options`, starts an
`archive.Run`, performs one operation and maps the outcome to GNU tar's exit
statuses: 0, 2 for a failure or a usage error, 64 for an unknown option or a
missing option argument. An active external filter is closed and reaped before
that exit decision, including archive-error paths.

`argv → opts → archive.create | archive.list | archive.extract → status`

- `src/opts/`: the command-line grammar, over one table of every long
  option in the pinned build's own order with its argument kind. The
  old-style first word (`cvf`) expands letter by letter, taking the
  arguments of its letters from the following words in letter order; short
  clusters (`-cvf FILE`), long options with `=` or a separate argument, and
  unique prefixes. `TAR_OPTIONS` is split like a shell word list without
  expansion (C escapes, no globbing) and read first; `TAPE` names the
  default archive. Operands and `-C` keep their order in one item list.
  Options this version does not implement are refused by name, never
  guessed, once the whole command line has been read.
- `src/archive/`: the streaming engine.
  - `Writer` holds one record (`-b` × 512 bytes). Aligned file data goes
    directly from one reusable bounded scratch slab to the output. Filtered
    writes use `write_some`, tracking complete records and the actual remainder
    of a failed record; a reusable tail handles partial writes without growing
    with the archive.
  - `Reader` retains any signature prefix before reading complete blocks, so
    member data streams straight to the extracted file. Only whole blocks
    of a member are written, so a member cut short keeps the blocks that
    arrived whole; any cut after the first member ends the run with one
    report and status 2, after directories are settled.
  - `create` walks operands in order, directories in the host's entry order
    unless `--sort` asks for name or inode order, and remembers files that
    can be reached twice: those with several links, and with two or more
    operands or under `-h` every file and symbolic link (none under
    `--hard-dereference`). Each operand keeps the positional `--recursion`
    and `--unquote` state it was given under; `--one-file-system` stops at
    a directory on another device than its operand's. `--mode` changes
    every stored mode, `-l` counts the links archived, `--atime-preserve`
    puts back the access times a read moved, and an archive that is
    `/dev/null` counts file data without opening the files.
  - `list` and `extract` apply GNU `L`/`K` records and pax `path`, `linkpath`,
    `size`, `uid`, `gid`, `uname`, `gname` and `mtime` records, report
    unreadable headers once per run of bad blocks, and read past zero blocks
    under `-i`. Members are selected through one name list: `-K`'s member
    first, compared as given; each operand counts its exact matches for
    `--occurrence`, which ends the read once every name has its occurrence;
    under `-s` one name is matched at a time and the next takes over once
    it has matched; an empty first name takes every member.
  - A remote archive name (`HOST:FILE`) is refused before anything is read
    or written, with status 128.
  - Extraction strips a leading `/` and everything through the last `..`
    component (reported once per distinct prefix), refuses member names that
    contain `..`, creates symbolic links with absolute or `..` targets behind
    an empty placeholder until the end, and settles a directory's mode, owner
    and times as soon as a member outside it arrives.
- `src/compression/`: external-program transport, not a codec. Creation maps
  a pipe to `/bin/sh -c PROG`; reading splits measured quote/escape/variable
  syntax and appends `-d`. File signatures select gzip on seekable inputs;
  compressed pipes require an explicit option. Child handles and parent pipe
  copies are closed/reaped exactly once, and child status remains observable.
  The read-side non-directory exec reason remains an upstream failure rather
  than a guessed errno or a changed expectation.
- `src/header/`: the header codec for ustar, pax and GNU, both directions:
  octal and base-256 numbers, the checksum, the 155/100 ustar split, pax
  extended records with self-inclusive lengths, GNU `././@LongLink` records.
  It never sees member data.
- `src/names/`: the ten quoting styles for messages and listings (a colon
  quoted too in messages about a file), unsafe-prefix stripping, the
  ten-character mode column and dates in local time through `std.time`.
- `src/dates/`: the date grammar of `--mtime` and `--newer` (calendar
  dates, times of day, zones and corrections, days of the week, relative
  items, pure numbers, `@SECONDS`, `TZ="RULE"` prefixes), the times it
  yields in the process's zone through `std.time`, and the `Treating date`
  rendering.
- `src/globs/`: shell patterns (`*`, `?`, bracket classes, escapes) with
  the four matching options, matched against a whole name or a trailing run
  of its components, a leading directory counting, for exclusions and for
  member names.

## Tools

- `tools/fetch-toolchain`: stages the pinned compiler, standard library and
  interpreter by digest, with retries and bounded downloads.
- `tools/fetch-oracle`: builds GNU tar and gzip from their signed release
  tarballs inside the pinned container and refuses a binary whose digest is
  not the recorded one. Release sources are build inputs only.
- `tools/build`, `tools/mkhoard`: native, release and static builds; the
  static build is made twice and refused unless both digests agree.
- `tools/check-test`: every `src/*_test.lu` on the native, checked and
  reference engines, each row named, the run continuing past a red row.
- `tests/header_oracle.py`: 360 single-member archives from the codec against
  the oracle's.
- `tools/oracle`: the command corpus. `--only NAME` runs one case. Rows that
  read the wall clock preload `tests/fixedclock.c`, built with the
  container's `cc`; on a static binary they print `NOT-MEASURED`. The
  `--one-file-system` rows read `/xdev` and `/xdev/inner`, two tmpfs mounts
  the container is started with: a preflight checks they are distinct
  devices, and without them those rows print `NOT-MEASURED` (red where the
  job sets `HOARD_REQUIRE_XDEV`, as the gate's job does).
- `tests/atime_preserve.py`: which access and change times a create leaves
  moved, with and without `--atime-preserve`, for each program on a fresh
  tree.
- `tests/truncated_archive.py`: oracle-made archives cut at named points,
  read from a file and a pipe; pins the oracle's results
  (`tests/truncated-archive.json`, rewritten by `--record`) and holds
  hoard's.
- `tests/vv_mtime.py`: the long listing of a create with `--mtime` or
  `--clamp-mtime`; pins the oracle's listing of each file's own time and
  holds hoard's listing of the stored time (divergence 6).
- `tests/create_write_errors.py`: creates whose archive stops accepting
  bytes, through a file size limit or a closed pipe; holds the native and
  release builds to the oracle's status, message and accepted bytes.
- `tools/memory`: peak resident size creating and extracting a 4 GiB member
  through a pipe.
- `tools/compression-env`, `tools/compression-oracle`: the fixed compressor
  PATH and executable identities, then 90 GNU-only compression observations
  pinned in `tests/compression-oracle.json`. These are oracle measurements,
  not hoard feature support or additions to the command agreement count.
- `tools/compression-runtime`: 96 separate gzip/filter rows over native,
  release and static programs. Summaries and raw mismatch streams/archives are
  retained; the three published count exceptions are reported apart from
  exact comparisons.
- `tests/filter_read_concat.py`: pins the original GNU concatenation outcomes
  and compares hoard with safe equivalents, as documented in divergence 4.
- `tests/partial_progress.py`, `tests/partial_progress_state.c` and
  `src/partial_progress_probe.lu`: runtime page/capacity/occupancy facts drive
  production IO, record accounting and diagnostic formatting. A held reader,
  nonblocking writer and exact drain establish deterministic progress without
  signals, sleeps or invented write returns. Linux must execute; other hosts
  may report a named skip, never a pass.
- `tests/filter_short_write.py`: repeated raw observations for the three
  failed-create fixtures, optionally checked against the count-only contract.
  The original GNU data remains pinned in `tests/failed-create-oracle.json`.
- `tools/gate`: every leaf above, in order, with an `END` line for each.
