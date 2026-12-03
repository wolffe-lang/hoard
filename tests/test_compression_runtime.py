#!/usr/bin/env python3
"""Predictions: 96 runtime rows, plain equality first, no stream/status/tree exceptions.

The non-directory exec reason stays an active failing predicate until its
producer contract is fixed. A known reason mismatch never becomes a skip/pass.
"""
import hashlib
import importlib.util
from importlib.machinery import SourceFileLoader
import json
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

    def test_raw_failed_create_oracle_is_preserved(self):
        raw = (ROOT/'tests/failed-create-oracle.json').read_bytes()
        self.assertEqual(hashlib.sha256(raw).hexdigest(), '6eadf27756f5a4cfcf6853ce9b44046e26b295b8f1ecc5c3944d36b62092c6e4')
        pin = json.loads(raw)
        self.assertEqual(pin['repeats'], 20)
        self.assertEqual(set(pin['observations']), {'native', 'release', 'static'})
        for cases in pin['observations'].values():
            self.assertEqual(set(cases), set(self.module().COUNT_EXCEPTIONS))
            for rows in cases.values():
                self.assertEqual(len(rows), 20)
                self.assertTrue(all(row['status'] == 2 and row['write_count'] == 4096 for row in rows))

    def test_failed_create_count_only_exception(self):
        module = self.module()
        names = {'cz-runtime-create-empty-filter', 'cz-runtime-create-gzip-wholeword',
                 'cz-runtime-create-missing-filter'}
        self.assertEqual(set(module.COUNT_EXCEPTIONS), names)
        expected = dict(status=2, stdout=b'', archive=b'', stderr=b'tar: /owned/archive: Wrote only 4096 of 10240 bytes\ntar: Error is not recoverable: exiting now\n')
        for case in module.cases():
            if case.name in names:
                actual = dict(expected, stderr=expected['stderr'].replace(b'only 4096', b'only 0'))
                self.assertEqual(module.compare_case(case, actual, expected), 'exception')
                self.assertEqual(module.compare_case(case, expected, expected), 'exception')

    def test_count_exception_rejects_every_other_change(self):
        module = self.module()
        case = next(c for c in module.cases() if c.name == 'cz-runtime-create-empty-filter')
        expected = dict(status=2, stdout=b'', archive=b'', stderr=b'tar: /owned/archive: Wrote only 4096 of 10240 bytes\ntar: Error is not recoverable: exiting now\n')
        changes = [('status', 0), ('stdout', b'x'), ('archive', b'x'),
                   ('stderr', expected['stderr'].replace(b'10240', b'512')),
                   ('stderr', expected['stderr'].replace(b'/owned/archive', b'/other/archive')),
                   ('stderr', expected['stderr']+b'extra line\n'),
                   ('stderr', expected['stderr'].replace(b'exiting now', b'exiting later')),
                   ('stderr', expected['stderr'].replace(b'4096', b'10240')),
                   ('stderr', expected['stderr'].replace(b'4096', b'-1')),
                   ('stderr', expected['stderr']*2)]
        for key, value in changes:
            with self.subTest(key=key, value=value), self.assertRaises(ValueError):
                module.compare_case(case, dict(expected, **{key: value}), expected)
        other = next(c for c in module.cases() if c.name == 'cz-runtime-read-child-nonzero')
        with self.assertRaises(ValueError):
            module.compare_case(other, dict(expected, stderr=expected['stderr'].replace(b'4096', b'0')), expected)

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
