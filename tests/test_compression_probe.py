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
import hashlib
import importlib.util
from importlib.machinery import SourceFileLoader
import os
import pathlib
import shutil
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]


def load(name):
    path = ROOT / 'tools' / name
    spec = importlib.util.spec_from_loader(name, SourceFileLoader(name, str(path)))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class CompressionProbe(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = pathlib.Path(self.temp.name)

    def test_case_names(self):
        names = load('compression-oracle').case_names()
        self.assertEqual(len(names), 90)
        self.assertEqual(len(set(names)), 90)
        self.assertIn('cz-oracle-pax-zstd-extract-stdin', names)
        self.assertIn('cz-oracle-gnu-gzip-create-file', names)

    def test_golden_key_set(self):
        module = load('compression-oracle')
        expected = {'a': {'status': 0}, 'b': {'status': 0}}
        module.check_observations(expected, expected)
        for actual in ({'a': expected['a']}, dict(expected, extra={})):
            with self.assertRaisesRegex(ValueError, 'observation keys differ'):
                module.check_observations(actual, expected)

    def test_golden_observation(self):
        module = load('compression-oracle')
        for changed in ({'status': 1}, {'stderr': 'bad'}, {'archive_sha256': 'changed'}):
            with self.assertRaisesRegex(ValueError, 'observation differs: a'):
                module.check_observations({'a': changed}, {'a': {'status': 0}})

    def test_inventory_links(self):
        module = load('compression-oracle')
        (self.root / 'file').write_bytes(b'content')
        os.link(self.root / 'file', self.root / 'hard')
        (self.root / 'sym').symlink_to('missing-target')
        first = module.inventory(self.root)
        self.assertEqual(first['sym']['target'], 'missing-target')
        self.assertEqual(first['file']['hardlinks'], ['file', 'hard'])
        (self.root / 'hard').unlink()
        shutil.copyfile(self.root / 'file', self.root / 'hard')
        self.assertNotEqual(first, module.inventory(self.root))

    def test_inventory_metadata(self):
        module = load('compression-oracle')
        path = self.root / 'file'
        path.write_bytes(b'content')
        first = module.inventory(self.root)
        path.chmod(0o600)
        os.utime(path, ns=(1700000000000000000, 1700000000000000000))
        self.assertNotEqual(first, module.inventory(self.root))

    def fake_environment(self):
        module = load('compression-env')
        (self.root / '.oracle').mkdir()
        snapshot = self.root / 'bin'
        snapshot.mkdir()
        for name in ('tar', 'gzip', 'bzip2', 'xz', 'lzma', 'zstd'):
            directory = self.root / '.oracle' if name in ('tar', 'gzip') else snapshot
            path = directory / name
            path.write_text('#!/bin/sh\nexit 0\n# ' + name + '\n')
            path.chmod(0o755)
        env = module.compression_environment(self.root, str(snapshot))
        identities = module.program_identities(env)
        pins = {name: {'binary_sha256': identities[name]['sha256']} for name in ('tar', 'gzip')}
        pins['compression_programs'] = {name: item['sha256'] for name, item in identities.items() if name not in ('tar', 'gzip')}
        pins['compression_programs']['python3'] = hashlib.sha256(pathlib.Path(sys.executable).read_bytes()).hexdigest()
        return module, env, pins

    def test_program_pins(self):
        module, env, pins = self.fake_environment()
        result = module.verify_program_identities(self.root, env, pins)
        self.assertEqual(set(result), {'tar', 'gzip', 'bzip2', 'xz', 'lzma', 'zstd', 'sh', 'python3'})
        (self.root / 'bin/zstd').write_bytes(b'changed')
        with self.assertRaisesRegex(ValueError, 'compression program identity mismatch: zstd'):
            module.verify_program_identities(self.root, env, pins)

    def test_pinned_gzip_required(self):
        module, env, pins = self.fake_environment()
        shutil.copyfile(self.root / '.oracle/gzip', self.root / 'bin/gzip')
        (self.root / 'bin/gzip').chmod(0o755)
        (self.root / '.oracle/gzip').unlink()
        with self.assertRaisesRegex(ValueError, 'pinned compression program not selected: gzip'):
            module.verify_program_identities(self.root, env, pins)


ROWS = (
    ('cz-probe-case-names', 'test_case_names'),
    ('cz-probe-golden-key-set', 'test_golden_key_set'),
    ('cz-probe-golden-observation', 'test_golden_observation'),
    ('cz-probe-inventory-links', 'test_inventory_links'),
    ('cz-probe-inventory-metadata', 'test_inventory_metadata'),
    ('cz-program-pins', 'test_program_pins'),
    ('cz-pinned-gzip-required', 'test_pinned_gzip_required'),
)

if __name__ == '__main__':
    success = True
    for name, method in ROWS:
        result = unittest.TextTestRunner(stream=sys.stdout, verbosity=2).run(CompressionProbe(method))
        print(('PASS ' if result.wasSuccessful() else 'FAIL ') + name, flush=True)
        success = success and result.wasSuccessful()
    raise SystemExit(not success)
