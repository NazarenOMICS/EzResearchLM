"""One claim's complete evidence, without weakening the delivery's global limits or integrity."""
from contextlib import redirect_stdout
from io import StringIO
import json
import unittest
from unittest.mock import patch

from ez import cli, mcp_server
from ez.contracts import ContractError, digest
from ez.process import Result
from ez.state import Store, atomic_json, lock, read_json
import test_engine


class ClaimAccessTests(unittest.TestCase):
    run_engine = test_engine.EngineTests.run_engine
    review = test_engine.EngineTests.review

    def setUp(self):
        test_engine.EngineTests.setUp(self)
        self.sources[0].update(authors=['Li J'], year=2020)
        with lock(self.folder):
            store = Store(self.folder)
            state = store.state()
            state['sources_hash'] = digest(self.sources)
            store.commit(state, {'sources.json': self.sources})
        self.run_engine()
        self.service.verification_passage = 'Otro párrafo correcto de la misma fuente.'
        original = self.service
        def verdicts(args, **kwargs):
            result = original(args, **kwargs)
            if args[1] == 'ask' and 'Evalúa si las fuentes' in args[-2]:
                value = json.loads(result.stdout)
                value['answer'] = value['answer'].replace('EZ_VERDICT c3: supported', 'EZ_VERDICT c3: partial')
                value['answer'] = value['answer'].replace('Soporte del corpus', 'Razonamiento completo ' * 40)
                return Result(0, json.dumps(value), '', None)
            return result
        self.service = verdicts
        review = self.review()
        review['claims'] = [dict(review['claims'][0], id=f'c{i}', context='Condición experimental ' * 40)
                            for i in range(1, 4)]
        self.assertEqual(self.run_engine(review)[0], 0)
        # The direct delivery contained a fourth, unselected claim: the global obligation must survive selection.
        atomic_json(self.folder / 'direct' / 'answer.json', {'claims': [{'id': f'c{i}'} for i in range(1, 5)]})

    def call(self, *args):
        output = StringIO()
        with redirect_stdout(output), patch('ez.cli.load_environment'):
            code = cli.main(['--root', self.temp.name, 'status', str(self.folder), *args, '--json'])
        return code, json.loads(output.getvalue())

    def selected(self, *args):
        return self.call('--answer', '--claim', 'c1', *args)

    def change_report(self, **updates):
        with lock(self.folder):
            store = Store(self.folder)
            report = read_json(self.folder / 'answer.json')
            report.update(updates)
            store.commit(store.state(), {'answer.json': report})

    def test_selection_preserves_every_reference_verdict_context_and_global_limit(self):
        code, selected = self.selected()
        self.assertEqual(code, 0)
        _, full = self.call('--answer', '--full')
        self.assertEqual(selected['claims'], full['claims'][:1])
        claim = selected['claims'][0]
        self.assertGreater(len(claim['references']), 1)
        self.assertIsInstance(claim['verification']['passages'], list)
        self.assertGreater(len(claim['verification']['rationale']), 200)
        self.assertGreater(len(claim['context']), 300)
        self.assertTrue(claim['citation'])
        self.assertEqual(claim['marker'], '[EZ:c1]')
        self.assertNotIn('rationale_truncated', claim['verification'])
        for key in ('verification', 'withheld_claims', 'gaps', 'coverage', 'answer', 'skipped_questions'):
            self.assertEqual(selected[key], full[key], key)
        self.assertEqual(selected['verification']['not_audited'], 1)
        self.assertEqual(selected['verification']['supported'], 2)
        self.assertIn('respaldo parcial', selected['next_action'])
        self.assertEqual(selected['selection'], {'claim_id': 'c1', 'total_claims': 2, 'selected_claims': 1,
                                                'omitted_claims': 1, 'total_withheld_claims': 1,
                                                'references': len(claim['references']), 'omitted_references': 0})

    def test_full_without_selector_is_unchanged_and_with_selector_keeps_only_selected_claim(self):
        _, compact = self.call('--answer')
        self.assertIn('--claim <id>', compact['detail'])
        self.assertNotIn('references', compact['claims'][0])
        _, full = self.call('--answer', '--full')
        self.assertNotIn('selection', full)
        self.assertEqual(len(full['claims']), 2)
        self.assertEqual(full['claims'][0]['references'], read_json(self.folder / 'answer.json')['claims'][0]['references'])
        _, selected = self.selected('--full')
        self.assertEqual(selected['claims'], full['claims'][:1])
        for key, value in full.items():
            if key not in ('claims', 'detail'):
                self.assertEqual(selected[key], value, key)

    def test_withheld_unknown_and_missing_answer_fail_clearly(self):
        for arguments, message in ((('--answer', '--claim', 'c3'), 'retenida'),
                                   (('--answer', '--claim', 'missing'), 'id missing'),
                                   (('--claim', 'c1'), 'requiere --answer')):
            with self.subTest(arguments=arguments):
                code, value = self.call(*arguments)
                self.assertEqual(code, 4)
                self.assertIn(message, value['next_action'])
                self.assertNotIn('claims', value)

    def test_duplicate_and_withheld_ids_never_become_a_confirmed_selection(self):
        answer = {'claims': [{'id': 'x'}, {'id': 'x'}]}
        with self.assertRaises(ContractError):
            cli.select_answer_claim(answer, 'x')
        with self.assertRaises(ContractError):
            cli.select_answer_claim(dict(answer, withheld_claims=[{'id': 'x'}]), 'x')
        report = read_json(self.folder / 'answer.json')
        self.change_report(claims=[report['claims'][0], report['claims'][0]])
        code, value = self.selected()
        self.assertEqual(code, 4)
        self.assertIn('única', value['next_action'])
        self.assertNotIn('claims', value)

    def test_pdf_integrity_is_checked_again_for_each_selection(self):
        self.assertEqual(self.selected()[0], 0)
        (self.folder / 'source.pdf').write_bytes(b'replaced after delivery')
        code, value = self.selected()
        self.assertEqual(code, 4)
        self.assertIn('pdf_changed', [f['code'] for f in value['findings']])
        self.assertNotIn('claims', value)

    def test_journal_integrity_cannot_be_bypassed_by_selection(self):
        journal = self.folder / 'events.jsonl'
        raw = journal.read_bytes()
        journal.write_bytes(raw.replace(b'"plan"', b'"done"', 1))
        self.assertNotEqual(journal.read_bytes(), raw)
        self.assertEqual(self.selected()[0], 4)
        self.assertNotIn('claims', self.selected()[1])

    def test_contract_integrity_cannot_be_bypassed_by_selection(self):
        path = self.folder / 'research-contract.json'
        contract = read_json(path)
        contract['question']['original'] = 'Changed outside canonical record'
        atomic_json(path, contract)
        code, value = self.selected()
        self.assertEqual(code, 4)
        self.assertIn('research-contract.json', value['next_action'])
        self.assertNotIn('claims', value)

    def test_missing_contract_does_not_fall_back_to_legacy_success_for_selection(self):
        (self.folder / 'research-contract.json').unlink()
        code, value = self.selected()
        self.assertEqual(code, 4)
        self.assertIn('respuesta canónica', value['next_action'])
        self.assertNotIn('claims', value)

    def test_stale_corpus_and_protocol_cannot_be_bypassed_by_selection(self):
        before = read_json(self.folder / 'answer.json')
        self.change_report(corpus_hash='0' * 64)
        code, value = self.selected()
        self.assertEqual(code, 4)
        self.assertIn('otra versión', value['next_action'])
        self.assertNotIn('claims', value)
        self.change_report(corpus_hash=before['corpus_hash'], support_protocol='historical-unchecked')
        code, value = self.selected()
        self.assertEqual(code, 2)
        self.assertNotIn('claims', value)

    def test_source_manifest_and_verification_receipts_are_checked_before_selection(self):
        sources = read_json(self.folder / 'sources.json')
        sources[0]['title'] = 'Changed source manifest'
        atomic_json(self.folder / 'sources.json', sources)
        code, value = self.selected()
        self.assertEqual(code, 4)
        self.assertNotIn('claims', value)
        sources[0]['title'] = 'Fuente de prueba'
        atomic_json(self.folder / 'sources.json', sources)
        receipt = next((self.folder / 'verification').glob('*.json'))
        receipt.write_text('{}', encoding='utf-8')
        code, value = self.selected()
        self.assertEqual(code, 4)
        self.assertNotIn('claims', value)

    def test_mcp_selector_and_full_use_the_same_checked_cli(self):
        def invoke(*args, **kwargs):
            self.assertEqual(kwargs, {'seconds': 120})
            self.assertEqual(args[:2], ('status', str(self.folder)))
            return self.call(*args[2:])[1]
        with patch('ez.mcp_server.run_folder', return_value=self.folder), \
                patch('ez.mcp_server.job_state', return_value=None), patch('ez.mcp_server.ez', side_effect=invoke):
            selected = mcp_server.ez_status('run', answer=True, claim='c1')
            full = mcp_server.ez_status('run', answer=True, claim='c1', full=True)
        self.assertEqual(selected['claims'], full['claims'])
        self.assertEqual(selected['selection']['selected_claims'], 1)
        self.assertEqual(mcp_server.ez_status('run', claim='c1')['error'], 'answer_required')

    def test_selection_preserves_exclusion_summary_and_full_has_all_exclusions(self):
        exclusions = [{'source_id': f'x{i}', 'reason': 'excluded_by_screening', 'detail': 'Long note ' * 100}
                      for i in range(20)]
        self.change_report(corpus_exclusions=exclusions)
        _, selected = self.selected()
        self.assertEqual(selected['corpus_exclusions_summary'], {'excluded_by_screening': 20})
        self.assertEqual(selected['omitted_exclusions'], 20)
        _, full = self.selected('--full')
        self.assertEqual(full['corpus_exclusions'], exclusions)
        self.assertEqual(full['claims'], selected['claims'])


class VerifiedDeliveryActionTests(unittest.TestCase):
    setUp = test_engine.EngineTests.setUp
    run_engine = test_engine.EngineTests.run_engine
    review = test_engine.EngineTests.review

    def test_verified_next_action_points_to_answer_with_and_without_withheld_claims(self):
        self.run_engine()
        code, state = self.run_engine(self.review())
        self.assertEqual(code, 0)
        command = f'ez status {state["run_id"]} --answer --json'
        self.assertIn(command, state['next_action'])
        self.assertFalse(state['next_action'].startswith('Dile esto'))
        review = self.review()
        review['claims'].append(dict(review['claims'][0], id='c2'))
        original = self.service
        def unsupported(args, **kwargs):
            result = original(args, **kwargs)
            if args[1] == 'ask' and 'Evalúa si las fuentes' in args[-2]:
                return Result(0, result.stdout.replace('EZ_VERDICT c2: supported', 'EZ_VERDICT c2: unsupported'), '', None)
            return result
        self.service = unsupported
        code, state = self.run_engine(review)
        self.assertEqual(code, 0)
        self.assertIn(command, state['next_action'])
        self.assertTrue(state['next_action'].startswith('Dile esto a la persona antes de resumir: ' +
                                                       state['verification']['must_tell']))
        self.assertEqual([c['id'] for c in state['verification']['withheld']], ['c2'])
