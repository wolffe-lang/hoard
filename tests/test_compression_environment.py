#!/usr/bin/env python3
"""Compression environment predictions, before the image change.

1. The current package recipe omits zstd; its named availability row will fail.
2. Compression rows must resolve gzip to the signed 1.13 build, not the distro
   executable. Their identity record must include every filter and /bin/sh.
3. Adding a snapshot package changes the exact package-closure digest. That
   digest and executable identities require measurement, never guessed pins.
"""
