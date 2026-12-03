#!/usr/bin/env python3
"""A real known pipe state must agree with production progress and diagnostic."""
import importlib.util
import pathlib
import unittest


class PartialProgress(unittest.TestCase):
    def module(self):
        path = pathlib.Path(__file__).with_name('partial_progress.py')
        spec = importlib.util.spec_from_file_location('partial_progress', path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module

    def observation(self, mode, record, drained, reported):
        state = 'STATE page=4096 capacity=65536 filled=65536 drained=%d queued=%d record=%d request=%d\n' % (drained, 65536-drained, record, record*3)
        stdout = (state+'PASS cz-filter-progress-'+mode+'\n').encode()
        stderr = ('tar: progress: Wrote only %d of %d bytes\ntar: Error is not recoverable: exiting now\n' % (reported, record)).encode()
        return stdout, stderr

    def test_real_remainders(self):
        for mode, record, drained, reported in [('zero',10240,0,0), ('partial',10240,8192,8192), ('complete-partial',5120,8192,3072)]:
            with self.subTest(mode=mode):
                self.module().validate(mode, 2, *self.observation(mode,record,drained,reported))

    def test_hardcoded_zero_or_page_is_rejected(self):
        for value in (0,4096):
            for mode, record in [('partial',10240), ('complete-partial',5120)]:
                with self.subTest(value=value,mode=mode), self.assertRaises(ValueError):
                    self.module().validate(mode,2,*self.observation(mode,record,8192,value))

    def test_inexact_state_or_extra_diagnostic_is_rejected(self):
        stdout, stderr = self.observation('partial',10240,8192,8192)
        for out, err in [(stdout.replace(b'filled=65536',b'filled=1'),stderr),
                         (stdout.replace(b'page=4096',b'page=8192'),stderr),
                         (stdout,stderr+b'extra\n')]:
            with self.subTest(out=out,err=err), self.assertRaises(ValueError):
                self.module().validate('partial',2,out,err)


if __name__ == '__main__':
    unittest.main(verbosity=2)
