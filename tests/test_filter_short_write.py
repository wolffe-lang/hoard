#!/usr/bin/env python3
"""Integrity checks for the short-write observation parser, not conformance."""
import importlib.util
import pathlib
import unittest


class ShortWriteParser(unittest.TestCase):
    def module(self):
        path = pathlib.Path(__file__).with_name('filter_short_write.py')
        spec = importlib.util.spec_from_file_location('short_write_probe', path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module

    def test_zero_is_an_observation(self):
        self.assertEqual(self.module().write_count(b'tar: archive: Wrote only 0 of 10240 bytes\n'), 0)

    def test_partial_is_an_observation(self):
        self.assertEqual(self.module().write_count(b'tar: archive: Wrote only 4096 of 10240 bytes\n'), 4096)

    def test_absent_is_not_zero(self):
        with self.assertRaises(ValueError):
            self.module().write_count(b'tar: Child returned status 127\n')

    def test_other_record_size_is_rejected(self):
        with self.assertRaises(ValueError):
            self.module().write_count(b'tar: archive: Wrote only 0 of 512 bytes\n')

    def test_duplicate_or_impossible_counts_are_rejected(self):
        for text in (b'Wrote only 4096 of 10240 bytes\n' * 2,
                     b'Wrote only 10241 of 10240 bytes\n'):
            with self.subTest(text=text), self.assertRaises(ValueError):
                self.module().write_count(text)


if __name__ == '__main__':
    unittest.main(verbosity=2)
