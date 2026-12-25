"""The profiler must time every stage of recall and name none of the text it reads."""
import json
from pathlib import Path
import unittest
from unittest.mock import patch

from scripts.profile_recall import stages

STAGES = {'historial', 'afirmaciones', 'fuentes', 'integridad_y_texto', 'troceado',
          'relectura_del_texto', 'bm25_afirmaciones', 'tokenizado_pasajes', 'bm25_pasajes'}


class ProfileRecallTests(unittest.TestCase):
    def run_stages(self, pages=None):
        source = {'source_id': 's1', 'content_sha256': 'ab' * 32, 'title': 'T', 'authors': ['A B'], 'year': 2020,
                  'pdf_path': 'x.pdf'}
        rows = [{'text': 'una afirmación del proyecto', 'context': None, 'passages': []}]
        with patch('ez.context.history', return_value=[]), patch('ez.vault.records', return_value=rows), \
                patch('ez.library.project_sources', return_value=[source]), \
                patch('ez.vault.page_cache', return_value=pages if pages is not None else
                      ['Results. Cells grown in the medium with the drug showed a lower growth rate.']):
            return stages(Path('/tmp/ez-profile-none/runs'), 'p', 'drug medium growth')

    def test_every_stage_is_timed(self):
        timing, _ = self.run_stages()
        self.assertEqual(set(timing), STAGES)
        self.assertTrue(all(isinstance(v, float) and v >= 0 for v in timing.values()))

    def test_the_counts_describe_the_corpus_and_not_its_text(self):
        _, counts = self.run_stages()
        self.assertEqual((counts['fuentes'], counts['paginas'], counts['afirmaciones']), (1, 1, 1))
        self.assertGreaterEqual(counts['pasajes'], 1)
        self.assertNotIn('growth rate', json.dumps(counts))

    def test_a_pdf_without_usable_text_does_not_stop_the_profile(self):
        timing, counts = self.run_stages(pages=[])
        self.assertEqual(set(timing), STAGES)
        self.assertEqual((counts['paginas'], counts['pasajes']), (0, 0))


class ThePdfChecksOfTheClaimsStageAreCountedTests(unittest.TestCase):
    """Every reference of every claim has its PDF hashed again, on purpose, and extraction multiplies the
    references: what that costs is counted apart before anyone proposes a cache for it."""

    def test_the_calls_distinct_files_and_bytes_are_reported_without_any_text(self):
        from ez import library, vault
        from scripts.profile_recall import records_counting
        one = {'source_id': 's1', 'content_sha256': 'ab' * 32, 'pdf_path': 'x.pdf'}
        two = dict(one, source_id='s2', content_sha256='cd' * 32)
        claims = [{'references': [{'source': one}, {'source': one}]}, {'references': [{'source': two}]}]

        def records(runs_root, project, issues=None, runs=None, verify=True):
            # As recall reads them: not checked here, and each row carries what it takes to check it later.
            self.assertFalse(verify)
            return [{'text': 'una afirmación', 'context': None, 'passages': [],
                     'cited_pdfs': vault.cited_pdfs(claim)} for claim in claims]

        counts = {}
        with patch.object(library, 'verify_pdf', lambda *a, **k: None), patch.object(vault, 'records', records):
            rows = records_counting(vault, counts, Path('/tmp/ez-profile-none/runs'), 'p', [])
        self.assertEqual(len(rows), 2)
        self.assertEqual((counts['comprobaciones_de_pdf'], counts['archivos_comprobados']), (3, 2))
        self.assertEqual(counts['megabytes_hasheados'], 0.0)
        self.assertGreaterEqual(counts['segundos_en_comprobar'], 0)
        # The three parts of the stage are timed apart, so a report can say which one grows.
        self.assertEqual(counts['segundos_leyendo_entregas'], 0.0)
        self.assertEqual(counts['segundos_armando_citas'], 0.0)
        # Of what reading a delivery costs, the state and answer.json are timed apart: only the second could
        # be cached without touching the journal's verification.
        self.assertEqual((counts['segundos_en_answer_json'], counts['megabytes_de_answer_json']), (0.0, 0.0))
        self.assertGreaterEqual(counts['segundos_en_el_estado'], 0)
        self.assertEqual((counts['journals'], counts['megabytes_de_journal']), ([], 0.0))
