"""Recall beyond keywords (citation expansion) and when a follow-up question needs new sources."""
import argparse
from pathlib import Path
import unittest
from unittest.mock import patch

from ez import cli
from ez.contracts import ContractError

from ez.cli import sufficiency
from ez.citations import expand, text_of
from ez.engine import Engine
from ez.state import Store, atomic_json, lock, read_json
import test_screening


class FakeResponse:
    def __init__(self, value, status=200):
        self.value, self.status_code = value, status

    def json(self):
        return self.value


class FakeSession:
    def __init__(self, routes):
        self.routes, self.urls = routes, []

    def get(self, url, timeout=None):
        self.urls.append(url)
        for fragment, value in self.routes.items():
            if fragment in url:
                return FakeResponse(value) if value is not None else FakeResponse({}, 503)
        return FakeResponse({}, 404)


class CitationModuleTests(unittest.TestCase):
    def test_references_and_citations_come_from_europepmc_and_openalex(self):
        session = FakeSession({
            'MED/111/references': {'referenceList': {'reference': [{'id': '222', 'source': 'MED', 'title': 'Cited work.', 'pubYear': '2001'}]}},
            'MED/111/citations': {'citationList': {'citation': [{'id': '333', 'source': 'MED', 'title': 'Citing work', 'pubYear': '2020'}]}},
            'works/doi:10.1/seed': {'id': 'https://openalex.org/W1', 'referenced_works': ['https://openalex.org/W2']},
            'openalex_id:W2': {'results': [{'id': 'W2', 'doi': 'https://doi.org/10.1/ref', 'title': 'Referenced by DOI',
                                            'publication_year': 1999, 'ids': {'pmid': 'https://pubmed.ncbi.nlm.nih.gov/444'},
                                            'abstract_inverted_index': {'world': [1], 'Hello': [0]}}]},
            'cites:W1': None,
        })
        records, failures = expand([{'source_id': 's1', 'pmid': '111', 'doi': '10.1/seed'}], session)
        self.assertEqual([(r['title'], r['links'][0]['relation']) for r in records],
                         [('Cited work', 'cited_by_seed'), ('Citing work', 'cites_seed'), ('Referenced by DOI', 'cited_by_seed')])
        self.assertEqual((records[2]['doi'], records[2]['pmid'], records[2]['abstract']), ('10.1/ref', '444', 'Hello world'))
        self.assertEqual(failures, 1)

    def test_abstracts_are_rebuilt_in_word_order(self):
        self.assertEqual(text_of({'b': [1], 'a': [0, 2]}), 'a b a')


class CitationExpansionTests(test_screening.ScreeningTests):
    # The inherited screening tests assume a plan without expansion.
    test_candidates_wait_for_screening_and_only_included_ones_are_acquired = None
    test_screening_respects_the_source_limit_and_the_current_candidates = None
    test_check_validates_screening_without_writing = None

    def setUp(self):
        super().setUp()
        self.service.discovery_records = [{'title': 'Relevant work', 'doi': '10.1/rel', 'pmid': '1'},
                                          {'title': 'Off topic work', 'doi': '10.1/off'}]
        self.expansion = {'records': [
            {'title': 'Ethambutol query effect on cell wall', 'doi': '10.9/topic', 'links': [{'seed': 'x', 'relation': 'cites_seed'}]},
            {'title': 'Unrelated cooking paper', 'doi': '10.9/far', 'links': [{'seed': 'x', 'relation': 'cites_seed'}]},
            {'title': 'Relevant work', 'doi': '10.1/rel', 'links': [{'seed': 'x', 'relation': 'cites_seed'}]},
        ], 'failures': 0}
        with lock(self.folder):
            store = Store(self.folder); state = store.state()
            from ez.contracts import digest
            contract = read_json(self.folder / 'research-contract.json')
            contract['plan']['citation_expansion'] = True
            contract['plan']['queries'][0]['text'] = 'ethambutol cell wall'
            state['contract_hash'] = digest(contract)
            store.commit(state, {'research-contract.json': contract})

    def runner(self, args, **kwargs):
        if args[1:3] == ['-m', 'ez.citations']:
            self.citation_calls = getattr(self, 'citation_calls', 0) + 1
            self.seeds = read_json(args[args.index('--input') + 1])
            if self.expansion is None:
                from ez.process import Result
                return Result(3, '', 'down', 'provider_error')
            atomic_json(args[args.index('--output') + 1], self.expansion)
            from ez.process import Result
            return Result(0, '', '', None)
        return super().runner(args, **kwargs)

    def test_included_sources_seed_a_second_screening_round_once(self):
        self.execute()
        code, engine = self.execute(self.decisions([('Relevant work', 'include'), ('Off topic work', 'exclude')]))
        self.assertEqual((code, engine.state['legacy_signals']), (2, ['NEEDS_SCREENING']))
        self.assertIn('Segunda ronda', engine.state['next_action'])
        self.assertIn('10.1/rel', [s['doi'] for s in self.seeds])
        self.assertNotIn('10.1/off', [s['doi'] for s in self.seeds])
        request = read_json(self.folder / 'screening-request.json')
        self.assertEqual([(c['title'], c['linked_to_included']) for c in request['candidates']],
                         [('Ethambutol query effect on cell wall', 1)])
        self.assertNotIn('included', request)
        self.assertEqual(engine.state['citation_expansion']['added'], 1)
        self.assertEqual(self.acquired, [])
        code, engine = self.execute(self.decisions([('Ethambutol query effect on cell wall', 'include')]))
        self.assertNotEqual(engine.state['legacy_signals'], ['NEEDS_SCREENING'])
        self.assertEqual(self.citation_calls, 1)

    def test_what_the_included_works_cite_goes_first_and_is_key_whoever_screened_noticed_or_not(self):
        titles = ['Relevant work', 'Second work', 'Third work', 'The work everyone cites']
        self.service.discovery_records = [{'title': title, 'doi': f'10.1/{n}'} for n, title in enumerate(titles)]
        self.execute()
        request = read_json(self.folder / 'screening-request.json')
        names = [c['source_id'] for c in request['candidates']]

        def cites(*seeds):
            return [{'seed': seed, 'relation': 'cited_by_seed'} for seed in seeds]
        self.expansion = {'failures': 0, 'records': [
            {'title': 'The work everyone cites', 'doi': '10.1/3', 'links': cites(*names[:2])},
            {'title': 'The work everyone cites', 'doi': '10.1/3', 'links': cites(names[2])},
            {'title': 'Cell wall', 'doi': '10.9/old', 'links': cites(*names[:3])},
            *({'title': f'Ethambutol query effect on cell wall number {n}', 'doi': f'10.9/{n}', 'abstract': 'ethambutol cell wall query effect',
               'links': [{'seed': names[0], 'relation': 'cites_seed'}, {'seed': names[1], 'relation': 'cites_seed'}, {'seed': names[2], 'relation': 'cites_seed'}]}
              for n in range(45))]}
        self.execute(self.decisions([(title, 'include') for title in titles]))
        request = read_json(self.folder / 'screening-request.json')
        first = request['candidates'][0]
        self.assertEqual((first['title'], first['cited_by_included'], len(request['candidates'])), ('Cell wall', 3, 40))
        self.assertNotIn('cited_by_included', request['candidates'][1])
        self.execute(self.decisions([('Cell wall', 'include')] + [(c['title'], 'exclude') for c in request['candidates'][1:]]))
        key = {s['title']: s['key_reason'] for s in read_json(self.folder / 'sources.json') if s.get('key')}
        self.assertEqual(key, {'The work everyone cites': 'lo citan 3 de 4 de los que entraron', 'Cell wall': 'lo citan 3 de 4 de los que entraron'})

    def test_with_no_room_left_the_second_round_can_take_the_place_of_a_weak_one(self):
        self.execute()
        with patch.object(Engine, 'max_sources', return_value=2):
            code, engine = self.execute(self.decisions([('Relevant work', 'include'), ('Off topic work', 'exclude')]))
            self.assertIn('Quedan 0 lugares de 2', engine.state['next_action'])
            request = read_json(self.folder / 'screening-request.json')
            self.assertIn('Relevant work', [row['title'] for row in request['included']])
            better, weak = request['candidates'][0]['source_id'], next(row['source_id'] for row in request['included'] if row['title'] == 'Relevant work')
            chosen = argparse.Namespace(include=[f'{better}: answers better'], exclude=[f'{weak}: leaves its place'], uncertain=None, exclude_rest=None, key=[better])
            self.execute(read_json(cli.screen_document(self.folder, chosen)))
            with self.assertRaisesRegex(ContractError, 'no es un candidato'):
                cli.screen_document(self.folder, argparse.Namespace(include=[f'{weak}: again'], exclude=None, uncertain=None, exclude_rest=None, key=None))
        chosen = [s['title'] for s in read_json(self.folder / 'sources.json') if s.get('screening') == 'include']
        self.assertIn('Ethambutol query effect on cell wall', chosen)
        self.assertNotIn('Relevant work', chosen)

    def test_a_failed_expansion_does_not_stop_the_research(self):
        self.expansion = None
        self.execute()
        code, engine = self.execute(self.decisions([('Relevant work', 'include'), ('Off topic work', 'exclude')]))
        self.assertEqual(engine.state['citation_expansion']['status'], 'failed')
        self.assertNotEqual(engine.state['legacy_signals'], ['NEEDS_SCREENING'])


class SufficiencyTests(unittest.TestCase):
    def test_a_follow_up_is_sufficient_only_with_claims_and_no_stated_gap(self):
        self.assertEqual(sufficiency({'claims': []}), 'insufficient')
        claim = {'claims': [{'id': 'ask1-1'}]}
        self.assertEqual(sufficiency(claim), 'sufficient')
        self.assertEqual(sufficiency(dict(claim, uncited_statements=[{'text': 'Las fuentes no mencionan la estructura.'}])), 'partial')


if __name__ == '__main__':
    unittest.main()


class FullTextRecallTests(unittest.TestCase):
    """ez recall searches the project's PDFs page by page, so methods and references need no NotebookLM query."""
    PAGES = ['Results. Cells grown in CGXII medium with 10 mg/L of the drug showed a lower growth rate.',
             'Discussion of the envelope.\nReferences\nGarcia E, Lopez A (2019) Earlier work on growth. J Bact 1:1-2.']

    def recall(self, question):
        import tempfile
        from pathlib import Path
        from unittest.mock import patch
        from ez.vault import recall
        source = {'source_id': 's1', 'content_sha256': 'ab' * 32, 'title': 'Growth under the drug',
                  'authors': ['Kim J', 'Lee S'], 'year': 2020, 'pdf_path': 'x.pdf'}
        with tempfile.TemporaryDirectory() as temp, patch('ez.library.project_sources', return_value=[source]), \
                patch('ez.vault.page_cache', return_value=self.PAGES):
            return recall(Path(temp) / 'runs', 'p', question)

    def test_literal_passages_carry_page_marker_citation_and_reference_flag(self):
        result = self.recall('CGXII medium growth rate drug concentration')
        best = result['pdf_passages'][0]
        self.assertEqual((best['marker'], best['page'], best['in_references']), ('[EZ:pdf-' + 'ab' * 6 + '-p1]', 1, False))
        self.assertEqual(best['source']['citation'], 'Kim y Lee, 2020')
        self.assertGreaterEqual(result['pdf_coverage'], 0.6)
        cited = self.recall('Garcia 2019 earlier work')['pdf_passages'][0]
        self.assertEqual((cited['page'], cited['in_references']), (2, True))

    def test_a_named_work_outside_the_corpus_is_never_answered(self):
        # In a live run (2026-10-11) «Smith 2019» looked answered by claims from other works.
        absent = self.recall('What did Garcia 2019 find about growth rate in CGXII medium with the drug?')
        # H6: a surname/year heuristic cannot prove absence of a bibliographic work.
        self.assertEqual(absent['named_works_absent'], [])
        self.assertEqual(absent['named_works_unresolved'], ['Garcia 2019'])
        self.assertNotEqual(absent['evidence'], 'sufficient')
        self.assertEqual(self.recall('Kim et al., 2020 growth rate in CGXII medium')['named_works_absent'], [])
        self.assertEqual(self.recall('growth in 10.1128/other.2019. and CGXII medium')['named_works_absent'],
                         ['10.1128/other.2019'])

    def test_reference_lists_do_not_count_towards_answering(self):
        result = self.recall('Garcia 2019 earlier work')
        self.assertTrue(result['pdf_passages'][0]['in_references'])
        self.assertLess(result['pdf_coverage'], 0.6)

    def test_low_overlap_does_not_identify_the_language_of_the_pdfs(self):
        # H7: the lexical observation survives; the unsupported language diagnosis does not.
        result = self.recall('¿Qué tasa de crecimiento se midió en el medio CGXII con la droga?')
        self.assertTrue(result['low_lexical_overlap'])
        self.assertIsNone(result['query_language_mismatch'])
        self.assertFalse(self.recall('tasa de crecimiento CGXII medium growth rate drug')['low_lexical_overlap'])

    def test_recall_next_action_puts_an_absent_named_work_first(self):
        import tempfile
        from contextlib import redirect_stdout
        from io import StringIO
        import json
        from unittest.mock import patch
        from ez.cli import main
        result = {'claims_in_project': 1, 'hits': [{'text': 'x'}], 'coverage': 0.9, 'evidence': 'partial', 'missing_words': [],
                  'pdf_passages': [], 'pdf_coverage': 0.0, 'pdfs_searched': 1, 'named_works_absent': ['Smith 2019'],
                  'query_language_mismatch': None, 'low_lexical_overlap': True}
        output = StringIO()
        with tempfile.TemporaryDirectory() as temp, patch('ez.vault.recall', return_value=result), \
                patch('ez.workspace.project_names', return_value={'p'}), patch('ez.cli.load_environment'), \
                redirect_stdout(output):
            main(['recall', 'Smith 2019', '--project', 'p', '--root', temp, '--json'])
        hint = json.loads(output.getvalue())['next_action']
        self.assertIn('Smith 2019 no está entre las fuentes', hint)
        self.assertIn('idioma del artículo', hint)

    def test_recall_finds_its_project_in_the_forms_agents_write(self):
        # A live agent wrote «ez recall <run> "<q>"» and «ez recall <project> "<q>"», and a missing --project searched an
        # empty «general» project (2026-10-11).
        import tempfile
        from pathlib import Path
        from types import SimpleNamespace
        from unittest.mock import patch
        from ez.cli import recall_project
        from ez.contracts import ContractError
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / 'runs'
            (root / 'ez-0123456789abcdef').mkdir(parents=True)
            (root / 'ez-0123456789abcdef' / 'research-contract.json').write_text(
                '{"context": {"project": "ayuno"}}', encoding='utf-8')
            form = lambda *words, project=None: recall_project(root, SimpleNamespace(question=list(words), project=project))
            with patch('ez.workspace.project_names', return_value={'ayuno', 'sueno'}):
                # H14: never consume a word of the question as a project name.
                with self.assertRaisesRegex(ContractError, 'Proyectos: ayuno, sueno'):
                    form('ayuno', 'insulin fasting')
                self.assertEqual(form('insulin fasting', project='ayuno'), ('ayuno', 'insulin fasting'))
                self.assertEqual(form('ez-0123456789abcdef', 'insulin fasting'), ('ayuno', 'insulin fasting'))
                self.assertEqual(form('ayuno intermitente', project='ayuno'), ('ayuno', 'ayuno intermitente'))
                with self.assertRaisesRegex(ContractError, 'Proyectos: ayuno, sueno'):
                    form('insulin fasting')
                with self.assertRaisesRegex(ContractError, 'No hay un proyecto «otro»'):
                    form('insulin', project='otro')
            with patch('ez.workspace.project_names', return_value={'ayuno'}):
                self.assertEqual(form('insulin fasting'), ('ayuno', 'insulin fasting'))

    def test_recall_answers_are_summarized_unless_full_is_asked(self):
        # Every passage carried its whole source record: a recall weighed 31 to 39 KB in a live project (2026-10-11).
        from ez.cli import compact
        source = {'title': 'Un título', 'citation': 'Kim y Lee, 2020', 'authors': ['Kim J'] * 40, 'pdf_path': 'x' * 200}
        hit = {'marker': '[EZ:r/qa1-1]', 'citation': '(Kim y Lee, 2020)', 'text': 'Afirmación.', 'path': 'y' * 200,
               'question': 'q' * 300, 'score': 3.2, 'passages': [{'text': 'pasaje ' * 100, 'page': 2, 'source': source}] * 3}
        chunk = {'marker': '[EZ:pdf-ab-p1]', 'page': 1, 'in_references': False, 'score': 2.0, 'text': 'literal', 'source': source}
        value = compact({'kind': 'recall', 'hits': [hit], 'pdf_passages': [chunk] * 6, 'evidence': 'partial'})
        shown = value['hits'][0]
        self.assertEqual((shown['marker'], shown['text'], shown['passages'], shown['passage']['page']),
                         ('[EZ:r/qa1-1]', 'Afirmación.', 3, 2))
        # A 250-character clip could not be quoted literally, so the operator read the 73.5 KB of --full whole
        # (2026-12-19). What fits in the budget now comes whole, and small PDF passages are no longer cut to four.
        self.assertEqual(shown['passage']['text'], 'pasaje ' * 100)
        self.assertFalse(shown['passage']['truncated'])
        self.assertEqual(shown['passage']['omitted_characters'], 0)
        self.assertNotIn('path', shown)
        self.assertEqual(len(value['pdf_passages']), 6)
        self.assertEqual(value['omitted_pdf_passages'], 0)
        self.assertEqual(value['pdf_passages'][0]['citation'], 'Kim y Lee, 2020')
        self.assertNotIn('source', value['pdf_passages'][0])
        self.assertIn('--full', value['detail'])

    def test_the_passages_shown_stay_inside_their_budget_and_say_what_they_cut(self):
        from ez.cli import compact, PASSAGE_BUDGET
        source = {'title': 'Un título', 'citation': 'Kim y Lee, 2020'}
        long_passage = {'text': 'palabra ' * 2000, 'page': 2, 'source': source}
        hits = [{'marker': f'[EZ:r/qa1-{n}]', 'citation': '(Kim y Lee, 2020)', 'text': 'Afirmación.',
                 'question': 'q', 'passages': [long_passage]} for n in range(8)]
        chunk = {'marker': '[EZ:pdf-ab-p1]', 'page': 1, 'in_references': False, 'text': 'x' * 4000, 'source': source}
        value = compact({'kind': 'recall', 'hits': hits, 'pdf_passages': [chunk] * 6, 'evidence': 'partial'})
        shown = sum(len(h['passage']['text']) for h in value['hits'])
        shown += sum(len(p['text']) for p in value['pdf_passages'])
        self.assertLessEqual(shown, PASSAGE_BUDGET + 1000)
        self.assertEqual(len(value['pdf_passages']), 4)
        self.assertEqual(value['omitted_pdf_passages'], 2)
        for hit in value['hits']:
            self.assertTrue(hit['passage']['truncated'])
            self.assertGreater(hit['passage']['omitted_characters'], 0)
            self.assertEqual(hit['passage']['omitted_characters'] + len(hit['passage']['text'].removesuffix(' …')),
                             len(long_passage['text']))

    def test_draft_check_accepts_only_existing_pdf_pages(self):
        from ez.deliver import check_draft
        exists = lambda sha12, page: sha12 == 'ab' * 6 and page <= 2
        text = 'Cells in CGXII grew more slowly with the drug [EZ:pdf-' + 'ab' * 6 + '-p1]. Other claim [EZ:pdf-' + 'ab' * 6 + '-p9].'
        result = check_draft({'claims': []}, text, pdf_page=exists)
        self.assertEqual(result['unknown_markers'], ['pdf-' + 'ab' * 6 + '-p9'])
        self.assertIn('pdf-' + 'ab' * 6 + '-p1', result['claims_used'])


class TheQuestionIsNotTranslatedForTheVerdictTests(unittest.TestCase):
    """Translating the question for `recall` was built, measured twice against the bank's version 3 and removed:
    0,750 of accuracy against 0,812, one question fixed and three broken, and the three errors that cost a search
    were the same with and without it. `ez pdf --terms` keeps them, where they doubled the pages found."""
    PAGES = ['Results. Ethambutol inhibited the arabinosyltransferase EmbC and lowered the growth rate.']

    def recall(self, question):
        import tempfile
        from ez.vault import recall
        source = {'source_id': 's1', 'content_sha256': 'ab' * 32, 'title': 'Growth under ethambutol',
                  'authors': ['Kim J'], 'year': 2020, 'pdf_path': 'x.pdf'}
        with tempfile.TemporaryDirectory() as temp, patch('ez.library.project_sources', return_value=[source]), \
                patch('ez.vault.page_cache', return_value=self.PAGES):
            return recall(Path(temp) / 'runs', 'p', question)

    def test_recall_takes_no_terms_and_says_what_it_measured_coverage_over(self):
        from inspect import signature
        from ez.vault import recall
        self.assertNotIn('terms', signature(recall).parameters)
        answer = self.recall('¿El etambutol inhibe la arabinosiltransferasa?')
        self.assertEqual(answer['coverage_over'], 'question')
        self.assertNotIn('terms_supplied', answer)

    def test_a_question_in_the_other_language_is_still_not_an_absence_and_the_hint_sends_it_to_the_reader(self):
        from argparse import Namespace
        from contextlib import redirect_stdout
        from io import StringIO
        import json
        import tempfile
        output = StringIO()
        with tempfile.TemporaryDirectory() as temp, patch('ez.cli.recall_project', return_value=('p', 'q')), \
                patch('ez.vault.recall', return_value=dict(self.recall('¿El etambutol?'), low_lexical_overlap=True)), \
                redirect_stdout(output):
            cli.recall_command(Path(temp), Namespace(project='p', question=['q'], limit=8, json=True, full=True))
        hint = json.loads(output.getvalue())['next_action']
        self.assertIn('otro idioma', hint)
        self.assertIn('ez pdf --terms', hint)
        self.assertIn('no lo tomes como ausencia', hint)


class CorpusFitTests(unittest.TestCase):
    """What the corpus holds is not what it answers: `corpus_fit` reports reach, never truth."""
    # A corpus wide enough for absence to mean something: with two sentences every question looks foreign.
    PAGES = ['Results. Cells grown in CGXII medium with 10 mg/L of ethambutol showed a lower growth rate, and the '
             'arabinofuranosyltransferase Emb was required for the arabinan of the cell envelope. Morphology changed '
             'at the poles and the septum, where peptidoglycan synthesis continued under treatment.',
             'Discussion. The envelope proteome of treated cells kept its porins, while mycolic acid transport and '
             'the arabinogalactan layer were altered. Concentrations above the minimal inhibitory concentration '
             'stopped elongation in rich and in minimal media, and viability dropped after four hours of exposure.',
             'Methods. Strains were cultured in brain heart infusion broth and in minimal medium with glucose, '
             'harvested by centrifugation, and analysed by microscopy and by mass spectrometry of membrane fractions.',
             'Discussion of the envelope proteome.\nReferences\nGarcia E, Lopez A (2019) Earlier work. J Bact 1:1-2.']

    def recall(self, question, pages=None):
        import tempfile
        from pathlib import Path
        from unittest.mock import patch
        from ez.vault import recall
        source = {'source_id': 's1', 'content_sha256': 'ab' * 32, 'title': 'Growth under ethambutol',
                  'authors': ['Kim J', 'Lee S'], 'year': 2020, 'pdf_path': 'x.pdf'}
        with tempfile.TemporaryDirectory() as temp, patch('ez.library.project_sources', return_value=[source]), \
                patch('ez.vault.page_cache', return_value=pages or self.PAGES):
            return recall(Path(temp) / 'runs', 'p', question)

    def test_a_subject_the_corpus_never_mentions_is_absent_not_a_judgement_call(self):
        # 2026-12-08: eight claims and the hint of a covered question came back for bedaquiline, absent from the corpus.
        result = self.recall('What does bedaquiline do to the ATP synthase of treated cells in minimal medium?')
        self.assertEqual(result['corpus_fit'], 'absent')
        self.assertIn('bedaquiline', result['off_corpus_words'])
        self.assertFalse(result['answer_assessed'])  # the corpus's reach is not a judgement of the answer

    def test_a_covered_subject_stays_covered(self):
        result = self.recall('ethambutol CGXII medium growth rate arabinan envelope')
        self.assertEqual(result['corpus_fit'], 'covered')
        self.assertEqual(result['off_corpus_words'], [])

    def test_a_named_work_outside_the_corpus_is_absent_whatever_else_matched(self):
        result = self.recall('growth in 10.1128/other.2019. with ethambutol in CGXII medium')
        self.assertEqual((result['corpus_fit'], result['named_works_absent']), ('absent', ['10.1128/other.2019']))

    def test_a_question_the_corpus_only_brushes_is_thin(self):
        # Every word is in the corpus, but only its bibliography matched: that is not an answer either.
        self.assertEqual(self.recall('earlier work growth')['corpus_fit'], 'thin')

    def test_the_corpus_own_words_count_even_in_another_form(self):
        # The inventory of arabinofuranosyltransferases was in the corpus and the question missed it (2026-12-08).
        result = self.recall('arabinosiltransferases of the envelope arabinan under ethambutol')
        self.assertNotIn('arabinosiltransferases', result['off_corpus_words'])
        self.assertNotEqual(result['corpus_fit'], 'absent')

    def test_low_lexical_overlap_is_not_true_for_every_question(self):
        self.assertFalse(self.recall('ethambutol CGXII medium growth rate arabinan envelope')['low_lexical_overlap'])

    def test_a_question_in_another_language_is_thin_because_absence_cannot_be_told_from_translation(self):
        result = self.recall('¿Qué efecto tiene la bedaquilina sobre la ATP sintasa?')
        self.assertEqual(result['corpus_fit'], 'thin')
        self.assertTrue(result['off_corpus_words'])

    def test_an_absent_subject_returns_few_claims_instead_of_filling_the_limit(self):
        from ez.vault import ABSENT_HITS
        from unittest.mock import patch
        hits = [{'text': 'x', 'context': None, 'passages': [], 'key': i} for i in range(8)]
        with patch('ez.vault.records', return_value=hits), patch('ez.vault.bm25', side_effect=lambda q, d: [1.0] * len(d)):
            result = self.recall('What does bedaquiline do to the ATP synthase of treated cells in minimal medium?')
        self.assertEqual(result['corpus_fit'], 'absent')
        self.assertEqual(len(result['hits']), ABSENT_HITS)

    def test_bibliography_passages_come_after_the_body_and_are_counted(self):
        result = self.recall('Garcia 2019 earlier work envelope proteome')
        self.assertFalse(result['pdf_passages'][0]['in_references'])
        self.assertEqual(result['reference_passages'], sum(p['in_references'] for p in result['pdf_passages']))

    def test_an_empty_question_is_thin_rather_than_absent(self):
        self.assertEqual(self.recall('de la')['corpus_fit'], 'thin')


class RecallHintTests(unittest.TestCase):
    def hint(self, result):
        import json
        import tempfile
        from argparse import Namespace
        from contextlib import redirect_stdout
        from io import StringIO
        from pathlib import Path
        from unittest.mock import patch
        from ez import cli
        with tempfile.TemporaryDirectory() as temp, patch('ez.cli.recall_project', return_value=('p', 'q')), \
                patch('ez.vault.recall', return_value=result):
            out = StringIO()
            with redirect_stdout(out):
                cli.recall_command(Path(temp), Namespace(project='p', question=['q'], limit=8, json=True, full=True))
        return json.loads(out.getvalue())['next_action']

    def result(self, **extra):
        base = {'claims_in_project': 1, 'hits': [{'text': 'x'}], 'coverage': 0.4, 'evidence': 'needs_judgment',
                'corpus_fit': 'covered', 'off_corpus_words': [], 'missing_words': [], 'pdf_passages': [],
                'pdf_coverage': 0.0, 'pdfs_searched': 1, 'named_works_absent': [], 'named_works_unresolved': [],
                'integrity_issues': [], 'low_lexical_overlap': False, 'query_language_mismatch': None}
        base.update(extra)
        return base

    def test_an_absent_subject_is_told_as_absent_and_does_not_send_the_agent_to_notebooklm(self):
        hint = self.hint(self.result(corpus_fit='absent', off_corpus_words=['bedaquilina', 'sintasa']))
        self.assertIn('no menciona el tema', hint)
        self.assertIn('bedaquilina', hint)
        self.assertIn('ez research', hint)
        self.assertIn('no la completes con memoria ni con ez ask', hint)

    def test_a_thin_subject_is_told_apart_from_a_covered_one(self):
        thin = self.hint(self.result(corpus_fit='thin'))
        covered = self.hint(self.result(corpus_fit='covered'))
        self.assertIn('roza el tema', thin)
        self.assertNotEqual(thin, covered)
        self.assertIn('EZ no juzga', covered)


class DoiPunctuationTests(unittest.TestCase):
    """A DOI at the end of a question keeps the sentence's punctuation out of it (2026-12-12)."""
    def works(self, question):
        from ez.vault import named_works
        return [label for label, _ in named_works(question)]

    def test_closing_punctuation_is_not_part_of_the_doi(self):
        for ending in ('?', '.', '!', '?»', '",'):
            self.assertEqual(self.works(f'¿Qué dice el DOI 10.1128/mbio.02213-16{ending}'),
                             ['10.1128/mbio.02213-16'], ending)

    def test_a_loaded_paper_asked_about_with_a_question_mark_is_not_declared_absent(self):
        import tempfile
        from pathlib import Path
        from unittest.mock import patch
        from ez.vault import recall
        source = {'source_id': 's1', 'content_sha256': 'ab' * 32, 'title': 'Growth under ethambutol', 'doi': '10.1128/mbio.02213-16',
                  'authors': ['Kim J'], 'year': 2020, 'pdf_path': 'x.pdf'}
        with tempfile.TemporaryDirectory() as temp, patch('ez.library.project_sources', return_value=[source]), \
                patch('ez.vault.page_cache', return_value=['Results. The drug lowered the growth rate in the medium.']):
            result = recall(Path(temp) / 'runs', 'p', '¿Qué dice el artículo con DOI 10.1128/mbio.02213-16?')
        self.assertEqual(result['named_works_absent'], [])
        self.assertNotEqual(result['corpus_fit'], 'absent')


class LanguageGuardTests(unittest.TestCase):
    """The guard against «another language» must not swallow «another subject» once the project has claims."""
    def fit(self, **extra):
        from ez.vault import corpus_fit
        asked = {'microbioma', 'intestinal', 'obesidad'}
        base = dict(asked=asked, vocabulary={'ethambutol', 'arabinan', 'envelope'}, coverage=0.1, pdf_coverage=0.0,
                    absent_works=[])
        base.update(extra)
        return corpus_fit(**base)[0]

    def test_without_claims_the_corpus_speaks_only_the_pdfs_language_so_absence_is_not_claimed(self):
        self.assertEqual(self.fit(claims=False), 'thin')

    def test_with_claims_an_off_topic_question_is_absent(self):
        self.assertEqual(self.fit(claims=True), 'absent')


class WordsThatDecidedForTheWrongReasonTests(unittest.TestCase):
    """Calibrating on the real corpus (2026-12-12) showed two words deciding reach for no reason of subject."""
    def test_a_generic_verb_is_not_a_subject_word(self):
        # «¿Qué pasa con la resistencia…» and «¿Qué componentes tiene el arabinogalactano…» came back thin:
        # the verb cannot be in English PDFs, and it said nothing about what was asked.
        from ez.workspace import topic_words
        self.assertEqual(topic_words('¿Qué pasa con la resistencia y qué componentes tiene?'),
                         {'resistencia', 'componentes'})

    def test_the_same_genus_in_two_languages_is_one_word(self):
        # «mecanismos de las micobacterias» was declared absent from a corpus that speaks of mycobacteria.
        from ez.vault import kin
        self.assertTrue(kin('micobacterias', {'mycobacteria'}))
        self.assertTrue(kin('micolicos', {'mycolic'}))
        self.assertTrue(kin('fenotipo', {'phenotype'}))

    def test_a_foreign_subject_stays_foreign_after_the_respelling(self):
        from ez.vault import kin
        self.assertFalse(kin('micobacterias', {'arabinan', 'envelope', 'proteome'}))
        self.assertFalse(kin('bedaquilina', {'ethambutol', 'arabinan'}))


class FocusTests(CorpusFitTests):
    """Focus asks how much of the question one claim or passage holds at once, which a union cannot say."""
    def test_a_question_one_passage_answers_has_more_focus_than_one_scattered_over_the_corpus(self):
        together = self.recall('ethambutol CGXII medium growth rate')
        scattered = self.recall('centrifugation porins septum viability glucose')
        self.assertGreater(together['focus'], scattered['focus'])
        # The union of the passages never holds less than the best single one of them.
        self.assertLessEqual(scattered['pdf_focus'], scattered['pdf_coverage'])

    def test_focus_is_reported_for_claims_and_for_pdfs_apart(self):
        result = self.recall('ethambutol CGXII medium growth rate')
        self.assertEqual(result['focus'], max(result['claim_focus'], result['pdf_focus']))
        self.assertGreater(result['pdf_focus'], 0.0)

    def test_an_empty_question_has_no_focus_instead_of_failing(self):
        self.assertEqual(self.recall('de la')['focus'], 0.0)


class ReachIsNotAnAnswerTests(RecallHintTests):
    """No lexical measure separates a question next to the corpus from one it answers (2026-12-12)."""
    def payload(self, **extra):
        import json
        import tempfile
        from argparse import Namespace
        from contextlib import redirect_stdout
        from io import StringIO
        from pathlib import Path
        from unittest.mock import patch
        from ez import cli
        with tempfile.TemporaryDirectory() as temp, patch('ez.cli.recall_project', return_value=('p', 'q')), \
                patch('ez.vault.recall', return_value=self.result(**extra)):
            out = StringIO()
            with redirect_stdout(out):
                cli.recall_command(Path(temp), Namespace(project='p', question=['q'], limit=8, json=True, full=True))
        return json.loads(out.getvalue())

    def test_a_covered_verdict_cannot_be_passed_on_as_an_answer(self):
        payload = self.payload(corpus_fit='covered')
        self.assertIn('nombra el marcador', payload['must_do'])
        self.assertTrue(payload['next_action'].startswith(payload['must_do']))

    def test_the_same_holds_for_thin_because_it_also_retrieved_something(self):
        self.assertIn('no la responde', self.payload(corpus_fit='thin')['must_do'])

    def test_the_must_do_forbids_saying_that_one_source_does_not_say_something(self):
        # Turn 6 of the harness run of 2026-12-19: «no contiene», «tampoco trae», about two sources it
        # never opened, taken from the passages of recall --full.
        must_do = self.payload(corpus_fit='covered')['must_do']
        self.assertIn('Tampoco digas que una fuente no dice algo', must_do)
        self.assertIn('ez pdf', must_do)
        self.assertIn('no encontrado en lo consultado', must_do)

    def test_an_absent_verdict_has_nothing_to_point_at(self):
        # Both cases carried no must_do until the second harness run (2026-12-19) asserted absence right after one of
        # them; the obligation not to infer absence from word matching now travels with every recall.
        self.assertIn('No afirmes ausencia', self.payload(corpus_fit='absent')['must_do'])

    def test_nor_does_a_search_that_retrieved_nothing(self):
        empty = self.payload(corpus_fit='covered', hits=[], pdf_passages=[])['must_do']
        self.assertIn('No afirmes ausencia', empty)
        self.assertIn('ez pdf', empty)
        self.assertNotIn('nombra el marcador', empty)

    def test_it_is_not_named_like_the_sentence_the_verification_has_the_operator_say(self):
        # Said word for word to the person it is gibberish: it tells the operator what to do (2026-12-12).
        self.assertNotIn('must_tell', self.payload(corpus_fit='covered'))


class PageTokenisationTests(unittest.TestCase):
    """Normalising once per page must give exactly what normalising each passage gave (2026-12-13)."""
    TEXTS = ['Résumé of the Study: arabinogalactan (AG) — 10 mg/L EMB; see Fig. 2.\n Next   line.',
             'σ-factor ΔembC mutant 1,5× growth rate in CGXII', 'one', 'de la', '—', '']

    def test_the_words_beside_each_token_are_the_words_of_the_whole_text(self):
        from ez.vault import normalized_tokens, words
        for text in self.TEXTS:
            with self.subTest(text=text[:20]):
                raw, beside = normalized_tokens(text)
                self.assertEqual(raw, text.split())
                flat = [w for token in beside for w in token if len(w) > 2]
                self.assertEqual(flat, words(text))

    def test_a_passage_carries_its_words_and_they_match_its_text(self):
        from ez.vault import pdf_chunks, words
        from unittest.mock import patch
        from pathlib import Path
        source = {'source_id': 's1', 'content_sha256': 'ab' * 32, 'title': 'T'}
        pages = [' '.join(f'palabra{n} résumé σ' for n in range(200))]
        with patch('ez.vault.page_cache', return_value=pages):
            chunks = pdf_chunks(Path('unused'), 'p', [source])
        self.assertTrue(chunks)
        for chunk in chunks:
            self.assertEqual(chunk['words'], words(chunk['text']))



class AClaimAnExtractionLeftIsMarkedAsSuchTests(unittest.TestCase):
    """A claim NotebookLM left when a source was extracted is knowledge of the base, but nobody asked for it:
    it carries from_extraction so a measurement can score the base with it and without it."""

    def test_recall_counts_the_claims_that_came_from_an_extraction(self):
        import sys, tempfile
        sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
        from profile_growth import build
        from ez.state import Store, atomic_json, lock
        from ez.vault import recall, records
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / 'runs'
            build(root, runs=2, sources_per_run=1, pages=2, claims_per_run=2)
            delivered = [folder for folder in sorted(root.iterdir()) if (folder / 'answer.json').exists()]
            self.assertEqual(len(delivered), 2)
            # The delivery is bound to its contract by hash, so the mark goes in with the hashes rebuilt.
            from ez.contracts import digest
            folder = delivered[0]
            contract = read_json(folder / 'research-contract.json')
            contract['plan'] = dict(contract.get('plan') or {}, extraction=True)
            store = Store(folder)
            state = store.state()
            state['contract_hash'] = digest(contract)
            report = dict(read_json(folder / 'answer.json'), contract_hash=state['contract_hash'])
            state['answer_hash'] = digest(report)
            with lock(folder):
                store.commit(state, {'research-contract.json': contract, 'answer.json': report})
            rows = records(root, 'synthetic')
            self.assertEqual(sum(row['from_extraction'] for row in rows), 2)
            self.assertEqual(len(rows), 4)
            answer = recall(root, 'synthetic', 'blue counter of this fixture')
            self.assertEqual((answer['claims_in_project'], answer['claims_from_extraction']), (4, 2))
            self.assertTrue(any(hit['from_extraction'] for hit in answer['hits']))


class AnExtractionRunMadeBeforeTheFlagIsStillRecognisedTests(unittest.TestCase):
    """The flag lives in the run's contract, so the 6 runs of the pilot carried none and 530 extracted claims
    of the real corpus read as asked-for research. The question `ez curate --run` writes is read as well."""

    def test_the_question_of_an_extraction_marks_its_claims_too(self):
        import tempfile
        from ez.vault import EXTRACTION_PREFIX, records
        import sys
        sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
        from profile_growth import build
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / 'runs'
            build(root, runs=1, sources_per_run=1, pages=2, claims_per_run=2)
            folder = [f for f in sorted(root.iterdir()) if (f / 'answer.json').exists()][0]
            self.assertEqual([row['from_extraction'] for row in records(root, 'synthetic')], [False, False])
            # The same run, read with the question `ez curate --run` writes and no flag in its contract.
            rows = records(root, 'synthetic', None,
                           [{'path': str(folder), 'question': EXTRACTION_PREFIX + '(Kim, 2020)',
                             'updated_at': '2026-12-24T00:00:00Z', 'follow_up': True}])
            self.assertEqual([row['from_extraction'] for row in rows], [True, True])


class OnlyTheClaimsThatAreServedHaveTheirPdfsCheckedTests(unittest.TestCase):
    """Reading the whole base checked 1.777 PDFs for 707 claims, and almost none of those claims are served.
    What is checked is what the answer carries; a claim whose PDF fails is dropped and reported."""

    def setUp(self):
        import sys
        sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))

    def base(self, temp):
        from profile_growth import build
        root = Path(temp) / 'runs'
        build(root, runs=1, sources_per_run=2, pages=2, claims_per_run=2)
        return root

    def test_a_claim_whose_pdf_changed_is_dropped_reported_and_replaced(self):
        import tempfile
        from ez.vault import recall, records
        with tempfile.TemporaryDirectory() as temp:
            root = self.base(temp)
            rows = records(root, 'synthetic', None, None, verify=False)
            self.assertEqual(len(rows), 2)
            self.assertTrue(all(row['cited_pdfs'] for row in rows))
            whole = recall(root, 'synthetic', 'synthetic claim blue counter fixture')
            self.assertEqual(len(whole['hits']), 2)
            self.assertEqual(whole['integrity_issues'], [])
            self.assertNotIn('cited_pdfs', whole['hits'][0])
            # The PDF one of the two claims cites is replaced, and only that claim stops being served.
            cited = {row['claim_id']: row['cited_pdfs'][0]['pdf_path'] for row in rows}
            Path(cited['c1']).write_bytes(b'%PDF-1.4 another document with the same name\n')
            after = recall(root, 'synthetic', 'synthetic claim blue counter fixture')
            self.assertEqual([hit['claim_id'] for hit in after['hits']], ['c0'])
            # The claim is reported, and the source of its PDF is reported too by the page reader.
            self.assertEqual([issue['claim_id'] for issue in after['integrity_issues'] if 'claim_id' in issue], ['c1'])
            self.assertTrue(all('pdf_integrity_error' in issue['problem'] for issue in after['integrity_issues']))


class HowManyWorksComesFromEzAndNotFromCountingTests(unittest.TestCase):
    """En la corrida del arnés del 2026-12-25 el operador contó los artículos a partir de lo que recall le
    sirvió y le dio a la persona un número incompleto como si fuera el total."""

    def test_recall_reports_how_many_works_the_base_holds(self):
        import tempfile
        from pathlib import Path
        from unittest.mock import patch
        from ez.vault import recall
        sources = [{'source_id': 's%d' % n, 'content_sha256': ('%02d' % n) * 32, 'title': 'Growth %d' % n,
                    'authors': ['Kim J'], 'year': 2020, 'pdf_path': 'x%d.pdf' % n} for n in range(1, 4)]
        with tempfile.TemporaryDirectory() as temp, patch('ez.library.project_sources', return_value=sources), \
                patch('ez.vault.page_cache', return_value=['Growth rate in the medium.']):
            result = recall(Path(temp) / 'runs', 'p', '¿Qué dice sobre el crecimiento?')
        self.assertEqual(result['sources_in_project'], 3)

    def test_the_must_do_carries_that_number(self):
        import json
        import tempfile
        from argparse import Namespace
        from contextlib import redirect_stdout
        from io import StringIO
        from pathlib import Path
        from unittest.mock import patch
        from ez import cli
        result = {'corpus_fit': 'covered', 'hits': [{'marker': '[EZ:a/1]', 'citation': 'Kim 2020'}],
                  'pdf_passages': [], 'sources_in_project': 30, 'claims_in_project': 177, 'missing_words': [],
                  'off_corpus_words': [], 'named_works_unresolved': [], 'named_works_absent': [],
                  'integrity_issues': [], 'evidence': 'needs_judgment', 'coverage': 0.6, 'pdf_coverage': 0.2,
                  'focus': 0.5, 'low_lexical_overlap': False}
        with tempfile.TemporaryDirectory() as temp, patch('ez.cli.recall_project', return_value=('p', 'q')), \
                patch('ez.vault.recall', return_value=result):
            out = StringIO()
            with redirect_stdout(out):
                cli.recall_command(Path(temp), Namespace(project='p', question=['q'], limit=8, json=True, full=True))
        said = json.loads(out.getvalue())['must_do']
        self.assertIn('30', said)
        self.assertIn('lo servido son los mejores, no todos', said)
