#!/usr/bin/env python3
"""The recorded container plan must contain every complete gate leaf, in order."""
import importlib.util
from importlib.machinery import SourceFileLoader
import pathlib
import shlex
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]


class GatePlan(unittest.TestCase):
    def module(self):
        spec = importlib.util.spec_from_loader('gate_plan', SourceFileLoader('gate_plan', str(ROOT / 'ci/gate-plan')))
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module

    def test_all_gate_leaves(self):
        rows = self.module().gate_commands(ROOT)
        self.assertEqual(len(rows), 54)
        self.assertEqual(len({name for name, _ in rows}), 54)
        names = {name for name, _ in rows}
        self.assertTrue({'compression-runtime-test', 'filter-concat-test', 'filter-short-write-test',
                         'spawn-probe-test', 'filtered-bulk-native', 'compression-runtime-native',
                         'compression-runtime-release', 'compression-runtime-static',
                         'filter-concat-native', 'filter-concat-release', 'filter-concat-static',
                         'partial-progress-test', 'partial-progress-native',
                         'partial-progress-release', 'partial-progress-static', 'list-payload-native',
                         'list-payload-release', 'direct-chunk-reads'} <= names)
        order = [name for name, _ in rows]
        build = order.index('command-build')
        self.assertEqual(order[build + 1:build + 12],
                         ['create-order', 'many-create-memory', 'retained-read-memory', 'small-create-native', 'small-create-release',
                          'list-payload-native', 'list-payload-release',
                          'direct-chunk-reads', 'span-copy-arithmetic', 'create-header-block-copy', 'create-write-errors'])
        self.assertIn(('create-write-errors', ['python3', '-I', 'tests/create_write_errors.py']), rows)
        self.assertIn(('compression-oracle', ['python3', '-I', 'tools/compression-oracle']), rows)
        self.assertEqual(rows[-1][0], 'public-text')

    def test_tools_are_declared_per_step(self):
        lines = self.module().render(ROOT, '/approved/podman', 'immutable-image', 'f' * 40).splitlines()
        declarations = {}
        for line in lines:
            if line.startswith('step '):
                tokens = shlex.split(line)
                declarations[tokens[1]] = next(t[6:] for t in tokens if t.startswith('tools=')).split(',')
        self.assertTrue(all('git' not in tools for tools in declarations.values()))
        self.assertEqual(declarations['format'], ['wolf'])
        self.assertEqual(declarations['gate-plan-test'], ['python3'])
        self.assertEqual(declarations['compression-oracle'], ['python3', 'tar', 'sh', 'gzip', 'bzip2', 'xz', 'lzma', 'zstd'])
        self.assertNotIn('gzip', declarations['public-text'])

    def test_container_plan_preserves_commands(self):
        module = self.module()
        lines = module.render(ROOT, '/approved/podman', 'immutable-image', 'f' * 40).splitlines()
        steps = [shlex.split(line) for line in lines if line.startswith('step ')]
        rows = module.gate_commands(ROOT)
        self.assertEqual([row[1] for row in steps], [name for name, _ in rows])
        for tokens, (_, command) in zip(steps, rows):
            self.assertIn('image=immutable-image', tokens)
            self.assertIn('--memory-swap=6g', tokens)
            self.assertIn('--memory=6g', tokens)
            self.assertIn('--cpus=2', tokens)
            self.assertEqual(tokens[-len(command):], command)
            self.assertEqual(tokens[tokens.index('--') + 1], '/approved/podman')
        self.assertIn('floor 35 ' + str(ROOT), lines)


if __name__ == '__main__':
    result = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(GatePlan))
    print(('PASS ' if result.wasSuccessful() else 'FAIL ') + 'cz-complete-gate-plan')
    raise SystemExit(not result.wasSuccessful())
