"""What can be affirmed and which studies stand behind it. Every PDF here is synthetic."""
from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
import re
import tempfile
import unittest
from unittest.mock import patch

from ez import answers, support
from ez.adding import add
from ez.cli import main
from ez.contracts import ContractError, digest
from ez.deliver import report_markdown
from ez.state import Store, lock, read_json
from local_pdf_fixture import make_pdf
import test_v6_rules

FOUND = 'We measured that the blue counter rose from 12 to 30 units after two weeks of warm trials.'
TAKEN = 'The blue counter rose after two weeks of warm trials in the work of Example et al. (2011).'
AGAINST = 'In our warm trials the blue counter did not rise after two weeks and stayed at 12 units.'
NAMED = 'The blue counter is a familiar object in warm trials and nobody has counted two weeks yet.'
OTHER = 'A purple kettle boils quickly in a different fictional village with narrow streets.'
CLAIM = 'El contador azul sube a las dos semanas en ensayos cálidos.'
TERMS = 'blue counter rose after two weeks; blue counter warm trials'
# What a second reader has to write to confirm a finding.
SEEN = 'contó las unidades de los contadores de una sala y vio cuántas eran'


class SupportTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root, self.papers = Path(temporary.name) / 'runs', Path(temporary.name) / 'papers'
        self.papers.mkdir()
        self.paper('found', FOUND), self.paper('taken', TAKEN), self.paper('against', AGAINST), self.paper('named', NAMED), self.paper('other', OTHER)
        self.load()
        self.file = self.root / 'say.txt'

    def paper(self, name, sentence):
        make_pdf(self.papers / f'{name}.pdf', [f'Imaginary study called {name}\nIntroduction\nA fictional town.',
                                               f'Results\n{sentence} Nothing else happened there.\nConclusions\nThe {name} study ends here.'])

    def load(self):
        add(self.root, 'p', self.papers, lookup=lambda doi: None)

    def sha(self, name):
        from hashlib import sha256
        return sha256((self.papers / f'{name}.pdf').read_bytes()).hexdigest()

    def say(self, *lines, run=None, answer=None, **more):
        self.file.write_text('\n'.join(lines or [f'{CLAIM} | {TERMS}']), encoding='utf-8')
        return support.review(self.root, 'p', run, answer, say=self.file, **more)

    @staticmethod
    def confirmed(value, line='sí', came='medición'):
        """Whether what is left is to confirm, with every finding confirmed by a second reader and every study told apart."""
        if not value.get('sheets') or not Path(value['sheets'][0]).name.startswith(('confirmar', 'estudios')):
            return False
        for sheet in value['sheets']:
            text = Path(sheet).read_text(encoding='utf-8')
            if Path(sheet).name.startswith('estudios'):
                SupportTests.studied(text)
                continue
            Path(re.search(r'Escribe en (.+?\.txt) una línea', text)[1]).write_text(
                '\n'.join(f'{name}: ' + ('sí, al revés' if line == 'sí' and against else line) + (f': {came}; {SEEN}' if line.startswith('sí') else '') for name, against in
                          re.findall(r'^\[([0-9a-f]{8})\].*\n.*quedó (?:A FAVOR|(EN CONTRA))', text, re.M)), encoding='utf-8')
        return True

    @staticmethod
    def studied(text, said='experimento | no dice cuántos | medido'):
        """Every article of a sheet told to be an experiment, with a sentence of its last page."""
        folder, lines = Path(re.search(r'por página en (.+?)\.\n', text)[1]), []
        for card, name in re.findall(r'^\[([0-9a-f]{8})\] ARTÍCULO \(texto entero: (\w+)\.txt\)', text, re.M):
            *_, number, page = re.split(r'=====.*?-p(\d+) =====', (folder / f'{name}.txt').read_text(encoding='utf-8'))
            lines.append(f'{card}: {said} | p{number}: ' + ' '.join(page.split()[:12]))
        Path(re.search(r'Escribe en (.+?\.txt) una línea', text)[1]).write_text('\n'.join(lines), encoding='utf-8')

    def judge(self, claim=CLAIM, reader='otro lector', run=None, second='sí', **verdicts):
        from ez.contracts import digest
        name = digest(claim)[:8]
        file = self.root / 'verdicts.txt'
        file.write_text('\n'.join(f'{support.pair_key(name, self.sha(n))}: {line}' for n, line in verdicts.items()), encoding='utf-8')
        value = support.review(self.root, 'p', run, verdicts=[file], reader=reader)
        if second and SupportTests.confirmed(value, second):
            value = {**support.review(self.root, 'p', run, reader='segundo lector'), **{k: value[k] for k in ('rejected',) if k in value}}
        return value

    ALL = {'found': f'halló | p2: {FOUND}', 'taken': f'cita a Example 2011 | p2: {TAKEN}', 'named': 'menciona',
           'against': f'contradice: no subió | p2: {AGAINST}'}

    def test_a_statement_is_looked_for_in_every_article_and_read_without_the_question(self):
        first = support.review(self.root, 'p')
        self.assertIn('<afirmación> | <búsqueda>', first['next_action'])
        value = self.say(show=True)
        sheet = value['sheets'][0]
        self.assertEqual((value['articles'], value['unread']), (5, 4))
        for sentence in (FOUND, TAKEN, AGAINST, NAMED, 'CONCLUYE: p2: The found study ends here.'):
            self.assertIn(sentence, sheet)
        self.assertNotIn(OTHER, sheet)
        self.assertEqual(len(re.findall(r'^\[[0-9a-f]{8}\] ' + re.escape(CLAIM), sheet, re.M)), 4)
        self.assertEqual(value['statements'][0]['state'], 'unread')
        self.assertIn('ez support --project p --reader', value['next_action'])

    def test_the_study_that_found_it_is_told_apart_from_the_rest(self):
        self.say()
        value = self.judge(**self.ALL)
        [row] = value['statements']
        self.assertEqual((value['unread'], row['state'], row['articles_that_do_not_speak_of_it']), (0, 'disputed', 1))
        self.assertEqual([len(row[kind]) for kind in ('found', 'cites', 'mentions', 'contradicts')], [1, 1, 1, 1])
        self.assertEqual((row['found'][0]['page'], row['found'][0]['quote']), (2, FOUND))
        self.assertRegex(row['found'][0]['marker'], r'^\[EZ:[0-9a-f]{8}\]$')
        self.assertEqual(row['cites'][0]['who'], 'Example 2011')
        self.assertIn('las dos cosas', value['use']['disputed'])

    def test_a_finding_is_not_cited_until_a_second_reader_confirms_it(self):
        self.say()
        value = self.judge(**self.ALL, second=None)
        self.assertEqual((value['unread'], value['statements'][0]['state']), (4, 'unread'))
        self.assertIn('Falta confirmar', value['next_action'])
        sheet = Path(value['sheets'][0]).read_text(encoding='utf-8')
        self.assertIn(f'Afirmación: {CLAIM}\n  El lector dice que quedó A FAVOR.', sheet)
        self.assertIn(f'Afirmación: {CLAIM}\n  El lector dice que quedó EN CONTRA: no subió', sheet)
        self.assertIn(f'»{AGAINST}«', sheet)
        self.assertNotIn(TAKEN, sheet)
        # When the two disagree, what claims less stays, with its reason.
        SupportTests.confirmed(value, 'no, cita: lo cuenta de Example 2011')
        [row] = support.review(self.root, 'p', reader='segundo lector')['statements']
        self.assertEqual((row['state'], len(row['cites']), row['cites_against'][0]['who']), ('second_hand', 2, 'lo cuenta de Example 2011'))
        for line, kind in (('no, en parte: solo una vez', 'partly'), ('no, menciona: no eran ensayos cálidos', 'mentions'), ('Sí.', 'found')):
            self.judge(found=self.ALL['found'], second=line)
            self.assertEqual(support.load(self.root, 'p')['pairs'][support.pair_key(row['id'], self.sha('found'))]['kind'], kind)

    def test_what_a_statement_is_worth_without_a_study_that_found_it(self):
        quiet = dict.fromkeys(self.ALL, 'menciona')
        for number, (verdicts, state) in enumerate((({'taken': self.ALL['taken']}, 'second_hand'), ({}, 'mentioned_only'),
                                                    ({'found': f'en parte: solo en caliente | p2: {FOUND}'}, 'partial'),
                                                    ({'found': 'dudoso: no dice cuándo'}, 'unsure'), ({'against': self.ALL['against']}, 'contradicted'),
                                                    ({'found': self.ALL['found']}, 'supported'),
                                                    ({'found': f'en parte: solo en caliente | p2: {FOUND}', 'against': self.ALL['against']}, 'disputed'))):
            claim = f'{CLAIM[:-1]}, caso {number}.'
            self.say(f'{claim} | {TERMS}')
            self.assertEqual(self.judge(claim, **{**quiet, **verdicts})['statements'][0]['state'], state)
        self.assertEqual(self.say('El sombrero verde vuela sobre la montaña. | green hat flies; hat over mountain')['statements'][0]['state'], 'absent')

    def test_a_finding_has_to_be_on_the_page_and_be_the_article_s_own(self):
        self.say()
        value = self.judge(found='halló | p2: The blue counter rose to 99 units after two weeks of trials.', taken=f'halló | p2: {TAKEN}')
        self.assertIn('no está tal cual', value['rejected'][0])
        self.assertIn('cita a otro trabajo', value['rejected'][1])
        # What is right is kept even when the line beside it is not.
        value = self.judge(found=f'Halló | p2: {FOUND}', taken='quizás | p9')
        self.assertEqual((len(value['rejected']), value['unread']), (1, 3))
        value = self.judge(taken=f'cita en contra a Example 2011 | p2: {TAKEN}')
        self.assertNotIn('rejected', value)
        for wrong in ('dudoso', 'contradice', 'halló', 'cita a Example'):
            self.assertEqual(len(self.judge(taken=wrong)['rejected']), 1, wrong)
        with self.assertRaisesRegex(ContractError, 'quién leyó'):
            self.judge(reader=' ', taken='menciona')

    def test_a_careless_copy_becomes_what_the_page_prints_and_one_that_turns_it_around_does_not(self):
        self.paper('dash', 'We saw the well-known blue counter climb [7] from 12 to 30 units in every warm trial of the town. It did not climb after two weeks in the cold trials of the town.')
        self.load()
        self.say()
        # A dash and an article less, the reference left out and the page before: EZ keeps the page's own sentence and its page.
        self.assertNotIn('rejected', self.judge(dash='halló: tabla 1; p1: "We saw the well known blue counter climb from 12 to 30 units in every warm trial of town"'))
        row = support.load(self.root, 'p')['pairs'][support.pair_key(support.digest(CLAIM)[:8], self.sha('dash'))]
        self.assertEqual((row['page'], row['quote']), (2, 'We saw the well-known blue counter climb [7] from 12 to 30 units in every warm trial of the town.'))
        for copy in ('We saw the well known blue counter climb from 12 to 35 units in every warm trial of the town',
                     'It did climb after two weeks in the cold trials of the town'):
            self.assertIn('no está tal cual', self.judge(dash=f'halló | p2: {copy}')['rejected'][0])

    def test_readers_write_where_ez_told_them(self):
        value = self.say()
        with self.assertRaisesRegex(ContractError, 'Ningún lector'):
            support.review(self.root, 'p', reader='otro lector')
        text = Path(value['sheets'][0]).read_text(encoding='utf-8')
        target = Path(re.search(r'Escribe en (.+?\.txt) una línea', text)[1])
        target.write_text('\n'.join(f'{name}: menciona' for name in re.findall(r'^\[([0-9a-f]{8})\]', text, re.M)), encoding='utf-8')
        self.assertEqual(support.review(self.root, 'p', reader='otro lector')['unread'], 0)

    def test_another_day_the_same_statement_keeps_its_studies(self):
        self.say()
        self.judge(**self.ALL)
        name = support.of_run(self.root, 'p', support.digest('p')[:8])[0]['id']
        self.assertEqual([row['id'] for row in support.related(self.root, 'p', '¿Sube el contador azul?')], [name])
        self.assertEqual(support.review(self.root, 'p', 'ez-2')['saved_in_project'][0]['id'], name)
        self.file.write_text(name, encoding='utf-8')
        answer = {'claims': []}
        value = support.review(self.root, 'p', 'ez-2', answer, say=self.file)
        self.assertEqual((value['unread'], value['statements'][0]['state']), (0, 'disputed'))
        # An article that arrives later and speaks of the same is the only one left to read.
        self.paper('later', AGAINST + ' Later on.')
        self.load()
        self.assertEqual(support.review(self.root, 'p', 'ez-2', answer)['unread'], 1)

    def test_an_article_that_arrives_later_says_what_it_changes(self):
        self.say(run='ez-1', answer={'claims': []})
        self.judge(run='ez-1', found=self.ALL['found'], taken='menciona', named='menciona', against='menciona')
        self.paper('later', 'We found that the blue counter did not rise after two weeks of warm trials.')
        added = add(self.root, 'p', self.papers, lookup=lambda doi: None)
        self.assertEqual(added['affirmed_before'], 1)
        self.assertIn('ez support --project p', added['next_action'])
        # Until it is read the statement keeps its worth and says that something is missing.
        [row] = support.related(self.root, 'p', '¿Sube el contador azul?')
        self.assertEqual((row['state'], row['articles_not_compared']), ('supported', 1))
        value = support.review(self.root, 'p', show=True)
        self.assertEqual((value['unread'], value['sheets'][0].count('ARTÍCULO ')), (1, 1))
        value = self.judge(later='contradice: no subió | p2: We found that the blue counter did not rise after two weeks of warm trials.')
        [change] = value['changes']
        self.assertEqual((change['was'], change['now'], value['affected_runs']), ('supported', 'disputed', ['ez-1']))
        self.assertEqual([(a['kind'], a['page']) for a in change['articles']], [('contradicts', 2)])
        self.assertEqual(value['next_action'].index('Empieza por changes'), 0)
        self.assertIn('las mismas condiciones', value['next_action'])
        [row] = support.related(self.root, 'p', '¿Sube el contador azul?')
        self.assertEqual((row['state'], len(row['changes']), 'articles_not_compared' in row), ('disputed', 1, False))
        # Read again and corrected, it changes back, and that is dated too.
        value = self.judge(later='menciona')
        [again] = value['changes'][0]['articles']
        self.assertEqual((value['changes'][0]['now'], again['kind'], again['before']), ('supported', 'mentions', 'halló lo contrario'))
        # Read once more with the same result there is nothing to tell.
        self.assertNotIn('changes', self.judge(later='menciona'))

    def test_a_change_with_no_article_behind_says_so(self):
        self.say(run='ez-1', answer={'claims': []})
        self.judge(run='ez-1', found=self.ALL['found'], taken='menciona', named='menciona', against='menciona')

        def older(record):
            for statement in record['statements'].values():
                statement['settled']['state'] = 'contradicted'
        support.save(self.root, 'p', older)
        [change] = support.settle(self.root, 'p')
        self.assertEqual((change['was'], change['now'], change['articles']), ('contradicted', 'supported', []))
        self.assertIn('No entró ningún artículo', change['why'])
        [row] = support.related(self.root, 'p', '¿Sube el contador azul?')
        self.assertIn('No entró ningún artículo', row['changes'][0]['why'])
        from ez.deliver import statement_lines
        self.assertNotIn('Se sumó', ' '.join(statement_lines([row])))

    def test_a_new_question_also_compares_what_was_affirmed_other_days(self):
        self.say(run='ez-1', answer={'claims': []})
        self.judge(run='ez-1', found=self.ALL['found'], taken='menciona', named='menciona', against='menciona')
        self.paper('later', 'We found that the blue counter did not rise after two weeks of warm trials.')
        self.load()
        value = self.say('El contador azul sube solo en ensayos tibios | blue counter rises in warm trials; the counter rose when warm', run='ez-2', answer={'claims': []}, show=True)
        self.assertTrue(value['also_comparing'].startswith('1 '))
        self.assertEqual([row['text'] for row in value['statements']], ['El contador azul sube solo en ensayos tibios'])
        later = next(block for sheet in value['sheets'] for block in sheet.split('ARTÍCULO ')[1:] if 'did not rise after two weeks' in block)
        self.assertIn(CLAIM, later)
        # What was read of the old articles for the old statement is not read again.
        self.assertEqual(sum(sheet.count(f'] {CLAIM}') for sheet in value['sheets']), 1)

    def test_an_article_that_changes_nothing_is_said_to_change_nothing(self):
        self.say(run='ez-1', answer={'claims': []})
        self.judge(run='ez-1', found=self.ALL['found'], taken='menciona', named='menciona', against='menciona')
        self.paper('kettle', 'Another purple kettle boils slowly in a fictional valley with wide streets.')
        self.load()
        value = support.review(self.root, 'p')
        self.assertNotIn('sheets', value)
        self.assertIn('no cambian nada', value['next_action'])
        self.assertTrue(support.review(self.root, 'p')['next_action'].startswith('No hay nada nuevo que comparar'))
        self.assertEqual(support.outdated(self.root, 'p'), {})

    def test_the_studies_of_a_statement_do_not_leave_when_others_enter(self):
        from unittest.mock import patch
        self.say()
        self.judge(**self.ALL)
        self.paper('later', FOUND + ' Later on.')
        self.load()
        # What a word weighs changes with every article: here none of the old ones would reach the threshold again.
        with patch('ez.support.MATCH', 2):
            [row] = support.review(self.root, 'p')['statements']
        self.assertEqual((row['state'], len(row['found']), len(row['contradicts'])), ('disputed', 1, 1))
        # Another way of looking for it does look in all of them again.
        self.assertEqual(self.say(f'{CLAIM} | {TERMS}; the counter after warm weeks')['unread'], 1)

    def test_what_the_readers_wrote_is_not_lost_nor_registered_twice(self):
        text = Path(self.say()['sheets'][0]).read_text(encoding='utf-8')
        target = Path(re.search(r'Escribe en (.+?\.txt) una línea', text)[1])
        target.write_text('\n'.join(f'{name}: menciona' for name in re.findall(r'^\[([0-9a-f]{8})\]', text, re.M)), encoding='utf-8')
        with self.assertRaisesRegex(ContractError, 'falta registrarlo'):
            support.review(self.root, 'p')
        support.review(self.root, 'p', reader='otro lector')
        self.assertFalse(target.exists())

    def test_what_is_written_has_to_say_something_and_how_to_look_for_it(self):
        with self.assertRaises(ContractError) as caught:
            support.review(self.root, 'p', 'ez-1', {'claims': [{'id': 'qa1-1'}]}, say=self.write('Contador azul | blue counter; counter', f'{CLAIM} | blue counter',
                                                                                              f'{CLAIM} | {TERMS} | qa9-9'))
        for words in ('no es una afirmación entera', 'le faltan búsquedas', 'no están en la entrega: qa9-9'):
            self.assertIn(words, str(caught.exception))
        # The file is the whole list: what leaves it leaves the answer and stays in the project.
        self.say()
        other = 'El hervidor violeta hierve rápido en otro pueblo. | purple kettle boils; kettle fictional village'
        self.assertEqual(len(self.say(other)['statements']), 1)
        self.assertEqual(len(support.load(self.root, 'p')['statements']), 2)

    def write(self, *lines):
        self.file.write_text('\n'.join(lines), encoding='utf-8')
        return self.file

    def test_an_article_notebooklm_cited_is_read_even_if_the_search_misses_it(self):
        source = next(s for s in answers.library(self.root, 'p') if s['content_sha256'] == self.sha('other'))
        answer = {'claims': [{'id': 'qa1-1', 'references': [{'page': 2, 'cited_text': OTHER, 'source': source}]}]}
        value = support.review(self.root, 'p', 'ez-1', answer, say=self.write(f'{CLAIM} | {TERMS} | qa1-1'), show=True)
        self.assertEqual(value['unread'], 5)
        self.assertIn(OTHER, value['sheets'][0])

    def test_the_report_says_who_found_it_and_who_not_to_cite(self):
        self.say()
        self.judge(**self.ALL)
        answer = {'claims': [], 'answer': {'status': 'complete'}, 'delivery': 'direct', 'contract_hash': 'c', 'corpus_hash': 'd'}
        contract = {'question': {'original': '¿Subió?'}, 'scope': [{'id': 'sq1', 'question': '¿Subió?'}]}
        report = report_markdown(answer, contract, {'run_id': 'ez-1'}, support.of_run(self.root, 'p', support.digest('p')[:8]))
        self.assertIn('**Hay estudios a favor y en contra**: 1 lo halló, 1 halló lo contrario, 1 lo toma de otro.', report)
        self.assertRegex(report, r'Lo halló: .*, p\. 2 \(' + SEEN + r'\): «We measured')
        self.assertIn('no los cites para esto', report)
        self.assertNotIn('Qué se puede afirmar', report_markdown(answer, contract, {'run_id': 'ez-1'}))

    def test_finding_no_effect_is_not_told_as_finding_the_opposite(self):
        self.say()
        value = self.judge(second=None, **self.ALL)
        text = Path(value['sheets'][0]).read_text(encoding='utf-8')
        name = support.pair_key(support.digest(CLAIM)[:8], self.sha('against'))
        self.confirmed(value, 'sí')
        target = Path(re.search(r'Escribe en (.+?\.txt) una línea', text)[1])
        written = target.read_text(encoding='utf-8')
        # A bare yes does not say which of the two it was, so it is asked again.
        target.write_text(written.replace(f'{name}: sí, al revés', f'{name}: sí'), encoding='utf-8')
        value = support.review(self.root, 'p', reader='segundo lector')
        self.assertIn('«sí, al revés» o «sí, sin efecto»', value['rejected'][0])
        # Nor does it say what was measured, and that is where a reader sees that it was something else.
        self.confirmed(value, 'sí, sin efecto')
        target.write_text(f'{name}: sí, sin efecto', encoding='utf-8')
        value = support.review(self.root, 'p', reader='segundo lector')
        self.assertIn('di cómo salió: sorteo, medición, encuesta o cálculo', value['rejected'][0])
        self.confirmed(value, 'sí, sin efecto')
        target.write_text(f'{name}: sí, sin efecto: medición; no subió', encoding='utf-8')
        value = support.review(self.root, 'p', reader='segundo lector')
        self.assertIn('di qué midió, en quién o en qué, y qué le salió', value['rejected'][0])
        self.confirmed(value, 'sí, sin efecto')
        [row] = support.review(self.root, 'p', reader='segundo lector')['statements']
        self.assertEqual((row['state'], row['count']), ('disputed', '1 lo halló, 1 no halló ese efecto, 1 lo toma de otro'))
        self.assertNotIn('contradicts', row)
        self.judge(second='sí, sin efecto', found='menciona', taken='menciona', against=self.ALL['against'])
        [row] = support.review(self.root, 'p')['statements'] or support.of_run(self.root, 'p', support.digest('p')[:8])
        self.assertEqual(row['state'], 'contradicted')

    def test_a_registry_edited_by_hand_is_not_served(self):
        self.say()
        self.judge(**self.ALL)
        path = support.shelf(self.root, 'p')
        path.write_text(path.read_text(encoding='utf-8').replace('"found"', '"mentions"'), encoding='utf-8')
        with self.assertRaisesRegex(ContractError, 'cambió fuera de EZ'):
            support.related(self.root, 'p', '¿Sube el contador azul?')


class DeliveryTests(test_v6_rules.DirectDeliveryTests):
    """The delivery sends the agent to the reading before it answers."""
    def test_the_delivery_and_the_answer_ask_for_the_reading(self):
        _, state = self.run_engine()
        self.assertIn(f'ez support {state["run_id"]} --json', state['next_action'])
        _, answer = self.cli('status', str(self.folder), '--answer')
        self.assertIn(f'ez support {state["run_id"]} --json', answer['next_action'])
        self.assertEqual(self.cli('support', str(self.folder))[1]['statements'], [])

    def test_when_notebooklm_fails_the_question_is_answered_with_the_articles(self):
        from ez.process import Result
        root, project = Path(self.temp.name), ('support', self.folder.name)
        self.assertIn('todavía no terminó de reunir', self.cli(*project)[1]['next_action'])
        self.service = lambda args, **kwargs: Result(1, '', 'the service is down', None)
        code, state = self.run_engine()
        self.assertEqual((code, state['answer']['status']), (3, 'unavailable'))
        self.assertIn(f'ez support {self.folder.name} los lee sin NotebookLM', state['next_action'])
        self.assertIn({'label': 'Responder ya, sin NotebookLM', 'action': f'ez support {self.folder.name}'}, state['choices'])
        self.assertNotIn('answered_statements', self.cli('status', self.folder.name)[1])
        papers = root / 'papers'
        papers.mkdir()
        make_pdf(papers / 'found.pdf', ['Imaginary study called found\nIntroduction\nA fictional town.', f'Results\n{FOUND} End.'])
        add(root, 'general', papers, lookup=lambda doi: None)
        self.assertIn(f'ez support {self.folder.name}', self.cli('draft', self.folder.name)[1]['next_action'])
        say = root / 'say.txt'
        say.write_text(f'{CLAIM} | {TERMS}', encoding='utf-8')
        value = self.cli(*project, '--say', str(say))[1]
        self.assertEqual(value['question'], read_json(self.folder / 'research-contract.json')['question']['original'])
        text = Path(value['sheets'][0]).read_text(encoding='utf-8')
        Path(re.search(r'Escribe en (.+?\.txt) una línea', text)[1]).write_text(
            f'{re.search(r"^.([0-9a-f]{8}). El contador", text, re.M)[1]}: halló | p2: {FOUND}', encoding='utf-8')
        self.assertTrue(SupportTests.confirmed(self.cli(*project, '--reader', 'otro lector')[1]))
        [row] = self.cli(*project, '--reader', 'segundo lector')[1]['statements']
        self.assertEqual(row['state'], 'supported')
        index = next(root.glob('projects/*/README.md')).read_text(encoding='utf-8')
        self.assertIn('answered from its articles', index)
        self.assertIn('do not answer from these files', index)
        # Another day, and for whoever only looks at the run: the answer is there although NotebookLM is not.
        status = self.cli('status', self.folder.name)[1]
        self.assertEqual(status['answered_statements'], 1)
        self.assertIn(f'ez draft {self.folder.name}', status['next_action'])
        listed = self.cli('projects')[1]
        self.assertEqual([row['answered_statements'] for row in listed['projects']], [1])
        self.assertIn('ez support --project', listed['next_action'])
        self.assertEqual(self.cli('draft', self.folder.name)[1]['statements'][0]['found'][0]['marker'], row['found'][0]['marker'])
        draft = root / 'draft.md'
        draft.write_text(f'El contador azul sube de 12 a 30 unidades {row["found"][0]["marker"]}.', encoding='utf-8')
        code, checked = self.cli('draft', self.folder.name, '--check', str(draft))
        self.assertEqual((code, checked['valid'], checked['ready']), (0, True, False))

    def test_whoever_does_not_use_notebooklm_chooses_it_in_the_plan_and_it_is_never_called(self):
        with lock(self.folder):
            store = Store(self.folder); state = store.state()
            contract = read_json(self.folder / 'research-contract.json')
            contract['plan']['delivery'] = 'articles'
            state['contract_hash'] = digest(contract)
            store.commit(state, {'research-contract.json': contract})

        def never(args, **kwargs):
            raise AssertionError(f'NotebookLM was called: {args}')
        self.service = never
        code, state = self.run_engine()
        self.assertEqual((code, state['phase'], state['legacy_signals']), (2, 'reading', ['NEEDS_READING']))
        self.assertIn(f'ez support {self.folder.name} --say', state['next_action'])
        self.assertNotIn('Volver a intentar', str(state['choices']))
        self.assertIn('Ya tengo', state['progress']['say'])
        waited = self.cli('wait', self.folder.name, '--seconds', '1')[1]
        self.assertIs(waited['running'], False)
        output = StringIO()
        with redirect_stdout(output), patch('ez.cli.load_environment'):
            main(['--root', self.temp.name, 'wait', self.folder.name, '--seconds', '1'])
        self.assertIs(json.loads(output.getvalue())['running'], False)
        self.assertNotIn('notebooklm_questions', waited)
        value = self.cli('support', self.folder.name)[1]
        self.assertIn('without_notebooklm', value)
        self.assertEqual(self.cli('status', self.folder.name)[1]['read'].partition(',')[0], 'docs/agent/entrega.md')
        # Going on without having read them says the same again.
        self.assertEqual(self.run_engine()[1]['legacy_signals'], ['NEEDS_READING'])

    def test_the_reports_of_other_days_say_what_changed_unless_the_person_edited_them(self):
        self.run_engine()
        root, papers = Path(self.temp.name), Path(self.temp.name) / 'papers'
        papers.mkdir()
        say = root / 'say.txt'
        say.write_text(f'{CLAIM} | {TERMS}', encoding='utf-8')
        self.assertEqual(self.cli('support', str(self.folder), '--say', str(say))[1]['statements'][0]['state'], 'absent')
        report = Path(read_json(self.folder / 'run-state.json')['workspace']['report'])

        def arrives(name, line):
            make_pdf(papers / f'{name}.pdf', [f'Imaginary study called {name}\nIntroduction\nA fictional town.', f'Results\n{line} End of {name}.'])
            add(root, 'general', papers, lookup=lambda doi: None)
            text = Path(self.cli('support', '--project', 'general')[1]['sheets'][0]).read_text(encoding='utf-8')
            verdict = 'halló' if line == FOUND else 'contradice: no subió'
            Path(re.search(r'Escribe en (.+?\.txt) una línea', text)[1]).write_text(
                f'{re.search(r"^.([0-9a-f]{8}). El contador", text, re.M)[1]}: {verdict} | p2: {line}', encoding='utf-8')
            self.assertTrue(SupportTests.confirmed(self.cli('support', '--project', 'general', '--reader', 'otro lector')[1]))
            return self.cli('support', '--project', 'general', '--reader', 'segundo lector')[1]
        planned = self.cli('research', '¿Sube el contador azul?', '--project', 'general', '--plan-only')[1]
        self.assertEqual([row['state'] for row in planned['affirmed_before']], ['absent'])
        self.assertIn('ez recall', planned['next_action'])
        value = arrives('first', FOUND)
        self.assertEqual((value['changes'][0]['was'], value['changes'][0]['now'], len(value['reports_updated'])), ('absent', 'supported', 1))
        self.assertRegex(report.read_text(encoding='utf-8'), r'Cambió el \d{4}-\d\d-\d\d.*lo halló')
        report.write_text('Lo que escribí yo.', encoding='utf-8')
        value = arrives('second', AGAINST)
        self.assertEqual((value['changes'][0]['now'], len(value['reports_edited_by_hand'])), ('disputed', 1))
        self.assertEqual(report.read_text(encoding='utf-8'), 'Lo que escribí yo.')


for name in [n for n in dir(test_v6_rules.DirectDeliveryTests) if n.startswith('test_')]:
    setattr(DeliveryTests, name, None)  # Only the fixture is wanted; those tests run in their own file.


if __name__ == '__main__':
    unittest.main()
