#!/usr/bin/env python3
"""Oracle verification refuses changed bytes, failed signatures and wrong signers."""
import hashlib
import importlib.util
from importlib.machinery import SourceFileLoader
import pathlib
import subprocess
import tempfile
import unittest
from unittest.mock import patch
ROOT=pathlib.Path(__file__).resolve().parents[1]

class OracleIdentity(unittest.TestCase):
    def setUp(self):
        spec=importlib.util.spec_from_loader('fetch_oracle',SourceFileLoader('fetch_oracle',str(ROOT/'tools/fetch-oracle')))
        self.module=importlib.util.module_from_spec(spec);spec.loader.exec_module(self.module)
        self.tmp=tempfile.TemporaryDirectory(dir=ROOT/'target/tmp');self.addCleanup(self.tmp.cleanup)
        self.work=pathlib.Path(self.tmp.name)
        self.source=self.work/'source';self.source.write_bytes(b'fixture-source')
        self.signature=self.work/'signature';self.signature.write_bytes(b'fixture-signature')
        self.keyring=self.work/'keys';self.keyring.write_bytes(b'fixture-keyring')
        self.home=self.work/'home';self.home.mkdir()
        self.pin={'sha256':hashlib.sha256(self.source.read_bytes()).hexdigest(),'signing_fingerprint':'A'*40}

    def signature_result(self,code=0,signer=None):
        return subprocess.CompletedProcess([],code,('[GNUPG:] VALIDSIG '+(signer or 'A'*40)+' rest\n').encode(),b'')

    def verify(self):
        return self.module.verify_source(self.source,self.signature,self.keyring,self.home,self.pin)

    def test_changed_source_is_rejected_before_signature(self):
        self.source.write_bytes(b'changed')
        with patch.object(self.module.subprocess,'run') as run:
            with self.assertRaises(ValueError):self.verify()
            run.assert_not_called()

    def test_wrong_signer_is_rejected(self):
        with patch.object(self.module.subprocess,'run',return_value=self.signature_result(signer='B'*40)):
            with self.assertRaises(ValueError):self.verify()

    def test_failed_signature_is_rejected(self):
        with patch.object(self.module.subprocess,'run',return_value=self.signature_result(code=1)):
            with self.assertRaises(ValueError):self.verify()

    def test_fingerprint_prefix_is_not_a_match(self):
        with patch.object(self.module.subprocess,'run',return_value=self.signature_result(signer='A'*41)):
            with self.assertRaises(ValueError):self.verify()

    def test_download_cache_avoids_network(self):
        cache=self.work/'cache';cache.mkdir();(cache/'release.tar.xz').write_bytes(b'cached fixture')
        destination=self.work/'download'
        with patch.dict(self.module.os.environ,{'HOARD_ORACLE_DOWNLOADS':str(cache)}), patch.object(self.module.subprocess,'run',side_effect=AssertionError('unexpected network')):
            self.module.fetch('https://example.invalid/release.tar.xz',destination)
        self.assertEqual(destination.read_bytes(),b'cached fixture')

    def test_each_download_has_a_bounded_timeout(self):
        with patch.dict(self.module.os.environ,{'HOARD_ORACLE_DOWNLOADS':''}), patch.object(self.module.subprocess,'run') as run:
            self.module.fetch('https://example.invalid/fixture',self.work/'download')
            argv=run.call_args.args[0]
            self.assertEqual(argv[argv.index('--max-time')+1],'60')

    def test_package_closure_mismatch_is_rejected(self):
        packages=self.work/'packages';packages.write_bytes(b'compiler=changed\n')
        with self.assertRaises(ValueError):self.module.verify_packages(packages,'0'*64)

    def test_missing_package_pin_is_rejected(self):
        packages=self.work/'packages';packages.write_bytes(b'compiler=fixture\n')
        with self.assertRaises(ValueError):self.module.verify_packages(packages,None)

    def test_package_closure_matches_exact_bytes(self):
        packages=self.work/'packages';packages.write_bytes(b'compiler=fixture\n')
        self.module.verify_packages(packages,hashlib.sha256(packages.read_bytes()).hexdigest())

    def test_verified_source_records_observed_keyring(self):
        with patch.object(self.module.subprocess,'run',return_value=self.signature_result()):
            self.assertEqual(self.verify(),hashlib.sha256(self.keyring.read_bytes()).hexdigest())

if __name__=='__main__':
    (ROOT/'target/tmp').mkdir(parents=True,exist_ok=True)
    result=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(OracleIdentity))
    print(('PASS' if result.wasSuccessful() else 'FAIL')+' oracle-identity')
    raise SystemExit(not result.wasSuccessful())
