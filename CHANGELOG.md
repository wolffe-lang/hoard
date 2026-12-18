# Changelog

## 0.1.0 — 2026-12-18

- First release. Create, list and extract GNU, ustar and pax archives. See
  the initial archive contract, the Linux comparisons against GNU tar 1.35
  and the published differences for the limits of compatibility.
- Skip payloads when listing regular seekable archives. Read payloads
  directly into chunks, batch record work, and encode ordinary headers
  directly in the archive record without a temporary block. Extended
  headers still stage the sequence before writing. The measured Linux
  release build passed all 12 speed rows and four uncompressed streaming
  memory rows; the 10,240-file create cases took 1.87 to 1.88 times GNU
  tar's child CPU, with matching output on the measured fixtures.
- Listing a 128 MiB archive by seeking past its payload takes 0.89 times
  GNU tar's CPU for ustar and 0.87 times for pax on Linux, with identical
  listings. A seek never hides a short archive: all 60 read checks for
  ustar, pax and GNU archives, with seeking and with `--no-seek`, report an
  archive cut inside a member's contents, its padding or the next header
  with status 2, and accept none.
- Sort directory entries by index during creation instead of copying
  entries and names. Sort order and archive bytes are unchanged. In the
  40,960-file Linux test, peak RSS fell from 530,992 KiB to 66,764 KiB;
  all 154 measured archive comparisons matched GNU tar.
- Release each member's stat lookup and header scratch once the member is
  written, so the memory kept during create no longer grows with the
  number of members. In the same 40,960-file test peak RSS fell further, from
  66,776 KiB to 25,604 KiB, measured in two steps; the 10,240-file case
  fell from 19,052 KiB to 8,696 KiB. Archive bytes still matched GNU tar
  on every measured fixture.

- Stream gzip and `-I` filters through outside programs with bounded buffers.
  Creation uses `/bin/sh -c PROG`; reading splits arguments and appends `-d`
  without a shell. Add gzip aliases, file-signature detection, compressed-pipe
  and compressed-operation refusals, child-status handling and native/static
  coverage. The separate 96-row corpus has 93 passing comparisons and three
  published count-only exceptions.

- Publish the scheduling-dependent short-write count exception for three
  failed-create fixtures; every other byte remains exact. Retain raw GNU
  observations and independently check real counts, completed records and
  diagnostics from measured pipe state. Extend the concatenated-word
  divergence to read-side filters without reproducing the oracle's abort or
  empty argument (`docs/DIVERGENCES.md`, entries 4 and 7).

- Prepare the compression oracle: snapshot zstd, gzip 1.13 first on its
  PATH, executable digest checks and 90 pinned GNU-only observations across
  gzip, bzip2, xz, lzma and zstd. Creation is compared after decompression;
  listing, status, diagnostics and extracted trees are checked too. These
  GNU-only observations remain separate from hoard's runtime comparisons.

- Report a member lost after a GNU long-name record or pax extended header
  also when the archive ends there with zero blocks, a lone zero block,
  fewer than 512 zero bytes or zero padding to the record, read past under
  `-i` or not: `Unexpected EOF in archive` and status 2, where GNU tar
  succeeds silently (`docs/DIVERGENCES.md`, entry 3).

- Build `--pax-option` as GNU tar 1.35 behaves. `exthdr.name` templates
  (`%d`, `%f`, `%n`, `%p`, `%%`) and `exthdr.mtime` set the extended
  headers' names and times; `delete=` takes shell patterns over the records
  hoard writes, and `delete=atime` alone now keeps `ctime`; `KEY:=VALUE`
  records follow a member's own records, in the pinned build's order, in
  the headers those records call for; a value in braces is a date. On read,
  `delete=` and `KEY:=VALUE` apply to the records. An unknown keyword gets
  GNU tar's text; `KEY=VALUE`, which writes a global header, is refused by
  name. The corpus grows to 2733 cases.

- Read `-T` name lists as GNU tar 1.35 does. A line is a name as written,
  not trimmed, with escapes unquoted unless `--no-unquote`; blank lines are
  skipped. A line starting with `-` may hold a positional option, its
  argument after `=` or a space or attached to `-C`, `-X` or `-T`; any other
  option line is reported by its line number and fails the run. `--null`
  separates names by NUL bytes, a NUL without it is warned about and then
  separates, `--verbatim-files-from` takes every line as a name, the same
  list twice is refused, and `-T -` reads standard input. Names from a list
  sit in order with the operands, on create and as member names on `-t`
  and `-x`. The corpus grows to 2675 cases.

- Build the patterns as GNU tar 1.35 behaves. `--exclude` and `-X` (one
  pattern a line, trailing white space dropped, `-X -` from standard input)
  leave out matching files on create and members on read, by default with
  wildcards that cross `/`, unanchored, a leading directory counting.
  `--exclude-vcs`, `--exclude-backups`, `--exclude-vcs-ignores`,
  `--exclude-ignore[-recursive]`, `--exclude-caches[-under|-all]` and
  `--exclude-tag[-under|-all]` act as GNU tar's do, with its messages. Member
  names on `-t` and `-x` take `--wildcards`, `--no-anchored` and
  `--ignore-case`, and a literal name with pattern characters that is not
  found gets GNU tar's warning. The pattern options are positional: each
  applies to the names after it, and one after the last operand of a create
  is reported. The corpus grows to 2622 cases.

- Read every date GNU tar 1.35 reads, in `--mtime`, `--newer`,
  `--after-date`, `-N` and `--newer-mtime`: calendar dates, times of day,
  zone names and corrections, days of the week, relative items, pure
  numbers, `@SECONDS` and `TZ="RULE"` prefixes, with the `Treating date`
  note under `-v` when the reading differs from the text. A name starting
  with `/` or `.` takes that file's modification time. An unparseable date
  is warned about and stored as the earliest time, as GNU tar does.
  `--newer` and its spellings leave out files older than the date, by
  modification or change time (`--newer-mtime`: modification time alone),
  and pass older members on `-t` and `-x`. `--clamp-mtime` lowers only later
  times to `--mtime`. A long listing of a create with `--mtime` shows the
  stored time (`docs/DIVERGENCES.md`, entry 6). The corpus grows to 2413
  cases, and corpus case directories carry a digest of their name, so names
  that differ only in case never share one.

- Report an archive that ends right after a GNU long-name or long-link
  record or a pax extended header, before the member it describes, with the
  two lines and status 2 used for every other cut (`docs/DIVERGENCES.md`,
  entry 3), where GNU tar 1.35 drops the record silently. Zero blocks after
  such a record are still a normal end. The truncation rows grow to 1014
  cases.

- Build the create controls as GNU tar 1.35 behaves: `-h` follows links (a
  link that dangles inside a directory ends the run with status 1),
  `--hard-dereference` stores every link whole, `-l` names the files whose
  links were not all archived, `--recursion`/`--no-recursion` and
  `--unquote`/`--no-unquote` are positional and reported when they follow
  the last operand, `--sort` orders by name or inode, `--ignore-failed-read`
  turns read failures into warnings, `--atime-preserve` puts access times
  back, `--add-file` adds a name, `--mode` takes POSIX's symbolic and octal
  forms, and `--one-file-system` stays on each operand's file system.
  Operands are unquoted as GNU tar unquotes them. An archive that is
  `/dev/null` counts file data without opening the files, a directory that
  cannot be read is left out, and an empty operand is reported, all as GNU
  tar does. `--atime-preserve=system` is refused by name. The corpus grows
  to 2114 cases; the gate's container gets two tmpfs mounts for the
  `--one-file-system` rows, and `tests/atime_preserve.py` compares the times
  a create leaves.

- Build the read controls as GNU tar 1.35 behaves: `-i` reads past zero
  blocks, `--record-size` takes its digits, suffixes and errors,
  `--occurrence` acts on the given occurrence of each name and stops reading
  once every name has it, `-K` starts at a member, and `-s` matches the names
  in archive order. `-B`, `-n`, `--seek`, `--no-seek` and `--restrict` are
  accepted. A remote archive name is refused with GNU tar's text for a host
  that does not resolve and status 128 (`docs/DIVERGENCES.md`, entry 5);
  `--force-local` keeps such a name local. `-R` now numbers the block after a
  header that does not decode and marks the end wherever a header was due, a
  lone zero block before a header is reported, and an empty first name takes
  every member, all as GNU tar does. The corpus grows to 1766 cases and the
  truncation rows to 918, with the GNU cuts also read under `-R`, `-i`, `-B`,
  `-n`, `--no-seek`, `-b1` and `--warning`.

- Build the listing controls as GNU tar 1.35 prints them: the ten
  `--quoting-style` values with `--quote-chars` and `--no-quote-chars`
  (messages about a file also quote a colon), listings and the `--mtime` note
  in local time through `TZ` with `--utc` and `--full-time`, `-R`, `--totals`,
  `--index-file`, `--show-omitted-dirs`, `--show-stored-names` and
  `--warning`. Unknown pax keywords are reported, and extraction reports
  member times in the future or before the epoch. `--show-defaults` prints
  hoard's own defaults. The corpus grows to 1251 cases; rows that read the
  wall clock run on a frozen clock and are not measured on the static binary.
- Read the command line as GNU tar 1.35 reads it: long options resolve and
  list their possibilities in its own table order, every option's argument
  is checked before anything not yet built is refused, operations not yet
  built still conflict, and the old-style first word expands letter by
  letter (a dash ends the options, a digit is refused). `TAR_OPTIONS` is
  read first, with its quoting, C escapes and error lines; `TAPE` names the
  default archive; a second `-f` is refused; `-b` takes leading blanks and
  `+` and goes up to 2147483647. argp's hidden `--program-name` and
  `--HANG` are built. The corpus grows to 963 cases. A quote inside a
  `TAR_OPTIONS` word, which makes GNU tar abort, joins the parts of the word
  as a shell does (`docs/DIVERGENCES.md`, entry 4).
- Report an archive that ends inside a member's data, a header or a GNU
  long-name record with `Unexpected EOF in archive` and status 2, in every
  form; the oracle's own texts for these cuts, and its silent success when a
  header is cut, are in `docs/DIVERGENCES.md`. Extract only the whole blocks
  of a cut member and settle the directories extracted before it, as GNU tar
  does. Refuse a partial first block as not a tar archive, and report a cut
  inside pax extended or global header data, both as GNU tar does.
- Cache the oracle image by its recipe and verify it on every run, retry the
  package snapshot fetch with growing pauses, and report a mirror that does
  not answer as a fetch failure, not a gate verdict.
- Run the hosted root device comparison on every pull request, in a scratch
  tree the runner owns: on trunk's first run the runner could not create it
  under the root-owned build tree, so no device row ran.
- Create (`-c`), list (`-t`) and extract (`-x`) archives in the GNU, ustar and
  pax formats with `-f` (a file, or `-` for standard input and output), `-C`,
  `-v`/`-vv`, operands and the old-style first word. Archives, listings,
  diagnostics and exit statuses match GNU tar 1.35 on the 479-case command
  corpus; the one published difference is in `docs/DIVERGENCES.md`.
- Stream member data through one record buffer: creating and extracting a
  4 GiB member through a pipe peaks near 2.3 MiB resident.
- Pin the oracle by its signed release tarballs, a dated package snapshot and
  the built binaries' digests; pin the compiler, standard library and
  interpreter by digest.
- Build a static x86-64 binary twice and refuse it unless both digests agree.
- Add the header codec for ustar, pax and GNU headers with unit rows on the
  native, checked and reference engines and 360 codec archives compared with
  the oracle's.
