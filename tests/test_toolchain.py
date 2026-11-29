#!/usr/bin/env python3
"""Offline tests for digest checks and extraction before any compiler executes."""
import hashlib
import importlib.util
import io
import pathlib
import tarfile
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]

class ToolchainIntegrity(unittest.TestCase):
    def setUp(self):
        spec = importlib.util.spec_from_file_location('fetch_toolchain', ROOT/'tools/fetch-toolchain')
        # The executable intentionally has no .py suffix.
        from importlib.machinery import SourceFileLoader
        spec = importlib.util.spec_from_loader('fetch_toolchain', SourceFileLoader('fetch_toolchain', str(ROOT/'tools/fetch-toolchain')))
        self.module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.module)
        self.tmp = tempfile.TemporaryDirectory(dir=ROOT/'target/tmp')
        self.addCleanup(self.tmp.cleanup)
        self.path = pathlib.Path(self.tmp.name)

    def archive(self, name, kind=None):
        p = self.path/'bundle.tar.gz'
        with tarfile.open(p, 'w:gz') as t:
            m = tarfile.TarInfo(name)
            if kind:
                m.type = kind
                m.linkname = '../../escape'
            else:
                m.size = 4
            t.addfile(m, None if kind else io.BytesIO(b'wolf'))
        return p

    def test_digest_mismatch_never_extracts(self):
        p = self.archive('bundle/wolf')
        with self.assertRaises(ValueError):
            self.module.verify_archive(p, '0'*64)
        self.assertFalse((self.path/'out').exists())

    def test_valid_digest(self):
        p = self.archive('bundle/wolf')
        self.module.verify_archive(p, hashlib.sha256(p.read_bytes()).hexdigest())

    def test_parent_traversal_is_rejected(self):
        p = self.archive('bundle/../../escape')
        with self.assertRaises(ValueError):
            self.module.extract_bundle(p, self.path/'out', 'bundle')
        self.assertFalse((self.path/'escape').exists())

    def test_absolute_member_is_rejected(self):
        p = self.archive('/escape')
        with self.assertRaises(ValueError):
            self.module.extract_bundle(p, self.path/'out', 'bundle')

    def test_symlink_is_rejected(self):
        p = self.archive('bundle/wolf', tarfile.SYMTYPE)
        with self.assertRaises(ValueError):
            self.module.extract_bundle(p, self.path/'out', 'bundle')

    def test_regular_member_extracts(self):
        p = self.archive('bundle/wolf')
        self.module.extract_bundle(p, self.path/'out', 'bundle')
        self.assertEqual((self.path/'out/wolf').read_bytes(), b'wolf')

if __name__ == '__main__':
    (ROOT/'target/tmp').mkdir(parents=True, exist_ok=True)
    result = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(ToolchainIntegrity))
    print(('PASS' if result.wasSuccessful() else 'FAIL')+' toolchain-integrity')
    raise SystemExit(not result.wasSuccessful())
