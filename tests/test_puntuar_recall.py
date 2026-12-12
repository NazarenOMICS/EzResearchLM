import csv
from pathlib import Path
import unittest

from gold_set_benchmark.puntuar_recall import markdown, measure, observed, questions, summarize

BANK = Path(__file__).resolve().parents[1] / 'gold_set_benchmark' / 'preguntas_recall.csv'


def answer(**extra):
    base = {'evidence': 'needs_judgment', 'coverage': 0.5, 'pdf_coverage': 0.2, 'pdf_passages': [{}] * 4,
            'hits': [{}] * 8, 'missing_words': ['x'], 'named_works_absent': []}
    base.update(extra)
    return base


class QuestionBankTests(unittest.TestCase):
    def test_the_bank_has_every_label_and_valid_rows(self):
        with BANK.open(encoding='utf-8-sig', newline='') as handle:
            rows = list(csv.DictReader(handle))
        self.assertEqual(len(rows), len({r['id'] for r in rows}))
        self.assertEqual({r['esperado'] for r in rows}, {'covered', 'thin', 'absent'})
        self.assertEqual({r['mision'] for r in rows}, {'M1', 'M2', 'M3'})
        for row in rows:
            self.assertTrue(row['pregunta'].strip() and row['fuente'].strip(), row['id'])

    def test_questions_filters_by_mission(self):
        self.assertTrue(all(r['mision'] == 'M2' for r in questions('M2')))
        self.assertGreaterEqual(len(questions(None)), 50)
        self.assertEqual(len(questions('M2')) + len(questions('M1')) + len(questions('M3')), len(questions(None)))


class VerdictTests(unittest.TestCase):
    def test_a_named_absent_work_is_the_only_absence_today(self):
        self.assertEqual(observed(answer(named_works_absent=['10.1/x'])), ('absent', 'named_works_absent'))
        self.assertEqual(observed(answer()), ('covered', 'evidence'))
        self.assertEqual(observed(answer(evidence='none')), ('absent', 'evidence'))

    def test_the_three_valued_corpus_fit_is_used_when_recall_reports_one(self):
        self.assertEqual(observed(answer(corpus_fit='thin')), ('thin', 'corpus_fit'))
        self.assertEqual(observed(answer(corpus_fit='algo raro')), ('covered', 'evidence'))


class ScoreTests(unittest.TestCase):
    def rows(self):
        return [{'id': 'A', 'mision': 'M2', 'pregunta': 'p1', 'esperado': 'covered', 'fuente': 'f'},
                {'id': 'B', 'mision': 'M2', 'pregunta': 'p2', 'esperado': 'absent', 'fuente': 'f'},
                {'id': 'C', 'mision': 'M2', 'pregunta': 'p3', 'esperado': 'thin', 'fuente': 'f'}]

    def test_todays_behaviour_scores_as_no_discrimination(self):
        measured = measure(self.rows(), lambda question: answer())
        summary = summarize(measured)
        self.assertEqual(summary['veredictos_distintos'], ['covered'])
        self.assertEqual(summary['ausentes_prometidas_como_cubiertas'], ['B'])
        self.assertEqual(summary['ausentes_no_prometidas'], 0.0)
        self.assertEqual(summary['acierto_exacto'], 0.33)
        self.assertIn('el campo no distingue nada', markdown(measured, summary, 'M2', 'proyecto'))

    def test_a_working_corpus_fit_scores_full_marks_and_keeps_the_spread(self):
        fits = {'p1': 'covered', 'p2': 'absent', 'p3': 'thin'}
        coverages = {'p1': 0.8, 'p2': 0.4, 'p3': 0.6}
        measured = measure(self.rows(), lambda q: answer(corpus_fit=fits[q], coverage=coverages[q]))
        summary = summarize(measured)
        self.assertEqual(summary['acierto_exacto'], 1.0)
        self.assertEqual(summary['ausentes_no_prometidas'], 1.0)
        self.assertEqual(summary['matriz']['absent']['absent'], 1)
        self.assertEqual(summary['coverage_por_esperado']['covered'], {'n': 1, 'min': 0.8, 'mediana': 0.8, 'max': 0.8})

    def test_the_report_marks_each_miss_and_writes_no_passage_text(self):
        measured = measure(self.rows(), lambda question: answer())
        text = markdown(measured, summarize(measured), 'M2', 'proyecto')
        self.assertEqual(text.count('✗'), 2)
        self.assertNotIn('p1', text)

    def test_seconds_are_measured_per_question(self):
        measured = measure(self.rows()[:1], lambda question: answer())
        self.assertIsInstance(measured[0]['segundos'], float)

    def test_the_recovered_claims_are_counted_from_the_field_recall_returns(self):
        # The scorer read `claims`, which recall does not return, so every row said zero (2026-12-12).
        measured = measure(self.rows()[:1], lambda question: answer())
        self.assertEqual(measured[0]['afirmaciones'], 8)

    def test_an_empty_bank_summarizes_without_dividing_by_zero(self):
        summary = summarize([])
        self.assertIsNone(summary['acierto_exacto'])
        self.assertIsNone(summary['ausentes_no_prometidas'])
        self.assertEqual(summary['segundos'], {})


if __name__ == '__main__':
    unittest.main()


class FocusSweepTests(unittest.TestCase):
    """The floor is swept over values already measured, so one run answers what it would change."""
    def measured(self):
        rows = [{'id': 'R01', 'esperado': 'covered', 'observado': 'covered', 'focus': 0.8},
                {'id': 'R02', 'esperado': 'absent', 'observado': 'covered', 'focus': 0.3},
                {'id': 'R03', 'esperado': 'thin', 'observado': 'thin', 'focus': 0.1},
                {'id': 'R04', 'esperado': 'absent', 'observado': 'absent', 'focus': 0.0}]
        return [dict(r, coverage=r['focus'], segundos=1.0) for r in rows]

    def sweep(self, floor):
        from gold_set_benchmark.puntuar_recall import focus_sweep
        return focus_sweep(self.measured(), floors=[floor])[0]

    def test_without_a_floor_nothing_moves(self):
        row = self.sweep(0.0)
        self.assertEqual((row['arregladas'], row['rotas'], row['graves']), ([], [], ['R02']))

    def test_a_floor_between_the_two_stops_the_grave_case_promising_an_answer(self):
        # `thin` is not the expected `absent`, so the floor removes the promise without buying accuracy.
        row = self.sweep(0.5)
        self.assertEqual((row['arregladas'], row['rotas'], row['graves'], row['acierto_exacto']),
                         (['R02'], [], [], 0.75))

    def test_a_floor_above_the_answered_question_breaks_it(self):
        row = self.sweep(0.9)
        self.assertEqual((row['arregladas'], row['rotas']), (['R02'], ['R01']))

    def test_the_sweep_is_reported_with_the_summary(self):
        from gold_set_benchmark.puntuar_recall import summarize
        summary = summarize(self.measured())
        self.assertEqual({r['piso'] for r in summary['barrido_de_foco']} & {0.0, 0.5, 0.8}, {0.0, 0.5, 0.8})
        self.assertEqual(summary['foco_por_esperado']['covered'], [('R01', 0.8)])
