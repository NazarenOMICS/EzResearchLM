from argparse import Namespace
import json
from pathlib import Path
import tempfile
import unittest

from scripts.simulate_user import END, simulate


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

if __name__ == '__main__':
    unittest.main()
