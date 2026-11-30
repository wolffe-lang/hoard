# Where hoard differs from GNU tar 1.35

hoard's default is byte-identical behaviour with GNU tar 1.35 built from its
signed release tarball (`hoard-oracle.toml`): archive bytes, standard output,
standard error and the exit status. Where the pinned build contradicts its own
manual or POSIX, writes a damaged archive, or reports a failure and acts
anyway, hoard does the correct thing instead and the difference is published
here. Every entry has one row that holds hoard's behaviour and one that pins
the oracle's, so a later GNU release that fixes the bug is noticed.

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

## Own text

`--help` and `--version` print hoard's own text, since hoard is not GNU tar.
Their streams and status (standard output, 0) follow the oracle. Every other
diagnostic is GNU's byte for byte, with the program name taken from argv[0].
This exception is pending review.
