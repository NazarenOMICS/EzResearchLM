import re
import unittest

from ez import design, support
from ez.contracts import ContractError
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
        self.assertEqual(sorted(re.findall(r'^ARTÍCULO \w+ \[([0-9a-f]{8})\]', text, re.M)), sorted(design.key(self.sha(name)) for name in ('found', 'against')))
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

    def test_a_card_is_checked_like_any_other_reading(self):
        self.say()
        self.judge(**self.ALL)
        for line, wrong in ((f'experimento | 40 contadores | medido | p2: {FOUND}', '40 no está en el artículo'), (f'buenísimo | contadores | medido | p2: {FOUND}', 'no es una de las clases'),
                            (f'experimento | contadores | bien | p2: {FOUND}', 'di «medido»'), ('experimento | contadores | medido | p2: Nobody wrote these six words in it.', 'no'),
                            ('experimento', 'no tiene la forma')):
            with self.assertRaisesRegex(ContractError, wrong):
                self.cards(found=line)
        card = self.cards(found=f'Experimento al azar | 12 contadores | medido | p2: {FOUND}')['studies'][self.sha('found')]
        self.assertEqual((design.label(card), card['page'], card['quote']), ('experimento al azar; 12 contadores; medido', 2, FOUND))

    def test_the_ones_that_prove_more_go_first_and_what_they_cannot_prove_is_said(self):
        self.paper('second', 'We found that the blue counter rose after two weeks of warm trials among 80 owners.')
        self.load()
        self.say()
        name = support.digest(CLAIM)[:8]
        file = self.root / 'verdicts.txt'
        file.write_text('\n'.join([f'{support.pair_key(name, self.sha(n))}: menciona' for n in ('taken', 'named', 'against')] + [
            f'{support.pair_key(name, self.sha("found"))}: halló | p2: {FOUND}',
            f'{support.pair_key(name, self.sha("second"))}: halló | p2: We found that the blue counter rose after two weeks of warm trials among 80 owners.']), encoding='utf-8')
        test_support.SupportTests.confirmed(support.review(self.root, 'p', verdicts=[file], reader='x'))
        support.review(self.root, 'p', reader='y')
        second = 'p2: We found that the blue counter rose after two weeks of warm trials among 80 owners.'

        def told(found, other):
            return support.standing(self.cards(found=f'{found} | contadores | {"dicho" if found == "encuesta" else "medido"} | p2: {FOUND}', second=f'{other} | {second}'), name)
        row = told('encuesta', 'experimento al azar | 80 dueños | medido')
        self.assertEqual([r['study'].split(';')[0] for r in row['found']], ['experimento al azar', 'encuesta'])
        self.assertEqual((row['by_study'], 'caution' in row), ({'lo hallaron': '1 experimento al azar, 1 encuesta'}, False))
        self.assertIn('se asocia con', told('encuesta', 'comparación | 80 dueños | dicho')['caution'])
        self.assertIn('sin sorteo', told('comparación', 'comparación | 80 dueños | medido')['caution'])
        self.assertIn('no se midió', told('modelo', 'modelo | 80 dueños | no se aplica')['caution'])
        from ez.deliver import statement_lines
        report = '\n'.join(statement_lines([told('encuesta', 'encuesta | 80 dueños | dicho')]))
        self.assertIn('2 encuestas. **Sale solo de lo que responden las personas', report)
        self.assertIn('Es encuesta; 80 dueños; según lo que responden las personas.', report)

    def test_one_study_alone_is_said(self):
        self.say()
        [row] = self.judge(found=self.ALL['found'], taken='menciona', named='menciona', against=f'en parte: solo una vez | p2: {AGAINST}')['statements']
        self.assertEqual(row['caution'], 'Lo sostiene un solo estudio: dilo.')


if __name__ == '__main__':
    unittest.main()
