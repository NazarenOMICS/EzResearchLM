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


class ScoringWithoutTheExtractedClaimsTests(unittest.TestCase):
    """The same base scored with and without what an extraction left is what says whether extraction hurts the
    verdict: dropped beforehand, the bank cannot get worse, so dropping them is not a result."""

    def test_the_claims_an_extraction_left_are_left_out_only_when_asked(self):
        from unittest.mock import patch
        from gold_set_benchmark.puntuar_recall_v3 import observe
        rows = [{'id': 'R01', 'pregunta': 'crecimiento en medio CGXII', 'veredicto_nuevo': 'covered'}]
        seen = {}

        def fake_records(runs_root, project, *args, **kwargs):
            return [{'key': 'r/c1', 'run_id': 'r', 'claim_id': 'c1', 'from_extraction': True, 'text': 'x',
                     'context': None, 'passages': [], 'citation': 'Kim, 2020', 'marker': '[EZ:r/c1]'},
                    {'key': 'r/c2', 'run_id': 'r', 'claim_id': 'c2', 'from_extraction': False, 'text': 'y',
                     'context': None, 'passages': [], 'citation': 'Lee, 2021', 'marker': '[EZ:r/c2]'}]

        def fake_recall(runs_root, project, question):
            from ez import vault
            seen['claims'] = [row['claim_id'] for row in vault.records(runs_root, project)]
            return {'corpus_fit': 'absent', 'hits': [], 'pdf_passages': [], 'coverage': 0.0, 'focus': 0.0,
                    'low_lexical_overlap': False}

        with patch('ez.vault.records', fake_records), patch('ez.vault.recall', fake_recall):
            observe('runs', 'p', rows)
            self.assertEqual(seen['claims'], ['c1', 'c2'])
            observe('runs', 'p', rows, without_extraction=True)
            self.assertEqual(seen['claims'], ['c2'])
