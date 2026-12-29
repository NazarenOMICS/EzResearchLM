import json
from pathlib import Path
import re
import unittest

from ez import design, support
from ez.contracts import ContractError
from local_pdf_fixture import make_pdf
import test_support
from test_support import AGAINST, CLAIM, FOUND


class DesignTests(unittest.TestCase):
    setUp, paper, load, say, sha, judge, ALL = (getattr(test_support.SupportTests, name) for name in ('setUp', 'paper', 'load', 'say', 'sha', 'judge', 'ALL'))

    def cards(self, **said):
        """The registry with the card of each article as a reader would write it."""
        from ez.library import project_sources
        by_key = {design.key(s['content_sha256']): s for s in project_sources(self.root, 'p')}
        read = dict(design.read(self.root, list(by_key.values()), by_key, f'{design.key(self.sha(name))}: {line}') for name, line in said.items())
        return support.save(self.root, 'p', lambda record: record.setdefault('studies', {}).update(read))

    def test_what_kind_of_study_it_is_is_asked_once_and_only_of_those_that_are_cited(self):
        self.say()
        value = self.judge(**self.ALL, second=None)
        kinds = [re.search(r'(\w+)-', sheet.replace('\\', '/').rsplit('/', 1)[1])[1] for sheet in value['sheets']]
        self.assertEqual((kinds, value['unread']), (['confirmar', 'estudios'], 4))
        self.assertIn('qué clase de estudio', value['next_action'])
        with open(value['sheets'][1], encoding='utf-8') as sheet:
            text = sheet.read()
        self.assertEqual(sorted(re.findall(r'^\[([0-9a-f]{8})\] ARTÍCULO ', text, re.M)), sorted(design.key(self.sha(name)) for name in ('found', 'against')))
        self.assertIn('warm trials', text)
        [row] = self.judge(**self.ALL)['statements']
        self.assertEqual(row['by_study'], {'lo halló': '1 experimento', 'halló lo contrario': '1 experimento'})
        self.assertEqual((row['found'][0]['study'], 'study' in row['cites'][0]), ('experimento; no dice cuántos; medido', False))
        # Another statement about the same articles does not ask again.
        other = 'El contador azul llega a treinta en ensayos cálidos.'
        self.say(f'{other} | blue counter rose after two weeks; blue counter warm trials')
        value = self.judge(other, second=None, **self.ALL)
        self.assertEqual([sheet for sheet in value['sheets'] if 'estudios' in sheet], [])

    def test_what_was_affirmed_before_is_asked_about_when_the_project_is_looked_at(self):
        self.say()
        self.judge(**self.ALL)
        support.save(self.root, 'p', lambda record: (record.pop('studies'), [row['runs'].clear() for row in record['statements'].values()]))
        value = support.review(self.root, 'p')
        self.assertEqual(([sheet.count('estudios-') for sheet in value['sheets']], value['unread'], 'also_comparing' in value), ([1], 2, False))
        self.assertTrue(test_support.SupportTests.confirmed(value))
        value = support.review(self.root, 'p', reader='lector')
        self.assertIn('qué clase de estudio es cada uno', value['next_action'])
        self.assertIn('No hay nada nuevo que comparar', support.review(self.root, 'p')['next_action'])

    def test_a_figure_is_kept_only_if_the_abstract_or_the_sentence_gives_it(self):
        told = 'A survey of 1,612 owners in two villages (N = 266 in the first).'
        for who, kept in (('1.612 dueños de dos pueblos', '1.612 dueños de dos pueblos'), ('dueños de dos pueblos, 568 después', 'dueños de dos pueblos, a cuántos, sin confirmar'),
                          ('552 dueños: 288 altos, 244 bajos', 'a cuántos, sin confirmar'), ('266 en la primera, 128 en la segunda', '266 en la primera')):
            self.assertEqual(design.counted(who, told), kept)

    def test_where_the_article_says_how_many_took_part_is_found(self):
        def told(text):
            return [a or b for a, b in design.HOW_MANY.findall(text)]
        self.assertEqual(told('a study where 47 participants worked; a sample of 1,612 owners (N = 266), involving 13 builders, final population of 106.'), ['47', '1,612', '266', '13', '106'])
        self.assertEqual(told('Another 568 owners joined later; with a total of 95% agreement and 12 units.'), [])
        self.assertEqual(design.counted('47 dueños en 4 pueblos', 'a study where 47 took part'), '47 dueños en 4 pueblos')

    def test_the_draw_of_another_study_does_not_make_an_experiment_of_this_one(self):
        quote = 'compared owners who were randomly assigned a kettle to a control group'
        self.assertTrue(design.of_others(f'Similarly, Cui et al. (2024) studied kettles in three towns. They counted the cups, and {quote}. The end.', quote))
        self.assertFalse(design.of_others(f'Cui et al. (2024) studied kettles. In our study we counted the cups, and {quote}.', quote))
        self.assertFalse(design.of_others(f'Kettles are familiar. We counted cups. Later we {quote}.', quote))

    def test_the_place_that_tells_of_the_draw_is_shown_first(self):
        filler = ['We collected data in surveys and interviews, with questionnaires, participants and a sample of owners. ' * 12] * 3
        shown = design.methods(['A town.', *filler, 'Half of them, assigned to a kettle at random, waited outside. ' + 'The street is narrow. ' * 40], passages=1)
        self.assertTrue(shown.startswith('p5: ') and 'at random' in shown, shown)

    def test_a_simulation_is_not_an_experiment(self):
        self.papers.joinpath('found.pdf').unlink()
        make_pdf(self.papers / 'found.pdf', ['Imaginary study called found\nAbstract\nWe follow blue counters with molecular dynamics simulations of a fictional town.\n' + 'A fictional town has narrow streets.\n' * 26,
                                             f'Results\n{FOUND}\nConclusions\nThe end.'])
        self.load()
        with self.assertRaisesRegex(ContractError, 'habla de una simulación'):
            self.cards(found=f'experimento | contadores | medido | p2: {FOUND}')
        self.assertEqual(self.cards(found=f'modelo | contadores | no se aplica | p2: {FOUND}')['studies'][self.sha('found')]['kind'], 'modelo')

    def test_figures_are_told_apart(self):
        self.assertEqual(design.FIGURE.findall('266 en la ola 1, 106 en la 2; 10.000 y 1,612 personas, 1.3 millones'), ['266', '1', '106', '2', '10.000', '1,612', '1.3'])

    def test_a_card_is_checked_like_any_other_reading(self):
        self.say()
        self.judge(**self.ALL)
        for line, wrong in ((f'buenísimo | contadores | medido | p2: {FOUND}', 'no es una de las clases'),
                            (f'experimento | contadores | bien | p2: {FOUND}', 'di «medido»'), ('experimento | contadores | medido | p2: Nobody wrote these six words in it.', 'no'),
                            ('experimento', 'no tiene la forma'),
                            (f'experimento al azar | contadores | medido | p2: {FOUND}', 'no muestra que sea'),
                            (f'síntesis | contadores | medido | p2: {FOUND}', 'no dice que reúna estudios de otros')):
            with self.assertRaisesRegex(ContractError, wrong):
                self.cards(found=line)
        self.assertEqual(design.label(self.cards(found=f'comparación | 40 contadores | medido | p2: {FOUND}')['studies'][self.sha('found')]),
                         'comparación sin sorteo; a cuántos, sin confirmar; medido')
        # The page is where the sentence is, whatever the reader says: from the abstract it was given they wrote p0, or none.
        for page in ('', 'p0: ', 'p1: '):
            self.assertEqual(self.cards(found=f'comparación | contadores | medido | {page}"{FOUND}"')['studies'][self.sha('found')]['page'], 2)
        card = self.cards(found=f'Comparación | 12 contadores | medido | p2: {FOUND}')['studies'][self.sha('found')]
        self.assertEqual((design.label(card), card['page'], card['quote']), ('comparación sin sorteo; 12 contadores; medido', 2, FOUND))

    def test_a_synthesis_says_that_it_gathers_studies_and_how_it_looked_for_them(self):
        index = 'We interact the search index for blue counters with a measure of the local demand.'
        essay = 'Multiple comprehensive studies agree on what blue counters do in small towns.'
        looked = 'We searched two databases for studies about blue counters and kept forty of them.'
        for name, quote in (('index', index), ('essay', essay), ('looked', looked)):
            make_pdf(self.papers / f'{name}.pdf', [f'Imaginary article called {name}\nIntroduction\nA town.', f'Results\n{quote}'])
        self.load()
        with self.assertRaisesRegex(ContractError, 'no dice que reúna estudios de otros'):
            self.cards(index=f'síntesis | contadores | medido | p2: {index}')
        read = self.cards(essay=f'síntesis | contadores | medido | p2: {essay}', looked=f'síntesis | contadores | medido | p2: {looked}')['studies']
        self.assertEqual([read[self.sha(name)]['kind'] for name in ('essay', 'looked')], ['revision', 'sintesis'])

    def test_an_article_nobody_can_sort_does_not_hold_the_answer(self):
        self.say()
        value = self.judge(**self.ALL, second=None)
        test_support.SupportTests.confirmed(value)
        file = next(self.root.rglob('veredictos-*-e1.txt'))
        bad = f'{design.key(self.sha("found"))}: experimento | contadores | medido | p2: Nobody ever wrote these six words in it.'
        file.write_text('\n'.join([bad, *(line for line in file.read_text(encoding='utf-8').splitlines() if design.key(self.sha('found')) not in line)]), encoding='utf-8')
        value = support.review(self.root, 'p', reader='uno')
        self.assertEqual((value['unread'], len(value['rejected'])), (1, 1))
        Path(re.search(r'Escribe en (.+?\.txt) una línea', Path(value['sheets'][0]).read_text(encoding='utf-8'))[1]).write_text(bad, encoding='utf-8')
        value = support.review(self.root, 'p', reader='dos')
        self.assertEqual((value['unread'], value['statements'][0]['by_study']), (0, {'lo halló': '1 sin clasificar', 'halló lo contrario': '1 experimento'}))

    def test_the_ones_that_prove_more_go_first_and_what_they_cannot_prove_is_said(self):
        self.paper('second', 'We found that the blue counter rose after two weeks of warm trials among 80 owners assigned at random.')
        self.load()
        self.say()
        name = support.digest(CLAIM)[:8]
        file = self.root / 'verdicts.txt'
        file.write_text('\n'.join([f'{support.pair_key(name, self.sha(n))}: menciona' for n in ('taken', 'named', 'against')] + [
            f'{support.pair_key(name, self.sha("found"))}: halló | p2: {FOUND}',
            f'{support.pair_key(name, self.sha("second"))}: halló | p2: We found that the blue counter rose after two weeks of warm trials among 80 owners assigned at random.']), encoding='utf-8')
        test_support.SupportTests.confirmed(support.review(self.root, 'p', verdicts=[file], reader='x'), came='sorteo')
        support.review(self.root, 'p', reader='y')
        second = 'p2: We found that the blue counter rose after two weeks of warm trials among 80 owners assigned at random.'

        def told(found, other):
            return support.standing(self.cards(found=f'{found} | contadores | {"dicho" if found == "encuesta" else "medido"} | p2: {FOUND}', second=f'{other} | {second}'), name)
        row = told('encuesta', 'experimento al azar | 80 dueños | medido')
        self.assertEqual([r['study'].split(';')[0] for r in row['found']], ['experimento al azar', 'encuesta'])
        self.assertEqual((row['by_study'], 'caution' in row), ({'lo hallaron': '1 experimento al azar, 1 encuesta'}, True))
        self.assertIn('se asocia con', told('encuesta', 'comparación | 80 dueños | dicho')['caution'])
        self.assertIn('por sorteo', told('comparación', 'comparación | 80 dueños | medido')['caution'])
        self.assertIn('Un lado lo midió y el otro lo preguntó: a favor hay 1 encuesta; del otro lado, 1 experimento.',
                      design.caution([{'kind': 'encuesta', 'how': 'dicho'}], [], [{'kind': 'experimento', 'how': 'medido'}, None]))
        self.assertIn('De los que están a favor midieron: 1 experimento al azar. El resto (1 encuesta, 1 revisión sin resultado propio)',
                      design.caution([{'kind': 'experimento al azar', 'how': 'medido'}, {'kind': 'encuesta', 'how': 'dicho'}], [{'kind': 'revision', 'how': 'no se aplica'}]))
        self.assertIn('no se midió', told('modelo', 'modelo | 80 dueños | no se aplica')['caution'])
        from ez.deliver import statement_lines
        report = '\n'.join(statement_lines([told('encuesta', 'encuesta | 80 dueños | dicho')]))
        self.assertIn('2 encuestas. **Los que lo hallaron no lo midieron: sale de lo que responden las personas', report)
        self.assertIn('Es encuesta; 80 dueños; según lo que responden las personas.', report)

    def test_whoever_writes_gets_the_kind_of_study_once_per_article(self):
        from ez.library import project_sources
        from ez.paragraph import material
        self.say()
        self.judge(**self.ALL)
        given = material(self.root, 'p', project_sources(self.root, 'p'), None)
        [row] = given['statements']
        self.assertEqual((row['by_study'], 'study' in row['found'][0]), ({'lo halló': '1 experimento', 'halló lo contrario': '1 experimento'}, False))
        self.assertEqual([article['study'] for article in given['articles'][row['found'][0]['citation']] if 'study' in article][0], 'experimento; no dice cuántos; medido')

    def test_how_a_result_came_out_prevails_over_the_class_of_its_article(self):
        from ez.library import project_sources
        from ez.paragraph import compose, material
        said, drew = 'We found that the blue counter rose after two weeks of warm trials.', 'In all, 80 owners were assigned at random to one of two rooms.'
        self.paper('second', f'{said} {drew}')
        self.load()
        self.say()
        name, file = support.digest(CLAIM)[:8], self.root / 'verdicts.txt'
        file.write_text('\n'.join([f'{support.pair_key(name, self.sha(n))}: menciona' for n in ('taken', 'named', 'against', 'found')]
                                  + [f'{support.pair_key(name, self.sha("second"))}: halló | p2: {said}']), encoding='utf-8')
        held = support.load(self.root, 'p')

        def told(came):
            support.save(self.root, 'p', lambda record: (record.clear(), record.update(json.loads(json.dumps(held)))))
            test_support.SupportTests.confirmed(support.review(self.root, 'p', verdicts=[file], reader='x'), came=came)
            support.review(self.root, 'p', reader='y')
            self.cards(second=f'experimento al azar | 80 dueños | medido | p2: {drew}')
            [row] = material(self.root, 'p', project_sources(self.root, 'p'), None)['statements']
            return row
        self.assertEqual((told('sorteo')['by_study'], 'here' in told('sorteo')['found'][0]), ({'lo halló': '1 experimento al azar'}, False))
        # The experiment drew lots, but not in the part that gave this.
        row = told('medición')
        self.assertEqual((row['by_study'], row['found'][0]['here']), ({'lo halló': '1 comparación sin sorteo'}, 'esta parte del estudio no se sorteó'))
        self.assertIn('por sorteo', row['caution'])
        # Nor is it told of the 80 that the whole article studied.
        [problem] = compose(self.root, 'p', f'El contador azul sube en 80 dueños {row["found"][0]["marker"]}.', project_sources(self.root, 'p'), 'p', lambda doi: None)['problems']
        self.assertIn('80 no está en la frase', problem)
        value = compose(self.root, 'p', f'El contador azul sube {row["found"][0]["marker"]}.', project_sources(self.root, 'p'), 'p', lambda doi: None)
        self.assertIn('. OJO: esta parte del estudio no se sorteó: …', Path(value['sheet']).read_text(encoding='utf-8'))
        row = told('encuesta')
        self.assertEqual(row['found'][0]['here'], 'es lo que respondieron las personas, no algo medido')
        self.assertIn('Los que lo hallaron no lo midieron', row['caution'])

    def test_what_was_confirmed_with_a_bare_yes_is_asked_again(self):
        self.say()
        self.judge(**self.ALL)
        self.assertFalse(support.review(self.root, 'p').get('sheets'))
        support.save(self.root, 'p', lambda record: [row.pop('came_from', None) for row in record['pairs'].values()])
        [sheet] = support.review(self.root, 'p')['sheets']
        self.assertTrue(Path(sheet).name.startswith('confirmar'))

    def test_a_sentence_of_a_survey_is_told_apart_before_anyone_confirms_it(self):
        for said, survey in (('90% respondents stated that it reduces the time', True), ('developers reported that they finished earlier', True),
                             ('habitual users showed an estimated 55.9% speedup', False), ('we report that the time fell by 21%', False), ('participants completed the task faster', False)):
            self.assertEqual(design.asked({'quote': said}), survey, said)
        self.assertFalse(design.asked({'quote': '90% respondents stated it', 'came_from': 'measured'}))

    def test_one_study_alone_is_said(self):
        self.say()
        [row] = self.judge(found=self.ALL['found'], taken='menciona', named='menciona', against=f'en parte: solo una vez | p2: {AGAINST}')['statements']
        self.assertEqual(row['caution'], 'Lo sostiene un solo estudio: dilo.')


if __name__ == '__main__':
    unittest.main()
