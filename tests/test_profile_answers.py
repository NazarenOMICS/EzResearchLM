"""Weighing the answers must report sizes alone, and must not change the run it reads."""
import json
import unittest
from unittest.mock import patch

from scripts.profile_answers import markdown, weigh


class WeighTests(unittest.TestCase):
    def weigh(self, payload):
        text = json.dumps(payload, ensure_ascii=False, separators=(',', ':'))
        with patch('scripts.profile_answers.answer', return_value=(0, text, payload)):
            return weigh('status', ['--json', 'status', 'ez-x'])

    def test_the_weight_is_the_bytes_the_agent_receives(self):
        row = self.weigh({'kind': 'status', 'claims': ['x' * 100]})
        self.assertEqual(row['bytes'], len(json.dumps({'kind': 'status', 'claims': ['x' * 100]},
                                                      ensure_ascii=False, separators=(',', ':')).encode('utf-8')))

    def test_the_heaviest_keys_come_first(self):
        row = self.weigh({'kind': 'status', 'claims': ['x' * 500], 'phase': 'qa'})
        self.assertEqual(list(row['claves'])[0], 'claims')

    def test_an_answer_that_is_not_json_still_weighs(self):
        with patch('scripts.profile_answers.answer', return_value=(2, 'no soy JSON', None)):
            row = weigh('draft', ['--json', 'draft', 'ez-x'])
        self.assertEqual((row['bytes'], row['claves']), (len('no soy JSON'), {}))

    def test_the_table_says_nothing_about_the_texts(self):
        table = markdown([self.weigh({'kind': 'status', 'claims': ['un pasaje literal del artículo']})])
        self.assertIn('status', table)
        self.assertNotIn('pasaje literal', table)
