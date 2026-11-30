#!/usr/bin/env python3
"""Every pull request selects real Linux work and the root device leg; full adds macOS."""
import importlib.util
import pathlib
import unittest
ROOT=pathlib.Path(__file__).resolve().parents[1]

class Tiers(unittest.TestCase):
    def setUp(self):
        spec=importlib.util.spec_from_file_location('tiers',ROOT/'ci/tiers.py')
        self.module=importlib.util.module_from_spec(spec);spec.loader.exec_module(self.module)

    def test_unlabelled_pr_runs_linux(self):
        self.assertEqual(self.module.select('pull_request',{},'refs/pull/1/merge',''),'pr')

    def test_full_matrix_label_selects_full(self):
        self.assertEqual(self.module.select('pull_request',{'pull_request':{'labels':[{'name':'full-matrix'}]}},'',''),'full')

    def test_trunk_push_runs_full(self):
        self.assertEqual(self.module.select('push',{},'refs/heads/trunk',''),'full')

    def test_other_push_does_not_invent_a_gate(self):
        with self.assertRaises(ValueError):self.module.select('push',{},'refs/heads/other','')

    def test_nightly_runs_full(self):
        self.assertEqual(self.module.select('schedule',{},'',''),'full')

    def test_explicit_pr_dispatch(self):
        self.assertEqual(self.module.select('workflow_dispatch',{},'','pr'),'pr')

    def test_explicit_full_dispatch(self):
        self.assertEqual(self.module.select('workflow_dispatch',{},'','full'),'full')

    def test_bad_dispatch_is_an_error(self):
        with self.assertRaises(ValueError):self.module.select('workflow_dispatch',{},'','typo')

    def test_unknown_event_is_an_error(self):
        with self.assertRaises(ValueError):self.module.select('unknown',{},'','')

    def test_tier_verdict_rejects_skipped_linux(self):
        with self.assertRaises(ValueError):self.module.verdict('pr',{'linux':{'result':'skipped'}})

    def test_full_requires_root_and_macos(self):
        with self.assertRaises(ValueError):self.module.verdict('full',{'linux':{'result':'success'},'macos':{'result':'success'},'root-devices':{'result':'skipped'}})

    def test_pr_allows_only_macos_to_skip(self):
        self.module.verdict('pr',{'linux':{'result':'success'},'macos':{'result':'skipped'},'root-devices':{'result':'success'}})

    def test_pr_requires_root_devices(self):
        with self.assertRaises(ValueError):self.module.verdict('pr',{'linux':{'result':'success'},'macos':{'result':'skipped'},'root-devices':{'result':'skipped'}})

    def test_pr_plans_root_devices(self):
        self.assertEqual(self.module.legs('pr'),{'tier':'pr','linux':'true','macos':'false','root':'true'})

    def test_full_plans_every_leg(self):
        self.assertEqual(self.module.legs('full'),{'tier':'full','linux':'true','macos':'true','root':'true'})

if __name__=='__main__':
    result=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Tiers))
    print(('PASS' if result.wasSuccessful() else 'FAIL')+' ci-tier-plan')
    raise SystemExit(not result.wasSuccessful())
