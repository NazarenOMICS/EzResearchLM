"""Where a run's wall time goes around NotebookLM, from a synthetic journal with no research subject in it."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from ez.state import Store, lock
from scripts.profile_notebook import profile


class ProfileNotebookTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name) / 'ez-run'
        self.root.mkdir()
        self.store = Store(self.root)

    def call(self, operation, command, seconds=None, exit_code=0):
        payload = {'operation': operation, 'command': command, 'exit_code': exit_code, 'reason': None}
        if seconds is not None:
            payload['seconds'] = seconds
        with lock(self.root):
            self.store.append('external_result', payload)

    def test_the_time_of_each_call_is_read_from_the_journal(self):
        with lock(self.root):
            self.store.update({'run_id': 'ez-run', 'phase': 'p1'})
        self.call('/opt/notebooklm', 'ask', 61.5)
        self.call('/opt/notebooklm', 'ask', 58.5, exit_code=1)
        self.call('/opt/paper-search', 'search', 4.0)
        row = profile(self.root)
        self.assertEqual(row['notebooklm'], {'calls': 2, 'seconds': 120.0, 'failed': 1})
        self.assertEqual(row['other_calls_seconds'], 4.0)
        self.assertEqual(row['timing'], 'measured')
        self.assertEqual(row['by_operation']['notebooklm ask']['calls'], 2)

    def test_a_journal_without_the_time_says_that_it_was_estimated(self):
        with lock(self.root):
            self.store.update({'run_id': 'ez-run', 'phase': 'p1'})
        self.call('/opt/notebooklm', 'ask')
        row = profile(self.root)
        self.assertEqual(row['timing'], 'estimated')
        self.assertEqual(row['by_operation']['notebooklm ask']['timing'], 'estimated')

    def test_a_run_with_both_kinds_of_record_is_marked_mixed(self):
        with lock(self.root):
            self.store.update({'run_id': 'ez-run', 'phase': 'p1'})
        self.call('/opt/notebooklm', 'ask', 60.0)
        self.call('/opt/notebooklm', 'ask')
        row = profile(self.root)
        self.assertEqual(row['timing'], 'mixed')
        self.assertEqual(row['by_operation']['notebooklm ask']['timing'], 'mixed')
        self.assertEqual(row['notebooklm']['calls'], 2)

    def test_an_empty_run_is_reported_instead_of_raising(self):
        self.assertIn('problem', profile(self.root))
