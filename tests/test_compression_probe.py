#!/usr/bin/env python3
"""Predictions for the oracle-only compression probes.

1. Ninety observations cover three formats, five compressors and six paths.
2. Compressed creation equals the same plain stream fed to the pinned program,
   and decompression restores every archive byte, including end padding.
3. GNU reading from a file and stdin agrees with its plain archive behavior;
   extracted trees retain contents, metadata, links and inode equivalence.
4. Missing, extra or changed golden observations and altered executable bytes
   are failures, never silently accepted or regenerated during a check.
"""
