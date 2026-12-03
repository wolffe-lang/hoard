#!/usr/bin/env python3
"""Predictions: 96 runtime rows, plain equality first, no stream/status/tree exceptions.

The non-directory exec reason stays an active failing predicate until its
producer contract is fixed. A known reason mismatch never becomes a skip/pass.
"""
import importlib.util
from importlib.machinery import SourceFileLoader
import pathlib
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]


class CompressionRuntime(unittest.TestCase):
    def module(self):
        spec = importlib.util.spec_from_loader('compression_runtime', SourceFileLoader('compression_runtime', str(ROOT / 'tools/compression-runtime')))
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module

    def test_all_rows_named(self):
        names = self.module().case_names()
        self.assertEqual(len(names), 96)
        self.assertEqual(len(set(names)), 96)
        self.assertIn('cz-runtime-plain-pax', names)
        self.assertIn('cz-runtime-read-notdir', names)
        self.assertIn('cz-runtime-read-child-nonzero', names)
        self.assertIn('cz-runtime-create-empty-filter', names)

    def test_only_documented_concatenation_uses_safe_reference(self):
        module = self.module()
        changed = {case.name: case.reference_flags for case in module.cases() if case.reference_flags is not None}
        self.assertEqual(changed, {
            'cz-runtime-read-words-env-concat': ['-I', "probe-filter 'prefixture valuepost'"],
            'cz-runtime-read-words-env-doubleconcat': ['-I', "probe-filter 'fixture valuex'"],
        })
        notdir = next(case for case in module.cases() if case.name == 'cz-runtime-read-notdir')
        self.assertTrue(notdir.known)
        self.assertIsNone(notdir.reference_flags)

    def test_each_result_dimension_is_checked(self):
        module = self.module()
        expected = dict(status=0, stdout=b'\0archive', stderr=b'', archive=b'\0bytes', tree={'f': {'mode': 420}})
        module.require_equal('owned fixture', expected, expected)
        for key, value in [('status', 1), ('stdout', b'changed'), ('stderr', b'changed'),
                           ('archive', b'changed'), ('tree', {'f': {'mode': 384}})]:
            with self.subTest(key=key):
                actual = dict(expected)
                actual[key] = value
                with self.assertRaisesRegex(ValueError, 'owned fixture differs'):
                    module.require_equal('owned fixture', actual, expected)


if __name__ == '__main__':
    result = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(CompressionRuntime))
    print(('PASS ' if result.wasSuccessful() else 'FAIL ') + 'cz-runtime-checker')
    raise SystemExit(not result.wasSuccessful())
