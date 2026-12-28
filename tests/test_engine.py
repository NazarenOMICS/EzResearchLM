"""Offline integration: actual checkpoints, CLI contracts, source bytes and QA.

The service double models NotebookLM's documented JSON envelope, not real auth.
"""
from hashlib import sha256
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from pypdf import PdfWriter

from ez.cli import create_run
from ez.contracts import ContractError, draft, digest
from ez.engine import Engine
from ez.doctor import diagnose
from ez.process import Result
from ez.state import Store, atomic_json, lock, read_json


class Service:
    def __init__(self):
        self.calls = []
        self.sources = []
        self.create_count = 0
        self.upload_count = 0
        self.wrong_citation = False
        self.verdict = 'supported'
        self.interrupt_upload = False
        self.overflow_uploads = 0
        self.interrupt_create = False
        self.notebooks = []
        self.discovery_records = []
        self.verification_passage = None
        self.fulltext = 'Introducción. Pasaje de prueba, sin contenido académico real. Otro párrafo correcto de la misma fuente.'
        # The questions the notebook's chat holds before EZ asks: anything EZ did not write it must not delete.
        self.chat_turns = []

    def __call__(self, args, **kwargs):
        self.calls.append(args)
        if args[1:3] == ['-m', 'ez.openaccess']:
            dois = json.loads(Path(args[args.index('--input') + 1]).read_text(encoding='utf-8'))
            atomic_json(args[args.index('--output') + 1], {'status': {d.lower(): {'is_oa': d.endswith('oa'), 'oa_status': 'gold'}
                                                                      for d in dois}})
            value = {}
        elif args[1:3] == ['-m', 'ez.discovery']:
            atomic_json(args[args.index('--output') + 1], {'candidates': self.discovery_records, 'status': 'complete'})
            value = {}
        elif args[1] == 'create':
            self.create_count += 1
            self.notebooks.append({'id': 'nb1', 'title': args[2]})
            if self.interrupt_create:
                self.interrupt_create = False
                return Result(124, '', '', 'deadline_exceeded')
            value = {'notebook': {'id': 'nb1'}}
        elif args[1] == 'list':
            value = {'notebooks': self.notebooks}
        elif args[1] == 'history':
            value = {'notebook_id': 'nb1', 'conversation_id': 'chat1', 'count': len(self.chat_turns),
                     'qa_pairs': [{'turn': number, 'question': question, 'answer': 'Respuesta.'}
                                  for number, question in enumerate(self.chat_turns, 1)]}
        elif args[1:3] == ['source', 'add']:
            self.upload_count += 1
            # The real CLI's file upload uses the filename even with --title.
            title = Path(args[-2]).name
            remote_id = 'remote%d' % self.upload_count
            self.sources.append({'id': remote_id, 'title': title, 'status': 'ready'})
            if self.interrupt_upload:
                self.interrupt_upload = False
                return Result(124, '', '', 'deadline_exceeded')
            if self.overflow_uploads:
                self.overflow_uploads -= 1
                return Result(125, '', 'the same warning again and again', 'output_limit')
            value = {'source': {'id': remote_id}}
        elif args[1:3] == ['source', 'list']:
            value = {'sources': self.sources}
        elif args[1:3] == ['source', 'fulltext']:
            value = {'source_id': args[3], 'content': self.fulltext}
        elif args[1] == 'ask':
            verification = 'Evalúa si las fuentes' in args[-2]
            if verification:
                claim_ids = [c['id'] for c in json.loads(args[-2].rsplit('\n', 1)[-1])['claims']]
                answer = '\n'.join(f'EZ_VERDICT {cid}: {self.verdict}\nEZ_RATIONALE {cid}: Soporte del corpus [1].' for cid in claim_ids)
            else:
                answer = 'Resultado de la fuente [1].'
            value = {'answer': answer, 'conversation_id': 'chat1', 'turn_number': 1, 'is_follow_up': False,
                     'references': [{'source_id': 'foreign' if self.wrong_citation else 'remote1', 'citation_number': 1,
                                     'cited_text': self.verification_passage if verification and self.verification_passage is not None
                                     else 'Pasaje de prueba, sin contenido académico real.'}]}
        else:
            raise AssertionError(args)
        return Result(0, json.dumps(value), '', None)


class EngineTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        contract = draft('Pregunta de prueba', {})
        contract['scope'].append({'id': 'sq2', 'question': 'Otra pregunta', 'central': True})
        contract['source_policies'] = [{'source_id': 'missing', 'policy': 'hard_block', 'scope_ids': ['sq2'],
                                       'rationale': 'Obligación explícita', 'locked_by_user': True}]
        contract['plan'] = {'status': 'ready', 'queries': [{'id': 'q1', 'text': 'query', 'provider': 'crossref', 'scope_ids': ['sq1', 'sq2']}],
                            'notebook_questions': [{'id': 'qa1', 'text': 'Pregunta', 'scope_ids': ['sq1']},
                                                   {'id': 'qa2', 'text': 'Otra', 'scope_ids': ['sq2']}], 'stop_rule': 'Una ronda, luego revisar cobertura'}
        self.folder, state = create_run(Path(self.temp.name), 'Pregunta de prueba', {}, contract)
        pdf = self.folder / 'source.pdf'
        writer = PdfWriter(); writer.add_blank_page(width=72, height=72)
        with pdf.open('wb') as f:
            writer.write(f)
        self.sources = [{'source_id': 's1', 'title': 'Fuente de prueba', 'pdf_path': str(pdf),
                         'content_sha256': sha256(pdf.read_bytes()).hexdigest(), 'validation_status': 'valid',
                         'identity_status': 'verified', 'notebook_status': 'pending', 'acquisition_status': 'downloaded'}]
        state.update(discovery_complete=True, sources_hash=digest(self.sources))
        with lock(self.folder):
            Store(self.folder).commit(state, {'sources.json': self.sources})
        self.service = Service()

    def run_engine(self, review=None):
        with lock(self.folder), patch('ez.engine.executable', return_value='notebooklm'):
            engine = Engine(self.folder, runner=self.service)
            code = engine.execute(review)
        return code, engine.state

    def review(self):
        state = Store(self.folder).state()
        return {'schema_version': '2.0', 'contract_hash': state['contract_hash'], 'corpus_hash': state['corpus_hash'],
                'reviewer': {'kind': 'host_agent', 'name': 'EZ'},
                'coverage': [{'scope_id': 'sq1', 'status': 'sufficient', 'rationale': 'QA citada revisada', 'limitations': []},
                             {'scope_id': 'sq2', 'status': 'insufficient', 'rationale': 'Falta fuente requerida', 'limitations': ['Fuente requerida ausente']}],
                'claims': [{'id': 'c1', 'text': 'Afirmación de prueba', 'scope_ids': ['sq1'], 'question_id': 'qa1', 'citation_numbers': [1]}]}

    def test_a_downloaded_pdf_without_confirmed_identity_asks_for_a_check_instead_of_leaving_quietly(self):
        self.sources[0]['identity_status'] = 'needs_review'
        with lock(self.folder):
            store = Store(self.folder); state = store.state()
            state['sources_hash'] = digest(self.sources)
            store.commit(state, {'sources.json': self.sources})
        code, state = self.run_engine()
        self.assertEqual(code, 2)
        self.assertEqual(state['legacy_signals'], ['NEEDS_IDENTITY_CONFIRMATION'])
        self.assertEqual([r['source_id'] for r in state['identity_review']], ['s1'])
        self.assertEqual(self.service.upload_count, 0)
        with lock(self.folder):
            store = Store(self.folder); state = store.state()
            state['identities_acknowledged'] = True
            store.update(state)
        code, state = self.run_engine()
        self.assertNotIn('NEEDS_IDENTITY_CONFIRMATION', state['legacy_signals'])

    def test_partial_delivery_and_resume_do_not_duplicate_remote_work(self):
        code, state = self.run_engine()
        self.assertEqual(code, 2)
        self.assertEqual(state['answer']['status'], 'unavailable')
        code, state = self.run_engine(self.review())
        self.assertEqual(code, 0)
        self.assertEqual(state['answer'], {'status': 'partial', 'scope_ids': ['sq1']})
        self.assertIn('NEEDS_SOURCE_RESCUE', state['legacy_signals'])
        report = read_json(self.folder / 'answer.json')
        self.assertEqual(len(report['claims']), 1)
        self.assertFalse(report['release_validation'])
        asks_before = sum(args[1] == 'ask' for args in self.service.calls)
        code, state = self.run_engine()
        self.assertEqual(code, 0)
        self.assertEqual(asks_before, sum(args[1] == 'ask' for args in self.service.calls))
        self.assertEqual(self.service.create_count, 1)
        self.assertEqual(self.service.upload_count, 1)

    def test_verification_cites_the_sources_without_passages_in_the_question(self):
        self.run_engine()
        self.service.verification_passage = 'Otro párrafo correcto de la misma fuente.'
        code, state = self.run_engine(self.review())
        self.assertEqual(code, 0)
        report = read_json(self.folder / 'answer.json')
        refs = report['claims'][0]['references']
        # The delivered claim carries both the QA passage and the passage the verification cited.
        self.assertEqual([(r['role'], r['cited_text']) for r in refs],
                         [('qa', 'Pasaje de prueba, sin contenido académico real.'),
                          ('verification', 'Otro párrafo correcto de la misma fuente.')])
        self.assertTrue(all(r['found_in_fulltext'] for r in refs))
        prompt = next(args[-2] for args in reversed(self.service.calls) if args[1] == 'ask')
        # Passages are not pasted into the question: NotebookLM must cite the sources itself.
        self.assertNotIn('Pasaje de prueba', prompt)
        self.assertEqual(json.loads(prompt.rsplit('\n', 1)[-1]), {'claims': [{'id': 'c1', 'claim': 'Afirmación de prueba'}]})

    def test_historical_verification_is_retained_but_not_reused(self):
        from ez.audit import SUPPORT_PROTOCOL, load_answers, review_claims
        self.run_engine()
        review = self.review()
        with lock(self.folder):
            engine = Engine(self.folder, runner=self.service)
            answers = load_answers(self.folder, engine.state, engine.contract, engine.sources)
            claim = review_claims(review, engine.state, engine.contract, engine.sources, answers)[0]
            key = digest({'claims': [claim], 'contract_hash': engine.state['contract_hash'],
                          'corpus_hash': engine.state['corpus_hash'], 'support_protocol': 'ez-verdict-v2'})
            old_path = self.folder / 'verification' / (key + '.json')
            atomic_json(old_path, {'answer': 'Historical unchecked response', 'references': []})
            old_bytes = old_path.read_bytes()
            engine.checkpoint(verification_receipts={key: sha256(old_bytes).hexdigest()})
        qa_before = {p.name: p.read_bytes() for p in (self.folder / 'qa').iterdir() if p.is_file()}
        self.assertEqual(self.run_engine(review)[0], 0)
        state = Store(self.folder).state()
        self.assertIn(key, state['verification_receipts'])
        self.assertEqual(len(state['verification_receipts']), 2)
        self.assertEqual(old_path.read_bytes(), old_bytes)
        self.assertEqual({p.name: p.read_bytes() for p in (self.folder / 'qa').iterdir() if p.is_file()}, qa_before)
        self.assertEqual(read_json(self.folder / 'answer.json')['support_protocol'], SUPPORT_PROTOCOL)
        asks_before = sum(args[1] == 'ask' for args in self.service.calls)
        self.assertEqual(self.run_engine()[0], 0)
        self.assertEqual(sum(args[1] == 'ask' for args in self.service.calls), asks_before)

    def test_status_withholds_historical_answer_until_current_passage_review(self):
        from contextlib import redirect_stdout
        from io import StringIO
        from ez.cli import main
        self.run_engine(); self.run_engine(self.review())
        with lock(self.folder):
            store = Store(self.folder); state = store.state()
            report = read_json(self.folder / 'answer.json'); report.pop('support_protocol')
            store.commit(state, {'answer.json': report})
        before = {p.relative_to(self.folder): p.read_bytes() for p in self.folder.rglob('*') if p.is_file()}
        for extra in ([], ['--answer']):
            with self.subTest(arguments=extra):
                output = StringIO()
                with redirect_stdout(output), patch('ez.cli.load_environment'):
                    code = main(['status', str(self.folder), '--json', *extra])
                self.assertEqual(code, 2)
                result = json.loads(output.getvalue())
                self.assertEqual(result['answer']['status'], 'unavailable')
                self.assertEqual(result['phase'], 'audit')
                self.assertEqual(result['execution']['status'], 'waiting_user')
                self.assertIn('NEEDS_QA_REVIEW', result['legacy_signals'])
                self.assertNotIn('claims', result)
        self.assertEqual({p.relative_to(self.folder): p.read_bytes() for p in self.folder.rglob('*') if p.is_file()}, before)
        self.assertEqual(self.run_engine()[0], 0)
        output = StringIO()
        with redirect_stdout(output), patch('ez.cli.load_environment'):
            self.assertEqual(main(['status', str(self.folder), '--answer', '--json']), 0)
        self.assertEqual(len(json.loads(output.getvalue())['claims']), 1)

    def test_discovery_accepts_pending_null_pdf_without_erasing_prior_import(self):
        self.service.discovery_records = [{'title': 'New metadata', 'doi': '10.1234/new', 'pdf_path': None, 'pdf_url': None,
                                           'sources': ['crossref'], 'queries': ['query'], 'pmid': None, 'pmcid': None}]
        with lock(self.folder):
            store = Store(self.folder); state = store.state(); state['discovery_complete'] = False; store.update(state)
            engine = Engine(self.folder, runner=self.service)
            engine.discover()
            self.assertEqual(len(engine.sources), 2)
            self.assertEqual(engine.sources[0]['source_id'], 's1')
            self.assertIsNone(engine.sources[1]['pdf_path'])
            self.assertTrue(engine.state['discovery_complete'])

    def test_require_complete_preserves_partial_answer_but_signals_pending_work(self):
        with lock(self.folder):
            store = Store(self.folder); state = store.state()
            state['require_complete'] = True
            store.update(state)
        self.run_engine()
        code, state = self.run_engine(self.review())
        self.assertEqual(code, 2)
        self.assertEqual(state['answer']['status'], 'partial')
        self.assertEqual(len(read_json(self.folder / 'answer.json')['claims']), 1)
        self.assertEqual(self.run_engine()[0], 2)

    def test_explicit_doi_is_acquired_even_when_discovery_finds_nothing(self):
        with lock(self.folder):
            store = Store(self.folder); state = store.state()
            contract = read_json(self.folder / 'research-contract.json')
            contract['source_policies'][0].update(doi='10.1234/required', title='Required source')
            state.update(contract_hash=digest(contract), discovery_complete=False)
            store.commit(state, {'research-contract.json': contract})
            engine = Engine(self.folder, runner=self.service)
            engine.discover()
            required = next(s for s in engine.sources if s['source_id'] == 'missing')
            self.assertEqual(required['doi'], '10.1234/required')
            self.assertEqual(required['acquisition_status'], 'pending')
            self.assertEqual(required['discovery_origin'], 'explicit_contract_requirement')

    def test_interrupted_upload_reconciles_by_title_without_reupload(self):
        self.service.interrupt_upload = True
        code, state = self.run_engine()
        self.assertEqual(code, 3)
        self.assertEqual(self.run_engine()[0], 2)
        self.assertEqual(self.service.upload_count, 1)
        self.assertEqual(self.service.create_count, 1)

    def test_an_upload_cut_by_its_own_output_goes_on_by_itself(self):
        self.service.overflow_uploads = 1
        code, state = self.run_engine()
        self.assertEqual(code, 2)
        self.assertEqual((self.service.upload_count, self.service.create_count), (1, 1))
        journal = (self.folder / 'events.jsonl').read_text(encoding='utf-8')
        self.assertIn('upload_resumed', journal)
        # What the program was saying when it was cut is kept: without it nobody could tell why.
        self.assertIn('the same warning again and again', journal)

    def test_lost_create_response_reconciles_without_another_notebook(self):
        self.service.interrupt_create = True
        code, state = self.run_engine()
        self.assertEqual(code, 3)
        self.assertEqual(state['pending_operation'], 'create_notebook')
        self.assertEqual(self.run_engine()[0], 2)
        self.assertEqual(self.service.create_count, 1)
        self.assertEqual(self.service.upload_count, 1)

    def test_a_create_that_never_happened_is_retried_by_ez(self):
        calls = {'create': 0}
        def dropped_once(args, **kwargs):
            if args[1] == 'create' and not calls['create']:
                calls['create'] += 1
                return Result(1, '', 'Connection reset by peer', None)
            return self.service(args, **kwargs)
        with lock(self.folder), patch('ez.engine.executable', return_value='notebooklm'):
            engine = Engine(self.folder, runner=dropped_once)
            engine.execute()
            self.assertEqual(engine.state.get('pending_operation'), 'create_notebook')
        self.assertEqual(self.run_engine()[0], 2)
        self.assertEqual(self.service.create_count, 1)
        self.assertEqual(self.service.upload_count, 1)

    def test_structural_citation_resolution_keeps_raw_text_and_detects_tampering(self):
        self.run_engine()
        quote = 'This synthetic source reports a specific change to the documented research procedure.'
        response = {'answer': '"' + quote + '" [1]', 'references': [
            {'source_id': 'remote1', 'citation_number': 1, 'cited_text': None}]}
        calls = []
        def fulltext(args, **kwargs):
            calls.append(args)
            self.assertEqual(args[1:4], ['source', 'fulltext', 'remote1'])
            return Result(0, json.dumps({'source_id': 'remote1', 'content': quote}), '')
        with lock(self.folder), patch('ez.engine.executable', return_value='notebooklm'):
            engine = Engine(self.folder, runner=fulltext)
            resolved = engine.resolve_citations(response)
            self.assertEqual(resolved['references'][0]['cited_text'], quote)
            self.assertEqual(engine.resolve_citations(response), resolved)
            self.assertEqual(len(calls), 1)
        receipt = next((self.folder / 'citation-resolution').glob('*.json'))
        self.assertIsNone(read_json(receipt)['raw_response']['references'][0]['cited_text'])
        receipt.write_text('{}', encoding='utf-8')
        self.assertFalse(diagnose(self.folder)['healthy'])

    def test_unknown_remote_envelope_waits_without_duplicate_create_or_traceback(self):
        def wrong_list(args, **kwargs):
            if args[1:3] == ['source', 'list']:
                return Result(0, '{"sources": [null]}', '')
            return self.service(args, **kwargs)
        with lock(self.folder), patch('ez.engine.executable', return_value='notebooklm'):
            engine = Engine(self.folder, runner=wrong_list)
            self.assertEqual(engine.execute(), 3)
            self.assertEqual(engine.state['legacy_signals'], ['invalid_notebooklm_output'])
        self.assertEqual(self.run_engine()[0], 2)
        self.assertEqual(self.service.create_count, 1)

    def test_expired_auth_does_not_leave_a_false_pending_create(self):
        with lock(self.folder), patch('ez.engine.executable', return_value='notebooklm'):
            engine = Engine(self.folder, runner=lambda *a, **k: Result(1, '', 'Authentication expired', ''))
            self.assertEqual(engine.execute(), 2)
            self.assertIsNone(engine.state.get('pending_operation'))
        self.assertEqual(self.run_engine()[0], 2)
        self.assertEqual(self.service.create_count, 1)

    def test_foreign_citation_blocks_delivery(self):
        self.service.wrong_citation = True
        self.run_engine()
        code, state = self.run_engine(self.review())
        self.assertEqual(code, 4)
        self.assertEqual(state['answer']['status'], 'unavailable')
        self.assertFalse((self.folder / 'answer.json').exists())

    def test_unsupported_claim_cannot_be_delivered_as_complete(self):
        self.run_engine()
        self.service.verdict = 'unsupported'
        code, state = self.run_engine(self.review())
        self.assertEqual(code, 2)
        self.assertEqual(state['answer']['status'], 'unavailable')
        self.assertEqual(read_json(self.folder / 'answer.json')['claims'], [])

    def test_empty_review_cannot_claim_coverage(self):
        self.run_engine()
        review = self.review(); review['claims'] = []
        code, state = self.run_engine(review)
        self.assertEqual(code, 2)
        self.assertEqual(state['answer']['status'], 'unavailable')
        report = read_json(self.folder / 'answer.json')
        self.assertEqual(report['coverage'][0]['status'], 'insufficient')
        self.assertIn({'scope_id': 'sq1', 'field': 'status', 'from': 'sufficient', 'to': 'insufficient'}, report['review_adjustments'])

    def test_doctor_detects_changed_pdf_without_altering_the_run(self):
        self.run_engine()
        self.assertTrue(diagnose(self.folder)['healthy'])
        (self.folder / 'source.pdf').write_bytes(b'changed')
        journal_before = (self.folder / 'events.jsonl').read_bytes()
        report = diagnose(self.folder)
        self.assertFalse(report['healthy'])
        self.assertIn('pdf_changed', [f['code'] for f in report['findings']])
        self.assertEqual(journal_before, (self.folder / 'events.jsonl').read_bytes())

    def test_answer_delivery_rechecks_pdf_and_preserves_tampered_bytes(self):
        from contextlib import redirect_stdout
        from io import StringIO
        from ez.cli import main
        self.run_engine()
        self.run_engine(self.review())
        pdf = self.folder / 'source.pdf'
        pdf.write_bytes(b'changed')
        output = StringIO()
        with redirect_stdout(output), patch('ez.cli.load_environment'):
            code = main(['status', str(self.folder), '--answer', '--json'])
        self.assertEqual(code, 4)
        self.assertEqual(json.loads(output.getvalue())['answer']['status'], 'unavailable')
        self.assertEqual(pdf.read_bytes(), b'changed')

    def test_reuse_preserves_origin_and_shares_the_project_notebook(self):
        from ez.context import reuse_sources
        self.run_engine()
        before = {p.relative_to(self.folder): p.read_bytes() for p in self.folder.rglob('*') if p.is_file()}
        contract = read_json(self.folder / 'research-contract.json')
        contract['plan'].update(discovery_mode='reuse_only', queries=[])
        destination, _ = create_run(Path(self.temp.name), 'Pregunta de prueba', {}, contract)
        reuse_sources(self.folder, destination)
        sources = read_json(destination / 'sources.json')
        self.assertNotIn('notebook_source_id', sources[0])
        self.assertEqual(sources[0]['reused_from']['notebook_source_id'], 'remote1')
        self.assertEqual(sources[0]['notebook_status'], 'pending')
        self.assertTrue(Path(sources[0]['pdf_path']).is_relative_to(destination))
        with lock(destination), patch('ez.engine.executable', return_value='notebooklm'):
            self.assertEqual(Engine(destination, runner=self.service).execute(), 2)
        # Same project: the existing notebook and its processed source are reused.
        self.assertEqual((self.service.create_count, self.service.upload_count), (1, 1))
        self.assertEqual(Store(destination).state()['notebook_id'], 'nb1')
        self.assertEqual(read_json(destination / 'sources.json')[0]['notebook_source_id'], 'remote1')
        self.assertFalse(any(c[1:3] == ['-m', 'ez.discovery'] for c in self.service.calls))
        self.assertEqual(before, {p.relative_to(self.folder): p.read_bytes() for p in self.folder.rglob('*') if p.is_file()})
        library = read_json(Path(self.temp.name) / 'projects' / 'general' / 'notebooks.json')
        self.assertEqual(library['notebooks'][0]['runs'], [Store(self.folder).state()['run_id'], Store(destination).state()['run_id']])
        # Opting out restores one notebook per run.
        other, _ = create_run(Path(self.temp.name), 'Pregunta de prueba', {}, contract)
        reuse_sources(self.folder, other)
        with lock(other), patch('ez.engine.executable', return_value='notebooklm'), patch.dict('os.environ', {'EZ_NOTEBOOK_REUSE': '0'}):
            self.assertEqual(Engine(other, runner=self.service).execute(), 2)
        self.assertEqual(self.service.create_count, 2)
        self.assertFalse(Store(other).state().get('notebook_shared'))

    def test_reuse_rejects_changed_evidence_and_does_not_create_sources(self):
        from ez.context import reuse_sources
        (self.folder / 'source.pdf').write_bytes(b'changed')
        destination, _ = create_run(Path(self.temp.name), 'Nueva', {})
        with self.assertRaises(ContractError):
            reuse_sources(self.folder, destination)
        self.assertFalse((destination / 'sources.json').exists())

    def test_metrics_are_local_and_do_not_claim_human_or_authenticated_validation(self):
        from ez.metrics import collect
        self.run_engine()
        self.run_engine(self.review())
        metrics = collect(self.folder)
        self.assertEqual(metrics['delivered_claim_count'], 1)
        self.assertEqual(metrics['claims_with_traceability'], 1)
        self.assertIsNone(metrics['human_citation_review'])
        self.assertIsNone(metrics['authenticated_e2e_verified'])
        self.assertFalse(metrics['sent_remotely'])
        serialized = json.dumps(metrics)
        self.assertNotIn('Pregunta', serialized)
        self.assertNotIn('Afirmación', serialized)
        self.assertNotIn(str(self.folder), serialized)

    def test_qa_tamper_and_stale_contract_fail_closed(self):
        self.run_engine()
        review = self.review()
        review['contract_hash'] = '0' * 64
        code, state = self.run_engine(review)
        self.assertEqual(code, 2)
        self.assertEqual(state['legacy_signals'], ['review_outdated'])
        self.assertFalse((self.folder / 'answer.json').exists())
        qa = read_json(self.folder / 'qa/manifest.json')['answers'][0]
        (self.folder / qa['path']).write_text('{}')
        self.assertEqual(self.run_engine(self.review())[0], 4)


class TransactionTests(unittest.TestCase):
    def test_crash_between_projections_recovers_one_commit(self):
        with tempfile.TemporaryDirectory() as folder, lock(folder):
            store = Store(folder)
            store.commit({'revision': 1}, {'contract.json': {'v': 1}, 'sources.json': []})
            real = atomic_json
            def fail_second(path, value):
                if Path(path).name == 'sources.json':
                    raise OSError('simulated power loss')
                return real(path, value)
            with patch('ez.state.atomic_json', side_effect=fail_second):
                with self.assertRaises(OSError):
                    store.commit({'revision': 2}, {'contract.json': {'v': 2}, 'sources.json': ['new']})
            self.assertEqual(store.state()['revision'], 2)
            self.assertEqual(store.recover(), ['sources.json'])
            store.recover(repair=True)
            self.assertEqual(read_json(Path(folder) / 'sources.json'), ['new'])
            self.assertEqual(len(store.events()), 2)

    def test_user_edit_is_preserved_during_recovery(self):
        with tempfile.TemporaryDirectory() as folder, lock(folder):
            store = Store(folder)
            store.commit({'v': 1}, {'contract.json': {'v': 1}})
            path = Path(folder) / 'contract.json'
            atomic_json(path, {'user_edit': True})
            with self.assertRaises(ContractError):
                store.recover(repair=True)
            self.assertEqual(read_json(path), {'user_edit': True})


class EZDoesNotDeleteAChatItDidNotWriteTests(EngineTests):
    """`ask --new` deletes the notebook's current conversation, and the turns are not recoverable. In a project
    notebook that chat is the person's too: what they typed there was lost at EZ's next question, and in a live
    extraction that happened before anyone knew (2026-12-24)."""

    def test_a_foreign_turn_stops_the_run_and_asks_the_person(self):
        self.service.chat_turns = ['¿Qué dicen estos papers sobre mi tesis?']
        code, state = self.run_engine()
        self.assertEqual(code, 2)
        self.assertIn('notebook_chat_not_ours', state.get('legacy_signals', []) + [state.get('pause_reason')])
        self.assertIn('--accept-chat-reset', state['next_action'])
        self.assertFalse(any(call[1] == 'ask' for call in self.service.calls))

    def test_the_chat_of_ez_itself_is_deleted_without_asking(self):
        from ez.engine import CITATION_SENTENCE
        self.service.chat_turns = ['Pregunta anterior de EZ.' + CITATION_SENTENCE,
                                   'EZ_VERDICT qa1-1: supported']
        _, state = self.run_engine()
        self.assertNotIn('notebook_chat_not_ours', state.get('legacy_signals', []) + [state.get('pause_reason')])
        self.assertTrue(any(call[1] == 'ask' for call in self.service.calls))

    def test_the_chat_is_read_once_per_process_and_not_before_every_question(self):
        self.run_engine()
        self.run_engine(self.review())  # the verification asks again, in the same process as nothing new was read
        self.assertGreater(sum(1 for call in self.service.calls if call[1] == 'ask'), 1)
        self.assertEqual(sum(1 for call in self.service.calls if call[1] == 'history'), 2)

    def test_the_person_can_allow_the_delete_and_it_is_journalled(self):
        self.service.chat_turns = ['Algo que escribió la persona.']
        self.assertEqual(self.run_engine()[0], 2)
        self.assertFalse(any(call[1] == 'ask' for call in self.service.calls))
        with lock(self.folder):
            store = Store(self.folder)
            state = store.state()
            store.append('decision', {'kind': 'chat_reset_allowed', 'actor': 'user'})
            state['chat_reset_allowed'] = True
            store.update(state)
        self.run_engine()
        self.assertTrue(any(call[1] == 'ask' for call in self.service.calls))


class ADeliveryIsNotTakenAwayByAPauseTests(EngineTests):
    """One `ez continue` over a finished run, with NotebookLM failing, left it looking as if it had no answer
    while answer.json sat there intact (seen on the real corpus, 2026-12-24)."""

    def deliver(self):
        self.run_engine()
        self.run_engine(self.review())
        state = Store(self.folder).state()
        self.assertIn(state['answer']['status'], ('complete', 'partial'))
        return state['answer']['status']

    def test_a_service_that_fails_today_does_not_undo_what_was_delivered(self):
        from ez.process import Result
        delivered = self.deliver()
        service = self.service

        def failing(args, **kwargs):
            if args[1] in ('ask', 'list', 'history') or args[1:3] == ['source', 'list']:
                return Result(1, '', 'not authenticated', None)
            return service(args, **kwargs)

        with lock(self.folder), patch('ez.engine.executable', return_value='notebooklm'):
            engine = Engine(self.folder, runner=failing)
            code = engine.execute()
        self.assertIn(code, (2, 3))
        self.assertEqual(engine.state['answer']['status'], delivered)
        self.assertTrue((self.folder / 'answer.json').exists())

    def test_an_integrity_failure_does_take_it_away(self):
        self.deliver()
        with lock(self.folder):
            store = Store(self.folder)
            state = store.state()
            state['sources_hash'] = '0' * 64
            store.update(state)
        code, state = self.run_engine()
        self.assertEqual(code, 4)
        self.assertEqual(state['answer']['status'], 'unavailable')

    def test_a_run_with_nothing_delivered_still_says_unavailable(self):
        code, state = self.run_engine()
        self.assertEqual(code, 2)
        self.assertEqual(state['answer']['status'], 'unavailable')


class ThePersonSeesWhereTheRunIsTests(EngineTests):
    """A research takes five to ten minutes and the person watches a still conversation: phase, signals and
    next_action are written for the agent, and nothing was written for them (2026-12-24)."""

    def test_each_stage_leaves_a_line_in_plain_words_with_its_count(self):
        self.run_engine()
        progress = Store(self.folder).state()['progress']
        self.assertIn('NotebookLM', progress['say'])
        self.assertEqual(progress['total'], 2)  # the plan's two questions
        self.assertNotIn('ez ', progress['say'])
        self.assertNotIn('--', progress['say'])

    def test_the_wait_carries_that_line_so_the_agent_can_relay_it(self):
        from contextlib import redirect_stdout
        from io import StringIO
        from ez.cli import main
        self.run_engine()
        output = StringIO()
        with redirect_stdout(output), patch('ez.cli.load_environment'):
            main(['--root', str(Path(self.temp.name).resolve()), 'wait', str(self.folder), '--seconds', '0', '--json'])
        value = json.loads(output.getvalue())
        self.assertIn('say', value['progress'])
        self.assertEqual(value['progress'], Store(self.folder).state()['progress'])

    def test_the_upload_counts_the_articles_as_they_go(self):
        lines = []
        original = Engine.progress

        def noted(engine, say, done=None, total=None):
            lines.append(say)
            return original(engine, say, done, total)

        with patch.object(Engine, 'progress', noted):
            self.run_engine()
        self.assertTrue(any('Cargando los artículos' in line and 'van 1 de 1' in line for line in lines), lines)


class AskingNotebookLMTwoAtATimeTests(EngineTests):
    """Waiting for NotebookLM is a third of a research's clock and 85 % of an extraction's, and the wait is the
    same with one question in flight or two (measured live, 2026-12-24)."""

    def unblocked_run(self):
        """A run whose two questions are both askable: the shared fixture blocks the second one on purpose."""
        contract = draft('Pregunta de prueba', {})
        contract['plan'] = {'status': 'ready',
                            'queries': [{'id': 'q1', 'text': 'query', 'provider': 'crossref', 'scope_ids': ['sq1']}],
                            'notebook_questions': [{'id': 'qa1', 'text': 'Pregunta', 'scope_ids': ['sq1']},
                                                   {'id': 'qa2', 'text': 'Otra', 'scope_ids': ['sq1']},
                                                   {'id': 'qa3', 'text': 'Una tercera', 'scope_ids': ['sq1']}],
                            'stop_rule': 'Una ronda'}
        folder, state = create_run(Path(self.temp.name), 'Pregunta de prueba', {}, contract)
        state.update(discovery_complete=True, sources_hash=digest(self.sources))
        with lock(folder):
            Store(folder).commit(state, {'sources.json': self.sources})
        return folder

    def groups_of(self, folder):
        sizes = []
        original = Engine.notebook_many

        def noted(engine, arg_lists, seconds):
            sizes.append(len(arg_lists))
            return original(engine, arg_lists, seconds)

        with lock(folder), patch('ez.engine.executable', return_value='notebooklm'), \
             patch.object(Engine, 'notebook_many', noted):
            engine = Engine(folder, runner=self.service)
            engine.execute(None)
        return sizes, Store(folder).state()

    def test_three_questions_go_in_a_group_of_two_and_one(self):
        folder = self.unblocked_run()
        sizes, _ = self.groups_of(folder)
        self.assertEqual(sizes, [2, 1])
        manifest = read_json(folder / 'qa' / 'manifest.json')
        self.assertEqual([a['question_id'] for a in manifest['answers']], ['qa1', 'qa2', 'qa3'])

    def test_each_question_still_opens_its_own_conversation(self):
        folder = self.unblocked_run()
        self.groups_of(folder)
        asks = [call for call in self.service.calls if call[1] == 'ask']
        self.assertEqual(len(asks), 3)
        for call in asks:
            self.assertIn('--new', call)

    def test_one_at_a_time_is_still_possible(self):
        folder = self.unblocked_run()
        with patch.dict('os.environ', {'EZ_QUESTIONS_AT_ONCE': '1'}):
            sizes, _ = self.groups_of(folder)
        self.assertEqual(sizes, [1, 1, 1])

    def test_the_person_is_told_how_far_the_questions_got(self):
        folder = self.unblocked_run()
        _, state = self.groups_of(folder)
        self.assertIn('preguntas', state['progress']['say'])
        self.assertEqual(state['progress']['total'], 3)

    def test_the_verification_batches_are_asked_in_a_group_too(self):
        sizes = []
        claims = [{'id': f'c{n}', 'text': f'Afirmación {n}', 'references': [{'source_id': 's1'}]} for n in range(4)]
        with lock(self.folder), patch('ez.engine.executable', return_value='notebooklm'):
            engine = Engine(self.folder, runner=self.service)
            engine.state.update(notebook_id='nb1', corpus_hash='a' * 64)
            engine.chat_checked = True
            with patch.object(Engine, 'notebook_many', lambda self, arg_lists, seconds: sizes.append(len(arg_lists)) or
                             [{'answer': 'x', 'citations': []} for _ in arg_lists]):
                engine.prefetch_verification([claims[:2], claims[2:]])
        self.assertEqual(sizes, [2])
        self.assertEqual(len(engine.state['verification_receipts']), 2)


class SendingTwoPdfsAtOnceTests(EngineTests):
    """An upload takes about 10 s and a corpus of 30 articles spent five minutes sending them one by one."""

    def two_sources(self):
        second = self.folder / 'otra.pdf'
        writer = PdfWriter(); writer.add_blank_page(width=72, height=90)
        with second.open('wb') as f:
            writer.write(f)
        sources = self.sources + [{'source_id': 's2', 'title': 'Otra fuente', 'pdf_path': str(second),
                                   'content_sha256': sha256(second.read_bytes()).hexdigest(), 'validation_status': 'valid',
                                   'identity_status': 'verified', 'notebook_status': 'pending',
                                   'acquisition_status': 'downloaded'}]
        state = Store(self.folder).state()
        state.update(sources_hash=digest(sources))
        with lock(self.folder):
            Store(self.folder).commit(state, {'sources.json': sources})
        return sources

    def test_both_pdfs_go_in_one_group(self):
        self.two_sources()
        sizes = []
        original = Engine.notebook_many
        with patch.object(Engine, 'notebook_many',
                          lambda engine, commands, seconds: sizes.append([c[1] for c in commands])
                          or original(engine, commands, seconds)):
            self.run_engine()
        self.assertIn(['add', 'add'], sizes)
        self.assertEqual(self.service.upload_count, 2)

    def test_an_interrupted_group_is_reconciled_by_title_without_reuploading(self):
        self.two_sources()
        self.service.interrupt_upload = True
        self.assertEqual(self.run_engine()[0], 3)
        self.assertEqual(self.run_engine()[0], 2)
        # Two titles went up; the interrupted answer is found again by its title, not sent twice.
        self.assertEqual(self.service.upload_count, 2)
        self.assertEqual(len({s['title'] for s in self.service.sources}), 2)

    def test_one_at_a_time_is_still_possible(self):
        self.two_sources()
        grouped = []
        original = Engine.notebook_many
        with patch.dict('os.environ', {'EZ_UPLOADS_AT_ONCE': '1'}), \
             patch.object(Engine, 'notebook_many',
                          lambda engine, commands, seconds: grouped.append([c[1] for c in commands])
                          or original(engine, commands, seconds)):
            self.run_engine()
        self.assertNotIn(['add', 'add'], grouped)
        self.assertEqual(self.service.upload_count, 2)


class ABaseBiggerThanOneNotebookQuestionTests(unittest.TestCase):
    """A consolidated base is meant to grow, but one research carries at most max_sources articles into
    NotebookLM, so a project with 60 of them could not be asked anything new (2026-12-25)."""

    def setUp(self):
        from local_pdf_fixture import make_pdf
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        from ez.contracts import draft
        contract = draft('¿Qué dice el contador azul sintético?', {'project': 'prueba'})
        contract['plan'] = {'status': 'ready', 'queries': [], 'stop_rule': 'Una ronda', 'discovery_mode': 'reuse_only',
                            'notebook_questions': [{'id': 'qa1', 'text': 'Contador azul', 'scope_ids': ['sq1']}]}
        contract['budgets'] = dict(contract['budgets'], max_sources=2)
        self.folder, state = create_run(Path(self.temp.name), '¿Qué dice el contador azul sintético?',
                                        {'project': 'prueba'}, contract)
        # The fixture writes the page text as ASCII, so these synthetic pages carry no accents.
        texts = {'s1': ['El contador azul sintetico paso de -2 a +3 unidades en esta prueba.'],
                 's2': ['Este documento sintetico habla del contador verde y de nada mas.'],
                 's3': ['Otro documento sintetico sobre el contador rojo, sin relacion.']}
        self.sources = []
        for source_id, pages in texts.items():
            pdf = self.folder / (source_id + '.pdf')
            make_pdf(pdf, pages)
            self.sources.append({'source_id': source_id, 'title': 'Fuente ' + source_id, 'pdf_path': str(pdf),
                                 'content_sha256': sha256(pdf.read_bytes()).hexdigest(), 'validation_status': 'valid',
                                 'identity_status': 'verified', 'notebook_status': 'pending',
                                 'acquisition_status': 'downloaded'})
        state.update(sources_hash=digest(self.sources))
        with lock(self.folder):
            Store(self.folder).commit(state, {'sources.json': self.sources})
        self.service = Service()

    def run_engine(self):
        with lock(self.folder), patch('ez.engine.executable', return_value='notebooklm'):
            engine = Engine(self.folder, runner=self.service)
            code = engine.execute(None)
        return code, engine

    def test_the_question_goes_to_what_fits_instead_of_stopping_the_run(self):
        code, engine = self.run_engine()
        self.assertNotIn('corpus_limit', engine.state.get('legacy_signals', []))
        self.assertEqual(self.service.upload_count, 2)
        chosen = [s['source_id'] for s in read_json(self.folder / 'sources.json')
                  if s.get('screening', 'include') == 'include']
        self.assertEqual(len(chosen), 2)
        # The question is about the blue counter, so that article is one of the two.
        self.assertIn('s1', chosen)

    def test_what_stayed_out_says_why_and_is_not_an_absence(self):
        self.run_engine()
        state = Store(self.folder).state()
        left = [e for e in state.get('corpus_exclusions', []) if e.get('reason') == 'beyond_notebook_capacity']
        self.assertEqual(len(left), 1)
        source = next(s for s in read_json(self.folder / 'sources.json') if s['source_id'] == left[0]['source_id'])
        self.assertIn('Sigue en la base', source['screening_reason'])

    def test_a_base_that_fits_is_left_alone(self):
        sources = self.sources[:2]
        state = Store(self.folder).state()
        state.update(sources_hash=digest(sources))
        with lock(self.folder):
            Store(self.folder).commit(state, {'sources.json': sources})
        self.run_engine()
        self.assertEqual([s.get('screening', 'include') for s in read_json(self.folder / 'sources.json')],
                         ['include', 'include'])


class ABaseWithAnUnreadablePdfTests(ABaseBiggerThanOneNotebookQuestionTests):
    """The ranking reads every article's text, and a PDF that cannot be read must not stop the run there: the
    upload verifies the bytes of what it sends and pauses with the reason the person can act on."""

    def test_an_unreadable_pdf_goes_last_instead_of_raising(self):
        sources = read_json(self.folder / 'sources.json')
        broken = next(s for s in sources if s['source_id'] == 's1')
        Path(broken['pdf_path']).write_bytes(b'no es un PDF')
        code, engine = self.run_engine()
        chosen = [s['source_id'] for s in read_json(self.folder / 'sources.json')
                  if s.get('screening', 'include') == 'include']
        # s1 was the closest to the question, but its bytes no longer match, so it is not one of the two sent.
        self.assertNotIn('s1', chosen)
        self.assertEqual(len(chosen), 2)
