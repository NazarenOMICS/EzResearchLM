"""The cited paragraph: EZ writes every citation and refuses the ones that would not hold. Every PDF and record is synthetic."""
import json
from pathlib import Path
import re
import shutil
import tempfile
import unittest

from ez import paragraph, support
from ez.adding import add, by_title
from ez.answers import library
from ez.contracts import ContractError
from local_pdf_fixture import make_pdf
import test_support
from test_support import AGAINST, CLAIM, FOUND, NAMED, OTHER, TAKEN
import test_v6_rules

PEOPLE = {'found': [{'family': 'Pérez', 'given': 'Ana María'}, {'family': 'Li', 'given': 'Wei'}, {'family': 'Doe', 'given': 'J.'}],
          'against': [{'family': 'Zuñiga', 'given': 'Jean-Luc'}],
          'taken': [{'family': 'Pérez', 'given': 'Ana María'}, {'family': 'Rossi', 'given': 'B'}, {'family': 'Doe', 'given': 'J.'}],
          'named': [{'family': 'Quiet', 'given': 'Q'}]}


def lookup(doi):
    name = doi.partition('/')[2]
    return {'title': f'Imaginary study called {name}', 'authors': PEOPLE[name], 'year': 2011, 'doi': doi, 'journal': 'Journal of Fiction',
            'volume': '7', 'issue': '2', 'pages': '10-19'} if name in PEOPLE else None


class ParagraphTests(unittest.TestCase):
    say, judge, sha, ALL = (getattr(test_support.SupportTests, name) for name in ('say', 'judge', 'sha', 'ALL'))

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root, self.papers, self.file = Path(temporary.name) / 'runs', Path(temporary.name) / 'papers', Path(temporary.name) / 'say.txt'
        self.papers.mkdir()
        for name, sentence in (('found', FOUND), ('taken', TAKEN), ('against', AGAINST), ('named', NAMED), ('other', OTHER)):
            self.paper(name, sentence)
        self.load()
        self.say()
        self.judge(**self.ALL)

    def paper(self, name, sentence, first=''):
        make_pdf(self.papers / f'{name}.pdf', [f'{first}Imaginary study called {name}\ndoi: 10.0000/{name}\nIntroduction\nA fictional town.',
                                               f'Results\n{sentence} Nothing else happened there.\nConclusions\nThe {name} study ends here.'])

    def load(self):
        add(self.root, 'p', self.papers, lookup=lookup)

    def compose(self, text, using=lookup, verdict='fiel'):
        name = support.digest(CLAIM)[:8]
        text = re.sub(r'<(\w+)>', lambda m: support.pair_key(name, self.sha(m[1])), text)
        held = library(self.root, 'p')
        value = paragraph.compose(self.root, 'p', text, held, 'p', using)
        if value.get('sheet') and verdict:
            self.read(value['sheet'], verdict)
            value = paragraph.compose(self.root, 'p', text, held, 'p', using, reader='otro lector')
        return value

    @staticmethod
    def read(sheet, verdict):
        text = Path(sheet).read_text(encoding='utf-8')
        Path(re.search(r'Escribe en (.+?\.txt) una línea', text)[1]).write_text(
            '\n'.join(f'{name}: {verdict}' for name in re.findall(r'^\[([0-9a-f]{8})\]', text, re.M)), encoding='utf-8')

    def refused(self, text):
        value = self.compose(text)
        self.assertFalse(value['valid'], value)
        self.assertNotIn('file', value)
        return ' '.join(value['problems'])

    GOOD = 'En ensayos cálidos el contador azul sube de 12 a 30 unidades [EZ:<found>, <taken>]. En cambio, [EZ:en texto <against>] halló que no sube [EZ:<against>].'

    def test_ez_writes_the_citations_and_the_references(self):
        value = self.compose(self.GOOD)
        self.assertTrue(value['valid'], value)
        # Two works that would both read «Pérez et al., 2011» are told apart, and what is second hand says so.
        self.assertEqual(value['text'], 'En ensayos cálidos el contador azul sube de 12 a 30 unidades (Example, 2011, citado en Pérez et al., 2011b; Pérez et al., 2011a). '
                                        'En cambio, Zuñiga (2011) halló que no sube.')
        self.assertEqual(value['references'][0], 'Pérez, A. M., Li, W. y Doe, J. (2011a). Imaginary study called found. *Journal of Fiction*, *7*(2), 10–19. '
                                                 'https://doi.org/10.0000/found')
        self.assertTrue(value['references'][2].startswith('Zuñiga, J.-L. (2011). '))
        self.assertEqual(value['second_hand'][0]['read_in'], 'Pérez et al., 2011b')
        written = Path(value['file']).read_text(encoding='utf-8')
        for part in (value['text'], '## Referencias', f'Pérez et al., 2011a, p. 2: lo halló ({test_support.SEEN}). «{FOUND}»', 'Zuñiga, 2011, p. 2: halló lo contrario'):
            self.assertIn(part, written)
        self.assertNotIn('[EZ:', written)
        self.assertIn('volume = {7}', Path(value['file']).with_suffix('.bib').read_text(encoding='utf-8'))
        # Without connection another day, the references are the same.
        self.assertEqual(self.compose(self.GOOD, using=lambda doi: None)['references'], value['references'])

    def test_an_article_read_in_its_arxiv_copy_is_said_since_its_pages_are_not_the_journal_s(self):
        self.assertNotIn('other_versions_read', self.compose(self.GOOD))
        self.root = self.papers.parent / 'other-runs'
        self.paper('against', AGAINST, first='arXiv:2501.00001v2 [cs.SE] 9 Apr 2025\n')
        self.paper('found', FOUND, first='As arXiv:2501.00002 said before.\n')
        self.load()
        self.say()
        self.judge(**self.ALL)
        value = self.compose(self.GOOD)
        self.assertEqual(value['other_versions_read'], [{'citation': 'Zuñiga, 2011', 'read': 'arXiv:2501.00001v2'}])
        self.assertIn('Zuñiga, 2011 (arXiv:2501.00001v2)', Path(value['file']).read_text(encoding='utf-8'))
        source = next(source for source in library(self.root, 'p') if source['doi'] == '10.0000/against')
        self.assertIsNone(paragraph.another_version(self.root, {**source, 'doi': '10.48550/arxiv.2501.00001'}))

    def test_nothing_is_delivered_until_another_reader_compared_each_sentence_with_its_studies(self):
        value = self.compose(self.GOOD, verdict=None)
        self.assertEqual((value['valid'], value['ready'], value['unread']), (True, False, 2))
        self.assertNotIn('text', value)
        sheet = Path(value['sheet']).read_text(encoding='utf-8')
        # The sentence as it will be read, the study's own inside its page, and what the article is; never the question.
        self.assertIn('Zuñiga (2011) halló que no sube.', sheet)
        self.assertIn(f'»{FOUND}« Nothing else happened there.', sheet)
        self.assertIn('Zuñiga, 2011: CLASE: experimento; no dice cuántos; medido. Imaginary study called against', sheet)
        self.assertFalse(list(self.root.rglob('*parrafo*')))
        done = self.compose(self.GOOD)
        self.assertEqual((done['ready'], done['compared_by']), (True, 'otro lector'))
        self.assertIn('(otro lector)', Path(done['file']).read_text(encoding='utf-8'))
        # What was compared is not compared again: only the sentence that changed.
        self.assertEqual(self.compose(self.GOOD.replace('halló que no sube', 'halló que ahí no sube'), verdict=None)['unread'], 1)
        # And a study that is read again and now rests on another sentence takes its sentences with it.
        self.judge(found='halló | p2: In our warm trials the blue counter rose after two weeks')
        self.assertEqual(self.compose('En ensayos cálidos el contador azul sube [EZ:<found>], y [EZ:en texto <against>] halló que no.', verdict=None)['unread'], 1)

    def test_what_the_other_reader_objects_goes_back_and_is_not_delivered(self):
        value = self.compose(self.GOOD, verdict='no: dice siempre y el estudio lo vio una vez')
        self.assertFalse(value['valid'])
        self.assertIn('la objeta: de Pérez et al., 2011a, dice siempre y el estudio lo vio una vez; de Pérez et al., 2011b,', value['problems'][0])
        self.assertFalse(self.compose(self.GOOD)['valid'])
        self.assertTrue(self.compose('Subió en ensayos cálidos [EZ:<found>], y [EZ:en texto <against>] halló que no.')['ready'])
        sheet = self.compose('Subió una vez [EZ:<found>], y [EZ:en texto <against>] halló que no.', verdict=None)['sheet']
        self.read(sheet, 'más o menos')
        value = paragraph.compose(self.root, 'p', 'Subió una vez [EZ:%s], y [EZ:en texto %s] halló que no.' % tuple(
            support.pair_key(support.digest(CLAIM)[:8], self.sha(name)) for name in ('found', 'against')), library(self.root, 'p'), 'p', lookup, reader='x')
        self.assertIn('no tiene la forma', value['rejected'][0])

    def test_the_reader_sees_how_the_study_was_done_and_not_where_its_authors_work(self):
        from ez.themes import opening
        names = 'Department of Imaginary Studies, University of Somewhere, 12 Long Street. ' * 40
        page = f'Counting blue\nA. Pérez\n{names}\nAbstract: We ran a controlled experiment with 151 clerks. ' + 'The counter rose. ' * 20 + '\nKeywords: counters\n1. Introduction\nOnce.'
        shown = opening({'title': 'Counting blue'}, [page])
        self.assertTrue(shown.startswith('Counting blue. We ran a controlled experiment with 151 clerks.'), shown[:200])
        self.assertNotIn('Long Street', shown)
        self.assertNotIn('Introduction', shown)
        # Without a heading that says where the abstract is, its first page as it comes.
        self.assertIn('ran a survey', opening({'title': 'X'}, ['X\nWe ran a survey of clerks.']))

    def test_each_study_of_a_sentence_is_judged_on_its_own(self):
        text = 'El contador azul subió [EZ:<found>], o no subió [EZ:<against>].'
        value = self.compose(text, verdict=None)
        self.assertEqual(value['unread'], 1)
        sheet = Path(value['sheet']).read_text(encoding='utf-8')
        names = re.findall(r'^\[([0-9a-f]{8})\] (\S+)', sheet, re.M)
        self.assertEqual([who for _, who in names], ['(la', 'Pérez', 'Zuñiga,'])
        target = Path(re.search(r'Escribe en (.+?\.txt) una línea', sheet)[1])
        target.write_text(f'{names[1][0]}: fiel', encoding='utf-8')
        text = re.sub(r'<(\w+)>', lambda m: support.pair_key(support.digest(CLAIM)[:8], self.sha(m[1])), text)
        again = lambda: paragraph.compose(self.root, 'p', text, library(self.root, 'p'), 'p', lookup, reader='x')
        self.assertEqual(again()['unread'], 1)
        target.write_text(f'{names[2][0]}: no: no fue un experimento\n{names[0][0]}: no: nadie dice por qué', encoding='utf-8')
        [problem] = again()['problems']
        self.assertTrue(problem.endswith('la objeta: de Zuñiga, 2011, no fue un experimento; nadie dice por qué'), problem)

    def test_a_finding_copied_up_to_just_before_its_reference_is_not_the_article_s_own(self):
        self.paper('later', 'The blue counter falls slowly in warm trials [24,26], and the town was cold. The red one fell in agreement with others [3]. The green one stayed up there, as opposed to [21]. The grey counter rose in all our warm trials. 1 Introduction Counters are old [1, 2].')
        self.load()
        support.review(self.root, 'p')
        value = self.judge(later='contradice: baja | p2: The blue counter falls slowly in warm trials')
        self.assertIn('sigue «[24,26], and the town was cold.»: lo toma de otro trabajo', value['rejected'][0])
        self.assertNotIn('rejected', self.judge(later='contradice: baja | p2: The red one fell in agreement with'))
        self.assertNotIn('rejected', self.judge(later='contradice: no baja | p2: The green one stayed up there'))
        for end in ('', '.'):
            self.assertNotIn('rejected', self.judge(later=f'halló | p2: The grey counter rose in all our warm trials{end}'))

    def test_repeating_the_folder_asks_only_about_what_has_no_record(self):
        asked = []
        self.assertEqual(add(self.root, 'p', self.papers, lookup=lambda doi: asked.append(doi))['added'], 0)
        self.assertEqual(asked, ['10.0000/other'])

    def test_a_citation_that_would_not_hold_is_refused(self):
        self.assertIn('habla del tema y no dice eso', self.refused(self.GOOD + ' Es conocido [EZ:<named>].'))
        self.assertIn('calla a los que hallaron lo contrario: Zuñiga, 2011', self.refused('En ensayos cálidos el contador azul sube [EZ:<found>].'))
        self.assertIn('calla a los que sí lo hallaron', self.refused('El contador azul no sube [EZ:<against>].'))
        self.assertIn('hallaron la contraria', self.refused('El contador azul se estudió en ensayos cálidos [EZ:<found>, <against>].'))
        self.assertIn('45 no está en la frase', self.refused(self.GOOD.replace('30', '45')))
        self.assertIn('cita escrita a mano', self.refused(self.GOOD + ' También lo vio Smith (2019).'))
        self.assertIn('no existe en este proyecto', self.refused(self.GOOD + ' Y más [EZ:00000000].'))
        self.assertIn('no es el marker de un estudio', self.refused(self.GOOD + ' Y más [EZ:qa1-1].'))
        self.assertIn('no cita ningún estudio', self.refused('El contador azul sube.'))
        # It was moved to the end of the sentence before, which was then told to rest on a study it had nothing to do with.
        self.assertIn('empieza una oración. Para nombrar al estudio en ella, [EZ:en texto', self.refused(self.GOOD + ' [EZ:<found>] midió además que sube.'))

    def test_the_key_works_that_nobody_could_read_are_named_with_the_paragraph(self):
        from ez.paragraph import material
        [path] = self.root.glob('*/sources.json')
        lost = {'source_id': 'x', 'title': 'The study everyone cites', 'authors': 'Ana Barron', 'year': 2020, 'doi': '10.1/x', 'screening': 'include',
                'acquisition_status': 'manual_needed', 'validation_status': 'unknown'}
        path.write_text(json.dumps([*json.loads(path.read_text(encoding='utf-8')), dict(lost, key=True), dict(lost, title='Another', doi='10.1/y')]), encoding='utf-8')
        found = {'citation': 'Barron, 2020', 'title': 'The study everyone cites', 'doi_url': 'https://doi.org/10.1/x'}
        value = material(self.root, 'p', library(self.root, 'p'), None)
        self.assertEqual(value['key_not_read'], [found])
        self.assertIn('ni escribas como si no faltara nada', value['next_action'])
        value = self.compose(self.GOOD)
        self.assertTrue(value.get('ready'), value)
        self.assertEqual(value['key_not_read'], [found])
        self.assertIn('Barron, 2020, «The study everyone cites» (https://doi.org/10.1/x)', Path(value['file']).read_text(encoding='utf-8'))

    def test_a_figure_of_an_earlier_version_is_not_given_as_the_one_of_the_article(self):
        [path] = self.root.glob('*/sources.json')
        rows = json.loads(path.read_text(encoding='utf-8'))
        row = next(row for row in rows if row.get('content_sha256') == self.sha('found'))
        row['abstract'] = 'A study of 2011. The blue counter rose from 12 to 25 units.'
        path.write_text(json.dumps(rows), encoding='utf-8')
        # What EZ read is the publication: its abstract is not everything it found.
        self.assertTrue(self.compose(self.GOOD)['valid'])
        row['read_copy'] = 'una versión previa'
        path.write_text(json.dumps(rows), encoding='utf-8')
        said = self.refused(self.GOOD)
        self.assertIn('30 es de la versión previa que leyó EZ de Pérez et al., 2011', said)
        self.assertIn('El resumen de lo publicado dice: «The blue counter rose from 12 to 25 units.»', said)
        self.assertTrue(self.compose(self.GOOD.replace('En ensayos', 'En una versión previa, en ensayos'))['valid'])
        text = self.GOOD.replace('30 unidades [EZ:<found>, <taken>]', '25 unidades [EZ:<found>]')
        value = self.compose(text, verdict=None)
        self.assertIn('EL RESUMEN PUBLICADO DICE: «The blue counter rose from 12 to 25 units.»', Path(value['sheet']).read_text(encoding='utf-8'))
        self.assertTrue(self.compose(text)['ready'])

    def test_a_copy_without_the_doi_of_the_publication_is_told_as_such(self):
        source = next(row for row in library(self.root, 'p') if row['content_sha256'] == self.sha('found'))
        for more, told in (({}, False), ({'pdf_source': 'web'}, False), ({'pdf_source': 'web', 'doi': '10.0000/elsewhere'}, True),
                           ({'provenance': {'source_version': 'submittedVersion'}, 'doi': '10.0000/elsewhere'}, True), ({'doi': '10.0000/elsewhere'}, False)):
            with self.subTest(**more):
                self.assertEqual(bool(paragraph.another_version(self.root, {**source, 'read_copy': None, **more})), told)

        # No index said which version it was; its own first page did.
        make_pdf(self.papers / 'series.pdf', ['Fictional Institute Working Papers No. 7\nImaginary study called series\nIntroduction\nA town.', f'Results\n{FOUND}'])
        self.load()
        source = next(row for row in library(self.root, 'p') if row['content_sha256'] == self.sha('series'))
        self.assertTrue(paragraph.another_version(self.root, {**source, 'doi': '10.0000/elsewhere', 'read_copy': None}))

    def test_a_marker_in_the_place_of_the_subject_is_refused(self):
        said = self.refused(self.GOOD + ' Los dos coinciden: [EZ:<found>] muestran que sube [EZ:<found>].')
        self.assertIn('hace de sujeto. Para nombrar al estudio ahí, [EZ:en texto', said)

    def test_a_group_of_studies_cites_at_least_two(self):
        against = ' En cambio, [EZ:en texto <against>] halló que no sube [EZ:<against>].'
        self.assertIn('dice «Otros experimentos» y no cita a dos', self.refused('Otros experimentos hallaron lo mismo, y en uno subió de 12 a 30 [EZ:<found>].' + against))
        # Who tells it of others can stand for several.
        self.assertTrue(self.compose('Otros experimentos hallaron que sube [EZ:<found>, <taken>].' + against)['valid'])
        self.assertTrue(self.compose('El contador azul sube [EZ:<found>], y lo repiten varios trabajos [EZ:<taken>].' + against)['valid'])
        self.assertTrue(self.compose('En una revisión de otros estudios el contador azul sube [EZ:<found>].' + against)['valid'])

    def test_a_reason_is_given_by_a_study_or_it_is_not_given(self):
        self.assertIn('«se deben a» da una causa o una conclusión y no cita a nadie', self.refused(self.GOOD + ' Estas diferencias se deben a que no midieron lo mismo.'))
        self.paper('cause', 'We measured that the blue counter rose from 3 to 5 units in our warm trials. It rose because the warm air dried its ink every single night.')
        self.load()
        support.review(self.root, 'p')
        self.judge(cause='halló | p2: We measured that the blue counter rose from 3 to 5 units in our warm trials.')
        text = self.GOOD + ' Sube porque el aire cálido le seca la tinta [EZ:<cause>].'
        sheet = Path(self.compose(text, verdict=None)['sheet']).read_text(encoding='utf-8')
        [name] = re.findall(r'^\[([0-9a-f]{8})\] \(por qué: «porque»\)$', sheet, re.M)
        text = re.sub(r'<(\w+)>', lambda m: support.pair_key(support.digest(CLAIM)[:8], self.sha(m[1])), text)
        target = Path(re.search(r'Escribe en (.+?\.txt) una línea', sheet)[1])

        def read(line):
            target.write_text(f'{name}: {line}', encoding='utf-8')
            return paragraph.compose(self.root, 'p', text, library(self.root, 'p'), 'p', lookup, reader='x')
        # «Faithful» alone is what a reader says without looking.
        for line, said in (('fiel', 'copia la frase del estudio que da esa causa'), (f'fiel: {FOUND}', 'cuenta un resultado y no da una causa'),
                           ('fiel: it rose because the moon was full over the cold town', 'no está en ninguno de sus estudios')):
            self.assertIn(said, read(line)['rejected'][0])
        ParagraphTests.read(self.compose(text, verdict=None)['sheet'], 'fiel')
        with target.open('a', encoding='utf-8') as more:
            more.write(f'\n{name}: fiel: It rose because the warm air dried its ink every single night.')
        self.assertTrue(paragraph.compose(self.root, 'p', text, library(self.root, 'p'), 'p', lookup, reader='x')['ready'])
        self.assertIn('la pone quien escribe', read('no: la pone quien escribe')['problems'][0])

    def test_the_two_sides_of_one_question_are_told_once(self):
        fall = 'El contador azul no sube a las dos semanas en ensayos cálidos.'
        self.say(f'{fall} | blue counter rose after two weeks; blue counter warm trials')
        self.judge(fall, found=f'contradice: sube | p2: {FOUND}', against=f'halló | p2: {AGAINST}', taken='menciona', named='menciona')
        name = support.digest(fall)[:8]
        other = support.pair_key(name, self.sha('against'))
        self.assertTrue(self.compose(f'El contador azul sube [EZ:<found>], aunque otro estudio halló que no sube [EZ:{other}].')['valid'])
        record = support.load(self.root, 'p')
        self.assertTrue(paragraph.opposite(record, name, support.digest(CLAIM)[:8]))
        for row in record['pairs'].values():
            if row['statement'] == name and row['sha'] == self.sha('against'):
                row['kind'] = 'mentions'
        self.assertFalse(paragraph.opposite(record, name, support.digest(CLAIM)[:8]))

    def test_who_is_left_out_of_the_paragraph_is_said(self):
        self.assertNotIn('left_out', self.compose(self.GOOD))
        self.paper('second', 'We found that the blue counter rose after two weeks of warm trials in every town.')
        self.load()
        support.review(self.root, 'p')
        name, file = support.digest(CLAIM)[:8], self.root / 'verdicts.txt'
        file.write_text(f'{support.pair_key(name, self.sha("second"))}: halló | p2: We found that the blue counter rose after two weeks of warm trials in every town.', encoding='utf-8')
        test_support.SupportTests.confirmed(support.review(self.root, 'p', verdicts=[file], reader='uno'))
        support.review(self.root, 'p', reader='dos')
        before = self.compose(self.GOOD.replace('En cambio', 'Pero'), verdict=None)
        self.assertEqual([(row['role'], row['study']) for row in before['left_out']], [('lo halló', 'experimento; no dice cuántos; medido')])
        self.assertIn('si uno prueba más que otro que sí está', before['next_action'])
        self.assertIn('dice «Un solo estudio» y hay más que lo hallaron igual', self.refused(self.GOOD.replace('En ensayos cálidos el', 'Un solo estudio halló que el')))
        value = self.compose(self.GOOD.replace('En cambio', 'Pero'))
        self.assertIn('El párrafo no nombra a otros estudios', Path(value['file']).read_text(encoding='utf-8'))
        self.assertIn('quedaron afuera', value['next_action'])

    def test_how_many_were_studied_can_be_said_from_the_card(self):
        def card(record):
            record['studies'][self.sha('found')]['who'] = '1.612 contadores'
        text = self.GOOD.replace('el contador azul sube', 'el contador azul de 1.612 vecinos sube')
        self.assertIn('1.612 no está en la frase', self.refused(text))
        support.save(self.root, 'p', card)
        self.assertTrue(self.compose(text)['valid'])

    def test_a_sentence_without_study_is_pointed_out_and_a_marker_after_the_full_stop_is_understood(self):
        value = self.compose('La pregunta por el contador azul tiene una respuesta discutida. Sube en ensayos cálidos. [EZ:<found>] [EZ:en texto <against>] halló que no.')
        self.assertTrue(value['text'].endswith('Sube en ensayos cálidos (Pérez et al., 2011). Zuñiga (2011) halló que no.'), value)
        self.assertEqual(value['sentences_without_study'], ['La pregunta por el contador azul tiene una respuesta discutida.'])

    def test_the_ones_that_found_it_in_part_are_not_left_out_when_nobody_found_it_whole(self):
        self.judge(found=f'en parte: solo en caliente | p2: {FOUND}', against=self.ALL['against'])
        self.assertIn('calla a los que lo hallaron en parte: Pérez et al., 2011', ' '.join(self.compose('[EZ:en texto <against>] halló que no sube.')['problems']))

    def test_a_marker_that_repeats_its_prefix_is_the_same_marker(self):
        self.assertEqual(self.compose(self.GOOD.replace('<found>, <taken>', '<found>, EZ:<taken>'))['text'], self.compose(self.GOOD)['text'])

    def test_a_work_is_cited_with_the_same_year_in_the_answer_another_day_and_in_the_reference(self):
        from ez.library import cards, completed, project_sources
        asked, held = [], project_sources(self.root, 'p')
        [found] = [source for source in held if source['content_sha256'] == self.sha('found')]
        # As an index gives it: the year it was put online and the authors in one line.
        online = dict(found, authors='Ana Pérez; Wei Li; Jane Doe', year=2010, journal=None)

        def registry(doi):
            asked.append(doi)
            return dict(lookup(doi), year=2012, volume='7') if doi == found['doi'] else {}
        [value] = completed(self.root, [online], registry, retry=False)
        self.assertEqual((value['year'], value['volume']), (2012, '7'))
        [same] = [source for source in project_sources(self.root, 'p') if source['content_sha256'] == self.sha('found')]
        self.assertEqual((same['year'], same['title'], same['doi']), (2012, found['title'], found['doi']))
        self.assertIn('Pérez et al., 2012', [row['citation'] for row in support.current(self.root, 'p')['pairs'].values()])
        # Not registered is remembered; not answered is asked again.
        other = dict(online, doi='10.0000/other')
        completed(self.root, [online, other], registry, retry=False)
        completed(self.root, [online, other], registry, retry=False)
        self.assertEqual(asked, [found['doi'], '10.0000/other'])
        completed(self.root, [dict(online, doi='10.0000/offline')], lambda doi: None, retry=False)
        self.assertNotIn('10.0000/offline', cards(self.root))

    def test_a_study_the_person_names_enters_and_is_compared_with_what_was_affirmed(self):
        from ez.adding import named
        card = lambda doi: lookup(doi) or dict(lookup('10.0000/found'), doi=doi, title=f'Another fictional survey of {doi.split("/")[1]} streets')
        say = lambda said, got=None: named(self.root, 'p', said, lookup=card, get=lambda folder, record: got or {},
                                           search=lambda text: [(card('10.0000/named-1'), 'posted-content'), (card('10.0000/found'), 'journal-article')])
        value = say('Pérez y Li, sobre contadores')
        self.assertEqual([(row['doi'], row.get('already_in_project')) for row in value['candidates']], [('10.0000/named-1', None), ('10.0000/found', True)])
        self.assertIn('Todavía no entró nada', value['next_action'])
        self.assertIn('ya está en el proyecto', say('https://doi.org/10.0000/found.')['next_action'])
        from ez.adding import cards
        work = lambda number, title, people, journal='': {'title': title, 'doi': f'10.0000/{number}', 'journal': journal, 'authors': [{'family': name} for name in people]}
        team, title = ['Pérez', 'Li'], 'Slow counters and warm rooms: evidence from {} towns'
        found = [(work(1, title.format('imaginary'), team), 'posted-content'), (work(2, title.format('imaginary'), team, 'SSRN Electronic Journal'), 'journal-article'),
                 (work(3, 'Purple kettles in a valley', team), 'posted-content'), (work(4, title.format('fictional'), team, 'Journal of Fiction'), 'journal-article'),
                 (work(5, 'Slow counters', ['Doe'], 'Journal of Fiction'), 'journal-article')]
        # One card per work, the journal's when there is one, and only the people named.
        self.assertEqual([(record['doi'][-1], journal) for record, journal in cards('un estudio de Perez y Li sobre contadores', found)], [('3', False), ('4', True)])
        self.assertEqual([record['doi'][-1] for record, _ in cards('contadores lentos', found)], ['3', '4', '5'])
        # Without an open copy nobody read it: its link, and the ones that did not answer EZ.
        value = say('10.0000/new')
        self.assertEqual((value['added'], value['without_pdf']['link'], 'open_copies' in value['without_pdf']), (0, 'https://doi.org/10.0000/new', False))
        self.assertIn('nadie lo leyó', value['next_action'])
        value = say('10.0000/new', {'attempts': [{'provider': 'openalex', 'url': 'https://series.example/a.pdf', 'result': 'failed'},
                                                 {'provider': 'core', 'url': 'https://api.core.example/x', 'result': 'failed'}]})
        self.assertEqual(value['without_pdf']['open_copies'], ['https://series.example/a.pdf'])
        with tempfile.TemporaryDirectory() as folder:
            got = Path(folder) / 'got.pdf'
            make_pdf(got, ['An early draft called new\nIntroduction\nA town.', 'Results\nWe found that the blue counter did not rise after two weeks of warm trials.'])
            result = {'validation_status': 'valid', 'pdf_path': str(got), 'provenance': {'final_url': 'https://series.example/a.pdf'}}
            value = say('10.0000/new', dict(result, identity_status='needs_review'))
            self.assertIn('An early draft called new', value['to_confirm']['first_page'])
            self.assertEqual((value['added'], Path(value['to_confirm']['file']).is_file()), (0, True))
            value = say('10.0000/new', dict(result, identity_status='verified'))
        self.assertEqual((value['added'], value['affirmed_before'], value['article']['doi']), (1, 1, '10.0000/new'))
        self.assertIn('ez support --project p', value['next_action'])
        [entered] = [source for source in library(self.root, 'p') if source.get('doi') == '10.0000/new']
        self.assertEqual(entered['provenance']['final_url'], 'https://series.example/a.pdf')
        # It prints another title: whoever cites a page of it has to know that it is not the published one.
        self.assertIn('otro título', paragraph.another_version(self.root, entered))

    def test_a_study_named_in_the_sentence_is_not_cited_again_in_parentheses(self):
        value = self.compose('[EZ:en texto <found>] y otros [EZ:<found>, <taken>] vieron que sube. En cambio, [EZ:en texto <against>] halló que no [EZ:<against>] y nada más.')
        self.assertEqual(value['text'], 'Pérez et al. (2011a) y otros (Example, 2011, citado en Pérez et al., 2011b) vieron que sube. En cambio, Zuñiga (2011) halló que no y nada más.')

    def test_a_reference_without_doi_says_where_it_is_and_what_is_missing(self):
        from ez.paragraph import reference
        source = {'title': 'An imaginary study', 'authors': [{'family': 'Li', 'given': 'Wei'}], 'url': 'https://journal.example/view/7'}
        self.assertEqual(reference(source, '2020'), 'Li, W. (2020). An imaginary study. [COMPLETAR dónde se publicó]. https://journal.example/view/7')
        published = dict(source, journal='Journal of Fiction', volume='7', issue='2', pages='10-19')
        self.assertEqual(reference(published, '2020'), 'Li, W. (2020). An imaginary study. *Journal of Fiction*, *7*(2), 10–19. https://journal.example/view/7')
        self.assertEqual(reference(dict(source, url='https://openalex.org/W1'), '2020'), 'Li, W. (2020). An imaginary study. [COMPLETAR dónde se publicó].')
        self.assertTrue(reference(dict(source, doi='10.0000/x'), '2020').endswith('An imaginary study. https://doi.org/10.0000/x'))

    def test_an_article_without_record_leaves_a_visible_gap_and_not_a_file_name(self):
        make_pdf(self.papers / '1.400.pdf', ['A study nobody has a record of\nIntroduction\nA town.', f'Results\n{FOUND} It was so.'])
        self.load()
        support.review(self.root, 'p')
        self.judge(**{'1.400': f'halló | p2: {FOUND}'})
        value = self.compose(self.GOOD.replace('<found>', '<1>').replace('<1>', support.pair_key(support.digest(CLAIM)[:8], self.sha('1.400'))))
        self.assertIn('[COMPLETAR autor y año de «1.400»]', value['text'])
        self.assertEqual(len(value['incomplete_references']), 1)
        self.assertIn('no lo completes de memoria', value['next_action'])

    def test_a_paragraph_with_an_article_still_unread_waits_and_one_already_written_is_named_when_something_changes(self):
        link = self.compose(self.GOOD)['file_link']
        self.paper('later', 'We found that the blue counter did not rise after two weeks of warm trials.')
        self.load()
        self.assertIn('faltan leer artículos', self.refused(self.GOOD))
        support.review(self.root, 'p')
        [change] = self.judge(later='contradice: no subió | p2: We found that the blue counter did not rise after two weeks of warm trials.')['changes']
        self.assertEqual(change['written_in'], [link])

    def test_a_paragraph_that_cites_a_study_for_what_it_no_longer_says_is_named(self):
        link = self.compose(self.GOOD)['file_link']
        self.assertNotIn('paragraphs_to_redo', support.review(self.root, 'p'))
        # The statement is worth the same, disputed with one study less behind it, and what was written is no longer true.
        value = self.judge(taken='menciona')
        self.assertNotIn('changes', value)
        self.assertEqual(value['paragraphs_to_redo'][0]['file_link'], link)
        self.assertEqual([(row['was'], row['now']) for row in value['paragraphs_to_redo'][0]['studies']], [('lo toma de otro', 'solo lo menciona')])
        self.assertIn('paragraphs_to_redo', value['next_action'])

    def test_a_folder_that_was_copied_or_moved_keeps_its_own_paragraphs(self):
        first = Path(self.compose(self.GOOD)['file'])
        written, place = first.read_bytes(), self.root.parent / 'another place'
        for folder in ('runs', 'projects'):
            shutil.copytree(self.root.parent / folder, place / folder)
        self.root = copied = place / 'runs'
        corrected = Path(self.compose(self.GOOD.replace('En cambio, ', ''))['file'])
        self.assertEqual((corrected.name, corrected.resolve().is_relative_to(place.resolve())), (first.name, True))
        self.assertEqual(first.read_bytes(), written)
        # The copy still says that what the paragraph rests on has changed. An older record kept the whole path.
        support.save(copied, 'p', lambda held: [row.update(file=f'C:\\\\gone\\\\reports\\\\{row["file"]}') for row in held['paragraphs'].values()])
        self.judge(taken='menciona')
        [redo] = support.outgrown(copied, 'p', support.current(copied, 'p', library(copied, 'p')))
        self.assertIn(corrected.name, redo['file_link'])

    def test_a_corrected_draft_replaces_its_paragraph_but_not_what_the_person_wrote_in_it(self):
        first = Path(self.compose(self.GOOD)['file'])
        self.assertEqual(Path(self.compose(self.GOOD.replace('En cambio, ', ''))['file']), first)
        first.write_text('Lo que escribí yo.', encoding='utf-8')
        self.assertNotEqual(Path(self.compose(self.GOOD)['file']), first)
        self.assertEqual(first.read_text(encoding='utf-8'), 'Lo que escribí yo.')

    def test_the_material_does_not_invite_to_cite_who_only_mentions_it(self):
        value = paragraph.material(self.root, 'p', library(self.root, 'p'), None)
        self.assertNotIn('Quiet', str(value['statements']))
        [article] = value['articles']['Zuñiga, 2011']
        self.assertEqual(article['title'], 'Imaginary study called against')
        self.assertEqual((article['study'], 'abstract' in article), ('experimento; no dice cuántos; medido', False))
        self.assertEqual(value['statements'][0]['count'], '1 lo halló, 1 halló lo contrario, 1 lo toma de otro')
        self.assertEqual({'who', 'marker'} - set(value['statements'][0]['cites'][0]), set())
        self.assertNotIn('quote', value['statements'][0]['cites'][0])
        support.save(self.root, 'p', lambda record: record.pop('studies'))
        [article] = paragraph.material(self.root, 'p', library(self.root, 'p'), None)['articles']['Zuñiga, 2011']
        self.assertIn('A fictional town.', article['abstract'])
        with self.assertRaisesRegex(ContractError, 'nada afirmado'):
            paragraph.material(self.root, 'empty', [], None)


class RecordByTitleTests(unittest.TestCase):
    PAGE = 'Slow counters in the warm towns of fiction\nAna Pérez, Wei Li\nUniversity of Nowhere\nAbstract\nWe count.'

    def found(self, *titles, page=PAGE, authors=('Pérez', 'Li'), kind='journal-article', dois=()):
        rows = [({'title': title, 'authors': [{'family': a} for a in authors], 'year': 2010, 'doi': f'10.0000/{n}'}, kind) for n, title in enumerate(titles)]
        return tuple(record and record['doi'] for record in by_title(page, list(dois), lambda text: rows))

    def test_only_the_whole_title_and_every_author_give_a_record(self):
        title = 'Slow counters in the warm towns of fiction'
        self.assertEqual(self.found('Another title about other counters altogether', title), ('10.0000/1', None))
        self.assertEqual(self.found(title, authors=('Pérez', 'Li', 'Absent')), (None, None))
        # The same authors and nearly the same title: only the person knows if it is the same work.
        self.assertEqual(self.found('Slow counters in warm towns of fiction'), (None, '10.0000/0'))
        self.assertEqual(self.found(title, title), (None, None))
        self.assertEqual(self.found(title, page='Comment on ' + self.PAGE), (None, None))
        self.assertEqual(self.found(title, dois=['10.0000/another']), (None, None))

    def test_the_person_can_say_which_one_it_is(self):
        with tempfile.TemporaryDirectory() as temp:
            root, paper = Path(temp) / 'runs', Path(temp) / 'copy.pdf'
            make_pdf(paper, ['Slow counters in the warm towns of fiction\nAna Perez, Wei Li\nAbstract\nWe count.', 'Results\nNothing.'])
            near = {'title': 'Slow counters in warm towns of fiction', 'authors': [{'family': 'Perez', 'given': 'Ana'}, {'family': 'Li', 'given': 'Wei'}], 'year': 2010, 'doi': '10.0000/near'}
            value = add(root, 'p', paper, lookup=lambda doi: None, search=lambda text: [(near, 'journal-article')])
            self.assertEqual((value['without_record'], value['maybe'][0]['doi']), (['copy.pdf'], '10.0000/near'))
            self.assertIn('pregúntale si es el mismo trabajo', value['must_do'])
            self.assertEqual(add(root, 'p', paper, lookup=lambda doi: near, doi='10.0000/near')['without_record'], [])
            [source] = library(root, 'p')
            self.assertEqual((source['year'], source['identity_basis']), (2010, 'confirmed_by_person'))


class ParagraphCommandTests(unittest.TestCase):
    setUp, cli, run_engine = (getattr(test_v6_rules.DirectDeliveryTests, name) for name in ('setUp', 'cli', 'run_engine'))

    def test_the_draft_of_a_research_is_checked_and_written_from_its_statements(self):
        self.run_engine()
        root, papers = Path(self.temp.name), Path(self.temp.name) / 'papers'
        papers.mkdir()
        make_pdf(papers / 'found.pdf', ['Imaginary study called found\nIntroduction\nA town.', f'Results\n{FOUND} The end.'])
        add(root, 'general', papers, lookup=lambda doi: None)
        say, draft = root / 'say.txt', root / 'draft.md'
        say.write_text(f'{CLAIM} | blue counter rose after two weeks; blue counter warm trials', encoding='utf-8')
        sheet = Path(self.cli('support', str(self.folder), '--say', str(say))[1]['sheets'][0]).read_text(encoding='utf-8')
        pair = re.search(r'^\[([0-9a-f]{8})\] El contador', sheet, re.M)[1]
        Path(re.search(r'Escribe en (.+?\.txt) una línea', sheet)[1]).write_text(f'{pair}: halló | p2: {FOUND}', encoding='utf-8')
        self.assertTrue(test_support.SupportTests.confirmed(self.cli('support', str(self.folder), '--reader', 'otro lector')[1]))
        self.cli('support', str(self.folder), '--reader', 'segundo lector')
        code, material = self.cli('draft', str(self.folder))
        self.assertEqual((code, material['statements'][0]['found'][0]['marker']), (0, f'[EZ:{pair}]'))
        self.assertIn('No escribas autores', material['next_action'])
        draft.write_text(f'El contador azul sube en ensayos cálidos [EZ:{pair}].', encoding='utf-8')
        code, value = self.cli('draft', str(self.folder), '--check', str(draft))
        self.assertEqual((code, value['kind'], value['valid'], value['ready']), (0, 'paragraph', True, False))
        self.assertIn(f'ez draft {self.folder.name} --check', value['next_action'])
        ParagraphTests.read(value['sheet'], 'fiel')
        code, value = self.cli('draft', str(self.folder), '--check', str(draft), '--reader', 'otro lector')
        self.assertEqual((code, value['ready']), (0, True))
        self.assertTrue(Path(value['file']).is_file())
        self.assertEqual(self.cli('draft', '--project', 'general', '--check', str(draft))[0], 0)
        draft.write_text(f'El contador azul sube 45 veces en ensayos cálidos [EZ:{pair}].', encoding='utf-8')
        self.assertEqual(self.cli('draft', '--project', 'general', '--check', str(draft))[0], 4)


if __name__ == '__main__':
    unittest.main()
