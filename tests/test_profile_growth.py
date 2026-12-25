"""The growth profiler must build a project that really grows, and report sizes, not text."""
import json
from pathlib import Path
import tempfile
import unittest

from ez.context import history
from ez.library import project_sources
from ez import vault
from scripts.profile_growth import build, growth, page_text, pass_of

STAGES = {'historial', 'afirmaciones', 'fuentes', 'integridad_y_texto', 'troceado',
          'bm25_afirmaciones', 'bm25_pasajes'}


class ProfileGrowthTests(unittest.TestCase):
    def test_the_built_project_holds_every_source_claim_and_page_it_reports(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            built = build(root, runs=2, sources_per_run=2, pages=3, claims_per_run=2)
            runs = history(root, 'synthetic', limit=500)
            self.assertEqual(len(runs), built['runs'])
            # One source per content hash: each fixture needs bytes of its own to count at all.
            self.assertEqual(len(project_sources(root, 'synthetic', runs=runs)), built['sources'])
            issues = []
            rows = vault.records(root, 'synthetic', issues, runs)
            self.assertEqual((len(rows), issues), (built['claims'], []))

    def test_every_stage_is_timed_and_the_counts_name_no_passage(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            build(root, runs=1, sources_per_run=1, pages=2, claims_per_run=1)
            timing, counts = pass_of(root, 'blue counter synthetic')
            self.assertEqual(set(timing), STAGES)
            self.assertTrue(all(isinstance(value, float) and value >= 0 for value in timing.values()))
            self.assertEqual((counts['fuentes'], counts['paginas'], counts['afirmaciones']), (1, 2, 1))
            self.assertGreaterEqual(counts['pasajes'], 1)
            self.assertNotIn(page_text(1, mark='r0s0').splitlines()[1], json.dumps(counts))

    def test_two_sizes_report_the_growth_of_every_stage_against_the_passages(self):
        report = growth([1, 2], pages=2, claims=1, repeat=1, question='blue counter synthetic')
        small, large = report['medido']
        self.assertGreater(large['conteos']['pasajes'], small['conteos']['pasajes'])
        self.assertGreater(large['conteos']['afirmaciones'], small['conteos']['afirmaciones'])
        self.assertGreater(report['crecimiento']['pasajes_por'], 1)
        self.assertEqual(set(report['crecimiento']['etapas_por']) - STAGES, set())
        self.assertIn('no establece la latencia del corpus real', report['limitaciones'])

    def test_one_size_reports_no_growth_factor_because_there_is_nothing_to_compare(self):
        report = growth([1], pages=2, claims=1, repeat=1, question='blue counter synthetic')
        self.assertNotIn('crecimiento', report)
