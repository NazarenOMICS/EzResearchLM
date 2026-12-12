"""Reading the history must replay a journal once, and only for the project asked (2026-12-08, 2026-12-12)."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from ez import context


class RunScanTests(unittest.TestCase):
    def setUp(self):
        context._CONTRACTS.clear()
        context._ROWS.clear()

    def scan(self, folder, states):
        calls = {'n': 0}

        def state_of(root):
            calls['n'] += 1
            return states[Path(root).name]

        class Store:
            def __init__(self, root):
                self.root = root

            def state(self):
                return state_of(self.root)

        with patch.object(context, 'Store', Store):
            yield calls

    def build(self, folder, projects=('a', 'b'), first=0):
        states = {}
        for offset, project in enumerate(p for p in projects for _ in range(2)):
            number = first + offset
            run = Path(folder) / f'ez-{number:016d}'
            run.mkdir()
            contract = {'context': {'project': project}, 'question': {'original': f'pregunta {number}'},
                        'plan': {'stop_rule': 'otra'}}
            (run / 'research-contract.json').write_text(json.dumps(contract), encoding='utf-8')
            (run / 'events.jsonl').write_text('', encoding='utf-8')
            states[run.name] = {'run_id': run.name, 'contract_hash': context.digest(contract),
                                'answer': {'status': 'complete'}, 'updated_at': f'2026-12-0{number + 1}T00:00:00Z'}
        return states

    def test_only_the_runs_of_the_project_asked_are_replayed(self):
        # Reading every project's journal to answer about one made a recall 2,3 times slower (2026-12-12).
        with tempfile.TemporaryDirectory() as folder:
            states = self.build(folder)
            for calls in self.scan(folder, states):
                rows = context.history(folder, 'a', limit=500)
                self.assertEqual((len(rows), calls['n']), (2, 2))

    def test_the_second_history_of_the_same_folder_reads_no_run_again(self):
        with tempfile.TemporaryDirectory() as folder:
            states = self.build(folder)
            for calls in self.scan(folder, states):
                first = context.history(folder, 'a', limit=500)
                read_once = calls['n']
                second = context.history(folder, 'b', limit=500)
                self.assertEqual(read_once, 2)  # only project a's runs
                self.assertEqual(calls['n'], 4)  # and then only project b's
                self.assertEqual(len(context.history(folder, 'a', limit=500)), 2)
                self.assertEqual(calls['n'], 4)  # the second read of a project replays nothing
                self.assertEqual([r['question'] for r in first], ['pregunta 1', 'pregunta 0'])
                self.assertEqual([r['question'] for r in second], ['pregunta 3', 'pregunta 2'])
                self.assertNotIn('project', first[0])

    def test_a_run_written_meanwhile_is_read_again(self):
        with tempfile.TemporaryDirectory() as folder:
            states = self.build(folder, projects=('a',))
            for calls in self.scan(folder, states):
                context.history(folder, 'a', limit=500)
                before = calls['n']
                journal = Path(folder) / 'ez-0000000000000000' / 'events.jsonl'
                journal.write_text('{"nuevo": 1}\n', encoding='utf-8')
                context.history(folder, 'a', limit=500)
                self.assertGreater(calls['n'], before)

    def test_a_new_run_appears_without_restarting_the_process(self):
        with tempfile.TemporaryDirectory() as folder:
            states = self.build(folder, projects=('a',))
            for calls in self.scan(folder, states):
                self.assertEqual(len(context.history(folder, 'a', limit=500)), 2)
                states.update(self.build(folder, projects=('a',), first=2))
                self.assertEqual(len(context.history(folder, 'a', limit=500)), 4)

    def test_listing_the_projects_reads_the_history_once_per_project(self):
        from ez import workspace
        calls = []
        with patch.object(workspace, 'project_dir', return_value=Path('/tmp/none')), \
                patch('ez.context.history', side_effect=lambda root, name, limit=20: calls.append(name) or []), \
                patch('ez.library.project_sources', return_value=[]), \
                patch.object(workspace, 'project_names', return_value={'a', 'b'}), \
                patch.object(workspace, 'pdfs', return_value=[]):
            workspace.projects(Path('/tmp/none/runs'))
        self.assertEqual(sorted(calls), ['a', 'b'])


if __name__ == '__main__':
    unittest.main()
