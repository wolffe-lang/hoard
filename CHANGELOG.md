# Changelog

## Unreleased — 0.1.0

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
