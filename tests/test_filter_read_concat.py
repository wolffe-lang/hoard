#!/usr/bin/env python3
"""Observed divergence pins require 20 identical complete observations."""
import importlib.util
import pathlib
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]


class FilterPins(unittest.TestCase):
    def module(self):
        spec = importlib.util.spec_from_file_location('filter_read_concat', ROOT / 'tests/filter_read_concat.py')
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module

    def test_twenty_complete_observations_required(self):
        module = self.module()
        observation = dict(status=2, stdout_hex='', stderr_hex='6f62736572766564')
        self.assertEqual(module.stable([observation] * 20), observation)
        with self.assertRaises(ValueError):
            module.stable([observation] * 19)
        for key, value in [('status', 0), ('stdout_hex', '00'), ('stderr_hex', '')]:
            with self.subTest(key=key):
                changed = dict(observation)
                changed[key] = value
                with self.assertRaises(ValueError):
                    module.stable([observation] * 19 + [changed])


if __name__ == '__main__':
    result = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(FilterPins))
    print(('PASS ' if result.wasSuccessful() else 'FAIL ') + 'cz-filter-concat-pins')
    raise SystemExit(not result.wasSuccessful())
