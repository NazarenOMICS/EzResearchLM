import json
from pathlib import Path
import sys
import tempfile
import time
import unittest
import unittest.mock

from ez.contracts import ContractError, draft, validate, require_ready
from ez.legacy import inspect_run
from ez.policies import evaluate, legacy_gate
from ez.state import Store, lock, atomic_json, read_json
from ez.process import run
from ez.pdf import validate_pdf


class CoreTests(unittest.TestCase):
    def test_contract_rejects_future_and_unknown_scope(self):
        contract = draft('Pregunta', {})
        validate(contract)
        contract['schema_version'] = '3.0'
        with self.assertRaises(ContractError):
            validate(contract)
        contract['schema_version'] = '2.0'
        contract['plan']['queries'] = [{'id': 'q', 'provider': 'crossref', 'text': 'x', 'scope_ids': ['wrong']}]
        with self.assertRaises(ContractError):
            validate(contract)

    def test_draft_does_not_pretend_host_planned_it(self):
        with self.assertRaises(ContractError):
            require_ready(draft('Pregunta', {}))

    def test_policy_scope_and_integrity(self):
        contract = draft('Pregunta', {})
        contract['scope'].append({'id': 'sq2', 'question': 'Otra', 'central': True})
        contract['source_policies'] = [{'source_id': 'missing', 'policy': 'hard_block', 'scope_ids': ['sq2']}]
        sources = [{'source_id': 'ok', 'notebook_status': 'ready', 'identity_status': 'verified', 'validation_status': 'valid'}]
        result = evaluate(contract, sources, {'sq1': 'sufficient', 'sq2': 'sufficient'}, 'pass')
        self.assertEqual(result['answer'], {'status': 'partial', 'scope_ids': ['sq1']})
        self.assertEqual(evaluate(contract, sources, {'sq1': 'sufficient'}, 'unknown')['answer']['status'], 'unavailable')
        contract['source_policies'][0]['policy'] = 'historical'
        self.assertEqual(evaluate(contract, sources, {'sq1': 'sufficient', 'sq2': 'sufficient'}, 'pass')['answer']['status'], 'complete')

    def test_legacy_switch_matrix(self):
        self.assertFalse(legacy_gate())
        self.assertTrue(legacy_gate(True))
        self.assertFalse(legacy_gate(False, continuing=True))
        self.assertTrue(legacy_gate(continuing=True))
        self.assertFalse(legacy_gate(continuing=True, persisted=False))

    def test_all_five_policies_apply_only_to_their_scopes(self):
        contract = draft('Pregunta', {})
        contract['scope'].append({'id': 'sq2', 'question': 'Otra', 'central': True})
        sources = [{'source_id': 'available', 'notebook_status': 'ready', 'identity_status': 'verified', 'validation_status': 'valid'}]
        for policy, expected in [('hard_block', 'partial'), ('soft_block', 'complete'), ('contextual', 'partial'),
                                 ('historical', 'complete'), ('optional', 'complete')]:
            with self.subTest(policy=policy):
                contract['source_policies'] = [{'source_id': 'missing', 'policy': policy, 'scope_ids': ['sq2']}]
                result = evaluate(contract, sources, {'sq1': 'sufficient', 'sq2': 'sufficient'}, 'pass')
                self.assertEqual(result['answer']['status'], expected)
                self.assertIn('sq1', result['answer']['scope_ids'])
                if policy == 'contextual':
                    self.assertIn('NEEDS_SOURCE_REVIEW', result['legacy_signals'])
        contract['source_policies'][0].update(policy='contextual', effective_policy='soft_block')
        result = evaluate(contract, sources, {'sq1': 'sufficient', 'sq2': 'sufficient'}, 'pass')
        self.assertEqual(result['answer']['status'], 'complete')
        self.assertIn('NEEDS_SOURCE_RESCUE', result['legacy_signals'])

    def test_journal_recovers_torn_tail_and_projection(self):
        with tempfile.TemporaryDirectory() as folder:
            store = Store(folder)
            with lock(folder):
                store.update({'phase': 'plan'})
                with store.journal.open('ab') as stream:
                    stream.write(b'{"interrupted":')
                self.assertEqual(store.state()['phase'], 'plan')
                store.update({'phase': 'discover'})
            self.assertEqual(len(store.events()), 2)
            self.assertTrue(list(Path(folder).glob('interrupted-*.bin')))
            (Path(folder) / 'run-state.json').write_text('broken')
            self.assertEqual(store.state()['phase'], 'discover')
            with lock(folder):
                with self.assertRaises(ContractError):
                    with lock(folder):
                        pass

    def test_journal_tampering_is_not_repaired_silently(self):
        with tempfile.TemporaryDirectory() as folder:
            store = Store(folder)
            with lock(folder):
                store.update({'phase': 'plan'})
            store.journal.write_text(store.journal.read_text().replace('plan', 'done'))
            with self.assertRaises(ContractError):
                store.state()

    def test_legacy_false_retains_historical_gate_and_conflicts(self):
        with tempfile.TemporaryDirectory() as folder:
            atomic_json(Path(folder) / 'run-state.json', {'stop_if_missing_must_have': False, 'vault_slug': 'old'})
            atomic_json(Path(folder) / 'questions-x.json', {'vault_slug': 'new'})
            result = inspect_run(folder)
            self.assertEqual(result['legacy_effective_gate'], 'block_all_required')
            self.assertEqual(result['conflicts'][0]['field'], 'vault_slug')

    def test_process_deadline_and_output_limit(self):
        result = run([sys.executable, '-c', 'import time; time.sleep(20)'], .2)
        self.assertEqual(result.reason, 'deadline_exceeded')
        result = run([sys.executable, '-c', 'print("x" * 20000)'], 5, max_output_bytes=1000)
        self.assertEqual(result.reason, 'output_limit')

    def test_process_descendants_die_on_deadline_and_normal_parent_exit(self):
        with tempfile.TemporaryDirectory() as folder:
            for keep_parent_alive in (False, True):
                marker = Path(folder) / str(keep_parent_alive)
                child = 'import time; from pathlib import Path; time.sleep(1); Path(' + repr(str(marker)) + ').write_text("orphan")'
                parent = 'import subprocess,sys,time; subprocess.Popen([sys.executable,"-c",' + repr(child) + ']); '
                if keep_parent_alive:
                    parent += 'time.sleep(30)'
                result = run([sys.executable, '-c', parent], .5 if keep_parent_alive else 5)
                self.assertEqual(result.reason, 'deadline_exceeded' if keep_parent_alive else '')
                time.sleep(1.2)
                self.assertFalse(marker.exists(), 'A descendant outlived its operation')

    def test_pdf_valid_and_fake(self):
        from pypdf import PdfWriter
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'x.pdf'
            writer = PdfWriter()
            writer.add_blank_page(width=72, height=72)
            with path.open('wb') as stream:
                writer.write(stream)
            self.assertEqual(validate_pdf(path)['status'], 'valid')
            path.write_bytes(b'%PDF-1.4\n' + b'x' * 2048)
            self.assertEqual(validate_pdf(path)['reason'], 'corrupt_pdf')


class StateSnapshotTests(unittest.TestCase):
    """Rebuilding the state event by event was 11,5 s of a 15,5 s recall (2026-12-13)."""
    def store(self, temp, events=3):
        from ez.state import Store, lock
        folder = Path(temp) / 'ez-run'
        store = Store(folder)
        with lock(folder):
            for n in range(events):
                store.update({'run_id': 'ez-run', 'phase': f'p{n}'})
        return store

    def test_the_state_comes_back_the_same_from_the_snapshot_and_from_the_chain(self):
        import tempfile
        from ez.state import SNAPSHOT, Store
        with tempfile.TemporaryDirectory() as temp:
            store = self.store(temp)
            fast = store.state()
            (store.root / SNAPSHOT).unlink()
            Store.__init__(store, store.root)
            self.assertEqual(fast['phase'], 'p2')
            self.assertEqual(store.state()['phase'], 'p2')

    def test_a_journal_that_grew_is_verified_only_at_its_tail(self):
        import tempfile
        from ez.state import Store, lock
        with tempfile.TemporaryDirectory() as temp:
            store = self.store(temp)
            store.state()
            with lock(store.root):
                Store(store.root).append('state', {'run_id': 'ez-run', 'phase': 'later'})
            self.assertEqual(Store(store.root).snapshot()['phase'], 'later')

    def test_a_tampered_journal_is_still_caught_and_the_snapshot_does_not_hide_it(self):
        import tempfile
        from ez.contracts import ContractError
        from ez.state import Store
        with tempfile.TemporaryDirectory() as temp:
            store = self.store(temp)
            store.state()
            lines = store.journal.read_bytes().splitlines(keepends=True)
            lines[1] = lines[1].replace(b'"p1"', b'"pX"')
            store.journal.write_bytes(b''.join(lines))
            fresh = Store(store.root)
            self.assertIsNone(fresh.snapshot())
            with self.assertRaises(ContractError):
                fresh.state()

    def test_a_snapshot_written_for_other_bytes_is_ignored(self):
        import tempfile
        import json
        from ez.state import SNAPSHOT, Store
        with tempfile.TemporaryDirectory() as temp:
            store = self.store(temp)
            store.state()
            saved = json.loads((store.root / SNAPSHOT).read_text(encoding='utf-8'))
            saved['sha256'] = 'f' * 64
            (store.root / SNAPSHOT).write_text(json.dumps(saved), encoding='utf-8')
            fresh = Store(store.root)
            self.assertIsNone(fresh.snapshot())
            self.assertEqual(fresh.state()['phase'], 'p2')  # and the chain answers instead

    def test_a_snapshot_written_before_the_check_existed_is_stamped_on_the_next_read(self):
        import tempfile
        import json
        from ez.contracts import ContractError
        from ez.state import SNAPSHOT, Store
        with tempfile.TemporaryDirectory() as temp:
            store = self.store(temp)
            store.state()
            saved = json.loads((store.root / SNAPSHOT).read_text(encoding='utf-8'))
            saved.pop('first_event_hash')  # as every snapshot written before 69c612b looks
            (store.root / SNAPSHOT).write_text(json.dumps(saved), encoding='utf-8')
            self.assertEqual(Store(store.root).state()['phase'], 'p2')  # a plain read stamps it
            stamped = json.loads((store.root / SNAPSHOT).read_text(encoding='utf-8'))
            self.assertIn('first_event_hash', stamped)
            lines = store.journal.read_bytes().splitlines(keepends=True)
            store.journal.write_bytes(b''.join(lines[:1]))
            with self.assertRaises(ContractError):
                Store(store.root).state()

    def test_a_journal_cut_short_is_refused_instead_of_serving_an_older_state(self):
        import tempfile
        from ez.contracts import ContractError
        from ez.state import Store
        with tempfile.TemporaryDirectory() as temp:
            store = self.store(temp)
            store.state()
            lines = store.journal.read_bytes().splitlines(keepends=True)
            store.journal.write_bytes(b''.join(lines[:1]))  # the chain that remains is still valid
            fresh = Store(store.root)
            with self.assertRaises(ContractError):
                fresh.snapshot()
            with self.assertRaises(ContractError):
                fresh.state()

    def test_another_journal_under_the_same_snapshot_goes_back_through_the_chain(self):
        import tempfile
        from ez.state import Store, lock
        with tempfile.TemporaryDirectory() as temp:
            store = self.store(temp)
            store.state()
            store.journal.unlink()
            with lock(store.root):
                Store(store.root).append('state', {'run_id': 'ez-run', 'phase': 'otro'})
            fresh = Store(store.root)
            self.assertIsNone(fresh.snapshot())  # shorter, but not the journal the snapshot counted from
            self.assertEqual(fresh.state()['phase'], 'otro')

    def test_an_interrupted_append_is_not_read_as_a_cut(self):
        import tempfile
        from ez.state import Store
        with tempfile.TemporaryDirectory() as temp:
            store = self.store(temp)
            store.state()
            with store.journal.open('ab') as stream:
                stream.write(b'{"schema_version": "2.0", "seq": 4, "kind": "state"')  # no newline: never committed
            fresh = Store(store.root)
            self.assertEqual(fresh.state()['phase'], 'p2')

    def test_a_run_without_events_has_no_state_and_does_not_fail(self):
        import tempfile
        from ez.state import Store
        with tempfile.TemporaryDirectory() as temp:
            self.assertIsNone(Store(Path(temp) / 'empty').state())


class AJournalStoresTheSourceEntriesThatChangedTests(unittest.TestCase):
    """Over 90 % of a journal's bytes were the same source entry copied into every transaction: 6,30 MB of
    7,16 in an extraction run and 50,64 of 59,26 in a research one (measured on the real corpus, 2026-12-24).
    What the chain hashes is the event's own body, so a delta is verified exactly as a whole document was."""

    def setUp(self):
        import tempfile
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name) / 'run'
        self.root.mkdir()

    def sources(self, titles):
        return [{'source_id': f's{n}', 'title': title, 'abstract': 'Resumen sintético. ' * 20}
                for n, title in enumerate(titles)]

    def commit(self, value, state=None):
        from ez.state import Store, lock
        store = Store(self.root)
        with lock(self.root):
            return store.commit(state or {'run_id': 'run'}, {'sources.json': value})

    def events(self):
        return [json.loads(line) for line in (self.root / 'events.jsonl').read_text(encoding='utf-8').splitlines()]

    def test_only_the_changed_entry_is_written_and_the_value_is_rebuilt_whole(self):
        from ez.state import Store
        first = self.sources(['Uno', 'Dos', 'Tres'])
        state = self.commit(first)
        second = [dict(entry) for entry in first]
        second[1] = dict(second[1], title='Dos, corregido')
        self.commit(second, state)
        documents = self.events()[-1]['payload']['documents']['sources.json']
        self.assertNotIn('value', documents)
        self.assertEqual([entry['source_id'] for entry in documents['delta']['changed']], ['s1'])
        self.assertEqual(documents['delta']['order'], ['s0', 's1', 's2'])
        store = Store(self.root)
        self.assertEqual(store.projected()['sources.json'], second)
        self.assertEqual(store.recover(), [])
        self.assertEqual(read_json(self.root / 'sources.json'), second)

    def test_a_delta_whose_base_does_not_match_is_an_integrity_failure(self):
        from ez.contracts import ContractError, digest
        from ez.state import Store
        state = self.commit(self.sources(['Uno', 'Dos']))
        self.commit(self.sources(['Uno', 'Dos, corregido']), state)
        lines = self.events()
        # The chain is rebuilt around a base that was never committed, so every event hash stays valid.
        lines[-1]['payload']['documents']['sources.json']['delta']['base_hash'] = digest([{'source_id': 's9'}])
        body = {k: v for k, v in lines[-1].items() if k != 'event_hash'}
        lines[-1]['event_hash'] = digest(body)
        (self.root / 'events.jsonl').write_text(
            ''.join(json.dumps(line, ensure_ascii=False) + '\n' for line in lines), encoding='utf-8')
        (self.root / 'state-snapshot.json').unlink(missing_ok=True)
        with self.assertRaisesRegex(ContractError, 'no se puede reconstruir'):
            Store(self.root).projected()

    def test_a_journal_written_before_deltas_existed_is_still_read(self):
        from ez.state import Store
        state = self.commit(self.sources(['Uno', 'Dos']))
        second = self.sources(['Uno', 'Dos, corregido'])
        self.commit(second, state)
        lines = self.events()
        self.assertIn('delta', lines[-1]['payload']['documents']['sources.json'])
        # The same run as it would have been journalled before: every document stored whole.
        from ez.contracts import digest
        document = lines[-1]['payload']['documents']['sources.json']
        document.pop('delta')
        document['value'] = second
        body = {k: v for k, v in lines[-1].items() if k != 'event_hash'}
        lines[-1]['event_hash'] = digest(body)
        (self.root / 'events.jsonl').write_text(
            ''.join(json.dumps(line, ensure_ascii=False) + '\n' for line in lines), encoding='utf-8')
        (self.root / 'state-snapshot.json').unlink(missing_ok=True)
        store = Store(self.root)
        self.assertEqual(store.projected()['sources.json'], second)
        self.assertEqual(store.recover(), [])

    def test_the_journal_of_many_versions_is_a_fraction_of_what_it_was(self):
        titles = [f'Trabajo {n}' for n in range(30)]
        state = self.commit(self.sources(titles))
        for version in range(10):
            changed = list(titles)
            changed[version] = f'Trabajo {version}, corregido'
            state = self.commit(self.sources(changed), state)
        bytes_now = (self.root / 'events.jsonl').stat().st_size
        whole = sum(len(json.dumps(self.sources(titles), ensure_ascii=False)) for _ in range(11))
        self.assertLess(bytes_now, whole / 3)


class AStateIsVerifiedOncePerProcessTests(unittest.TestCase):
    """Every `recall` verified each journal twice, once to list the runs and once to read the delivery, and
    with 223 MB of journals that was about 0,4 s of a 4,0 s query (Naza-PC, 2026-12-24). The hash is still
    computed whenever the journal or its snapshot changes, so nothing is served on trust."""

    def store(self, temp):
        root = Path(temp) / 'run'
        root.mkdir()
        store = Store(root)
        with lock(root):
            store.commit({'run_id': 'ez-run', 'phase': 'p1'}, {'sources.json': [{'source_id': 's1'}]})
        return store

    def test_the_journal_is_read_once_when_nothing_changed(self):
        with tempfile.TemporaryDirectory() as temp:
            store = self.store(temp)
            store.state()
            reads = []
            original = Path.read_bytes

            def counted(self, *rest):
                if self.name == 'events.jsonl':
                    reads.append(str(self))
                return original(self, *rest)

            with unittest.mock.patch.object(Path, 'read_bytes', counted):
                self.assertEqual(Store(store.root).state()['phase'], 'p1')
                self.assertEqual(Store(store.root).state()['phase'], 'p1')
            self.assertEqual(reads, [])

    def test_an_altered_journal_is_still_refused_in_the_same_process(self):
        from ez.contracts import ContractError
        with tempfile.TemporaryDirectory() as temp:
            store = self.store(temp)
            self.assertEqual(Store(store.root).state()['phase'], 'p1')
            raw = store.journal.read_bytes().replace(b'"p1"', b'"p9"')
            self.assertNotEqual(raw, store.journal.read_bytes())
            store.journal.write_bytes(raw)
            (store.root / 'state-snapshot.json').unlink()
            with self.assertRaises(ContractError):
                Store(store.root).state()

    def test_a_journal_that_grew_is_read_again(self):
        with tempfile.TemporaryDirectory() as temp:
            store = self.store(temp)
            self.assertEqual(Store(store.root).state()['phase'], 'p1')
            with lock(store.root):
                store.update({'run_id': 'ez-run', 'phase': 'p2'})
            self.assertEqual(Store(store.root).state()['phase'], 'p2')


class TheStateMemoHoldsAWholeProjectTests(unittest.TestCase):
    """A query reads every run of the project twice. With 32 states kept and 35 runs read in the same order,
    the oldest was dropped just before it was needed again and every run was verified twice anyway
    (2026-12-24)."""

    def test_more_runs_than_a_project_can_hold_stay_remembered(self):
        from ez.state import STATES_KEPT, _STATES
        self.assertGreaterEqual(STATES_KEPT, 100)
        with tempfile.TemporaryDirectory() as temp:
            roots = []
            for number in range(40):
                root = Path(temp) / f'ez-{number:04d}'
                root.mkdir()
                with lock(root):
                    Store(root).commit({'run_id': f'ez-{number:04d}', 'phase': 'p1'}, {'sources.json': []})
                roots.append(root)
            _STATES.clear()
            for root in roots:
                Store(root).state()
            reads = []
            original = Path.read_bytes

            def counted(self, *rest):
                if self.name == 'events.jsonl':
                    reads.append(str(self))
                return original(self, *rest)

            with unittest.mock.patch.object(Path, 'read_bytes', counted):
                for root in roots:
                    self.assertEqual(Store(root).state()['phase'], 'p1')
            self.assertEqual(reads, [])
