#!/usr/bin/env python3
"""Compression environment predictions, before the image change.

1. The current package recipe omits zstd; its named availability row will fail.
2. Compression rows must resolve gzip to the signed 1.13 build, not the distro
   executable. Their identity record must include every filter and /bin/sh.
3. Adding a snapshot package changes the exact package-closure digest. That
   digest and executable identities require measurement, never guessed pins.
"""
import hashlib
import importlib.util
from importlib.machinery import SourceFileLoader
import os
import pathlib
import shlex
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]


class CompressionEnvironment(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = pathlib.Path(self.temp.name)
        (self.root / '.oracle').mkdir()
        self.bin = self.root / 'bin'
        self.bin.mkdir()
        for name in ('tar', 'gzip', 'bzip2', 'xz', 'lzma', 'zstd'):
            path = (self.root / '.oracle' if name in ('tar', 'gzip') else self.bin) / name
            path.write_text('#!/bin/sh\nexit 0\n# ' + name + '\n')
            path.chmod(0o755)

    def module(self):
        path = ROOT / 'tools/compression-env'
        spec = importlib.util.spec_from_loader('compression_env', SourceFileLoader('compression_env', str(path)))
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module

    def test_snapshot_zstd(self):
        # The image installs exactly its locked inputs (ci/oracle-inputs.lock, each .deb by the size and SHA512
        # Ubuntu's signed index gives for the snapshot's version), and zstd is one of them.
        recipe = (ROOT / 'ci/oracle.Containerfile').read_text().replace('\\\n', ' ')
        install = recipe.split('install -y --no-install-recommends', 1)[1].split('&&', 1)[0]
        self.assertEqual(shlex.split(install), ['/pins/debs/*.deb'])
        lock = (ROOT / 'ci/oracle-inputs.lock').read_text().split()
        self.assertTrue(any(word.startswith('zstd_') and word.endswith('.deb') for word in lock))

    def test_path_pinned_gzip(self):
        env = self.module().compression_environment(self.root, str(self.bin))
        import shutil
        self.assertEqual(pathlib.Path(shutil.which('gzip', path=env['PATH'])), self.root / '.oracle/gzip')
        self.assertEqual(env['PATH'].split(os.pathsep)[0], str(self.root / '.oracle'))

    def test_shell_fixed(self):
        env = self.module().compression_environment(self.root, str(self.bin))
        self.assertEqual(env['SHELL'], '/bin/sh')
        self.assertTrue(pathlib.Path(env['HOME']).is_dir())
        self.assertTrue(pathlib.Path(env['TMPDIR']).is_dir())
        self.assertNotIn('TAR_OPTIONS', env)
        self.assertNotIn('GZIP', env)

    def test_program_identities(self):
        module = self.module()
        record = module.program_identities(module.compression_environment(self.root, str(self.bin)))
        self.assertEqual(set(record), {'tar', 'gzip', 'bzip2', 'xz', 'lzma', 'zstd', 'sh'})
        for item in record.values():
            data = pathlib.Path(item['path']).read_bytes()
            self.assertEqual(item['sha256'], hashlib.sha256(data).hexdigest())
        self.assertEqual(record['sh']['path'], '/bin/sh')
        self.assertEqual(record['gzip']['path'], str(self.root / '.oracle/gzip'))

    def test_missing_program_refused(self):
        module = self.module()
        (self.bin / 'zstd').unlink()
        with self.assertRaisesRegex(ValueError, 'missing compression program: zstd'):
            module.program_identities(module.compression_environment(self.root, str(self.bin)))


ROWS = (
    ('cz-snapshot-zstd', 'test_snapshot_zstd'),
    ('cz-path-pinned-gzip', 'test_path_pinned_gzip'),
    ('cz-shell-fixed', 'test_shell_fixed'),
    ('cz-program-identities', 'test_program_identities'),
    ('cz-missing-program-refused', 'test_missing_program_refused'),
)

if __name__ == '__main__':
    success = True
    for name, method in ROWS:
        result = unittest.TextTestRunner(stream=sys.stdout, verbosity=2).run(CompressionEnvironment(method))
        print(('PASS ' if result.wasSuccessful() else 'FAIL ') + name, flush=True)
        success = success and result.wasSuccessful()
    raise SystemExit(not success)
