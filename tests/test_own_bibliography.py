"""Pointing at a folder, reading its map, and asking it. Every PDF here is synthetic."""
from pathlib import Path
import json
import tempfile
import unittest
from unittest.mock import patch

from ez import answers
from ez.adding import add
from ez.contracts import ContractError
from ez.themes import absent_works, abstract_end, printed_keywords, survey
from local_pdf_fixture import make_pdf

RESULT = 'The blue counter rose from 12 to 30 units after the second week of trials.'
CITED = 'Example, A. (2011). A fictional classic about counters of every colour. Imaginary Journal, 1, 1-9.'
QUESTION = '¿Cuánto subió el contador azul?'
TERMS = ['blue counter increase', 'counter units after two weeks']


def article(title, body, doi=None):
    return [f'{title}\n' + (f'doi: {doi}\n' if doi else '') + 'Keywords: blue counter, imaginary trials\nIntroduction\n' + body,
            'Results\n' + body, 'References\n' + CITED + '\nOther, B. (2012). The red counter fell by 99 units in a fictional town.']


class OwnBibliographyTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root, self.folder = Path(temporary.name) / 'runs', Path(temporary.name) / 'papers'
        (self.folder / 'more').mkdir(parents=True)
        make_pdf(self.folder / 'one.pdf', article('First imaginary study of counters', RESULT, '10.0000/one'))
        make_pdf(self.folder / 'two.pdf', article('Second imaginary study', 'The blue counter in imaginary trials. ' * 3))
        make_pdf(self.folder / 'more' / 'three.pdf', article('Third imaginary study', 'A blue counter and imaginary trials. ' * 3))

    def lookup(self, doi):
        return {'title': 'First imaginary study of counters', 'authors': [{'family': 'Example', 'given': 'A'}], 'year': 2020,
                'doi': doi, 'journal': 'Imaginary Journal'}

    def load(self, lookup=None):
        return add(self.root, 'p', self.folder, lookup=lookup or self.lookup)

    def marker(self, page=2):
        found = answers.find(self.root, 'p', QUESTION, TERMS, again=True)
        first = next(c for c in found['candidates'] if RESULT in ' '.join(c['text'].split()))
        return first['marker'].rsplit('-p', 1)[0] + f'-p{page}]: '

    def refuses(self, words, *args, **kwargs):
        with self.assertRaises(ContractError) as caught:
            answers.answer(self.root, 'p', QUESTION, *args, **kwargs)
        self.assertIn(words, str(caught.exception))

    def test_a_folder_enters_whole_and_says_what_could_not(self):
        (self.folder / 'broken.pdf').write_bytes(b'not a pdf')
        make_pdf(self.folder / 'scanned.pdf', ['', ''])
        result = self.load()
        self.assertEqual((result['added'], result['articles_in_project']), (4, 4))
        self.assertEqual([p['file'] for p in result['problems']], ['broken.pdf'])
        self.assertEqual(result['without_text'], ['scanned.pdf'])
        again = self.load()
        self.assertEqual((again['added'], again['articles_in_project'], len(again['already_there'])), (0, 4, 4))
        # What has no author or year is reported every time, not only the first.
        self.assertEqual(again['without_record'], ['scanned.pdf', 'three.pdf', 'two.pdf'])

    def test_a_record_is_taken_only_when_the_page_prints_its_title(self):
        wrong = dict(self.lookup('10.0000/one'), title='Another work with a different title altogether')
        self.assertIn('one.pdf', self.load(lambda doi: wrong)['without_record'])
        source = next(s for s in answers.library(self.root, 'p') if not s.get('doi') and 'authors' not in s)
        self.assertNotIn('Example', answers.about(source)['citation'])
        # With the right record later, the same file is completed instead of entering twice.
        improved = self.load()
        self.assertEqual((improved['added'], improved['articles_in_project']), (1, 3))
        self.assertNotIn('one.pdf', improved['without_record'])

    def test_the_doi_is_found_at_the_foot_of_the_page_split_or_after_another(self):
        from ez.acquisition import header_identity
        from ez.adding import SUPPLEMENT, printed_dois
        title = 'First imaginary study of counters'
        record = dict(self.lookup('10.0000/mep-2374.10635'))
        foot = title + '\n' + 'filler words here ' * 260 + '\nhttps://doi.org/10.0000/mep-\n2374.10635\n'
        # «Distiller 10.1» in the document information is a version, not a DOI.
        self.assertEqual(printed_dois(foot, {'Producer': 'Distiller 10.1.16'}), ['10.0000/mep-2374.10635'])
        self.assertEqual(header_identity(foot, {'Producer': 'Distiller 10.1.16'}, record), 'verified')
        # Another work's DOI in the header still stops it.
        self.assertEqual(header_identity(title + ' 10.0000/other\n' + foot, {}, record), 'needs_review')
        beside = 'Supplemental Material: https://doi.org/10.0000/extra\n' + title + '\ndoi: 10.0000/mep-2374.10635'
        self.assertEqual(printed_dois(SUPPLEMENT.sub('', beside), {}), ['10.0000/mep-2374.10635'])

    def test_the_year_is_the_one_in_print(self):
        from ez.adding import crossref
        item = {'title': ['A title'], 'issued': {'date-parts': [[2016, 11]]}, 'published-print': {'date-parts': [[2017, 3]]}}
        with patch('requests.get') as get:
            get.return_value.json.return_value = {'message': item}
            self.assertEqual(crossref('10.0000/one')['year'], 2017)
            del item['published-print']
            self.assertEqual(crossref('10.0000/one')['year'], 2016)

    def test_an_article_on_the_subject_is_shown_even_if_no_passage_of_it_was(self):
        for n in range(12):
            make_pdf(self.folder / f'near{n}.pdf', article(f'Imaginary note number {n} on towns', 'Blue counter increase, blue counter units after two weeks. ' * 4))
        make_pdf(self.folder / 'against.pdf', ['Blue counter increase after two weeks was not found\n' + 'Towns were visited by nobody. ' * 14 + '\nNothing changed in this imaginary trial.\n'
                                              'Keywords: towns\nIntroduction\n' + 'filler words here ' * 40, 'Results\nNo change.'])
        self.load()
        found = answers.find(self.root, 'p', QUESTION, TERMS)
        near = {row['citation']: row for row in found['about_it']}
        self.assertIn('against', near)
        self.assertIn('Nothing changed', near['against']['abstract_end'])
        one = next(s for s in answers.library(self.root, 'p') if s.get('doi'))
        marker = f'[EZ:pdf-{one["content_sha256"][:12]}-p2]: '
        # What is near the subject and the answer leaves out is said to the agent and shown to the person.
        given = answers.answer(self.root, 'p', QUESTION, 'Subió de 12 a 30 unidades.', [marker + RESULT])
        self.assertIn('against', [row['citation'] for row in given['not_cited']])
        self.assertIn('not_cited', given['must_do'])
        page = (self.root.parent / 'projects' / 'p' / 'bibliografia.html').read_text(encoding='utf-8')
        self.assertIn('cercanos al tema, que esta respuesta no cita', page)

    def test_a_review_left_out_is_read_before_delivering(self):
        make_pdf(self.folder / 'review.pdf', article('A systematic review of blue counter increase', 'Blue counter units. ' * 3))
        self.load()
        one = next(s for s in answers.library(self.root, 'p') if s.get('doi'))
        answers.find(self.root, 'p', QUESTION, TERMS)
        given = answers.answer(self.root, 'p', QUESTION, 'Subió de 12 a 30.', [f'[EZ:pdf-{one["content_sha256"][:12]}-p2]: ' + RESULT])
        self.assertEqual([row['citation'] for row in given['not_cited'] if row.get('review')], ['review'])
        self.assertTrue(given['must_do'].startswith('Antes de entregarla: review'))

    def test_a_question_searched_and_never_registered_is_named(self):
        self.load()
        answers.find(self.root, 'p', '¿Bajó el contador rojo?', ['red counter fell'])
        given = answers.answer(self.root, 'p', QUESTION, 'Subió de 12 a 30 unidades.', [self.marker() + RESULT])
        self.assertEqual(given['searched_without_outcome'], ['¿Bajó el contador rojo?'])

    def test_a_marker_inside_the_text_is_explained(self):
        self.load()
        self.refuses('solo en --quote', 'Subió de 12 a 30 unidades [EZ:pdf-000000000000-p2].', [self.marker() + RESULT])

    def test_an_answer_needs_its_sentence_on_its_page_and_survives_a_new_conversation(self):
        self.load()
        marker = self.marker()
        saved = answers.answer(self.root, 'p', QUESTION, 'Subió de 12 a 30.', [marker + RESULT])
        self.assertEqual((saved['status'], saved['quotes'][0]['page']), ('answered', 2))
        self.assertIn('Example', saved['quotes'][0]['source']['citation'])
        # An agent that follows the instructions brings its formulations; that is not asking for a new search.
        later = answers.find(self.root, 'p', QUESTION, TERMS)
        self.assertEqual(later['already_answered']['text'], 'Subió de 12 a 30.')
        self.assertNotIn('candidates', later)
        self.assertIn('candidates', answers.find(self.root, 'p', QUESTION, TERMS, again=True))
        # The same question with no word in common is recognised by the articles on its subject.
        self.assertNotIn('asked_before', answers.find(self.root, 'p', '¿Creció aquel medidor celeste?', TERMS))
        with patch.object(answers, 'ABOUT_IT', 1):
            other = answers.find(self.root, 'p', '¿Creció aquel medidor celeste?', TERMS)
            self.assertNotIn('asked_before', other)
            answers.answer(self.root, 'p', QUESTION, 'Subió de 12 a 30.', [self.marker() + RESULT])
            other = answers.find(self.root, 'p', '¿Creció aquel medidor celeste?', TERMS)
            self.assertEqual([row['text'] for row in other['asked_before']], ['Subió de 12 a 30.'])
            # What was asked in other words and answered is not left over.
            self.assertEqual(answers.unrecorded(self.root, 'p'), [])
        # Nothing changed, so it is served at once; searching again is asked for with --terms.
        self.assertNotIn('candidates', later)
        self.assertEqual(answers.find(self.root, 'p', '¿Cuánto subió ese contador azul?', TERMS)['asked_before'][0]['question'], QUESTION)
        make_pdf(self.folder / 'four.pdf', article('Fourth imaginary study', 'A blue counter that never moved at all.'))
        self.load()
        later = answers.find(self.root, 'p', QUESTION)
        self.assertEqual((later['already_answered']['articles_added_since'], 'candidates' in later), (1, True))
        page = (self.root.parent / 'projects' / 'p' / 'bibliografia.html').read_text(encoding='utf-8')
        self.assertIn(RESULT, page)
        self.assertIn('#page=2', page)

    def test_what_can_be_proved_wrong_is_refused(self):
        self.load()
        self.refuses('Primero busca', 'Subió.', ['[EZ:pdf-000000000000-p1]: ' + RESULT])
        marker = self.marker()
        self.refuses('no está tal cual', 'Bajó.', [marker + RESULT.replace('rose', 'fell')])
        self.refuses('Está en la página', 'Subió.', [self.marker(3) + RESULT])
        self.refuses('cita su afirmación: 31', 'Subió a 31.', [marker + RESULT])
        self.refuses('lista de referencias', 'Bajó.', [self.marker(3) + 'The red counter fell by 99 units in a fictional town.'])
        self.refuses('no es un artículo', 'Subió.', ['[EZ:pdf-000000000000-p1]: ' + RESULT])
        self.refuses('al menos seis palabras', 'Subió.', [marker + 'The blue counter rose'])
        self.refuses('al menos un --quote', 'Subió.')

    def test_every_statement_names_its_sentence_and_waits_for_a_second_reader(self):
        self.load()
        other = 'This is a second sentence with the number 7 in it.'
        make_pdf(self.folder / 'five.pdf', article('Fifth imaginary study', other))
        self.load()
        one = self.marker() + RESULT
        two = next(c['marker'] for c in answers.find(self.root, 'p', QUESTION, ['second sentence number'])['candidates']
                   if other in ' '.join(c['text'].split())).rsplit('-p', 1)[0] + '-p2]: ' + other
        self.refuses('no dice de qué frase sale', 'Subió de 12 a 30 [1]. Y siete [2]. Además, baja.', [one, two])
        self.refuses('exactamente de [1] a [2]', 'Subió de 12 a 30 [1].', [one, two])
        # The 7 is quoted, but not in the sentence this statement names.
        self.refuses('cita su afirmación: 7', 'Subió 7 [1]. Hay otra frase [2].', [one, two])
        answers.answer(self.root, 'p', QUESTION, 'Bajó de 30 a 12 [1]. Hay un 7 [2].', [one, two])
        given = answers.check(self.root, 'p')
        pending = given['pending']
        self.assertIn('Fifth imaginary study', given['article_starts'][pending[1]['quotes'][0]['article']])
        self.assertEqual([p['quotes'][0]['quote'] for p in pending], [RESULT, other])
        self.assertNotIn(QUESTION, json.dumps(pending, ensure_ascii=False))
        page = self.root.parent / 'projects' / 'p' / 'bibliografia.html'
        self.assertIn('sin segunda lectura', page.read_text(encoding='utf-8'))
        read = answers.check(self.root, 'p', [pending[0]['id'] + ': no: dice bajó y la frase dice subió', pending[1]['id'] + ': fiel'])
        self.assertEqual((read['pending'], read['objected'][0]['reason']), ([], 'dice bajó y la frase dice subió'))
        self.assertIn('la objeta', page.read_text(encoding='utf-8'))
        # Another wording is another pair: it has not been read by anybody.
        answers.answer(self.root, 'p', QUESTION, 'Subió de 12 a 30 [1]. Hay un 7 [2].', [one, two])
        self.assertEqual(len(answers.check(self.root, 'p')['pending']), 2)
        with self.assertRaises(ContractError):
            answers.check(self.root, 'p', [pending[0]['id'] + ': fiel'])

    def test_not_found_needs_two_searches_and_a_way_to_get_it(self):
        self.load()
        answers.find(self.root, 'p', QUESTION, TERMS[:1])
        gap = {'not_found': True, 'missing': 'El contador en otra ciudad.'}
        self.refuses('dos formulaciones', **gap, search=['blue counter other town'])
        answers.find(self.root, 'p', QUESTION, TERMS[1:])
        self.refuses('al menos una en inglés', **gap, search=['contador azul en otra ciudad'])
        self.refuses('Di qué falta', not_found=True, search=['blue counter other town'])
        self.refuses('sin --text', 'Subió.', **gap)
        saved = answers.answer(self.root, 'p', QUESTION, **gap, search=['blue counter other town'])
        self.assertEqual(saved['status'], 'not_found')
        self.assertIn('No prueba', saved['must_tell'])
        self.assertIn('--query openalex:"blue counter other town"', saved['next_action'])

    def test_an_edited_record_is_not_served(self):
        self.load()
        answers.answer(self.root, 'p', QUESTION, 'Subió de 12 a 30.', [self.marker() + RESULT])
        path = answers.record_path(self.root, 'p', QUESTION)
        record = json.loads(path.read_text(encoding='utf-8'))
        path.write_text(json.dumps(dict(record, text='Subió a 300.')), encoding='utf-8')
        with self.assertRaises(ContractError):
            answers.find(self.root, 'p', QUESTION)

    def test_the_map_groups_by_printed_keywords_and_names_what_they_all_cite(self):
        chart = self.load()['map']
        self.assertEqual(chart['themes'], {'blue counter': 3, 'imaginary trials': 2})
        self.assertEqual([(w['title'], w['cited_by']) for w in chart['cited_but_not_here']][:1],
                         [('A fictional classic about counters of every colour', 3)])


class MapTests(unittest.TestCase):
    def test_keywords_stop_where_the_list_does(self):
        self.assertEqual(printed_keywords(['Title\nKeywords: the blue effect, green counter, Volume 9, A et al\nIntroduction\nText, more']),
                         ['blue effect', 'green counter'])
        self.assertEqual(printed_keywords(['No list here.']), [])

    def test_the_end_of_the_abstract_says_what_the_work_itself_found(self):
        page = 'Title\n' + 'Earlier reports saw a rise. ' * 15 + 'Contrary to them, we saw no rise.\nKeywords: blue counter, trials\nIntroduction\nMore'
        self.assertTrue(abstract_end([page]).endswith('Contrary to them, we saw no rise.'))
        self.assertIsNone(abstract_end(['A page without the list.']))

    def test_a_subject_of_almost_every_article_is_not_a_group(self):
        page = 'Keywords: blue counter, {}\nIntroduction\n' + 'blue counter {} ' * 4
        chart = survey({str(n): [page.format(*[('odd thing', 'even thing')[n % 2]] * 5)] for n in range(6)})
        self.assertEqual(chart['common'], ['blue counter'])
        self.assertEqual({t['name']: len(t['articles']) for t in chart['themes']}, {'even thing': 3, 'odd thing': 3})

    def test_a_journal_is_not_a_work_everybody_cites(self):
        lists = {str(n): CITED + ' (2010). Annals of quite imaginary counters. ' * 4 for n in range(3)}
        self.assertEqual([w['year'] for w in absent_works(lists, [])], [2011])

    def test_a_work_already_in_the_folder_is_not_missing(self):
        lists = {str(n): CITED for n in range(3)}
        self.assertEqual(absent_works(lists, [])[0]['year'], 2011)
        self.assertEqual(absent_works(lists, ['A fictional classic about counters of every colour']), [])
        self.assertEqual(absent_works(dict(list(lists.items())[:2]), []), [])

    def test_the_work_is_found_in_any_reference_style(self):
        title = 'A fictional classic about counters of every colour'
        lists = {'apa': f'Example, A. (2011). {title}. Imaginary Journal, 1, 1-9.',
                 'vancouver': '1. Example A, Other B. ' + title.replace('counters of', 'counters\r\nof') + '. Imag J. 2011;1:1-9.',
                 'ieee': f'[1] A. Example and B. Other, “{title},” Imag. J., vol. 1, 2011.',
                 'colon': f'1) Example A, Other B: {title}. Imag J, 2011, 1: 1-9.'}
        self.assertEqual(absent_works(lists, []), [{'title': title, 'year': 2011, 'cited_by': sorted(lists)}])
        self.assertEqual(absent_works({k: v for k, v in lists.items() if k != 'apa'}, [])[0]['title'], title)

    def test_the_same_work_with_and_without_its_subtitle_is_one(self):
        short, long = 'Example A. Fictional counters of every colour', ': a review of imaginary trials'
        lists = {str(n): f'1. {short}{long if n < 3 else ""}. Imag J. 2011;1:1-9.' for n in range(6)}
        found = absent_works(lists, [])
        self.assertEqual([len(w['cited_by']) for w in found], [6])

    def test_a_title_inside_a_longer_one_is_another_work(self):
        lists = {str(n): '1. Example A. Fictional counters for the blue effect. Imag J. 2011;1:1-9.' for n in range(3)}
        lists['9'] = '1. Other B. Supervised fictional counters for the blue effect in adults. Imag J. 2015;1:1-9.'
        self.assertEqual(absent_works(lists, [])[0]['cited_by'], ['0', '1', '2'])

    def test_an_article_without_a_record_is_still_in_the_folder(self):
        lists = {str(n): CITED for n in range(3)}
        front = 'Imaginary Journal\r\nA Fictional Classic About\r\nCounters of Every Colour\r\nA. Example'
        self.assertEqual(absent_works(lists, ['archivo-3.pdf'], fronts=[front]), [])


if __name__ == '__main__':
    unittest.main()
