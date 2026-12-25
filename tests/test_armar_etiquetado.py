"""El material de re-etiquetado se arma sin el ranking que se va a medir, y sin texto de pasajes."""
import csv
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import importlib.util

SPEC = importlib.util.spec_from_file_location(
    'armar_etiquetado', Path(__file__).resolve().parents[1] / 'gold_set_benchmark' / 'armar_etiquetado.py')
armar = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(armar)

SECRET = 'El texto literal de una página que no debe salir en la planilla.'
CORPUS = {('s1', 1): {'etambutol', 'blanco', 'molecular', 'arabinosiltransferasa'},
          ('s1', 7): {'crecimiento', 'medio'},
          ('s2', 1): {'etambutol', 'blanco'}}


class EvidenceTests(unittest.TestCase):
    def test_a_page_with_more_terms_of_the_question_comes_first(self):
        terms, where, pages = armar.evidence('¿Cuál es el blanco molecular del etambutol?', CORPUS)
        self.assertEqual(terms, ['blanco', 'etambutol', 'molecular'])
        self.assertEqual(where['etambutol'], ['s1', 's2'])
        self.assertEqual((pages[0]['source_id'], pages[0]['pagina'], len(pages[0]['terminos'])), ('s1', 1, 3))
        self.assertEqual((pages[1]['source_id'], len(pages[1]['terminos'])), ('s2', 2))
        # A page that holds none of the question's terms is not offered at all.
        self.assertNotIn(('s1', 7), [(p['source_id'], p['pagina']) for p in pages])

    def test_a_term_of_the_question_that_the_corpus_does_not_have_is_named_as_such(self):
        terms, where, _ = armar.evidence('¿Qué dice sobre la proteómica temporal del etambutol?', CORPUS)
        self.assertIn('proteomica', [t for t in terms])
        self.assertEqual(where['proteomica'], [])

    def test_the_corpus_is_read_from_the_verified_sources_and_never_from_ez_recall(self):
        source = {'source_id': 's1', 'content_sha256': 'ab' * 32, 'title': 'T', 'authors': ['A B'], 'year': 2020,
                  'pdf_path': 'x.pdf'}
        with patch('ez.library.project_sources', return_value=[source]), \
                patch('ez.vault.page_cache', return_value=[SECRET]), \
                patch('ez.vault.recall', side_effect=AssertionError('el banco no se etiqueta con el ranking medido')):
            corpus = armar.pages_of_corpus(Path('runs'), 'p')
        self.assertEqual(sorted(corpus), [('s1', 1)])
        self.assertIn('literal', corpus[('s1', 1)])

    def test_the_sheets_carry_pages_and_counts_and_no_passage_text(self):
        rows = []
        for item in ({'id': 'R01', 'esperado': 'covered', 'pregunta': '¿Cuál es el blanco molecular del etambutol?'},
                     {'id': 'R02', 'esperado': 'absent', 'pregunta': '¿Y la proteómica temporal?'}):
            terms, where, pages = armar.evidence(item['pregunta'], CORPUS)
            rows.append({'id': item['id'], 'esperado': item['esperado'], 'terminos': terms,
                         'donde': where, 'paginas': pages})
        with tempfile.TemporaryDirectory() as temp:
            out = Path(temp)
            armar.write_tables(rows, out)
            armar.write_worksheet(rows, out, 'p', 3, 2)
            written = {path.name: path.read_text(encoding='utf-8') for path in out.iterdir()}
        self.assertEqual(set(written), {'etiquetado_terminos.csv', 'etiquetado_paginas.csv', 'hoja_de_etiquetado.md'})
        for text in written.values():
            self.assertNotIn(SECRET, text)
            self.assertNotIn('literal de una página', text)
        pages = list(csv.DictReader(written['etiquetado_paginas.csv'].splitlines()))
        self.assertEqual(pages[0], {'id': 'R01', 'source_id': 's1', 'pagina': '1',
                                    'terminos_presentes': '3', 'de_cuantos': '3'})
        terms = list(csv.DictReader(written['etiquetado_terminos.csv'].splitlines()))
        self.assertIn({'id': 'R02', 'termino': 'proteomica', 'fuentes_con_el_termino': '0', 'en_el_corpus': 'NO'},
                      terms)
        sheet = written['hoja_de_etiquetado.md']
        self.assertIn('| R01 | covered |', sheet)
        self.assertIn('s1 p1', sheet)
        # The sheet proposes pages to read and leaves the verdict to whoever reads them.
        self.assertIn('veredicto nuevo', sheet)
        self.assertIn('lo que decide es la lectura', sheet)


if __name__ == '__main__':
    unittest.main()
