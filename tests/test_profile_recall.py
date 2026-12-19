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
