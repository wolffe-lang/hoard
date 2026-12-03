#!/usr/bin/env python3
"""The checked observation, not the runner's process status, is the verdict."""
import hashlib
import importlib.util
from importlib.machinery import SourceFileLoader
import json
import pathlib
import unittest
ROOT=pathlib.Path(__file__).resolve().parents[1]

class CheckedRecords(unittest.TestCase):
    def setUp(self):
        spec=importlib.util.spec_from_loader('check_test',SourceFileLoader('check_test',str(ROOT/'tools/check-test')))
        self.module=importlib.util.module_from_spec(spec);spec.loader.exec_module(self.module)
        output='PASS header-i64-minimum\nPASS header-i64-maximum\n'
        self.record=dict(protocol=1,impl='wolfgang',impl_version='0.2.42',phase_reached='run',verdict='exit(0)',diagnostics=[],warnings=[],stdout_inline=output,stdout_sha256=hashlib.sha256(output.encode()).hexdigest())

    def check(self,code=0):
        return self.module.accept_checked(json.dumps(self.record).encode(),code,'0.2.42',{'header-i64-minimum','header-i64-maximum'})

    def test_compression_requires_every_named_row(self):
        expected = {
            'cz-filter-words-basic', 'cz-filter-words-single', 'cz-filter-words-double',
            'cz-filter-words-backslash', 'cz-filter-words-metachar', 'cz-filter-words-empty',
            'cz-filter-words-empty-quoted', 'cz-gzip-magic', 'cz-filter-var-double',
            'cz-filter-var-unquoted', 'cz-filter-var-single', 'cz-filter-var-default',
            'cz-filter-var-missing', 'cz-filter-var-emptyquoted', 'cz-filter-var-escaped',
            'cz-filter-var-brace-concat', 'cz-filter-var-quote-concat',
            'cz-filter-var-c-escapes', 'cz-filter-unclosed',
        }
        self.assertEqual(self.module.REQUIRED['compression_test'], expected)
        for omitted in expected:
            with self.subTest(omitted=omitted):
                output = ''.join('PASS '+name+'\n' for name in sorted(expected-{omitted}))
                self.record.update(stdout_inline=output, stdout_sha256=hashlib.sha256(output.encode()).hexdigest())
                with self.assertRaises(ValueError):
                    self.module.accept_checked(json.dumps(self.record).encode(), 0, '0.2.42', expected)

    def test_success_requires_the_dynamic_record(self):
        self.assertEqual(self.check(),self.record['stdout_inline'].encode())

    def test_zero_status_with_compilation_failure_is_red(self):
        self.record.update(verdict='fail(E0301)',phase_reached='resolve')
        with self.assertRaises(ValueError):self.check()

    def test_static_pass_is_not_execution(self):
        self.record.update(verdict='pass',phase_reached='wir')
        with self.assertRaises(ValueError):self.check()

    def test_trap_after_every_named_row_is_red(self):
        self.record['verdict']='trap(assert)'
        with self.assertRaises(ValueError):self.check()

    def test_unsupported_is_not_success(self):
        self.record['verdict']='unsupported'
        with self.assertRaises(ValueError):self.check()

    def test_nonzero_tool_status_is_rejected(self):
        with self.assertRaises(ValueError):self.check(1)

    def test_wrong_version_is_rejected(self):
        self.record['impl_version']='0.0.0'
        with self.assertRaises(ValueError):self.check()

    def test_output_digest_is_checked(self):
        self.record['stdout_sha256']='0'*64
        with self.assertRaises(ValueError):self.check()

    def test_missing_named_boundary_row_is_rejected(self):
        self.record['stdout_inline']='PASS header-i64-minimum\n'
        self.record['stdout_sha256']=hashlib.sha256(self.record['stdout_inline'].encode()).hexdigest()
        with self.assertRaises(ValueError):self.check()

    def test_no_record_is_not_success(self):
        with self.assertRaises(ValueError):self.module.accept_checked(b'',0,'0.2.42',set())

    def test_diagnostics_are_not_ignored(self):
        self.record['diagnostics']=[dict(code='E0301')]
        with self.assertRaises(ValueError):self.check()

if __name__=='__main__':
    result=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(CheckedRecords))
    print(('PASS' if result.wasSuccessful() else 'FAIL')+' checked-record-guard')
    raise SystemExit(not result.wasSuccessful())
