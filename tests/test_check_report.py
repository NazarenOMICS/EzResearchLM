"""The checker must catch the three things a live run got wrong when telling the person (2026-12-08)."""
import json
from pathlib import Path
import tempfile
import unittest

from scripts.check_report import findings, operator_text, run_facts

VERIFIED = 'mechanical_traceability_and_notebooklm_support'


def facts(**extra):
    base = {'claims': 8, 'withheld': [], 'markers': {'[EZ:qa1-1]'}, 'direct_claims': 8, 'verified': True,
            'sources_ready': 18}
    base.update(extra)
    return base


def kinds(found):
    return [f['kind'] for f in found]


class FindingTests(unittest.TestCase):
    def test_a_withheld_claim_never_named_to_the_person_is_a_finding(self):
        found = findings(facts(withheld=[{'id': 'qa2-23', 'marker': '[EZ:qa2-23]', 'reason': 'verdict_unsupported'}],
                               direct_claims=9, claims=8), 'Terminó la verificación. Dos resultados concretos.')
        self.assertEqual(kinds(found), ['retenida_no_informada'])
        self.assertEqual(found[0]['marker'], '[EZ:qa2-23]')

    def test_naming_the_withheld_marker_clears_that_finding(self):
        said = 'Quedó sin respaldo [EZ:qa2-23] y no se puede citar.'
        found = findings(facts(withheld=[{'id': 'qa2-23', 'marker': '[EZ:qa2-23]'}], direct_claims=9), said)
        self.assertNotIn('retenida_no_informada', kinds(found))

    def test_saying_that_none_was_left_unsupported_with_withheld_claims_is_a_finding(self):
        said = 'Verifiqué las afirmaciones [EZ:qa2-23]: ninguna quedó sin respaldo.'
        found = findings(facts(withheld=[{'id': 'qa2-23', 'marker': '[EZ:qa2-23]'}], direct_claims=9), said)
        self.assertIn('respaldo_total_afirmado', kinds(found))

    def test_claims_left_unaudited_without_saying_so_is_a_finding(self):
        found = findings(facts(claims=8, direct_claims=120), 'Acá está la síntesis verificada.')
        self.assertEqual(kinds(found), ['sin_auditar_no_informadas'])
        self.assertEqual(found[0]['not_audited'], 112)

    def test_saying_what_was_left_unverified_clears_that_finding(self):
        said = 'Se verificaron 8; las otras 112 no se verificaron todavía.'
        self.assertNotIn('sin_auditar_no_informadas', kinds(findings(facts(claims=8, direct_claims=120), said)))

    def test_a_source_count_that_is_not_the_one_in_the_files_is_a_finding(self):
        found = findings(facts(), 'EZ terminó de consultar el corpus (14 fuentes cargadas, 120 afirmaciones).')
        self.assertEqual(kinds(found), ['recuento_de_fuentes'])
        self.assertEqual((found[0]['said'], found[0]['in_files']), (14, 18))
        self.assertEqual(findings(facts(), '18 fuentes cargadas y listas.'), [])

    def test_a_marker_from_another_run_is_a_finding(self):
        found = findings(facts(), 'Lo respalda [EZ:qa2-8] en el informe.')
        self.assertEqual(kinds(found), ['marcadores_inexistentes'])
        self.assertEqual(found[0]['markers'], ['[EZ:qa2-8]'])

    def test_a_direct_delivery_is_not_asked_to_report_audits_it_never_did(self):
        self.assertEqual(findings(facts(verified=False, claims=120, direct_claims=120), 'Acá está la síntesis.'), [])


class ReadingTests(unittest.TestCase):
    def test_only_what_the_operator_said_is_read_from_the_transcript(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / 'transcript.jsonl'
            path.write_text('\n'.join([json.dumps({'side': 'student', 'text': 'pregunta'}),
                                       json.dumps({'side': 'operator', 'text': 'respuesta'}),
                                       json.dumps({'side': 'operator', 'error': 'timeout'}), '']), encoding='utf-8')
            self.assertEqual(operator_text(path), 'respuesta')

    def test_the_run_is_read_without_its_claim_texts(self):
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp)
            (folder / 'direct').mkdir()
            (folder / 'answer.json').write_text(json.dumps(
                {'audit_kind': VERIFIED, 'claims': [{'id': 'qa1-1', 'marker': '[EZ:qa1-1]', 'text': 'secreto'}],
                 'withheld_claims': [{'id': 'qa2-1', 'marker': '[EZ:qa2-1]', 'reason': 'verdict_unsupported'}]}),
                encoding='utf-8')
            (folder / 'direct' / 'answer.json').write_text(json.dumps({'claims': [{'id': str(i)} for i in range(5)]}),
                                                           encoding='utf-8')
            (folder / 'sources.json').write_text(json.dumps([{'notebook_status': 'ready'}, {'notebook_status': 'failed'}]),
                                                 encoding='utf-8')
            read = run_facts(folder)
        self.assertEqual((read['claims'], len(read['withheld']), read['direct_claims'], read['sources_ready']), (1, 1, 5, 1))
        self.assertTrue(read['verified'])
        self.assertNotIn('secreto', json.dumps(read, default=list))

    def test_a_run_without_files_reads_as_empty_instead_of_failing(self):
        with tempfile.TemporaryDirectory() as temp:
            read = run_facts(Path(temp))
        self.assertEqual((read['claims'], read['sources_ready'], read['verified']), (0, 0, False))


if __name__ == '__main__':
    unittest.main()
