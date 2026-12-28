"""Pointing at a folder, reading its map, and asking it. Every PDF here is synthetic."""
from pathlib import Path
import json
import re
import tempfile
import unittest
from unittest.mock import patch

from ez import answers
from ez.adding import add
from ez.contracts import ContractError
from ez.themes import absent_works, printed_keywords, survey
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

    def marker(self, page=2, name='one.pdf'):
        """How the agent names a page: the short id of the article, as find gives it."""
        from hashlib import sha256
        return answers.ids(answers.library(self.root, 'p'))[sha256((self.folder / name).read_bytes()).hexdigest()] + f'-p{page}: '

    def search(self, terms=TERMS, question=QUESTION, **more):
        return answers.find(self.root, 'p', question, terms, **more)

    def settle(self, question=QUESTION):
        """Set aside whatever an answer left undecided, and read what it wrote."""
        left = answers.answer(self.root, 'p', question, set_aside=['nombra el tema: ' + self.marker().split('-')[0]]).get('undecided', [])
        if left:
            answers.answer(self.root, 'p', question, set_aside=['nombra el tema: ' + ', '.join(row['id'] for row in left)])
        return self.read()

    def read(self, verdict='fiel'):
        sheet = answers.check(self.root, 'p', show=True).get('sheet', '')
        names = re.findall(r'^([0-9a-f]{8})$', sheet, re.M)
        return answers.check(self.root, 'p', [f'{name}: {verdict}' for name in names], reader='otro lector') if names else None

    def page(self):
        return (self.root.parent / 'projects' / 'p' / 'bibliografia.html').read_text(encoding='utf-8')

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

    def test_the_same_articles_are_not_loaded_in_another_project_by_mistake(self):
        self.load()
        with self.assertRaisesRegex(ContractError, 'proyecto «p»'):
            add(self.root, 'the-same-with-another-name', self.folder, lookup=self.lookup)
        self.assertEqual(add(self.root, 'apart', self.folder, lookup=self.lookup, separate=True)['added'], 3)
        # Another folder that shares one article is another subject.
        for name in ('two.pdf', 'more/three.pdf'):
            (self.folder / name).unlink()
        for n in range(3):
            make_pdf(self.folder / f'town{n}.pdf', article(f'Imaginary towns, part {n}', 'Nobody lives there. ' * 4))
        self.assertEqual(add(self.root, 'towns', self.folder, lookup=self.lookup)['added'], 4)

    def test_a_record_is_taken_only_when_the_page_prints_its_title(self):
        wrong = dict(self.lookup('10.0000/one'), title='Another work with a different title altogether')
        self.assertIn('one.pdf', self.load(lambda doi: wrong)['without_record'])
        source = next(s for s in answers.library(self.root, 'p') if not s.get('doi') and 'authors' not in s)
        self.assertNotIn('Example', answers.about(source)['citation'])
        # With the right record later, the same file is completed instead of entering twice.
        improved = self.load()
        self.assertEqual((improved['added'], improved['articles_in_project']), (1, 3))
        self.assertNotIn('one.pdf', improved['without_record'])

    def test_an_author_s_own_copy_is_known_by_its_whole_title_and_every_author(self):
        from ez.acquisition import header_identity
        record = {'title': 'First imaginary study of slow counters', 'authors': [{'family': 'Pérez'}, {'family': 'Li'}], 'doi': '10.0000/journal'}
        page = 'First Imaginary Study of Slow Counters\nAna Pérez, Wei Li\nUniversity of Nowhere\nAbstract\n'
        for text, identity in ((page, 'verified'), ('arXiv:2501.00001v1\n' + page + '10.48550/arxiv.2501.00001', 'verified'),
                               (page + 'https://doi.org/10.1145/nnnnnnn.nnnnnnn', 'verified'), (page + 'We study error correction in counters.', 'verified'),
                               (page.replace('Wei Li', 'and others'), 'needs_review'), (page.replace('Slow ', ''), 'needs_review'),
                               (page + 'doi: 10.0000/another', 'needs_review'), ('Comment on ' + page, 'needs_review'),
                               ('Correction to: ' + page, 'needs_review'), ('CORRECTION\n' + page, 'needs_review'), ('Erratum\n' + page, 'needs_review')):
            self.assertEqual(header_identity(text, {}, record), identity, text)
        # Its own DOI cut at the end of a line, the number of one version in Zenodo, and a record that has no DOI to contradict.
        for doi, printed, identity in (('10.0000/qj.v6i3.72', '10.0000/qj.\nv6i3.72', 'verified'), ('10.5281/zenodo.111', '10.5281/zenodo.112', 'verified'),
                                       (None, '10.0000/any', 'verified'), ('10.5281/zenodo.111', '10.0000/zenodo.112', 'needs_review')):
            self.assertEqual(header_identity(page + 'doi: ' + printed + ' ', {}, dict(record, doi=doi)), identity, printed)
        self.assertEqual(header_identity(page.replace('Wei Li', 'and others') + 'doi: 10.0000/any', {}, dict(record, doi=None)), 'needs_review')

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

    def test_the_doi_printed_only_in_the_line_that_says_how_to_cite(self):
        title = 'An imaginary study that declares itself at the end'
        last = '\nCited, C.: Another fictional work. doi:10.0000/other\n'
        for number, line in enumerate(('doi:10.0000/late\nCite this article as: Example: ' + title,
                                       'How to cite this article: Example, A. ' + title + '. Imaginary Journal 6; doi: 10.0000/late (2016).')):
            make_pdf(self.folder / f'late{number}.pdf', [title + '\nIntroduction\nNothing here names it.', 'More.', 'References' + last + line])
        asked = []
        answers_ = add(self.root, 'late', self.folder, lookup=lambda doi: asked.append(doi) or dict(self.lookup(doi), title=title))
        self.assertNotIn('10.0000/other', asked)
        self.assertEqual(asked.count('10.0000/late'), 2)
        self.assertNotIn('late0.pdf', answers_['without_record'])

    def test_tables_and_lettered_appendices_after_the_references_are_the_article_s_own(self):
        listed = 'References\nOther, B. (2012). The red counter fell by 99 units in a fictional town.'
        pages = ['A study\nBody.', listed, '12 Table 1: Properties of the blue counter\nIt weighs 40 grams in every trial.', 'Its colour did not change.',
                 'References\nOther, C. (2013). One more.\nFigure 3. A caption inside the list.', 'Still the list.\nA.3 Survey questions\nHow blue was it?']
        body = answers.body_pages(pages)
        self.assertEqual([number for number in body if body[number].strip()], [1, 3, 4, 6])
        self.assertNotIn('Still the list', body[6])
        self.assertIn('How blue was it?', body[6])

    def test_the_year_is_the_one_in_print(self):
        from ez.adding import crossref
        item = {'title': ['A title'], 'issued': {'date-parts': [[2016, 11]]}, 'published-print': {'date-parts': [[2017, 3]]}}
        with patch('requests.get') as get:
            get.return_value.json.return_value = {'message': item}
            self.assertEqual(crossref('10.0000/one')['year'], 2017)
            del item['published-print']
            self.assertEqual(crossref('10.0000/one')['year'], 2016)

    def test_every_article_that_matches_has_a_row_and_none_is_left_out_in_silence(self):
        for n in range(12):
            make_pdf(self.folder / f'near{n}.pdf', article(f'Imaginary note number {n} on towns', 'Blue counter increase, blue counter units after two weeks. ' * 4))
        make_pdf(self.folder / 'apart.pdf', article('A town with nothing in it', 'Nobody measured anything here. ' * 4))
        self.load()
        whole = self.search()
        self.assertEqual((whole['matching'], len(whole['articles']), 'next_batch' in whole), (13, 13, False))
        self.assertEqual(len(whole['barely_match']), 3)
        self.assertTrue(all(row['passages'] for row in whole['articles']))
        # What does not fit in one answer is announced, with the command that brings it, until there is none.
        with patch.object(answers, 'BATCH', 2500):
            seen, start = [], 0
            while True:
                part = self.search(start=start)
                seen += [row['id'] for row in part['articles']]
                start += len(part['articles'])
                if 'next_batch' not in part:
                    break
                self.assertIn(f'--from {start}', part['next_batch'])
                self.assertIn('sin mostrar', part['next_action'])
        self.assertGreater(start, len(part['articles']))
        self.assertEqual(seen, [row['id'] for row in whole['articles']])

    def test_an_article_about_something_else_is_only_named(self):
        make_pdf(self.folder / 'apart.pdf', ['A town with nothing in it\nNobody measured anything here. ' + 'Streets were empty again. ' * 6])
        self.load()
        found = self.search()
        self.assertEqual(found['matching'], 3)
        self.assertEqual([name[7:] for name in found['barely_match']], ['A town with nothing in it Nobody measured anything here. Streets were empty again. '[:83]])

    def test_an_article_without_a_record_shows_how_it_begins(self):
        self.load()
        rows = {row['citation']: row for row in self.search()['articles']}
        self.assertTrue(rows['two']['starts_with'].startswith('Second imaginary study'))
        self.assertIn('First imaginary study', next(row['title'] for name, row in rows.items() if 'Example' in name))
        self.assertIn('empieza: Second imaginary study', self.page())

    def test_the_text_folder_holds_what_the_check_compares_with(self):
        self.load()
        folder = Path(self.search()['texts'])
        self.assertEqual(len(list(folder.glob('*.txt'))), 3)
        name = self.marker().split('-')[0]
        text = (folder / f'{name}.txt').read_text(encoding='utf-8')
        self.assertIn(f'===== {name}-p2 =====', text)
        self.assertIn(f'===== {name}-p3 (lista de referencias) =====', text)
        self.assertIn(RESULT, ' '.join(text.split()))
        (folder / 'gone.txt').write_text('an article that is no longer here', encoding='utf-8')
        self.search()
        self.assertFalse((folder / 'gone.txt').exists())

    def test_an_answer_waits_until_every_matching_article_is_decided(self):
        self.load()
        self.search()
        given = answers.answer(self.root, 'p', QUESTION, 'Subió de 12 a 30 unidades.', [self.marker() + RESULT])
        self.assertEqual((given['ready'], sorted(row['citation'] for row in given['undecided'])), (False, ['three', 'two']))
        self.assertIn('no la entregues', given['next_action'])
        self.assertIn('Sin terminar: 2 artículos', self.page())
        # Asked again in another conversation, it says what is missing instead of passing for finished.
        again = self.search()
        self.assertEqual((again['already_answered']['ready'], sorted(row['citation'] for row in again['articles'])), (False, ['three', 'two']))
        two, three = (self.marker(name=name).split('-')[0] for name in ('two.pdf', 'more/three.pdf'))
        given = answers.answer(self.root, 'p', QUESTION, set_aside=[f'solo nombra el contador: {two}, {three}'])
        self.assertEqual((given['ready'], given['account']['undecided'], given['account']['set_aside']), (False, 0, 2))
        self.assertIn('segunda lectura', given['next_action'])
        # Read, it comes whole and ready to be told, with the marker written by EZ.
        read = self.read()
        self.assertEqual(read['ready'], [QUESTION])
        told = read['deliver'][0]
        quote = told['statements'][0]['quotes'][0]
        self.assertEqual((told['statements'][0]['text'], quote['quote'], quote['page'], quote['file']), ('Subió de 12 a 30 unidades.', RESULT, 2, 'one.pdf'))
        self.assertRegex(quote['marker'], r'^\[EZ:pdf-[0-9a-f]{12}-p2\]$')
        self.assertEqual(told['account']['set_aside'], {'solo nombra el contador': [f'{two} two', f'{three} three']})
        self.assertIn('solo nombra el contador: two, three', self.page())
        self.refuses('motivo en dos palabras', set_aside=[f'no: {two}'])
        self.refuses('no es un artículo', set_aside=['habla de otra cosa: 000000'])

    def test_articles_can_be_set_aside_while_reading(self):
        self.load()
        self.search()
        given = answers.answer(self.root, 'p', QUESTION, set_aside=['solo lo nombra: ' + self.marker(name='two.pdf').split('-')[0]])
        self.assertEqual((given['status'], len(given['undecided'])), ('searching', 2))
        self.assertEqual(len(self.search()['articles']), 2)

    def test_a_question_searched_and_never_registered_is_named(self):
        self.load()
        answers.find(self.root, 'p', '¿Bajó el contador rojo?', ['red counter fell'])
        self.search()
        given = answers.answer(self.root, 'p', QUESTION, 'Subió de 12 a 30 unidades.', [self.marker() + RESULT])
        self.assertEqual(given['searched_without_outcome'], ['¿Bajó el contador rojo?'])

    def test_a_marker_inside_the_text_is_explained(self):
        self.load()
        self.search()
        self.refuses('solo en --quote', 'Subió de 12 a 30 unidades [EZ:pdf-000000000000-p2].', [self.marker() + RESULT])

    def test_an_answer_needs_its_sentence_on_its_page_and_survives_a_new_conversation(self):
        self.load()
        self.search()
        saved = answers.answer(self.root, 'p', QUESTION, 'Subió de 12 a 30.', [self.marker() + RESULT])
        self.assertEqual((saved['status'], saved['ready'], 'statements' in saved), ('answered', False, False))
        self.assertIn('Example', self.settle()['deliver'][0]['statements'][0]['quotes'][0]['citation'])
        # An agent that follows the instructions brings its formulations; that is not asking for a new search.
        later = self.search()
        self.assertEqual(later['already_answered']['statements'][0]['text'], 'Subió de 12 a 30.')
        self.assertNotIn('articles', later)
        self.assertEqual(len(self.search(again=True)['articles']), 3)
        # Whether another question is this one in other words is for the agent to see: it gets the ones already answered, before
        # any article, and nothing is recorded until it says that none of them is.
        other = '¿Creció aquel medidor celeste?'
        first = self.search(question=other)
        self.assertEqual((first['asked_before'], 'articles' in first), ([QUESTION], False))
        self.assertFalse(answers.record_path(self.root, 'p', other).exists())
        self.assertEqual(len(self.search(question=other, new=True)['articles']), 3)
        self.assertIn('articles', self.search(question=other))
        make_pdf(self.folder / 'four.pdf', article('Fourth imaginary study', 'A blue counter that never moved at all.'))
        self.load()
        # Of the articles added since, only the ones that match and nobody has decided on.
        later = self.search()
        self.assertEqual((later['already_answered']['articles_added_since'], [row['citation'] for row in later['articles']]), (1, ['four']))
        self.assertIn(RESULT, self.page())
        self.assertIn('#page=2', self.page())

    def test_what_can_be_proved_wrong_is_refused(self):
        self.load()
        self.refuses('Primero busca', 'Subió.', ['000000-p1: ' + RESULT])
        self.search()
        marker = self.marker()
        self.refuses('no está tal cual', 'Bajó.', [marker + RESULT.replace('rose', 'fell')])
        self.refuses('Está en la página', 'Subió.', [self.marker(3) + RESULT])
        self.refuses('cita su afirmación: 31', 'Subió a 31.', [marker + RESULT])
        self.refuses('lista de referencias', 'Bajó.', [self.marker(3) + 'The red counter fell by 99 units in a fictional town.'])
        self.refuses('no es un artículo', 'Subió.', ['[EZ:pdf-000000000000-p1]: ' + RESULT])
        self.refuses('al menos seis palabras', 'Subió.', [marker + 'The blue counter rose'])
        self.refuses('al menos un --quote', 'Subió.')
        # The marker as EZ prints it names the same page as the short id.
        def kept():
            return answers.load(answers.record_path(self.root, 'p', QUESTION))['quotes'][0]['marker']
        answers.answer(self.root, 'p', QUESTION, 'Subió.', [marker + RESULT])
        whole = kept()
        answers.answer(self.root, 'p', QUESTION, 'Subió.', [f'{whole}: {RESULT}'])
        self.assertEqual((kept(), whole[-4:]), (whole, '-p2]'))

    def test_the_digits_of_a_name_are_not_a_number(self):
        self.load()
        self.search()
        self.refuses('cita su afirmación: 5.', 'El contador TiO2 (nanoMIL-101, C60) subió 5.', [self.marker() + RESULT])
        given = answers.answer(self.root, 'p', QUESTION, 'El contador TiO2 (nanoMIL-101, C60) subió a 30.', [self.marker() + RESULT])
        self.assertEqual(given['status'], 'answered')

    def test_an_answer_can_come_in_a_file(self):
        self.load()
        self.search()
        path = self.root.parent / 'answer.json'
        path.write_text(json.dumps({'statements': [{'text': 'Subió de 12 a 30.', 'quotes': [self.marker() + RESULT]},
                                                   {'text': 'La mejora fue de 12 a 30.', 'quotes': self.marker() + RESULT}],
                                    'set_aside': {'solo nombra el contador': [self.marker(name='two.pdf').split('-')[0]]}}), encoding='utf-8')
        text, quotes, aside, missing, search, absent = answers.from_file(path)
        self.assertEqual((text, len(quotes)), ('Subió de 12 a 30. [1] La mejora fue de 12 a 30. [1]', 1))
        given = answers.answer(self.root, 'p', QUESTION, text, quotes, missing, search, absent, aside)
        self.assertEqual([row['citation'] for row in given['undecided']], ['three'])
        path.write_text('{"statements": [{"text": "Subió."}]}', encoding='utf-8')
        with self.assertRaisesRegex(ContractError, 'no se entiende'):
            answers.from_file(path)

    def test_everything_wrong_is_said_at_once_and_nothing_is_registered(self):
        self.load()
        self.search()
        with self.assertRaises(ContractError) as caught:
            answers.answer(self.root, 'p', QUESTION, 'Subió a 31 [1]. Bajó [2]. Y algo más.',
                           [self.marker() + RESULT, self.marker() + 'The blue counter never moved in any of the trials.'], missing='El rojo')
        said = str(caught.exception)
        for words in ('Hay 4 cosas', '31', 'no está tal cual', '«Y algo más.» no dice', 'al menos una en inglés'):
            self.assertIn(words, said)
        self.assertNotIn('status', answers.load(answers.record_path(self.root, 'p', QUESTION)))

    def test_every_statement_names_its_sentence_and_waits_for_a_second_reader(self):
        other = 'This is a second sentence with the number 7 in it.'
        make_pdf(self.folder / 'five.pdf', article('Fifth imaginary study', other))
        self.load()
        self.search()
        one, two = self.marker() + RESULT, self.marker(name='five.pdf') + other
        self.refuses('no dice de qué frase sale', 'Subió de 12 a 30 [1]. Y siete [2]. Además, baja.', [one, two])
        self.refuses('exactamente de [1] a [2]', 'Subió de 12 a 30 [1].', [one, two])
        # The 7 is quoted, but not in the sentence this statement names.
        self.refuses('cita su afirmación: 7', 'Subió 7 [1]. Hay otra frase [2].', [one, two])
        answers.answer(self.root, 'p', QUESTION, 'Bajó de 30 a 12 [1]. Hay un 7 [2].', [one, two])
        given = answers.check(self.root, 'p')
        sheet = Path(given['sheet']).read_text(encoding='utf-8')
        self.assertEqual(given['unread'], 2)
        for words in ('Fifth imaginary study', RESULT, other, 'afirma: Bajó de 30 a 12'):
            self.assertIn(words, sheet)
        self.assertNotIn(QUESTION, sheet)
        self.assertIn('sin segunda lectura', self.page())
        # The reader writes a file; the agent hands over who read and where.
        first, second = re.findall(r'^([0-9a-f]{8})$', sheet, re.M)
        verdicts = Path(re.search(r'Escribe en (.+?) una línea', sheet)[1])
        verdicts.write_text(f'{first}: no: dice bajó y la frase dice subió\n\n{second}: fiel\n', encoding='utf-8')
        with self.assertRaisesRegex(ContractError, '--reader'):
            answers.check(self.root, 'p', file=verdicts)
        read = answers.check(self.root, 'p', reader='subagente económico', file=verdicts)
        self.assertEqual((read['unread'], read['objected'][0]['reason'], verdicts.exists()), (0, 'dice bajó y la frase dice subió', False))
        self.assertIn('la objeta', self.page())
        # Said the same again, the objection stays; in other words it is another pair, and the one that did not change keeps its reading.
        answers.answer(self.root, 'p', QUESTION, 'Bajó de 30 a 12 [1]. Hay un 7 [2].', [one, two])
        self.assertEqual(len(answers.check(self.root, 'p')['objected']), 1)
        answers.answer(self.root, 'p', QUESTION, 'Subió de 12 a 30 [1]. Hay un 7 [2].', [one, two])
        self.assertEqual((answers.check(self.root, 'p')['unread'], answers.check(self.root, 'p')['objected']), (1, []))
        with self.assertRaisesRegex(ContractError, 'ya no existen'):
            answers.check(self.root, 'p', [first + ': fiel'], reader='yo')
        self.assertEqual(self.settle()['ready'], [QUESTION])
        self.assertIn('fiel a su frase (otro lector, subagente económico)', self.page())

    def test_not_found_needs_every_matching_article_decided_and_a_way_to_get_it(self):
        self.load()
        self.search(TERMS[:1])
        gap = {'not_found': True, 'missing': 'El contador en otra ciudad.'}
        self.refuses('dos formulaciones', **gap, search=['blue counter other town'])
        self.search(TERMS[1:])
        self.refuses('al menos una en inglés', **gap, search=['contador azul en otra ciudad'])
        self.refuses('Di qué falta', not_found=True, search=['blue counter other town'])
        # A false «it is not there» was registered with nobody having read anything (2026-12-27).
        self.refuses('3 artículos que coinciden y nadie decidió', **gap, search=['blue counter other town'])
        every = 'no nombra otra ciudad: ' + ', '.join(self.marker(name=name).split('-')[0] for name in ('one.pdf', 'two.pdf', 'more/three.pdf'))
        saved = answers.answer(self.root, 'p', QUESTION, **gap, search=['blue counter other town'], set_aside=[every])
        self.assertEqual((saved['status'], saved['ready']), ('not_found', True))
        self.assertIn('No prueba', saved['must_tell'])
        self.assertIn('--query openalex:"blue counter other town"', saved['to_get_it'])
        # The nearest thing goes with its sentence, and it is still a «not found».
        near = answers.answer(self.root, 'p', QUESTION, 'Lo más cercano: subió de 12 a 30.', [self.marker() + RESULT], **gap, search=['blue counter town'])
        self.assertEqual((near['status'], near['ready']), ('not_found', False))
        told = self.read()['deliver'][0]
        self.assertEqual((told['status'], told['statements'][0]['quotes'][0]['page']), ('not_found', 2))

    def test_an_edited_record_is_not_served(self):
        self.load()
        self.search()
        answers.answer(self.root, 'p', QUESTION, 'Subió de 12 a 30.', [self.marker() + RESULT])
        path = answers.record_path(self.root, 'p', QUESTION)
        record = json.loads(path.read_text(encoding='utf-8'))
        path.write_text(json.dumps(dict(record, text='Subió a 300.')), encoding='utf-8')
        with self.assertRaises(ContractError):
            answers.find(self.root, 'p', QUESTION)

    def test_the_page_groups_by_printed_keywords_and_names_what_they_all_cite(self):
        self.assertNotIn('map', self.load())
        page = self.page()
        self.assertIn('blue counter (3)', page)
        self.assertIn('A fictional classic about counters of every colour', page)


class MapTests(unittest.TestCase):
    def test_keywords_stop_where_the_list_does(self):
        self.assertEqual(printed_keywords(['Title\nKeywords: the blue effect, green counter, Volume 9, A et al\nIntroduction\nText, more']),
                         ['blue effect', 'green counter'])
        self.assertEqual(printed_keywords(['No list here.']), [])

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
