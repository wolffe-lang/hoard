#!/usr/bin/env python3
"""The oracle image comes from the cache when it can, and is built with no
network and saved when it cannot. Its inputs are fetched before the build
(ci/oracle-inputs, exit 75 on a fetch failure), so a failed build fetched
nothing and is never called a fetch failure."""
import os
import pathlib
import subprocess
import tempfile
import unittest
ROOT = pathlib.Path(__file__).resolve().parents[1]

FAKE = '''#!/bin/sh
echo "$*" >> "$FAKE_LOG"
case "$1" in
  load) [ "$FAKE_MODE" = badload ] && { echo 'open: invalid tar header' >&2; exit 1; }; exit 0 ;;
  image) exit 0 ;;
  save) shift; [ "$1" = -o ] && echo image > "$2"; exit 0 ;;
  build)
    case "$FAKE_MODE" in
      fetch) echo '#9 E: Failed to fetch http://snapshot.ubuntu.com/x.deb 503 Service Unavailable'
             echo '#9 FETCH-FAILURE package mirror: apt-get install failed 5 times' ; exit 1 ;;
      broken) echo '#4 ERROR: failed to solve: dockerfile parse error' ; exit 1 ;;
      *) echo '#10 DONE' ; exit 0 ;;
    esac ;;
esac
exit 2
'''


class OracleImage(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = pathlib.Path(self.tmp.name)
        (self.dir / 'bin').mkdir()
        fake = self.dir / 'bin/docker'
        fake.write_text(FAKE)
        fake.chmod(0o755)
        self.cache = self.dir / 'cache'
        self.log = self.dir / 'calls'

    def run_image(self, mode='ok'):
        env = dict(PATH=str(self.dir / 'bin') + ':/usr/bin:/bin', FAKE_LOG=str(self.log), FAKE_MODE=mode)
        p = subprocess.run(['python3', '-I', str(ROOT / 'ci/oracle-image'), '--cache', str(self.cache)],
                           cwd=ROOT, env=env, capture_output=True, text=True)
        calls = [line.split()[0] for line in self.log.read_text().splitlines()] if self.log.exists() else []
        return p, calls

    def test_cached_image_is_loaded_not_built(self):
        self.cache.mkdir()
        (self.cache / 'oracle-image.tar').write_text('image')
        p, calls = self.run_image()
        self.assertEqual(p.returncode, 0)
        self.assertIn('load', calls)
        self.assertNotIn('build', calls)

    def test_missing_cache_builds_offline_and_saves(self):
        p, calls = self.run_image()
        self.assertEqual(p.returncode, 0)
        self.assertEqual([c for c in calls if c in ('build', 'save')], ['build', 'save'])
        self.assertTrue((self.cache / 'oracle-image.tar').is_file())
        build = next(l for l in self.log.read_text().splitlines() if l.startswith('build '))
        self.assertIn('--network=none', build, 'the build has no network')

    def test_a_build_is_never_called_a_fetch_failure(self):
        p, calls = self.run_image('fetch')
        self.assertEqual(p.returncode, 1)
        self.assertNotIn('FETCH-FAILURE oracle image', p.stdout)
        self.assertNotIn('save', calls)
        self.assertFalse((self.cache / 'oracle-image.tar').exists())

    def test_other_build_failure_is_not_called_a_fetch(self):
        p, calls = self.run_image('broken')
        self.assertEqual(p.returncode, 1)
        self.assertIn('FAIL oracle-image', p.stdout)
        self.assertNotIn('FETCH-FAILURE oracle image', p.stdout)

    def test_unreadable_cache_falls_back_to_a_build(self):
        self.cache.mkdir()
        (self.cache / 'oracle-image.tar').write_text('torn')
        p, calls = self.run_image('badload')
        self.assertEqual(p.returncode, 0)
        self.assertEqual([c for c in calls if c in ('load', 'build', 'save')], ['load', 'build', 'save'])


if __name__ == '__main__':
    result = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(OracleImage))
    print(('PASS' if result.wasSuccessful() else 'FAIL') + ' oracle-image')
    raise SystemExit(not result.wasSuccessful())
