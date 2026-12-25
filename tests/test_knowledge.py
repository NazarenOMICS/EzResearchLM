"""The map of the project's local base: what it holds, what it repeats, and where it has no knowledge."""
from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from ez import cli
from ez.contracts import ContractError
from ez.knowledge import survey
from ez.state import atomic_json
from local_pdf_fixture import fixture, QUOTE


def claim(marker, text, source_id='s1', page=2, run_id='r1', from_extraction=True):
    return {'key': f'{run_id}/{marker}', 'run_id': run_id, 'claim_id': marker, 'marker': f'[EZ:{run_id}/{marker}]',
            'from_extraction': from_extraction,
            'citation': '(Kim y Lee, 2020)', 'text': text, 'context': None, 'question': 'Una pregunta larga',
            'delivery': 'verified', 'date': '2026-12-01', 'path': 'x', 'verification': {},
            'passages': [{'text': 'pasaje', 'page': page, 'source': {'source_id': source_id}}]}


def source(source_id, title='Un artículo'):
    return {'source_id': source_id, 'content_sha256': 'ab' * 32, 'title': title, 'authors': ['Kim J', 'Lee S'],
            'year': 2020, 'pdf_path': 'x.pdf', 'validation_status': 'valid', 'identity_status': 'verified'}


class KnowledgeSurveyTests(unittest.TestCase):
    def survey(self, claims, sources, runs=None, limit=20):
        runs = runs if runs is not None else [{'run_id': 'r1', 'path': 'x', 'question': 'Una pregunta',
                                               'updated_at': '2026-12-01T00:00:00Z', 'follow_up': False}]
        with patch('ez.context.history', return_value=runs), \
                patch('ez.vault.records', return_value=claims), \
                patch('ez.library.project_sources', return_value=sources):
            return survey(Path('runs'), 'p', limit)

    def test_a_loaded_source_without_claims_is_named_as_the_hole_it_is(self):
        value = self.survey([claim('c1', 'El fármaco baja la tasa de crecimiento.')],
                            [source('s1'), source('s2', 'Otro artículo'), source('s3')])
        self.assertEqual(value['totals'], {'sources': 3, 'sources_without_claims': 2, 'claims': 1, 'researches': 1,
                                          'claims_from_extraction': 1, 'sources_not_extracted': 2,
                                          'near_duplicate_groups': 0, 'groups_worth_checking': 0})
        self.assertEqual(value['sources_without_claims'], ['s2', 's3'])
        self.assertEqual([row['source_id'] for row in value['sources']], ['s2', 's3', 's1'])
        held = next(row for row in value['sources'] if row['source_id'] == 's1')
        self.assertEqual((held['claims'], held['pages_with_evidence'], held['extracted']), (1, [2], True))
        self.assertFalse(next(row for row in value['sources'] if row['source_id'] == 's2')['extracted'])

    def test_the_same_claim_delivered_in_two_researches_is_grouped_as_a_duplicate(self):
        text = 'El fármaco baja la tasa de crecimiento en medio CGXII.'
        value = self.survey([claim('c1', text), claim('c2', text, run_id='r2'),
                             claim('c3', 'La envoltura celular cambia su composición.')],
                            [source('s1')])
        self.assertEqual(value['totals']['near_duplicate_groups'], 1)
        group = value['near_duplicates'][0]['claims']
        self.assertEqual(sorted(row['run_id'] for row in group), ['r1', 'r2'])
        self.assertEqual(group[0]['marker'], '[EZ:r1/c1]')

    def test_claims_on_the_same_page_that_differ_are_offered_for_checking_not_called_contradictions(self):
        value = self.survey([claim('c1', 'El fármaco baja la tasa de crecimiento en medio CGXII.'),
                             claim('c2', 'El fármaco no baja la tasa de crecimiento en medio rico.', run_id='r2')],
                            [source('s1')])
        self.assertEqual(value['totals']['groups_worth_checking'], 1)
        row = value['worth_checking'][0]
        self.assertEqual((row['source_id'], row['page']), ('s1', 2))
        self.assertEqual([c['marker'] for c in row['claims']], ['[EZ:r1/c1]', '[EZ:r2/c2]'])
        self.assertIn('no contradicciones comprobadas', value['must_do'])
        self.assertIn('no es evidencia', value['must_do'])

    def test_two_claims_on_different_pages_are_not_compared_with_each_other(self):
        value = self.survey([claim('c1', 'El fármaco baja la tasa de crecimiento en medio CGXII.', page=2),
                             claim('c2', 'El fármaco no baja la tasa de crecimiento en medio rico.', page=5)],
                            [source('s1')])
        self.assertEqual(value['totals']['groups_worth_checking'], 0)

    def test_long_text_is_clipped_and_says_so(self):
        value = self.survey([claim('c1', 'palabra ' * 200), claim('c2', 'palabra ' * 200, run_id='r2')],
                            [source('s1')])
        shown = value['near_duplicates'][0]['claims'][0]
        self.assertTrue(shown['truncated'])
        self.assertLessEqual(len(shown['text']), 202)

    def test_a_project_without_researches_is_refused_instead_of_answered_empty(self):
        with self.assertRaisesRegex(ContractError, 'todavía no tiene corridas'):
            self.survey([], [], runs=[])

    def test_the_command_emits_the_map_with_its_rules(self):
        runs = [{'run_id': 'r1', 'path': 'x', 'question': 'Una pregunta', 'updated_at': '2026-12-01T00:00:00Z',
                 'follow_up': False}]
        output = StringIO()
        with patch('ez.context.history', return_value=runs), \
                patch('ez.vault.records', return_value=[claim('c1', 'Algo medido.')]), \
                patch('ez.library.project_sources', return_value=[source('s1'), source('s2')]), \
                patch('ez.cli.load_environment'), patch('ez.cli.load_user_config'), redirect_stdout(output):
            code = cli.main(['--root', 'runs', 'knowledge', '--project', 'p', '--json'])
        value = json.loads(output.getvalue())
        self.assertEqual(code, 0)
        self.assertEqual((value['kind'], value['project']), ('knowledge', 'p'))
        self.assertEqual(value['sources_without_claims'], ['s2'])
        self.assertIn('extracted: false', value['next_action'])
        self.assertIn('operator_reminder', value)


if __name__ == '__main__':
    unittest.main()


class AskConsultsTheLocalBaseFirstTests(unittest.TestCase):
    """Every follow-up opened a run and spent a minute of NotebookLM, even with the answer already in the base."""
    COVERED = {'kind': 'recall', 'corpus_fit': 'covered', 'hits': [], 'pdf_passages': [
        {'marker': '[EZ:pdf-' + 'ab' * 6 + '-p1]', 'page': 1, 'in_references': False, 'text': 'un pasaje literal',
         'source': {'source_id': 's1', 'citation': 'Kim y Lee, 2020', 'title': 'Un artículo'}}],
        'evidence': 'partial', 'coverage': 0.9, 'claims_in_project': 3}

    def ask(self, result, *extra, local=True):
        # A NotebookLM query starts as a background job, or as ask_command itself where the environment
        # forces the foreground (scripts/validate.py does): both are sentinels of the same thing.
        output = StringIO()
        with patch('ez.vault.recall', **({'return_value': result} if local else
                                         {'side_effect': AssertionError('--notebook no consulta la base')})) as recall, \
                patch('ez.cli.in_background', side_effect=AssertionError('no debe consultar NotebookLM')), \
                patch('ez.cli.ask_command', side_effect=AssertionError('no debe consultar NotebookLM')), \
                patch('ez.cli.load_environment'), patch('ez.cli.load_user_config'), redirect_stdout(output):
            code = cli.main(['--root', 'runs', 'ask', 'una pregunta', '--project', 'p', *extra, '--json'])
        return code, output.getvalue(), recall

    def test_a_covered_question_is_answered_from_the_base_without_a_notebook_query(self):
        code, text, recall = self.ask(self.COVERED)
        value = json.loads(text)
        self.assertEqual((code, value['kind'], value['project']), (0, 'ask_local', 'p'))
        self.assertEqual(recall.call_args[0][1:3], ('p', 'una pregunta'))
        self.assertIn('sin consultar NotebookLM', value['must_do'])
        self.assertIn('--notebook', value['must_do'])
        self.assertEqual(value['pdf_passages'][0]['marker'], '[EZ:pdf-' + 'ab' * 6 + '-p1]')
        # The answer is compacted like a recall, so the passages do not carry the whole source record.
        self.assertNotIn('source', value['pdf_passages'][0])

    def test_a_question_the_base_does_not_cover_goes_on_to_notebooklm(self):
        for result in ({**self.COVERED, 'corpus_fit': 'thin'}, {**self.COVERED, 'corpus_fit': 'absent'},
                       {**self.COVERED, 'pdf_passages': []}):
            with self.subTest(fit=result['corpus_fit'], passages=len(result['pdf_passages'])):
                with self.assertRaisesRegex(AssertionError, 'no debe consultar NotebookLM'):
                    self.ask(result)

    def test_notebook_asks_notebooklm_without_consulting_the_base_first(self):
        with self.assertRaisesRegex(AssertionError, 'no debe consultar NotebookLM'):
            self.ask(self.COVERED, '--notebook', local=False)


class ExtractionPlanTests(unittest.TestCase):
    """The plan exists so the questions can be read and corrected before any extraction spends a minute."""
    def plan(self, sources, claims, selector=None, context=None, thin=None):
        runs = [{'run_id': 'r1', 'path': 'x', 'question': 'Una pregunta', 'updated_at': '2026-12-01T00:00:00Z',
                 'follow_up': False}]
        from ez.knowledge import extraction_plan
        with patch('ez.context.history', return_value=runs), \
                patch('ez.vault.records', return_value=claims), \
                patch('ez.library.project_sources', return_value=sources), \
                patch('ez.cli.context_path', return_value=Path('no-existe.json')) as path:
            if context is not None:
                path.return_value = Path('existe.json')
                with patch('pathlib.Path.exists', return_value=True), \
                        patch('ez.state.read_json', return_value=context):
                    return extraction_plan(Path('runs'), 'p', selector, thin)
            return extraction_plan(Path('runs'), 'p', selector, thin)

    def test_only_the_sources_without_knowledge_are_planned_and_nothing_is_asked(self):
        value = self.plan([source('s1'), source('s2'), source('s3')], [claim('c1', 'Algo medido.')])
        self.assertEqual([row['source_id'] for row in value['sources_to_extract']], ['s2', 's3'])
        self.assertFalse(value['applied'])
        # Five questions a source without a declared subject: the sixth would name the project's identifier.
        self.assertEqual(value['estimate']['notebook_questions'], 10)
        self.assertEqual(value['estimate']['sources'], 2)
        self.assertIn('no consume tokens', value['estimate']['tokens'])
        self.assertIn('no preguntó nada', value['must_do'])
        self.assertIn('pasaje se encuentra literalmente', value['must_do'])

    def test_the_last_question_carries_the_project_subject_only_when_there_is_one(self):
        value = self.plan([source('s2')], [])
        self.assertEqual([q['id'] for q in value['questions']],
                         ['objetivo', 'material', 'resultado', 'metodo', 'limites'])
        with_goal = self.plan([source('s2')], [], context={'goal': 'la resistencia a etambutol'})
        self.assertEqual([q['id'] for q in with_goal['questions']],
                         ['objetivo', 'material', 'resultado', 'metodo', 'limites', 'tema'])
        self.assertIn('sobre la resistencia a etambutol', with_goal['questions'][-1]['text'])
        self.assertEqual(with_goal['subject'], 'la resistencia a etambutol')

    def test_the_thinnest_sources_can_be_planned_too_because_one_claim_is_a_low_bar(self):
        sources = [source('s1'), source('s2'), source('s3')]
        claims = [claim('c1', 'Algo medido en la primera fuente.'),
                  claim('c2', 'Otra cosa medida en la primera fuente.'),
                  claim('c3', 'Algo medido en la segunda.', source_id='s2')]
        only_empty = self.plan(sources, claims)
        self.assertEqual([row['source_id'] for row in only_empty['sources_to_extract']], ['s3'])
        self.assertIsNone(only_empty['thin_at_most'])
        self.assertIn('con --thin N', only_empty['next_action'])
        with_thin = self.plan(sources, claims, thin=1)
        self.assertEqual([row['source_id'] for row in with_thin['sources_to_extract']], ['s3', 's2'])
        self.assertEqual([row['claims'] for row in with_thin['sources_to_extract']], [0, 1])
        self.assertEqual(with_thin['thin_at_most'], 1)
        self.assertIn('1 afirmaciones o menos', with_thin['next_action'])
        self.assertIn('dejó al menos una afirmación', with_thin['must_do'])
        self.assertEqual([row['source_id'] for row in self.plan(sources, claims, thin=2)['sources_to_extract']],
                         ['s3', 's2', 's1'])

    def test_one_source_can_be_planned_on_its_own(self):
        value = self.plan([source('s2'), source('s3')], [], selector='s3')
        self.assertEqual([row['source_id'] for row in value['sources_to_extract']], ['s3'])

    def test_the_command_asks_to_choose_between_planning_and_extracting(self):
        for extra in ([], ['--plan', '--run']):
            output = StringIO()
            with patch('ez.cli.load_environment'), patch('ez.cli.load_user_config'), redirect_stdout(output):
                code = cli.main(['--root', 'runs', 'curate', '--project', 'p', *extra, '--json'])
            self.assertEqual(code, 4)
            self.assertIn('--plan arma las preguntas sin preguntar nada', output.getvalue())
            self.assertIn('visto bueno', output.getvalue())


class ExtractionChecksEachPassageAgainstItsOwnPdfTests(unittest.TestCase):
    """The cross-check: a claim NotebookLM delivers only counts as checked when its passage is found
    literally in the page of the PDF it names. Nothing here talks to NotebookLM."""

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.folder, self.source = fixture(self.root)

    def extract(self, claims, **kwargs):
        from ez import knowledge
        answered = {'claims': claims, 'delivery': 'verified'}

        def deliver(engine):
            atomic_json(Path(engine.folder) / 'answer.json', answered)
            return 0
        with patch('ez.engine.Engine.execute', deliver), patch('ez.cli.context_path',
                                                               return_value=self.root / 'none.json'):
            return knowledge.extract(self.root, 'synthetic', 's1', **kwargs)

    def claim(self, quote, page=2, source_id='s1'):
        return [{'id': 'c1', 'text': 'Lo que la fuente aporta sobre el contador.',
                 'references': [{'source_id': source_id, 'page': page, 'cited_text': quote}]}]

    def test_a_passage_found_in_its_page_is_checked_and_one_invented_is_not(self):
        checked = self.extract(self.claim(QUOTE))
        self.assertEqual([row['claim_id'] for row in checked['passages_checked']], ['c1'])
        self.assertEqual(checked['passages_unchecked'], [])
        self.assertFalse(checked['semantic_assessment'])
        self.assertIn('no dice que responda la pregunta', checked['must_do'])
        invented = self.extract(self.claim('Una cita inventada que no aparece en ninguna página de este PDF.'))
        self.assertEqual(invented['passages_checked'], [])
        self.assertIn('no se encontró en ninguna página', invented['passages_unchecked'][0]['why'])
        self.assertIsNone(invented['passages_unchecked'][0]['level'])

    def test_a_citation_naming_the_source_as_notebooklm_names_it_is_translated_before_it_is_judged(self):
        """The pilot's 989 citations all read as «another source» because NotebookLM names it by its own id."""
        from ez.state import Store, lock, read_json
        from ez.contracts import digest
        remote = dict(self.source, notebook_source_id='c80d202a')
        store = Store(self.folder)
        state = store.state()
        state['sources_hash'] = digest([remote])
        with lock(self.folder):
            store.commit(state, {'sources.json': [remote]})
        answer = self.extract(self.claim(QUOTE, source_id='c80d202a'))
        self.assertEqual([row['claim_id'] for row in answer['passages_checked']], ['c1'])
        self.assertEqual(answer['passages_unchecked'], [])

    def test_the_format_of_a_quote_may_differ_but_never_its_digits_or_its_signs(self):
        quote = QUOTE.replace('counter', 'coun-\nter')  # a word cut by a line break keeps no hyphen
        levelled = self.extract(self.claim(quote))
        self.assertEqual([row['level'] for row in levelled['passages_checked']], ['format'])
        changed = self.extract(self.claim(QUOTE.replace('-2', '2')))
        self.assertEqual(changed['passages_checked'], [])
        self.assertIn(changed['passages_unchecked'][0]['level'], ('words_only', None))

    def test_a_passage_of_another_page_is_reported_with_its_page_and_still_not_checked(self):
        other = self.extract(self.claim(QUOTE, page=3))
        self.assertEqual(other['passages_checked'], [])
        row = other['passages_unchecked'][0]
        self.assertEqual((row['level'], row['page'], row['cited_page']), ('another_page', 2, 3))
        self.assertIn('otra página del mismo PDF', row['why'])

    def test_a_citation_of_another_source_or_without_a_page_is_never_counted_as_checked(self):
        for claims in (self.claim(QUOTE, source_id='other'), self.claim(QUOTE, page=None),
                       self.claim('tres palabras solas')):
            answer = self.extract(claims)
            self.assertEqual(answer['passages_checked'], [])
            self.assertEqual(len(answer['passages_unchecked']), 1)

    def test_only_the_first_questions_are_asked_when_a_limit_is_given(self):
        answer = self.extract(self.claim(QUOTE), limit=2)
        self.assertEqual(len(answer['questions_asked']), 2)
        self.assertEqual(answer['source']['source_id'], 's1')
        self.assertTrue(answer['applied'])

    def test_an_ambiguous_source_is_refused_before_anything_is_asked(self):
        from ez import knowledge
        with patch('ez.local_pdf.select', return_value=(None, [{'source_id': 'a'}, {'source_id': 'b'}])), \
                patch('ez.engine.Engine.execute', side_effect=AssertionError('nothing may be asked')):
            with self.assertRaises(ContractError):
                knowledge.extract(self.root, 'synthetic', None)


class TheSubjectQuestionIsNotTheProjectsNameTests(unittest.TestCase):
    """Found in the pilot's own plan: with no goal in the context, the subject question asked NotebookLM about
    «etambutol-cglutamicum», the project's identifier, which is not a question anyone would ask."""

    def plan(self, context=None):
        import tempfile
        from ez.knowledge import extraction_plan
        rows = {'kind': 'knowledge', 'totals': {'sources': 1},
                'sources': [{'source_id': 's1', 'citation': '(Kim, 2020)', 'claims': 0, 'extracted': False,
                             'pages_with_evidence': []}]}
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / 'context.json'
            if context is not None:
                atomic_json(path, context)
            with patch('ez.knowledge.survey', return_value=rows), patch('ez.cli.context_path', return_value=path):
                return extraction_plan(Path(temp) / 'runs', 'etambutol-cglutamicum')

    def test_without_a_declared_subject_the_question_is_not_asked_at_all(self):
        value = self.plan({'project': 'etambutol-cglutamicum', 'language': 'es', 'revision': 0})
        self.assertTrue(value['subject_missing'])
        self.assertIsNone(value['subject'])
        self.assertNotIn('tema', [question['id'] for question in value['questions']])
        self.assertNotIn('etambutol-cglutamicum', ' '.join(q['text'] for q in value['questions']))
        self.assertIn('no tiene tema declarado', value['next_action'])
        self.assertEqual(value['estimate']['questions_per_source'], len(value['questions']))

    def test_with_a_declared_subject_the_question_names_it(self):
        value = self.plan({'project': 'p', 'goal': 'el efecto de un antibiótico en una bacteria industrial',
                           'language': 'es', 'revision': 0})
        self.assertFalse(value['subject_missing'])
        asked = next(q['text'] for q in value['questions'] if q['id'] == 'tema')
        self.assertIn('antibiótico en una bacteria industrial', asked)

    def test_a_project_with_no_context_file_asks_no_question_about_a_subject(self):
        value = self.plan(None)
        self.assertTrue(value['subject_missing'])
        self.assertNotIn('tema', [question['id'] for question in value['questions']])


class AClaimThatDeniesSomethingIsNeverCheckedAgainstAPageTests(unittest.TestCase):
    """Of 15 claims judged «supported in part» in the pilot's sample, 6 asserted that the article lacks a
    limitation, an experiment or a file. A page cannot prove that a work does not say something."""
    setUp = ExtractionChecksEachPassageAgainstItsOwnPdfTests.setUp
    extract = ExtractionChecksEachPassageAgainstItsOwnPdfTests.extract
    claim = ExtractionChecksEachPassageAgainstItsOwnPdfTests.claim

    def test_a_claim_denying_something_is_reported_apart_even_with_a_literal_passage(self):
        claims = self.claim(QUOTE)
        claims[0]['text'] = 'El trabajo no menciona ninguna limitación de su método.'
        answer = self.extract(claims)
        self.assertEqual(answer['passages_checked'], [])
        self.assertEqual([row['claim_id'] for row in answer['claims_asserting_absence']], ['c1'])
        self.assertEqual(answer['passages_unchecked'][0]['level'], 'asserts_absence')
        self.assertIn('una página no prueba una ausencia', answer['passages_unchecked'][0]['why'])
        self.assertIn('claims_asserting_absence', answer['must_do'])

    def test_a_claim_that_states_what_the_work_does_say_is_checked_as_usual(self):
        answer = self.extract(self.claim(QUOTE))
        self.assertEqual(answer['claims_asserting_absence'], [])
        self.assertEqual([row['claim_id'] for row in answer['passages_checked']], ['c1'])


class ANumberThatIsNotOnThePageIsNeverToldAsCheckedTests(unittest.TestCase):
    """The three claims a reader judged unsupported in the pilot's sample were numbers that are on neither the
    passage nor its page: all three cited the legend of a supplementary figure."""
    setUp = ExtractionChecksEachPassageAgainstItsOwnPdfTests.setUp
    extract = ExtractionChecksEachPassageAgainstItsOwnPdfTests.extract
    claim = ExtractionChecksEachPassageAgainstItsOwnPdfTests.claim

    def test_a_number_absent_from_the_passage_and_its_page_is_reported_with_the_number(self):
        claims = self.claim(QUOTE)
        claims[0]['text'] = 'La constante medida fue de 36,7 ± 7,1 µM en esta fuente sintética.'
        answer = self.extract(claims)
        self.assertEqual(answer['passages_checked'], [])
        off = answer['claims_with_numbers_off_the_page'][0]
        self.assertEqual(off['claim_id'], 'c1')
        self.assertEqual(off['numbers'], ['36.7', '7.1'])
        self.assertEqual(answer['passages_unchecked'][0]['level'], 'numbers_off_the_page')
        self.assertIn('ninguno de sus pasajes', answer['passages_unchecked'][0]['why'])

    def test_a_number_the_passage_carries_passes_whatever_its_decimal_mark(self):
        from ez.knowledge import numbers
        self.assertEqual(numbers('36,7 y 36.7 y 7'), {'36.7', '7'})
        claims = self.claim(QUOTE)
        claims[0]['text'] = 'El contador pasó de -2 a +3 unidades.'
        answer = self.extract(claims)
        self.assertEqual(answer['claims_with_numbers_off_the_page'], [])
        self.assertEqual([row['claim_id'] for row in answer['passages_checked']], ['c1'])


class TheNumbersOfAClaimAreLookedForInAllOfItsPassagesTests(unittest.TestCase):
    """A claim that cites two passages takes its numbers from both: checking each passage on its own marked 116
    of the 164 claims whose numbers were all there among their own citations (second pilot, 2026-12-24)."""
    setUp = ExtractionChecksEachPassageAgainstItsOwnPdfTests.setUp
    extract = ExtractionChecksEachPassageAgainstItsOwnPdfTests.extract

    OTHER = 'Another fictional report by Example (2019) described a green counter.'

    def two_passages(self, text):
        return [{'id': 'c1', 'text': text,
                 'references': [{'source_id': 's1', 'page': 2, 'cited_text': QUOTE},
                                {'source_id': 's1', 'page': 3, 'cited_text': self.OTHER}]}]

    def test_a_number_held_by_another_passage_of_the_same_claim_is_not_marked(self):
        answer = self.extract(self.two_passages('El contador pasó de -2 a +3 y el informe de Example (2019) es otro.'))
        self.assertEqual(answer['claims_with_numbers_off_the_page'], [])
        self.assertEqual([row['cited_page'] for row in answer['passages_checked']], [2, 3])

    def test_a_number_held_by_none_of_them_still_marks_the_whole_claim(self):
        answer = self.extract(self.two_passages('El contador llegó a 4891 unidades según Example (2019).'))
        self.assertEqual(answer['claims_with_numbers_off_the_page'], [{'claim_id': 'c1', 'numbers': ['4891']}])
        self.assertEqual(answer['passages_checked'], [])
        self.assertEqual([row['level'] for row in answer['passages_unchecked']],
                         ['numbers_off_the_page', 'numbers_off_the_page'])


class MoreWaysOfSayingThatTheWorkLacksSomethingTests(unittest.TestCase):
    """In the second pilot's sample about 9 of 40 claims asserted an absence and the phrases caught 2, so the
    list grew with what NotebookLM actually wrote. It is a floor: it only catches what it catches."""
    setUp = ExtractionChecksEachPassageAgainstItsOwnPdfTests.setUp
    extract = ExtractionChecksEachPassageAgainstItsOwnPdfTests.extract
    claim = ExtractionChecksEachPassageAgainstItsOwnPdfTests.claim

    def test_the_phrases_the_second_pilot_found_are_apart_as_well(self):
        for text in ('El texto disponible no se indica para el contador.',
                     'No se analizan las poblaciones del contador azul.',
                     'No hay correcciones posteriores a este trabajo.',
                     'Tampoco trae la tabla completa del contador.'):
            claims = self.claim(QUOTE)
            claims[0]['text'] = text
            answer = self.extract(claims)
            self.assertEqual([row['claim_id'] for row in answer['claims_asserting_absence']], ['c1'], text)
            self.assertEqual(answer['passages_checked'], [], text)


class WhatCountsAsExtractedTests(KnowledgeSurveyTests):
    """`extracted` used to be «this source left at least one claim», so a source that answered one question of
    one research counted as extracted and a real project's 30 sources all read as done (2026-12-25)."""

    def test_a_claim_from_an_ordinary_research_does_not_make_a_source_extracted(self):
        value = self.survey([claim('c1', 'Algo medido en una investigación.', from_extraction=False)],
                            [source('s1'), source('s2')])
        held = next(row for row in value['sources'] if row['source_id'] == 's1')
        self.assertEqual((held['claims'], held['claims_from_extraction'], held['extracted']), (1, 0, False))
        # It is not a source without knowledge either: it has a claim, it just has no extraction of its own.
        self.assertEqual(value['sources_without_claims'], ['s2'])
        self.assertEqual(value['sources_not_extracted'], ['s2', 's1'])

    def test_a_claim_left_by_an_extraction_does(self):
        value = self.survey([claim('c1', 'Algo medido por una extracción.')], [source('s1')])
        self.assertTrue(value['sources'][0]['extracted'])
        self.assertEqual(value['sources_not_extracted'], [])


class SayingThatAWorkLacksSomethingTests(unittest.TestCase):
    """A page cannot prove that a work does not bring something, so those claims never count as checked. The
    fixed phrases only had the «no se …» forms, so of 6 absence claims in the sample of 2026-12-25 EZ marked 1."""

    def test_the_plain_forms_are_marked_too(self):
        from ez.knowledge import asserts_absence
        for text in ('El artículo no reporta la desviación estándar.',
                     'No presenta una tabla de medios de cultivo.',
                     'El trabajo no detalla el número de réplicas.',
                     'No incluye datos de crecimiento.',
                     'No menciona la cepa usada.',
                     'Tampoco se corrigieron los valores.'):
            self.assertTrue(asserts_absence(text), text)

    def test_the_forms_that_escaped_the_first_rule_are_marked(self):
        from ez.knowledge import asserts_absence
        # Read by hand over the 25 sources that were not used to write the rule (2026-12-25): these nine forms
        # carried a denial and went unmarked.
        for text in ('El trabajo no evalúa el efecto del pH.',
                     'No formula una hipótesis ni compara los grupos tratados.',
                     'No enuncia el criterio de exclusión.',
                     'Las secuencias no forman parte del texto publicado.',
                     'El dato está ausente en el corpus consultado.',
                     'Reporta 12 cepas sin precisar su origen.',
                     'Da la media de las réplicas sin incluir la desviación.',
                     'Informa el valor sin identificación de la fuente.',
                     'No explica el criterio de normalización.',
                     'No valida el método con un estándar.',
                     'No realiza el control negativo.',
                     'No aporta el detalle de la curva.'):
            self.assertTrue(asserts_absence(text), text)

    def test_a_datum_called_unidentified_is_not_the_work_failing_to_say_something(self):
        from ez.knowledge import asserts_absence
        # About one in ten of what the rule marked was this: «no identificado» as an adjective of the data.
        for text in ('Se detectaron 42 péptidos no identificados en la fracción.',
                     'Los compuestos no identificados representan el 8 % del total.'):
            self.assertFalse(asserts_absence(text), text)

    def test_a_result_of_the_work_is_not_an_absence(self):
        from ez.knowledge import asserts_absence
        # «No se observaron diferencias» is something the work found and its page can hold; «no reporta» is not.
        for text in ('No se observaron diferencias entre las cepas.',
                     'No se detectó actividad enzimática en el mutante.',
                     'No hay diferencias significativas entre los grupos.',
                     'No obstante, el efecto persiste a las 24 h.',
                     'El crecimiento bajó 30 % respecto del control.'):
            self.assertFalse(asserts_absence(text), text)

    def test_the_caller_can_add_its_own_phrases(self):
        from ez.knowledge import asserts_absence
        self.assertTrue(asserts_absence('Las fuentes consultadas no alcanzan.', ('fuentes consultadas no alcanzan',)))
