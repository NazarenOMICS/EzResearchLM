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

    def call(self, operation, command, seconds=None, exit_code=0, action=None, started_at=None):
        payload = {'operation': operation, 'command': command, 'exit_code': exit_code, 'reason': None}
        if action:
            payload['action'] = action
        if seconds is not None:
            payload['seconds'] = seconds
        if started_at is not None:
            payload['started_at'] = started_at
        with lock(self.root):
            self.store.append('external_result', payload)

    def test_the_time_of_each_call_is_read_from_the_journal(self):
        with lock(self.root):
            self.store.update({'run_id': 'ez-run', 'phase': 'p1'})
        self.call('/opt/notebooklm', 'ask', 61.5, started_at='2026-12-25T06:00:00+00:00')
        self.call('/opt/notebooklm', 'ask', 58.5, exit_code=1, started_at='2026-12-25T06:01:02+00:00')
        self.call('/opt/paper-search', 'search', 4.0, started_at='2026-12-25T06:02:01+00:00')
        row = profile(self.root)
        self.assertEqual(row['notebooklm'], {'calls': 2, 'seconds': 120.0, 'added_seconds': 120.0, 'failed': 1})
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

    def test_an_upload_is_told_from_a_listing(self):
        from ez.engine import call_action
        self.assertEqual(call_action(['/opt/notebooklm', 'source', 'add', '--notebook', 'n1', 'file.pdf']),
                         'source add')
        self.assertEqual(call_action(['/opt/notebooklm', 'source', 'list', '--notebook', 'n1']), 'source list')
        self.assertEqual(call_action(['/opt/notebooklm', 'ask', '--new', '¿Qué dice?']), 'ask')
        with lock(self.root):
            self.store.update({'run_id': 'ez-run', 'phase': 'p1'})
        self.call('/opt/notebooklm', 'source', 10.0, action='source add')
        self.call('/opt/notebooklm', 'source', 2.0, action='source list')
        row = profile(self.root)
        self.assertEqual(row['by_operation']['notebooklm source add']['seconds'], 10.0)
        self.assertEqual(row['by_operation']['notebooklm source list']['seconds'], 2.0)


class TwoCallsAtOnceTests(ProfileNotebookTests):
    """Two calls can run at the same time, and adding their durations counted the same seconds twice: an 836 s
    run read as more time inside the calls than it had, and the time outside them came out negative."""

    def test_overlapping_calls_are_counted_once(self):
        with lock(self.root):
            self.store.update({'run_id': 'ez-run', 'phase': 'p1'})
        # Two questions in flight together: 61,5 s of waiting, not 120.
        self.call('/opt/notebooklm', 'ask', 61.5, started_at='2026-12-25T06:00:00+00:00')
        self.call('/opt/notebooklm', 'ask', 58.5, started_at='2026-12-25T06:00:00+00:00')
        row = profile(self.root)
        self.assertEqual(row['notebooklm']['seconds'], 61.5)
        self.assertEqual(row['notebooklm']['added_seconds'], 120.0)
        self.assertEqual(row['overlapped_seconds'], 58.5)
        self.assertEqual(row['by_operation']['notebooklm ask']['seconds'], 120.0)

    def test_the_time_outside_the_calls_never_goes_negative(self):
        with lock(self.root):
            self.store.update({'run_id': 'ez-run', 'phase': 'p1'})
        self.call('/opt/notebooklm', 'ask', 300.0, started_at='2026-12-25T06:00:00+00:00')
        self.call('/opt/notebooklm', 'ask', 300.0, started_at='2026-12-25T06:00:00+00:00')
        row = profile(self.root)
        self.assertGreaterEqual(row['outside_calls_seconds'], 0.0)
        self.assertLessEqual(row['notebooklm']['seconds'], 300.0)
