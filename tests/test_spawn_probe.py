#!/usr/bin/env python3
"""The spawn checker rejects nonzero exits and either changed byte stream."""
import contextlib
import importlib.util
import io
import pathlib
import subprocess
import tempfile
import unittest
from unittest.mock import patch

ROOT = pathlib.Path(__file__).resolve().parents[1]


class SpawnChecker(unittest.TestCase):
    def setUp(self):
        spec = importlib.util.spec_from_file_location('spawn_probe', ROOT / 'tests/spawn_probe.py')
        self.module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.module)
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.work = pathlib.Path(self.temp.name)
        self.binary = self.work / 'probe'
        self.binary.write_bytes(b'owned fixture, never executed')
        self.binary.chmod(0o755)
        (self.work / 'hoard-oracle.toml').write_text('[compression_programs]\n')

    def check(self, change=None):
        module = self.module
        expected = {
            'pipes': (b''.join(('PASS ' + name + '\n').encode() for name in module.PIPE_ROWS), b''),
            'stdio': (module.PAYLOAD + b'PASS cz-spawn-standard-handles\n', b'ERR'),
            'shell': (b'PASS cz-spawn-shell-status\n', b''),
        }
        calls = []

        def run(argv, **kwargs):
            mode = argv[1]
            calls.append(mode)
            self.assertEqual(kwargs['env']['SHELL'], '/bin/sh')
            self.assertEqual(kwargs['env']['HOARD_PROBE_ENV'], 'inherited')
            self.assertTrue(pathlib.Path(kwargs['env']['HOME']).is_relative_to(self.work))
            out, err = expected[mode]
            status = 0
            if change and change[0] == mode:
                if change[1] == 'status':
                    status = 7
                elif change[1] == 'stdout':
                    out += b'changed'
                else:
                    err += b'changed'
            return subprocess.CompletedProcess(argv, status, out, err)

        output = io.StringIO()
        with patch.object(module, 'ROOT', self.work), patch.object(module.sys, 'platform', 'darwin'), \
             patch.object(module.sys, 'argv', ['spawn_probe.py', '--bin', str(self.binary), '--label', 'native']), \
             patch.object(module.subprocess, 'run', side_effect=run), \
             patch.object(module, 'digest', return_value='0' * 64), contextlib.redirect_stdout(output):
            result = module.main()
        self.assertEqual(calls, ['pipes', 'stdio', 'shell'])
        return result, output.getvalue()

    def test_exact_observations_pass(self):
        code, output = self.check()
        self.assertEqual(code, 0)
        self.assertIn('PASS cz-spawn-native-adequacy', output)

    def test_any_changed_status_or_stream_fails(self):
        for mode in ('pipes', 'stdio', 'shell'):
            for field in ('status', 'stdout', 'stderr'):
                with self.subTest(mode=mode, field=field):
                    code, output = self.check((mode, field))
                    self.assertEqual(code, 1)
                    self.assertIn('FAIL cz-spawn-native-adequacy', output)


if __name__ == '__main__':
    result = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(SpawnChecker))
    print(('PASS ' if result.wasSuccessful() else 'FAIL ') + 'cz-spawn-probe-checker')
    raise SystemExit(not result.wasSuccessful())
