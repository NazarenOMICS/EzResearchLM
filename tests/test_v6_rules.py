"""Refactor v6: verified claims stand on their own, review slips are corrected, project notebooks are reused."""
from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
import unittest
from unittest.mock import patch

from ez.cli import main
from ez.contracts import digest
from ez.engine import NOTEBOOK_SOURCE_LIMIT, Engine
from ez.process import Result
from ez.state import Store, lock, read_json
import test_engine
import test_phase1


class RuleTests(unittest.TestCase):
    setUp = test_engine.EngineTests.setUp
    run_engine = test_engine.EngineTests.run_engine
    review = test_engine.EngineTests.review
    add_source = test_phase1.Phase1Tests.add_source

    def test_verification_may_cite_another_verified_source_of_the_corpus(self):
        self.add_source('s2')
        self.run_engine()
        def other_source(args, **kwargs):
            if args[1] == 'ask' and 'Evalúa si las fuentes' in args[-2]:
                answer = 'EZ_VERDICT c1: supported\nEZ_RATIONALE c1: Lo dice la otra fuente [1].'
                return Result(0, json.dumps({'answer': answer, 'references': [{'source_id': 'remote2', 'citation_number': 1,
                                             'cited_text': 'Pasaje de la segunda fuente.'}]}), '', None)
            return self.service(args, **kwargs)
        with lock(self.folder), patch('ez.engine.executable', return_value='notebooklm'):
            self.assertEqual(Engine(self.folder, runner=other_source).execute(self.review()), 0)
        claim = read_json(self.folder / 'answer.json')['claims'][0]
        self.assertEqual([(r['role'], r['source']['source_id']) for r in claim['references']],
                         [('qa', 's1'), ('verification', 's2')])

    def test_review_slips_are_corrected_and_recorded(self):
        self.run_engine()
        review = self.review()
        review['claims'][0].update(scope_ids=['sq1', 'sq2'], citation_numbers=[1, 2])
        self.assertEqual(self.run_engine(review)[0], 0)
        report = read_json(self.folder / 'answer.json')
        self.assertEqual(report['claims'][0]['scope_ids'], ['sq1'])
        self.assertEqual(report['claims'][0]['citation_numbers'], [1])
        self.assertEqual(report['review_adjustments'], [
            {'claim_id': 'c1', 'field': 'scope_ids', 'from': ['sq1', 'sq2'], 'to': ['sq1']},
            {'claim_id': 'c1', 'field': 'citation_numbers', 'from': [1, 2], 'to': [1]}])

    def test_a_claim_without_any_cited_passage_is_still_rejected(self):
        self.run_engine()
        review = self.review()
        review['claims'][0]['citation_numbers'] = [5]
        code, state = self.run_engine(review)
        self.assertEqual((code, state['legacy_signals']), (2, ['review_invalid']))


class NotebookReuseTests(unittest.TestCase):
    setUp = test_engine.EngineTests.setUp
    run_engine = test_engine.EngineTests.run_engine

    def library(self, notebook_id='old'):
        from ez.state import atomic_json
        path = Path(self.temp.name) / 'projects' / 'general' / 'notebooks.json'
        path.parent.mkdir(parents=True, exist_ok=True)
        atomic_json(path, {'schema_version': '1.0', 'notebooks': [{'notebook_id': notebook_id, 'created_by_run': 'x', 'runs': ['x'], 'sources': {}}]})
        return path

    def runner(self, listing):
        def run(args, **kwargs):
            if args[1:3] == ['source', 'list'] and args[args.index('--notebook') + 1] == 'old':
                return listing()
            return self.service(args, **kwargs)
        return run

    def execute(self, runner):
        with lock(self.folder), patch('ez.engine.executable', return_value='notebooklm'):
            return Engine(self.folder, runner=runner).execute()

    def test_a_project_notebook_with_room_receives_only_the_missing_pdfs(self):
        self.library()
        other = [{'id': 'x%d' % i, 'title': 'src-%d-aaaaaaaaaaaa.pdf' % i, 'status': 'ready'} for i in range(3)]
        def listing():
            return Result(0, json.dumps({'sources': other + self.service.sources}), '', None)
        self.assertEqual(self.execute(self.runner(listing)), 2)
        self.assertEqual((self.service.create_count, self.service.upload_count), (0, 1))
        state = read_json(self.folder / 'run-state.json')
        self.assertEqual((state['notebook_id'], state['notebook_shared']), ('old', True))
        # Every question starts a fresh conversation.
        self.assertTrue(all('--new' in a for a in self.service.calls if a[1] == 'ask'))

    def test_a_full_or_missing_project_notebook_is_replaced(self):
        for name, listing in (('full', lambda: Result(0, json.dumps({'sources': [
                                  {'id': 'x%d' % i, 'title': 't%d.pdf' % i, 'status': 'ready'} for i in range(NOTEBOOK_SOURCE_LIMIT)]}), '', None)),
                              ('deleted', lambda: Result(1, '', 'Notebook not found', None))):
            with self.subTest(name):
                self.setUp()
                self.library()
                self.assertEqual(self.execute(self.runner(listing)), 2)
                self.assertEqual(self.service.create_count, 1)
                library = read_json(Path(self.temp.name) / 'projects' / 'general' / 'notebooks.json')
                self.assertEqual([n['notebook_id'] for n in library['notebooks']], ['old', 'nb1'])


ANSWER = ('**Resultado:** la fuente describe un resultado experimental concreto [1].\n'
          '* Esta oración no tiene cita y señala un límite del corpus disponible.')


class DirectDeliveryTests(unittest.TestCase):
    run_engine = test_engine.EngineTests.run_engine

    def setUp(self):
        test_engine.EngineTests.setUp(self)
        with lock(self.folder):
            store = Store(self.folder); state = store.state()
            contract = read_json(self.folder / 'research-contract.json')
            contract['plan']['delivery'] = 'direct'
            state['contract_hash'] = digest(contract)
            store.commit(state, {'research-contract.json': contract})
        service = self.service
        def answering(args, **kwargs):
            result = service(args, **kwargs)
            if args[1] == 'ask' and 'Evalúa si las fuentes' not in args[-2]:
                value = json.loads(result.stdout); value['answer'] = ANSWER
                return Result(0, json.dumps(value), '', None)
            return result
        answering.calls = service.calls
        self.service = answering

    def cli(self, *arguments):
        output = StringIO()
        with redirect_stdout(output), patch('ez.cli.load_environment'):
            code = main(['--root', self.temp.name, *arguments, '--json'])
        return code, json.loads(output.getvalue())

    def test_drafting_from_a_direct_delivery_points_to_the_reading(self):
        self.assertEqual(self.run_engine()[0], 0)
        code, material = self.cli('draft', str(self.folder))
        self.assertEqual(code, 0)
        self.assertIn(f'ez support {self.folder.name}', material['unverified'])

    def test_draft_loads_local_registry_only_for_local_markers_and_only_once(self):
        from ez import local_pdf
        from local_pdf_fixture import fixture, QUOTE
        self.assertEqual(self.run_engine()[0], 0)
        project = read_json(self.folder / 'research-contract.json').get('context', {}).get('project') or 'general'
        root = Path(self.temp.name)
        fixture(root, project=project, source_id='local-source')
        proposal = local_pdf.register(root, project, 'local-source', 'What changed?', 'Synthetic proposal.', 2, QUOTE)
        marker = proposal['proposal']['marker']
        draft = root / 'draft.md'
        draft.write_text('[EZ:qa1-1] ' + marker + ' ' + marker, encoding='utf-8')
        with patch('ez.local_pdf.load_claims', wraps=local_pdf.load_claims) as load:
            code, result = self.cli('draft', str(self.folder), '--check', str(draft))
        self.assertEqual((code, result['valid']), (0, True))
        self.assertEqual(load.call_count, 1)
        self.assertIn('no evaluó', result['must_tell'])
        (local_pdf.registry(root, project) / 'claims.json').write_text('{"tampered":true}', encoding='utf-8')
        draft.write_text('[EZ:qa1-1]', encoding='utf-8')
        with patch('ez.local_pdf.load_claims', side_effect=AssertionError('Unrelated registry must not be read')):
            self.assertEqual(self.cli('draft', str(self.folder), '--check', str(draft))[0], 0)
        draft.write_text(marker, encoding='utf-8')
        self.assertEqual(self.cli('draft', str(self.folder), '--check', str(draft))[0], 4)

    def test_delivery_points_to_the_command_that_returns_citable_claims(self):
        import re
        code, state = self.run_engine()
        self.assertEqual(code, 0)
        command = re.search(r'ez support (\S+) --json', state['next_action'])
        self.assertIsNotNone(command, state['next_action'])
        self.assertNotIn('report.md', state['next_action'])
        code, answer = self.cli('status', command[1], '--answer')
        self.assertEqual(code, 0)
        claim = answer['claims'][0]
        self.assertEqual((claim['id'], claim['marker']), ('qa1-1', '[EZ:qa1-1]'))
        self.assertIn('citation', claim)
        self.assertIn('describe un resultado experimental', claim['text'])
        self.assertEqual(answer['workspace']['report_link'], state['workspace']['report_link'])
        self.assertEqual(sum(a[1] == 'ask' for a in self.service.calls), 1)

    def test_direct_delivery_needs_no_review_and_no_second_query(self):
        code, state = self.run_engine()
        self.assertEqual(code, 0)
        self.assertEqual(state['answer'], {'status': 'partial', 'scope_ids': ['sq1']})
        report = read_json(self.folder / 'answer.json')
        self.assertEqual((report['delivery'], report['support_protocol']), ('direct', 'ez-direct-v1'))
        claim = report['claims'][0]
        self.assertEqual((claim['id'], claim['text'], claim['citation_numbers']),
                         ('qa1-1', 'Resultado: la fuente describe un resultado experimental concreto.', [1]))
        self.assertEqual([(r['role'], r['source']['source_id']) for r in claim['references']], [('qa', 's1')])
        self.assertEqual([n['text'] for n in report['uncited_statements']],
                         ['Esta oración no tiene cita y señala un límite del corpus disponible.'])
        self.assertEqual(sum(a[1] == 'ask' for a in self.service.calls), 1)
        text = (self.folder / 'report.md').read_text(encoding='utf-8')
        self.assertIn('Cómo se obtuvo', text)
        self.assertIn('Lo que NotebookLM dijo sin citar', text)
        from ez.metrics import collect
        from ez.presenter import render
        self.assertIn('describe un resultado experimental', render(report))
        self.assertEqual(collect(self.folder)['claims_with_traceability'], 1)
        self.assertTrue((self.folder / 'review-request.json').exists())
        self.assertEqual(self.cli('draft', str(self.folder))[1]['claims'][0]['marker'], '[EZ:qa1-1]')
        self.assertEqual(self.run_engine()[0], 0)
        self.assertEqual(sum(a[1] == 'ask' for a in self.service.calls), 1)

    def test_a_person_can_withdraw_a_direct_claim(self):
        self.run_engine()
        with patch('ez.engine.Engine.__init__.__defaults__', (self.service,)), patch('ez.engine.executable', return_value='notebooklm'):
            code, _ = self.cli('verify', str(self.folder), '--claim', 'qa1-1', '--judgement', 'unsupported')
        self.assertEqual(code, 0)
        answer = read_json(self.folder / 'answer.json')
        self.assertEqual((answer['claims'], answer['withheld_claims'][0]['reason']), ([], 'human_rejected'))

    def test_manual_review_returns_the_passage_and_pdf_in_the_compact_answer(self):
        self.assertEqual(self.run_engine()[0], 0)
        code, sample = self.cli('verify', str(self.folder))
        self.assertEqual((code, sample['kind']), (0, 'verify_sample'))
        code, full = self.cli('verify', str(self.folder), '--full')
        self.assertEqual(code, 0)
        claim = sample['claims'][0]
        self.assertEqual(claim['references'], full['claims'][0]['references'][:1])
        self.assertEqual(claim['omitted_passages'], claim['passages'] - 1)
        self.assertEqual(claim['references'][0]['source']['pdf_path'], str(self.folder / 'source.pdf'))
        self.assertTrue(claim['references'][0]['cited_text'])
        self.assertNotIn('human_checks', Store(self.folder).state())
        self.assertEqual(sum(a[1] == 'ask' for a in self.service.calls), 1)

    def test_a_review_switches_the_run_to_verified_delivery(self):
        self.run_engine()
        review = test_engine.EngineTests.review(self)
        review['claims'][0]['text'] = 'La fuente describe un resultado experimental concreto.'
        code, _ = self.run_engine(review)
        self.assertEqual(code, 0)
        report = read_json(self.folder / 'answer.json')
        self.assertEqual((report.get('delivery'), report['support_protocol']), (None, 'ez-verdict-v5-grounded'))
        self.assertEqual(sum('Evalúa si las fuentes' in a[-2] for a in self.service.calls if a[1] == 'ask'), 1)
        # A later continue keeps the reviewed answer instead of returning to direct delivery.
        self.assertEqual(self.run_engine()[0], 0)
        self.assertEqual(read_json(self.folder / 'answer.json')['support_protocol'], 'ez-verdict-v5-grounded')

    def test_continue_verify_builds_the_review_from_the_direct_answer(self):
        self.run_engine()
        with patch('ez.engine.Engine.__init__.__defaults__', (self.service,)), patch('ez.engine.executable', return_value='notebooklm'):
            code, state = self.cli('continue', str(self.folder), '--verify')
        self.assertEqual(code, 0)
        report = read_json(self.folder / 'answer.json')
        self.assertEqual((report['support_protocol'], [c['id'] for c in report['claims']]), ('ez-verdict-v5-grounded', ['qa1-1']))
        self.assertEqual(read_json(self.folder / 'direct' / 'answer.json')['delivery'], 'direct')
        self.assertTrue((self.folder / 'direct' / 'report.md').exists())
        with patch('ez.engine.Engine.__init__.__defaults__', (self.service,)), patch('ez.engine.executable', return_value='notebooklm'):
            self.assertEqual(self.cli('continue', str(self.folder), '--verify', 'nada')[0], 4)
        # The verified answer stays; a later continue does not fall back to direct delivery.
        self.assertEqual(self.run_engine()[0], 0)
        self.assertEqual(read_json(self.folder / 'answer.json')['support_protocol'], 'ez-verdict-v5-grounded')


class SpeedTests(unittest.TestCase):
    setUp = test_engine.EngineTests.setUp

    def processing(self, polls):
        state = {'lists': 0}
        def run(args, **kwargs):
            result = self.service(args, **kwargs)
            if args[1:3] == ['source', 'list'] and self.service.sources:
                state['lists'] += 1
                value = json.loads(result.stdout)
                if state['lists'] <= polls:
                    value['sources'] = [dict(s, status='processing') for s in value['sources']]
                return Result(0, json.dumps(value), '', None)
            return result
        return run

    def test_ez_waits_for_processing_inside_the_same_call(self):
        with lock(self.folder), patch('ez.engine.executable', return_value='notebooklm'), \
                patch('ez.engine.time.sleep') as sleep:
            self.assertEqual(Engine(self.folder, runner=self.processing(2)).execute(), 2)
        self.assertEqual(sleep.call_count, 2)
        self.assertEqual(read_json(self.folder / 'run-state.json')['phase'], 'audit')

    def test_processing_beyond_the_wait_still_pauses(self):
        with lock(self.folder), patch('ez.engine.executable', return_value='notebooklm'), \
                patch('ez.engine.READINESS_WAIT_SECONDS', 0):
            self.assertEqual(Engine(self.folder, runner=self.processing(99)).execute(), 3)
        self.assertEqual(read_json(self.folder / 'run-state.json')['legacy_signals'], ['waiting_on_processing'])

    def test_downloads_run_in_parallel_and_are_journaled_in_order(self):
        import threading
        from ez.state import Store as S
        with lock(self.folder):
            store = S(self.folder); state = store.state()
            sources = read_json(self.folder / 'sources.json')
            sources += [{'source_id': 'p%d' % i, 'title': 'Pendiente %d' % i, 'acquisition_status': 'pending', 'screening': 'include',
                         'validation_status': 'unknown', 'identity_status': 'unknown', 'notebook_status': 'pending'} for i in range(4)]
            state['sources_hash'] = digest(sources)
            store.commit(state, {'sources.json': sources})
        barrier = threading.Barrier(4, timeout=5)
        def run(args, **kwargs):
            if args[1:3] == ['-m', 'ez.acquisition']:
                barrier.wait()  # Fails unless the four downloads are in flight together.
                return Result(1, '', '', 'routes_exhausted')
            return self.service(args, **kwargs)
        with lock(self.folder), patch('ez.engine.executable', return_value='notebooklm'):
            Engine(self.folder, runner=run).execute()
        sources = {s['source_id']: s for s in read_json(self.folder / 'sources.json')}
        self.assertEqual({sources['p%d' % i]['failure_code'] for i in range(4)}, {'routes_exhausted'})


class StuckProcessingTests(unittest.TestCase):
    setUp = test_engine.EngineTests.setUp
    add_source = test_phase1.Phase1Tests.add_source

    def test_a_pdf_stuck_in_processing_leaves_the_corpus_and_returns_when_ready(self):
        for i in range(2, 6):
            self.add_source('s%d' % i)
        state = {'stuck': True}
        def run(args, **kwargs):
            result = self.service(args, **kwargs)
            if args[1:3] == ['source', 'list'] and state['stuck']:
                value = json.loads(result.stdout)
                value['sources'] = [dict(x, status='processing' if x['id'] == 'remote2' else x['status']) for x in value['sources']]
                return Result(0, json.dumps(value), '', None)
            return result
        with lock(self.folder), patch('ez.engine.executable', return_value='notebooklm'), \
                patch('ez.engine.READINESS_WAIT_SECONDS', 0):
            self.assertEqual(Engine(self.folder, runner=run).execute(), 2)
        first = read_json(self.folder / 'run-state.json')
        stuck = [s for s in read_json(self.folder / 'sources.json') if s['notebook_status'] == 'processing_stuck']
        self.assertEqual(len(stuck), 1)
        self.assertIn('processing_stuck', [e['reason'] for e in first['corpus_exclusions']])
        state['stuck'] = False
        with lock(self.folder), patch('ez.engine.executable', return_value='notebooklm'), patch('ez.engine.time.sleep') as sleep:
            self.assertEqual(Engine(self.folder, runner=run).execute(), 2)
        self.assertEqual(sleep.call_count, 0)
        second = read_json(self.folder / 'run-state.json')
        self.assertNotEqual(first['corpus_hash'], second['corpus_hash'])
        self.assertEqual(second['corpus_exclusions'], [])


class DirectQualityTests(unittest.TestCase):
    def test_repeated_sentences_merge_and_the_report_leads_with_key_claims(self):
        from ez.audit import merge_repeated
        from ez.deliver import key_claims
        ref = lambda source, text: {'source_id': source, 'cited_text': text}
        merged = merge_repeated([
            {'id': 'a1', 'text': 'La respuesta observada aumentó en adultos.', 'scope_ids': ['sq1'], 'question_id': 'qa1',
             'citation_numbers': [1], 'references': [ref('r1', 'p1')]},
            # H2: retain the positive exact-duplicate test; near matches no longer merge.
            {'id': 'b1', 'text': 'La respuesta observada aumentó en adultos.', 'scope_ids': ['sq2'], 'question_id': 'qa2',
             'citation_numbers': [3], 'references': [ref('r2', 'p2')]},
            {'id': 'b2', 'text': 'Otra cosa distinta sobre la pared celular.', 'scope_ids': ['sq2'], 'question_id': 'qa2',
             'citation_numbers': [4], 'references': [ref('r3', 'p3')]}])
        self.assertEqual([c['id'] for c in merged], ['a1', 'b2'])
        self.assertEqual((merged[0]['scope_ids'], len(merged[0]['references'])), (['sq1', 'sq2'], 2))
        self.assertEqual([c['id'] for c in key_claims({'claims': merged}, 1)], ['a1'])

    def test_trailing_uncited_clauses_and_contained_sentences(self):
        from ez.audit import cited_clauses, merge_repeated
        self.assertEqual(cited_clauses('En C. glutamicum emb es esencial [5]; no hay datos proteómicos globales.'),
                         ('En C. glutamicum emb es esencial [5].', 'no hay datos proteómicos globales.'))
        self.assertEqual(cited_clauses('A ocurre; B también ocurre [2].'), ('A ocurre; B también ocurre [2].', None))
        ref = lambda source: [{'source_id': source, 'cited_text': source}]
        short = {'id': 'a', 'text': 'El etambutol inhibe EmbC.', 'scope_ids': ['sq1'], 'question_id': 'qa1', 'citation_numbers': [1],
                 'references': ref('r1')}
        longer = dict(short, id='b', text='El etambutol inhibe EmbC en Corynebacterium glutamicum ATCC 13032.', question_id='qa2')
        negated = dict(short, id='c', text='El etambutol no inhibe EmbC.', question_id='qa3')
        other_source = dict(short, id='d', text='El etambutol inhibe EmbC en Mycobacterium smegmatis mc2 155.', references=ref('r9'))
        merged = merge_repeated([short, longer, negated, other_source])
        # H2: a longer sentence introduces a population/condition and is not equivalent.
        self.assertEqual([c['id'] for c in merged], ['a', 'b', 'c', 'd'])
        self.assertEqual(merged[0]['text'], short['text'])
        self.assertNotIn('merged_from', merged[0])

    def test_scopes_with_many_claims_keep_the_rest_in_an_annex(self):
        from ez.deliver import report_markdown
        claims = [{'id': 'qa1-%d' % i, 'text': 'Afirmación %d del corpus.' % i, 'scope_ids': ['sq1'],
                   'references': [{'source_id': 'r%d' % (i % 3), 'cited_text': 'p', 'role': 'qa'}]} for i in range(14)]
        text = report_markdown({'answer': {'status': 'complete'}, 'claims': claims, 'contract_hash': 'c', 'corpus_hash': 'k',
                                'delivery': 'direct'}, {'question': {'original': 'P'}, 'scope': [{'id': 'sq1', 'question': 'P'}]},
                               {'run_id': 'r'})
        self.assertIn('Otras 4 afirmaciones de esta subpregunta están en el anexo.', text)
        self.assertIn('## Anexo: resto de las afirmaciones', text)
        self.assertEqual(sum(text.count('`[EZ:qa1-%d]`' % i) > 0 for i in range(14)), 14)

    def test_a_long_report_opens_with_the_key_claims_after_its_header(self):
        from ez.deliver import report_markdown
        claims = [{'id': 'qa1-%d' % i, 'text': 'Afirmación %d del corpus.' % i, 'scope_ids': ['sq1'],
                   'references': [{'source_id': 'r%d' % (i % 3), 'cited_text': 'p', 'role': 'qa'}]} for i in range(9)]
        text = report_markdown({'answer': {'status': 'complete'}, 'claims': claims, 'contract_hash': 'c', 'corpus_hash': 'k',
                                'delivery': 'direct'}, {'question': {'original': 'P'}, 'scope': [{'id': 'sq1', 'question': 'P'}]},
                               {'run_id': 'r'})
        headings = [line for line in text.splitlines() if line.startswith('## ')]
        self.assertEqual(headings[:2], ['## Lo central', '## Respuesta por subpregunta'])


class SentenceTests(unittest.TestCase):
    def test_species_abbreviations_and_trailing_markers_stay_in_their_sentence(self):
        from ez.audit import plain, sentences
        text = ('* **Blanco:** en *C. glutamicum* el etambutol inhibe EmbC (Radmacher et al. 2005) [1, 2]. '
                'Se observó hinchazón polar. [3]\n1. Ver Fig. 2 para M. tuberculosis [4].')
        self.assertEqual([plain(s) for s in sentences(text)],
                         ['Blanco: en C. glutamicum el etambutol inhibe EmbC (Radmacher et al. 2005).',
                          'Se observó hinchazón polar.', 'Ver Fig. 2 para M. tuberculosis.'])

    ANSWER = ('Las condiciones se detallan por estudio:\n\n---\n\n'
              '### 1. Ensayo en adultos (García et al., 2021)\n'
              '* **Dosis:** 16 h de ayuno diario [1].\n'
              '* **Resultado observado:**\n'
              '  * **Insulina:** bajó \\\\(12\\text{ }\\%\\\\) a las \\\\(8\\text{ }\\mu\\text{M}\\\\) [2].\n'
              '### 2. Kim y Lee (2020)\n'
              '**Condición 1: ayuno con ejercicio**\n'
              '* **Dosis:** 16 h de ayuno diario [3].\n'
              'Ningún estudio midió adolescentes [4].')

    def test_list_items_keep_the_headings_and_labels_they_sit_under(self):
        # A bullet like «Dose: 16 h» says nothing alone; in a live run 63% of the claims were such bullets.
        from ez.audit import plain, statements
        found = [(plain(s), c) for s, c in statements(self.ANSWER)]
        self.assertEqual(found, [
            # H3: a plain label ending in ':' is structural just like a bold label.
            ('Dosis: 16 h de ayuno diario.', 'Ensayo en adultos (García et al., 2021)'),
            ('Insulina: bajó 12 % a las 8 µM.', 'Ensayo en adultos (García et al., 2021) › Resultado observado'),
            ('Dosis: 16 h de ayuno diario.', 'Kim y Lee (2020) › Condición 1: ayuno con ejercicio'),
            ('Ningún estudio midió adolescentes.', 'Kim y Lee (2020) › Condición 1: ayuno con ejercicio')])

    def test_inline_latex_becomes_plain_text(self):
        from ez.audit import plain
        self.assertEqual(plain('A \\\\(30\\text{ }^\\circ\\text{C}\\\\), \\\\(\\text{OD}_{600} \\approx 10\\\\) y '
                               '\\\\(10^{6}\\\\) células con \\\\(\\Sigma\\text{FIC} \\leq 0.5\\\\) [1].'),
                         # Numeric sub- and superscripts keep their typography (charges such as Fe³⁺ need it).
                         'A 30 °C, OD₆₀₀ ≈ 10 y 10⁶ células con ΣFIC ≤ 0.5.')

    def test_the_same_bullet_under_two_studies_stays_two_claims(self):
        from ez.audit import merge_repeated
        from ez.presenter import stated
        ref = lambda source: [{'source_id': source, 'cited_text': source}]
        first = {'id': 'a', 'text': 'Dosis: 16 h de ayuno diario.', 'context': 'Ensayo en adultos (García et al., 2021)',
                 'scope_ids': ['sq1'], 'question_id': 'qa1', 'citation_numbers': [1], 'references': ref('r1')}
        second = dict(first, id='b', context='Kim y Lee (2020)', references=ref('r2'))
        self.assertEqual([c['id'] for c in merge_repeated([first, second])], ['a', 'b'])
        self.assertEqual(stated(first), 'Ensayo en adultos (García et al., 2021) — Dosis: 16 h de ayuno diario.')


if __name__ == '__main__':
    unittest.main()



class AQuestionIsAskedOverTheSourcesItNamesTests(unittest.TestCase):
    """Saying «about this work only» in the prose does not hold: asked over the whole notebook, 25 of the 34
    misplaced citations of the extraction pilot came from another work by the same author (2026-12-24)."""

    def test_a_question_without_sources_is_asked_over_every_ready_source(self):
        from ez.engine import scoped_sources
        self.assertEqual(scoped_sources({'id': 'qa1'}, ['a', 'b']), ['a', 'b'])
        self.assertEqual(scoped_sources({'id': 'qa1', 'sources': []}, ['a', 'b']), ['a', 'b'])

    def test_a_question_that_names_its_sources_is_asked_over_those_only(self):
        from ez.engine import scoped_sources
        self.assertEqual(scoped_sources({'id': 'qa1', 'sources': ['b']}, ['a', 'b', 'c']), ['b'])
        self.assertEqual(scoped_sources({'id': 'qa1', 'sources': ['b', 'c']}, ['a', 'b', 'c']), ['b', 'c'])

    def test_naming_a_source_that_is_not_ready_asks_nothing_instead_of_asking_about_others(self):
        from ez.contracts import ContractError
        from ez.engine import scoped_sources
        with self.assertRaises(ContractError):
            scoped_sources({'id': 'qa1', 'sources': ['d']}, ['a', 'b'])

    def test_the_extraction_scopes_its_questions_to_the_source_it_extracts(self):
        from ez.contracts import draft, validate
        contract = draft('Extracción por fuente: (Kim, 2020)', {'project': 'p', 'follow_up': True})
        contract['plan'].update(status='ready', delivery='direct', discovery_mode='reuse_only', queries=[],
                                notebook_questions=[{'id': 'objetivo', 'scope_ids': ['sq1'], 'sources': ['c80d202a'],
                                                     'text': 'Sobre «(Kim, 2020)» solamente: ¿cuál es el objetivo?'}],
                                stop_rule='Una sola fuente')
        validate(contract, 'research-contract')
