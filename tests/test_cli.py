from contextlib import redirect_stdout
from io import StringIO
from copy import deepcopy
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from ez.cli import main, create_run, import_contract
from ez.contracts import ContractError, draft
from ez.setup import prepare
from ez.state import Store, atomic_json, lock, read_json


class CliTests(unittest.TestCase):
    def scope_contract(self):
        contract = draft('Eficacia y seguridad', {})
        contract['scope'] = [{'id': 'sq1', 'question': 'Eficacia', 'central': True},
                             {'id': 'sq2', 'question': 'Seguridad', 'central': True}]
        contract['source_policies'] = [{'source_id': 'required', 'policy': 'hard_block', 'scope_ids': ['sq2'],
                                       'rationale': 'Fuente de seguridad requerida', 'locked_by_user': True}]
        return contract

    def test_scope_meaning_cannot_move_after_discovery_even_with_policy_authorization(self):
        with tempfile.TemporaryDirectory() as temp:
            contract = self.scope_contract()
            folder, state = create_run(Path(temp), contract['question']['original'], {}, contract)
            proposal = deepcopy(contract)
            proposal['scope'][0]['question'], proposal['scope'][1]['question'] = 'Seguridad', 'Eficacia'
            proposal_path = Path(temp) / 'proposal.json'; atomic_json(proposal_path, proposal)
            with lock(folder):
                state['discovery_complete'] = True; Store(folder).update(state)
                before = (folder / 'events.jsonl').read_bytes()
                for authorized in (False, True):
                    with self.assertRaisesRegex(ContractError, 'alcance después'):
                        import_contract(folder, proposal_path, authorized)
                self.assertEqual((folder / 'events.jsonl').read_bytes(), before)
                self.assertEqual(read_json(folder / 'research-contract.json'), contract)

    def test_locked_scope_changes_need_authorization_before_discovery(self):
        with tempfile.TemporaryDirectory() as temp:
            contract = self.scope_contract()
            folder, _ = create_run(Path(temp), contract['question']['original'], {}, contract)
            proposal = deepcopy(contract); proposal['scope'][1]['question'] = 'Otro significado'
            proposal_path = Path(temp) / 'proposal.json'; atomic_json(proposal_path, proposal)
            with lock(folder):
                with self.assertRaisesRegex(ContractError, 'obligación'):
                    import_contract(folder, proposal_path)
                import_contract(folder, proposal_path, accept_policy_change=True)
            self.assertEqual(read_json(folder / 'research-contract.json')['scope'][1]['question'], 'Otro significado')

    def test_scope_order_can_change_without_changing_meaning(self):
        with tempfile.TemporaryDirectory() as temp:
            contract = self.scope_contract()
            folder, state = create_run(Path(temp), contract['question']['original'], {}, contract)
            proposal = deepcopy(contract); proposal['scope'].reverse()
            proposal_path = Path(temp) / 'proposal.json'; atomic_json(proposal_path, proposal)
            with lock(folder):
                state['discovery_complete'] = True; Store(folder).update(state)
                import_contract(folder, proposal_path)
            self.assertEqual(read_json(folder / 'research-contract.json')['scope'], proposal['scope'])

    def invoke(self, args):
        output = StringIO()
        with redirect_stdout(output), patch('ez.cli.load_environment'):
            result = main(args)
        return result, json.loads(output.getvalue())

    def test_context_is_preserved_in_contract_and_machine_output_is_single_json(self):
        with tempfile.TemporaryDirectory() as folder:
            root = str(Path(folder) / 'runs')
            code, context = self.invoke(['--root', root, 'context', '--project', 'thesis', '--set', 'discipline', 'Biología', '--json'])
            self.assertEqual(code, 0)
            code, result = self.invoke(['research', 'Pregunta natural', '--project', 'thesis', '--plan-only', '--root', root, '--json'])
            self.assertEqual(code, 0)
            contract = read_json(Path(result['path']) / 'research-contract.json')
            self.assertEqual(contract['context']['discipline'], 'Biología')
            self.assertEqual(contract['operator']['backend'], 'host_agent')
            self.assertEqual(contract['plan']['status'], 'needs_host_plan')
            code, waiting = self.invoke(['continue', result['path'], '--json'])
            self.assertEqual(code, 2)
            self.assertEqual(waiting['legacy_signals'], ['NEEDS_PLAN'])
            code, context = self.invoke(['context', '--project', 'thesis', '--root', root, '--json'])
            self.assertEqual(code, 0)
            self.assertEqual(context['research_history'][0]['run_id'], result['run_id'])
            self.assertTrue(context['research_history'][0]['evidence_must_be_rechecked'])

    def test_pdf_import_keeps_origin_and_requires_identity_decision(self):
        from pypdf import PdfWriter
        from ez.cli import create_run
        from ez.contracts import draft
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            contract = draft('Pregunta', {})
            contract['source_policies'] = [{'source_id': 'manual1', 'policy': 'hard_block', 'scope_ids': ['sq1'],
                                           'rationale': 'Fuente solicitada', 'locked_by_user': True, 'title': 'Fuente sintética'}]
            folder, _ = create_run(root / 'runs', 'Pregunta', {}, contract)
            pdf = root / 'user.pdf'; writer = PdfWriter(); writer.add_blank_page(width=72, height=72)
            with pdf.open('wb') as stream:
                writer.write(stream)
            code, status = self.invoke(['rescue', str(folder), '--source', 'manual1', '--import', str(pdf),
                                   '--origin-provider', 'institution', '--origin', 'Biblioteca del usuario', '--source-version', 'accepted', '--json'])
            self.assertEqual(code, 0)
            self.assertEqual(status['execution']['status'], 'waiting_user')
            self.assertEqual(status['integrity']['status'], 'pending')
            self.assertEqual(status['phase'], 'acquire')
            source = read_json(folder / 'sources.json')[0]
            self.assertEqual(source['identity_status'], 'needs_review')
            self.assertEqual(source['provenance']['source_version'], 'accepted')
            self.assertEqual(source['provenance']['origin_provider'], 'institution')
            code, _ = self.invoke(['rescue', str(folder), '--source', 'manual1', '--confirm-identity', '--json'])
            self.assertEqual(code, 0)
            self.assertEqual(read_json(folder / 'sources.json')[0]['identity_status'], 'verified')

    def test_setup_check_is_read_only(self):
        from ez.process import Result
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder) / 'researches'
            with patch('ez.setup.executable', side_effect=lambda name: name if name == 'notebooklm' else None), patch('ez.setup.run', return_value=Result(0, '{"notebooks": []}', '')):
                checks = prepare(root, check=True)
                self.assertTrue(checks['can_notebook_qa'])
                self.assertNotIn('can_recall', checks)
                self.assertEqual(list(Path(folder).iterdir()), [])
                prepare(root)
                config = root / 'ez-config.json'
                before = config.read_bytes()
                prepare(root)
                self.assertEqual(config.read_bytes(), before)

    def test_setup_missing_notebooklm_has_action_without_false_readiness(self):
        with tempfile.TemporaryDirectory() as folder, patch('ez.setup.executable', return_value=None):
            checks = prepare(Path(folder) / 'runs', check=True)
            self.assertTrue(checks['can_plan'])
            self.assertFalse(checks['can_notebook_qa'])
            self.assertIn('--install-notebooklm', checks['next_action'])

    def test_setup_installs_notebooklm_with_login_browser(self):
        from ez.setup import NOTEBOOKLM_SPEC
        self.assertTrue(NOTEBOOKLM_SPEC.startswith('notebooklm-py[browser]=='))
        self.assertIn('notebooklm-py[browser]==', (Path(__file__).resolve().parents[1] / 'pyproject.toml').read_text(encoding='utf-8'))

    def test_setup_flags_isolated_install_without_playwright(self):
        from ez.process import Result
        with tempfile.TemporaryDirectory() as folder:
            scripts = Path(folder) / 'tools/Scripts'
            scripts.mkdir(parents=True)
            command = scripts / 'notebooklm.exe'
            command.write_text('')
            (scripts / ('python.exe' if os.name == 'nt' else 'python')).write_text('')

            from ez.setup import BROWSER_PATH

            def fake_run(argv, timeout=60, **_):
                return Result(1, '', 'No module named playwright') if argv[1:] == ['-c', BROWSER_PATH] else Result(1, '', 'auth')
            with patch('ez.setup.executable', return_value=str(command)), patch('ez.setup.isolated_notebooklm', return_value=str(command)), \
                    patch('ez.setup.run', side_effect=fake_run):
                checks = prepare(Path(folder) / 'runs', check=True)
            self.assertTrue(checks['login_browser_missing'])
            self.assertIn('--install-notebooklm', checks['next_action'])
            self.assertEqual(checks['next_step']['id'], 'notebooklm_installed')

            def installed_run(argv, timeout=60, **_):
                # Playwright and the Chromium it needs (any existing file stands for the browser executable).
                return Result(0, str(command) + '\n', '') if argv[1:] == ['-c', BROWSER_PATH] else Result(1, '', 'auth')
            with patch('ez.setup.executable', return_value=str(command)), patch('ez.setup.isolated_notebooklm', return_value=str(command)), \
                    patch('ez.setup.run', side_effect=installed_run):
                checks = prepare(Path(folder) / 'runs', check=True)
            self.assertFalse(checks['login_browser_missing'])
            self.assertEqual(checks['next_step']['id'], 'projects_dir')

    def test_ez_prefers_its_isolated_notebooklm_over_another_on_path(self):
        from ez.paths import executable
        with tempfile.TemporaryDirectory() as home, patch('pathlib.Path.home', return_value=Path(home)), \
                patch('shutil.which', return_value='C:/other-agent/notebooklm.exe'), patch.dict(os.environ, {}, clear=False):
            os.environ.pop('EZRESEARCH_NOTEBOOKLM_EXE', None)
            self.assertEqual(executable('notebooklm'), 'C:/other-agent/notebooklm.exe')
            isolated = Path(home) / '.ezresearch/tools/notebooklm' / ('Scripts/notebooklm.exe' if os.name == 'nt' else 'bin/notebooklm')
            isolated.parent.mkdir(parents=True)
            isolated.write_text('')
            self.assertEqual(executable('notebooklm'), str(isolated))

    def test_setup_reports_a_half_finished_login_and_offers_a_fresh_one(self):
        from ez.process import Result
        missing = Result(2, '{"error": true, "message": "Missing required cookies: SID, __Secure-1PSIDTS"}', '')
        with tempfile.TemporaryDirectory() as folder, patch('ez.setup.executable', return_value='notebooklm'), \
                patch('ez.setup.run', return_value=missing):
            checks = prepare(Path(folder) / 'runs', check=True)
        self.assertFalse(checks['can_notebook_qa'])
        self.assertEqual(checks['notebooklm_failure'], 'incomplete_login')
        self.assertEqual(checks['login_command'][-3:], ['ez', 'setup', '--login'])

    def test_login_does_not_reopen_the_window_when_access_already_works(self):
        from ez import setup
        from ez.process import Result
        with patch('ez.setup.executable', return_value='notebooklm'), patch('ez.setup.notebooklm_python', return_value=Path('python')),                 patch('ez.setup.run', return_value=Result(0, '{"notebooks": []}', '')), patch('subprocess.Popen') as popen:
            result = setup.start_login()
        self.assertFalse(result['login_started'])
        popen.assert_not_called()

    def test_login_records_what_happened_in_the_window(self):
        import subprocess
        from types import SimpleNamespace
        from ez import setup
        def done(stdout='', code=0):
            return SimpleNamespace(stdout=stdout, stderr='', returncode=code)
        cases = {'ready': [done('{"outcome": "signed_in"}'), done(), done('{"notebooks": []}')],
                 'browser_closed': [done('{"outcome": "browser_closed"}', 1)],
                 'saved_session_invalid': [done('{"outcome": "signed_in"}'), done(), done(code=2)]}
        for expected, calls in cases.items():
            with self.subTest(expected=expected), tempfile.TemporaryDirectory() as temp,                     patch('ez.setup.LOGIN_STATUS', Path(temp) / 'login-status.json'),                     patch('ez.setup.executable', return_value='notebooklm'), patch('ez.setup.notebooklm_python', return_value=Path('python')),                     patch.object(subprocess, 'CREATE_NO_WINDOW', 0, create=True), patch('subprocess.run', side_effect=calls):
                self.assertEqual(setup.run_login(), expected)
                self.assertEqual(read_json(Path(temp) / 'login-status.json')['state'], expected)

    def test_setup_rejects_success_exit_with_unknown_notebook_envelope(self):
        from ez.process import Result
        for payload in ('{}', '<html>login</html>', '{"notebooks": [null]}', '{"notebooks": [{"id": "a"}, {"id": "a"}]}'):
            with self.subTest(payload=payload), tempfile.TemporaryDirectory() as folder:
                with patch('ez.setup.executable', return_value='notebooklm'), patch('ez.setup.run', return_value=Result(0, payload, '')):
                    checks = prepare(Path(folder) / 'runs', check=True)
                self.assertFalse(checks['can_notebook_qa'])
                self.assertEqual(checks['notebooklm_failure'], 'invalid_notebooklm_output')


class ProjectsDirTests(unittest.TestCase):
    def test_projects_move_to_the_chosen_visible_folder_and_the_install_is_recorded(self):
        from ez.workspace import ensure
        with tempfile.TemporaryDirectory() as temp, patch('ez.setup.executable', return_value=None):
            root = Path(temp) / '.ezresearch' / 'runs'
            old = ensure(root, 'tesis')
            (Path(old['inbox']) / 'mio.pdf').write_bytes(b'%PDF-1.4')
            visible = Path(temp) / 'Documents' / 'EZresearchLM' / 'projects'
            checks = prepare(root, projects_dir=str(visible))
            self.assertEqual(Path(checks['projects_dir']), visible.resolve())
            self.assertTrue((visible / 'tesis' / 'inbox' / 'mio.pdf').exists())
            self.assertTrue((root.parent / 'projects' / 'tesis' / 'inbox' / 'mio.pdf').exists())
            self.assertEqual((visible / 'tesis' / 'inbox' / 'mio.pdf').read_bytes(), b'%PDF-1.4')
            self.assertEqual(Path(ensure(root, 'otro')['project']).parent, visible.resolve())
            pointer = read_json(root.parent / 'install.json')
            self.assertEqual(pointer['runs_root'], str(root))
            self.assertIn('python', pointer)
            before = sorted(p.name for p in root.parent.iterdir())
            prepare(root, check=True)
            self.assertEqual(sorted(p.name for p in root.parent.iterdir()), before)


class ContinueCanWaitForTheStageTests(unittest.TestCase):
    """Answering «sigue corriendo» costs the caller a second call, and 20 of 34 `ez continue` of a measured run
    came back that way: 10,39 M of context resent for nothing (2026-12-24)."""

    class Worker:
        """A stage that ends after `ends_after` polls, as a detached worker would."""

        def __init__(self, ends_after):
            self.polls, self.ends_after, self.returncode, self.pid = 0, ends_after, 0, 4321

        def poll(self):
            self.polls += 1
            return 0 if self.polls >= self.ends_after else None

    def run_in_background(self, seconds, ends_after):
        from types import SimpleNamespace
        from ez import cli
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        log = Path(temp.name) / 'log.txt'
        log.write_text('{"kind": "continue", "phase": "done"}\n', encoding='utf-8')
        worker = self.Worker(ends_after)
        output = StringIO()
        with patch.object(cli, 'spawn_worker', return_value=(worker, log)), redirect_stdout(output):
            code = cli.in_background(Path(temp.name), ['continue', 'run'],
                                     SimpleNamespace(command='continue', run='run', project='general',
                                                     seconds=seconds, json=True))
        return code, output.getvalue(), worker

    def test_it_waits_and_answers_as_the_command_would_when_the_stage_ends(self):
        code, printed, _ = self.run_in_background(570, ends_after=3)
        self.assertEqual(code, 0)
        self.assertIn('"phase": "done"', printed)
        self.assertNotIn('background', printed)

    def test_seconds_zero_launches_and_answers_at_once(self):
        code, printed, worker = self.run_in_background(0, ends_after=10 ** 6)
        self.assertEqual((code, worker.polls), (0, 2))  # the loop's check and the one after it
        self.assertTrue(json.loads(printed)['running'])
        self.assertIn('--seconds', json.loads(printed)['next_action'])

    def test_without_seconds_the_wait_of_before_is_kept(self):
        from ez.cli import FOREGROUND_SECONDS
        self.assertEqual(FOREGROUND_SECONDS, 25)


class TheDeliveryAnswersWhatTheReportWasRereadForTests(unittest.TestCase):
    """After a delivery the agent went back to the report 24 times, in 12 reads and 12 searches, for the answer
    to each subquestion, for what is not covered and for which works got in: 14,3 M of context resent to add
    110 kB of text (2026-12-24)."""

    report = {'schema_version': '2.1', 'answer': {'status': 'complete', 'scope_ids': ['s1']},
              'coverage': [{'scope_id': 's1', 'question': '¿Qué condiciones se probaron?', 'status': 'sufficient'},
                           {'scope_id': 's2', 'question': '¿Qué pasa en otro sistema?', 'status': 'insufficient'}],
              'claims': [{'id': 'qa1-1', 'text': 'Una afirmación.', 'scope_ids': ['s1'],
                          'references': [{'source_id': 'src-a', 'page': 3,
                                          'source': {'source_id': 'src-a', 'authors': ['Wu, L.'], 'year': 2022,
                                                     'title': 'Un trabajo'}},
                                         {'source_id': 'src-a', 'page': 4, 'source': {'source_id': 'src-a'}}]},
                         {'id': 'qa1-2', 'text': 'Otra afirmación.', 'scope_ids': ['s1'],
                          'references': [{'source_id': 'src-b', 'page': 1, 'source': {'source_id': 'src-b'}}]}],
              'withheld_claims': [{'id': 'qa2-1', 'scope_ids': ['s2'], 'reason': 'verdict_unsupported'}]}

    def test_each_subquestion_carries_the_markers_that_answer_it(self):
        from ez.cli import answer_view
        shown = answer_view(deepcopy(self.report))
        first, second = shown['by_question']
        self.assertEqual((first['question'], first['status'], first['claims']),
                         ('¿Qué condiciones se probaron?', 'sufficient', 2))
        self.assertEqual(first['markers'], ['[EZ:qa1-1]', '[EZ:qa1-2]'])
        self.assertNotIn('withheld', first)
        self.assertEqual((second['claims'], second['markers'], second['withheld']), (0, [], 1))

    def test_every_work_the_delivery_cites_is_listed_with_its_citation(self):
        from ez.cli import answer_view
        shown = answer_view(deepcopy(self.report))
        self.assertEqual([row['source_id'] for row in shown['sources_answering']], ['src-a', 'src-b'])
        self.assertEqual(shown['sources_answering'][0]['claims'], 1)  # one claim cites it, on two pages
        self.assertIn('Wu', shown['sources_answering'][0]['citation'])

    def test_an_answer_with_no_claims_still_says_what_each_question_is_waiting_for(self):
        from ez.cli import answer_view
        shown = answer_view(dict(deepcopy(self.report), claims=[]))
        self.assertEqual([row['claims'] for row in shown['by_question']], [0, 0])
        self.assertEqual(shown['sources_answering'], [])


class ThePlanSaysWhatTheRunWillCostTests(unittest.TestCase):
    """The plan showed how long a run would take and asked for a yes, and said nothing about money, while a full
    run billed 56,68 USD to the person's own account (2026-12-24)."""

    def plan_for(self, reuse_only=False, delivery='direct'):
        from ez.contracts import draft, estimate
        contract = draft('Pregunta de prueba', {})
        contract['plan'] = {'status': 'ready', 'stop_rule': 'una ronda', 'delivery': delivery,
                            'queries': [{'id': 'q1', 'text': 'x', 'provider': 'crossref', 'scope_ids': ['sq1']}],
                            'notebook_questions': [{'id': 'qa1', 'text': 'p', 'scope_ids': ['sq1']}]}
        if reuse_only:
            contract['plan']['discovery_mode'] = 'reuse_only'
        return estimate(contract)

    def test_the_text_the_person_approves_names_the_money_and_who_pays_it(self):
        guess = self.plan_for()
        self.assertIn('dólares de tu cuenta de IA', guess['text'])
        self.assertIn('EZ no cobra', guess['cost']['who_pays'])
        self.assertIn('NotebookLM no gasta tokens', guess['cost']['who_pays'])
        self.assertIn('56,68', guess['cost']['basis'])

    def test_a_run_that_reads_the_articles_does_not_promise_questions_to_notebooklm(self):
        guess = self.plan_for(delivery='articles')
        self.assertEqual(guess['notebooklm_questions'], 0)
        self.assertIn('No usa NotebookLM', guess['text'])
        self.assertIn('única corrida medida', guess['text'])
        self.assertIn('EZ no cobra', guess['cost']['who_pays'])
        self.assertNotIn('consultas a NotebookLM', guess['text'])
        self.assertLess(guess['minutes'][1], self.plan_for()['minutes'][1])

    def test_a_run_over_a_corpus_already_loaded_costs_less_than_one_from_scratch(self):
        self.assertLess(self.plan_for(reuse_only=True)['cost']['usd'][1],
                        self.plan_for()['cost']['usd'][0] + 1)

    def test_the_estimate_says_the_price_depends_on_the_person_plan(self):
        basis = self.plan_for()['cost']['basis']
        self.assertIn('tu plan', basis)
        self.assertIn('diciembre de 2026', basis)


class TheEstimateCountsGroupsNotQuestionsTests(unittest.TestCase):
    """The questions go to NotebookLM in groups, and a group waits about as long as its slowest question."""

    def contract(self, questions):
        from ez.contracts import draft
        value = draft('Pregunta de prueba', {})
        value['plan'] = {'status': 'ready', 'queries': [], 'stop_rule': 'Una ronda',
                         'discovery_mode': 'reuse_only',
                         'notebook_questions': [{'id': f'qa{n}', 'text': f'Pregunta {n}', 'scope_ids': ['sq1']}
                                                for n in range(questions)]}
        return value

    def test_five_questions_are_three_rounds_not_five_waits(self):
        from ez.contracts import estimate
        value = estimate(self.contract(5))
        self.assertIn('3 tandas', value['text'])
        self.assertEqual(value['notebooklm_questions'], 5)
        self.assertLess(value['minutes'][1], estimate(self.contract(10))['minutes'][1])

    def test_one_at_a_time_keeps_the_old_wording_and_a_longer_estimate(self):
        from ez.contracts import estimate
        with patch.dict('os.environ', {'EZ_QUESTIONS_AT_ONCE': '1'}):
            alone = estimate(self.contract(6))
        paired = estimate(self.contract(6))
        self.assertIn('Cada pregunta tarda', alone['text'])
        self.assertGreater(alone['minutes'][1], paired['minutes'][1])
