from argparse import Namespace
import json
from pathlib import Path
import tempfile
import unittest
import unittest.mock

from scripts.simulate_user import END, EZ_CALL, claude_turn, marker_kinds, read_stream, simulate, summarize


def args(out, **extra):
    base = dict(question='¿Qué se sabe de X?', out=str(out), persona='una tesista', ez_dir=str(out), max_turns=5,
                operator_timeout=60, permission_mode='dontAsk', allowed_tools='Bash,Read', model=None,
                operator_model=None, claude_bin='claude')
    base.update(extra)
    return Namespace(**base)


class SimulateUserTests(unittest.TestCase):
    def test_relays_messages_resumes_sessions_and_stops_when_student_ends(self):
        calls = []
        script = iter(['Quiero investigar X.', 'Plan listo, ¿arranco? [EZ:c1]', 'Sí.',
                       'Hallazgo A [EZ:c1] [EZ:c2]', 'Gracias. ' + END])

        def turn(binary, message, *, cwd, session, extra, timeout):
            calls.append({'message': message, 'session': session, 'student': '--system-prompt' in extra})
            side = 's' if calls[-1]['student'] else 'o'
            return {'text': next(script), 'session': side + '-id', 'seconds': 1.0, 'cost_usd': 0.01,
                    'tokens': {'input_tokens': 10, 'output_tokens': 2}}

        with tempfile.TemporaryDirectory() as folder:
            summary = simulate(args(Path(folder)), turn=turn)
            lines = (Path(folder) / 'transcript.jsonl').read_text(encoding='utf-8').splitlines()
            saved = json.loads((Path(folder) / 'summary.json').read_text(encoding='utf-8'))
        self.assertEqual(summary['ended'], 'student_finished')
        self.assertEqual(len(lines), 5)
        self.assertEqual(saved['turns'], 5)
        self.assertEqual([c['student'] for c in calls], [True, False, True, False, True])
        self.assertEqual(calls[1]['message'], 'Quiero investigar X.')
        self.assertIsNone(calls[1]['session'])
        self.assertEqual(calls[3]['session'], 'o-id')
        self.assertEqual(summary['ez_markers'], 3)
        self.assertEqual(summary['tokens']['operator']['input_tokens'], 20)

    def test_operator_failure_ends_the_run_and_is_reported(self):
        def turn(binary, message, *, cwd, session, extra, timeout):
            if '--system-prompt' in extra:
                return {'text': 'Hola', 'session': 's', 'seconds': 1.0}
            return {'error': 'timeout', 'seconds': 60}

        with tempfile.TemporaryDirectory() as folder:
            summary = simulate(args(Path(folder)), turn=turn)
        self.assertEqual(summary['ended'], 'operator_timeout')
        self.assertEqual(summary['errors'], [{'turn': 2, 'side': 'operator', 'error': 'timeout'}])

    def test_a_claude_error_result_ends_the_run(self):
        def turn(binary, message, *, cwd, session, extra, timeout):
            return {'text': 'Authentication error', 'session': 's', 'seconds': 1, 'is_error': True}

        with tempfile.TemporaryDirectory() as folder:
            summary = simulate(args(Path(folder)), turn=turn)
        self.assertEqual(summary['ended'], 'student_is_error')
        self.assertEqual(summary['turns'], 1)

    def test_student_has_no_tools_and_operator_cannot_use_the_question_tool(self):
        seen = {}
        replies = iter(['Hola', 'Hola, soy EZ.', END])

        def turn(binary, message, *, cwd, session, extra, timeout):
            seen['student' if '--system-prompt' in extra else 'operator'] = extra
            return {'text': next(replies), 'session': 's', 'seconds': 0}

        with tempfile.TemporaryDirectory() as folder:
            simulate(args(Path(folder)), turn=turn)
        self.assertEqual(seen['student'][:2], ['--tools', ''])
        operator = seen['operator']
        self.assertEqual(operator[operator.index('--disallowedTools') + 1], 'AskUserQuestion')
        self.assertEqual(operator[operator.index('--allowedTools') + 1], 'Bash,Read')

class CallsAreRecordedTests(unittest.TestCase):
    def stream(self, *events):
        return '\n'.join(json.dumps(event, ensure_ascii=False) for event in events) + '\n'

    def test_the_tools_a_turn_called_are_read_from_the_stream_and_their_results_are_not(self):
        stdout = self.stream(
            {'type': 'system', 'subtype': 'init'},
            'no es un objeto',
            {'type': 'assistant', 'message': {'content': [
                {'type': 'text', 'text': 'Busco'},
                {'type': 'tool_use', 'name': 'Bash', 'input': {'command': 'ez recall "etambutol" --project tesis --json'}}]}},
            {'type': 'user', 'message': {'content': [
                {'type': 'tool_result', 'content': 'el texto de una afirmación entregada'}]}},
            {'type': 'assistant', 'message': {'content': [
                {'type': 'tool_use', 'name': 'Read', 'input': {'file_path': 'docs/agent/corpus.md'}}]}},
            {'type': 'result', 'result': 'listo', 'session_id': 'o-1', 'usage': {'cache_read_input_tokens': 7},
             'total_cost_usd': 1.5, 'num_turns': 9})
        result, calls = read_stream(stdout)
        self.assertEqual(result['session_id'], 'o-1')
        self.assertEqual(calls, [{'tool': 'Bash', 'command': 'ez recall "etambutol" --project tesis --json'},
                                 {'tool': 'Read'}])
        self.assertNotIn('afirmación', json.dumps(calls, ensure_ascii=False))

    def test_the_launcher_path_of_a_windows_call_does_not_hide_which_ez_command_it_was(self):
        for command, expected in (
                ('ez recall "x" --project p --json', 'recall'),
                ('& "C:\\Users\\a\\ez-sim\\harness\\.venv\\Scripts\\ez.exe" pdf "q" --project p', 'pdf'),
                ('python -m ez status run --answer --json', 'status'),
                ('C:\\x\\ez.exe pdf-claim "t" --page 2', 'pdf-claim')):
            with self.subTest(command=command):
                match = EZ_CALL.search(command)
                self.assertIsNotNone(match, command)
                self.assertEqual(match.group(1), expected)
        for command in ('cd C:\\Users\\a\\ez-sim\\harness', 'git -C Documents\\ez-sim\\harness log',
                        'cat ez-sim/notes.md'):
            with self.subTest(command=command):
                self.assertIsNone(EZ_CALL.search(command), command)

    def test_a_run_that_measured_the_installed_ez_says_so_by_itself(self):
        # A measured run of 2026-12-25 was lost because the operator read ~/.ezresearch/install.json, as
        # AGENTS.md tells it to, and ran the INSTALLED ez rather than the clone under test. The summary said
        # nothing: it kept the command's name and threw the path away.
        rows = [{'side': 'operator', 'turn': 1, 'text': '', 'calls': [
            {'tool': 'Bash', 'command': '& "C:\\Users\\a\\ez-sim\\harness\\.venv\\Scripts\\ez.exe" recall "x" --json'},
            {'tool': 'Bash', 'command': '& "C:\\Users\\a\\Documents\\EZresearchLM\\.venv\\Scripts\\ez.exe" pdf "y"'}]}]
        summary = summarize(rows, 'student_finished', under_test=Path('C:\\Users\\a\\ez-sim\\harness'))
        self.assertEqual(len(summary['calls']['ez_ajeno']), 1)
        foreign = summary['calls']['ez_ajeno'][0]
        self.assertEqual((foreign['turno'], foreign['comando']), (1, 'ez pdf'))
        self.assertIn('EZresearchLM', foreign['lanzador'])
        self.assertEqual(sum(summary['calls']['lanzadores'].values()), 2)

    def test_a_marker_that_names_nothing_is_counted_as_malformed(self):
        # One went out elided as «[EZ:pdf-...]» in the run of 2026-12-19 and was caught by eye, not by the harness.
        kinds, malformed = marker_kinds('Uno [EZ:r1/qa1-1], otro [EZ:pdf-abababababab-p3], una propuesta '
                                       '[EZ:local-' + 'ab' * 12 + '], del mismo run [EZ:qa1-2], '
                                       'y dos rotos [EZ:pdf-...] [EZ:local-abc].')
        self.assertEqual(kinds, {'claim': 1, 'pdf_page': 1, 'local_proposal': 1, 'claim_same_run': 1, 'malformado': 2})
        self.assertEqual(malformed, ['local-abc', 'pdf-...'])

    def test_the_summary_counts_the_markers_of_the_operator_by_shape(self):
        rows = [{'side': 'operator', 'turn': 2, 'text': 'Dice algo [EZ:r1/qa1-1] y algo roto [EZ:pdf-...].',
                 'seconds': 1, 'cost_usd': 0.1, 'tokens': {}, 'calls': []},
                {'side': 'student', 'turn': 3, 'text': 'Gracias [EZ:no-cuenta].', 'seconds': 1, 'tokens': {}}]
        summary = summarize(rows, 'fin')
        self.assertEqual(summary['marcadores']['por_forma'], {'claim': 1, 'malformado': 1})
        self.assertEqual(summary['marcadores']['malformados'], [{'turno': 2, 'marcador': 'pdf-...'}])

    def test_a_well_formed_marker_that_names_no_claim_is_reported_without_a_passage(self):
        from unittest.mock import patch
        from scripts.simulate_user import resolve_markers
        rows = [{'key': 'r1/qa1-1', 'run_id': 'r1', 'claim_id': 'qa1-1'}]
        chunk = {'marker': '[EZ:pdf-' + 'ab' * 6 + '-p1]', 'text': 'un pasaje que no debe salir'}
        with patch('ez.vault.records', return_value=rows), patch('ez.vault.pdf_chunks', return_value=[chunk]), \
                patch('ez.library.project_sources', return_value=[]):
            value = resolve_markers(Path('runs'), 'p',
                                    ['Cita buena [EZ:r1/qa1-1], página buena [EZ:pdf-' + 'ab' * 6 + '-p1], '
                                     'inventada [EZ:r9/qa9-9] y una propuesta [EZ:local-' + 'ab' * 12 + '].'])
        self.assertEqual(value['comprobados'], 4)
        self.assertEqual(value['sin_respaldo'], ['r9/qa9-9'])
        self.assertNotIn('no debe salir', json.dumps(value, ensure_ascii=False))

    def test_a_stream_without_a_result_is_reported_as_an_error(self):
        class Done:
            stdout, stderr, returncode = '{"type": "system"}\n', 'se cortó', 1

        with unittest.mock.patch('subprocess.run', return_value=Done()):
            row = claude_turn('claude', 'hola', cwd='.', session=None, extra=[], timeout=5)
        self.assertEqual(row['error'], 'not_json')

    def test_the_stream_format_is_the_one_asked_for(self):
        seen = {}

        class Done:
            stdout, stderr, returncode = '{"type": "result", "result": "ok"}\n', '', 0

        def fake(command, **kwargs):
            seen['command'] = command
            return Done()

        with unittest.mock.patch('subprocess.run', fake):
            claude_turn('claude', 'hola', cwd='.', session='s-1', extra=['--model', 'x'], timeout=5)
        self.assertEqual(seen['command'][:5], ['claude', '-p', '--output-format', 'stream-json', '--verbose'])
        self.assertEqual(seen['command'][-2:], ['--resume', 's-1'])

    def test_the_summary_counts_the_calls_per_turn_and_per_ez_command(self):
        replies = iter(['Hola', 'Hola, soy EZ.', END])
        calls = iter([[], [{'tool': 'Bash', 'command': 'ez wait ez-1 --seconds 570'},
                           {'tool': 'Bash', 'command': 'ez wait ez-1 --seconds 570'},
                           {'tool': 'Bash', 'command': 'ez continue ez-1 --json'},
                           {'tool': 'Read'}], []])

        def turn(binary, message, *, cwd, session, extra, timeout):
            return {'text': next(replies), 'session': 's', 'seconds': 3, 'cost_usd': 2.0, 'calls': next(calls)}

        with tempfile.TemporaryDirectory() as folder:
            summary = simulate(args(Path(folder)), turn=turn)
        self.assertEqual(summary['calls']['total'], 4)
        self.assertEqual(summary['calls']['por_comando_ez'], {'ez wait': 2, 'ez continue': 1, 'Read': 1})
        self.assertEqual(summary['calls']['por_turno'],
                         [{'turno': 2, 'llamadas': 4, 'segundos': 3, 'cost_usd': 2.0,
                           'comandos': {'ez wait': 2, 'ez continue': 1, 'Read': 1}}])


if __name__ == '__main__':
    unittest.main()
