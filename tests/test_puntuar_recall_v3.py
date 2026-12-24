"""The version 3 scorer must cross the bank by id, keep the doubtful questions out of the accuracy, and
count the two errors apart: the measurement is what decides whether an option stays."""
import unittest

from gold_set_benchmark.puntuar_recall_v3 import bank, score


class BankVersionThreeTests(unittest.TestCase):
    def test_every_question_carries_its_text_verdict_and_terms(self):
        rows = bank()
        self.assertEqual(len(rows), 37)
        self.assertTrue(all(row['pregunta'].strip() for row in rows))
        self.assertTrue(all(row['veredicto_nuevo'] in ('covered', 'thin', 'absent', 'dudosa') for row in rows))
        self.assertTrue(all(row['terminos'] for row in rows))
        counted = {label: sum(row['veredicto_nuevo'] == label for row in rows)
                   for label in ('covered', 'thin', 'absent', 'dudosa')}
        self.assertEqual(counted, {'covered': 22, 'thin': 3, 'absent': 7, 'dudosa': 5})

    def test_a_page_is_written_down_for_every_question_the_bank_says_is_answered(self):
        for row in bank():
            if row['veredicto_nuevo'] in ('covered', 'thin'):
                self.assertTrue(row['fuente'] and row['pagina'], row['id'])


class ScoreTests(unittest.TestCase):
    OBSERVED = [{'id': 'A', 'esperado': 'covered', 'observado': 'covered'},
                {'id': 'B', 'esperado': 'absent', 'observado': 'covered'},
                {'id': 'C', 'esperado': 'covered', 'observado': 'absent'},
                {'id': 'D', 'esperado': 'thin', 'observado': 'covered'},
                {'id': 'E', 'esperado': 'dudosa', 'observado': 'thin'}]

    def test_the_doubtful_question_is_reported_apart_and_never_scored(self):
        summary = score(self.OBSERVED)
        self.assertEqual((summary['n'], summary['dudosas']), (4, {'E': 'thin'}))
        self.assertEqual(summary['acierto'], 0.25)

    def test_the_two_errors_are_counted_apart_from_each_other(self):
        summary = score(self.OBSERVED)
        self.assertEqual(summary['absent_o_thin_como_covered'], ['B', 'D'])
        self.assertEqual(summary['absent_como_covered'], ['B'])
        self.assertEqual(summary['covered_como_absent'], ['C'])
        self.assertEqual(summary['matriz']['absent']['covered'], 1)

    def test_a_bank_with_nothing_to_score_does_not_divide_by_zero(self):
        self.assertEqual(score([{'id': 'E', 'esperado': 'dudosa', 'observado': 'thin'}])['acierto'], 0.0)
