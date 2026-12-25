"""The project's evidence memory: notes rebuilt from delivered claims, recall without NotebookLM, run-qualified markers."""
from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
import unittest
from unittest.mock import patch

from ez import vault
from ez.cli import main
from ez.deliver import check_draft
from ez.state import Store
import test_v6_rules


class VaultTests(unittest.TestCase):
    def setUp(self):
        self.case = test_v6_rules.DirectDeliveryTests('test_direct_delivery_needs_no_review_and_no_second_query')
        self.case.setUp()
        self.addCleanup(self.case.temp.cleanup)
        self.assertEqual(self.case.run_engine()[0], 0)
        self.root = Path(self.case.temp.name).resolve()
        self.run_id = Store(self.case.folder).state()['run_id']

    def cli(self, *arguments):
        output = StringIO()
        with redirect_stdout(output), patch('ez.cli.load_environment'):
            code = main(['--root', str(self.root), *arguments, '--json'])
        return code, json.loads(output.getvalue())

    def test_each_delivery_rebuilds_the_project_notes(self):
        notes = self.root / 'projects' / 'general' / 'notes'
        [source] = sorted((notes / 'sources').glob('*.md'))
        [research] = sorted((notes / 'researches').glob('*.md'))
        text = source.read_text(encoding='utf-8')
        self.assertIn('## Pasajes citados por NotebookLM', text)
        self.assertIn(f'[EZ:{self.run_id}/qa1-1]', text)
        self.assertIn('[[' + research.stem + ']]', text)
        self.assertIn('[[' + source.stem + ']]', research.read_text(encoding='utf-8'))
        self.assertEqual(Store(self.case.folder).state()['workspace']['notes'], str(notes))

    def test_recall_answers_from_delivered_claims_without_notebooklm(self):
        calls = len(self.case.service.calls)
        code, value = self.cli('recall', '¿Qué resultado experimental describe la fuente?', '--project', 'general')
        # H7: retrieval coverage is observable; sufficiency requires assessment of the passages.
        self.assertEqual((code, value['evidence']), (0, 'needs_judgment'))
        self.assertFalse(value['answer_assessed'])
        self.assertEqual(value['hits'][0]['marker'], f'[EZ:{self.run_id}/qa1-1]')
        self.assertTrue(value['hits'][0]['passages'])
        self.assertEqual(len(self.case.service.calls), calls)
        code, value = self.cli('recall', 'estructura cristalográfica del transportador', '--project', 'general')
        self.assertEqual((value['evidence'], value['hits']), ('none', []))
        self.assertIn('ez ask', value['next_action'])

    def test_a_draft_may_cite_claims_of_other_researches_of_the_project(self):
        draft = self.root / 'draft.md'
        draft.write_text(f'La fuente describe un resultado experimental [EZ:{self.run_id}/qa1-1]. '
                         'Otra frase cita algo inexistente [EZ:ez-0000000000000000/qa1-1].', encoding='utf-8')
        code, value = self.cli('draft', str(self.case.folder), '--check', str(draft))
        self.assertEqual(code, 4)
        self.assertEqual(value['claims_used'], [f'{self.run_id}/qa1-1'])
        self.assertEqual(value['unknown_markers'], ['ez-0000000000000000/qa1-1'])

    def test_local_markers_still_resolve_against_the_run(self):
        answer = {'claims': [{'id': 'qa1-1'}], 'withheld_claims': [{'id': 'qa2-1'}]}
        result = check_draft(answer, 'Uno [EZ:qa1-1]. Dos [EZ:qa2-1]. Tres [EZ:ez-x/qa1-1].', lambda run: {'claims': [{'id': 'qa1-1'}]})
        self.assertEqual((result['claims_used'], result['withheld_markers'], result['unknown_markers']),
                         (['ez-x/qa1-1', 'qa1-1'], ['qa2-1'], []))


if __name__ == '__main__':
    unittest.main()


class ARunLeftOutByIntegrityIsReportedTests(VaultTests):
    """Leaving a run out is right; leaving it out in silence is not. With an altered journal a `recall` served
    nothing from that run and said the corpus barely touched the subject, which is how an omission gets told
    as an absence (2026-12-24)."""

    def test_an_altered_journal_is_named_in_integrity_issues_and_in_the_next_action(self):
        from ez import context
        journal = Path(self.case.folder) / 'events.jsonl'
        journal.write_bytes(journal.read_bytes().replace(b'resultado experimental', b'resultado experimentaL', 1))
        (Path(self.case.folder) / 'state-snapshot.json').unlink(missing_ok=True)
        context._ROWS.clear()
        code, value = self.cli('recall', '¿Qué resultado experimental describe la fuente?', '--project', 'general')
        self.assertEqual((code, value['hits']), (0, []))
        [issue] = value['integrity_issues']
        self.assertEqual(issue['run_path'], str(Path(self.case.folder).resolve()))
        self.assertIn('journal_unreadable', issue['problem'])
        self.assertIn('no lo tomes como ausencia', value['next_action'])

    def test_the_same_run_is_reported_again_on_a_second_read_of_the_history(self):
        from ez import context
        journal = Path(self.case.folder) / 'events.jsonl'
        journal.write_bytes(journal.read_bytes().replace(b'resultado experimental', b'resultado experimentaL', 1))
        (Path(self.case.folder) / 'state-snapshot.json').unlink(missing_ok=True)
        context._ROWS.clear()
        self.cli('recall', 'cualquier cosa', '--project', 'general')  # fills the per-process cache
        code, value = self.cli('recall', '¿Qué resultado experimental describe la fuente?', '--project', 'general')
        self.assertEqual(code, 0)
        self.assertIn('journal_unreadable', value['integrity_issues'][0]['problem'])


class TheSameFamilyAndNotTheSameSuffixTests(unittest.TestCase):
    """A shared tail joins the compounds of a family; with 8 characters it also joined «germinación» to
    «eliminación», and that one match made a question the corpus never answers read as covered."""

    VOCABULARY = {'eliminacion', 'cultivo', 'semilla', 'arabinofuranosiltransferasas', 'mycobacteria',
                  'aislamiento', 'purificacion'}

    def test_a_derivation_suffix_of_spanish_joins_nothing(self):
        for word in ('germinacion', 'maduracion', 'obtencion'):
            self.assertFalse(vault.kin(word, self.VOCABULARY), word)
            self.assertIsNone(vault.kin_word(word, self.VOCABULARY), word)

    def test_a_family_of_compounds_is_still_joined(self):
        self.assertTrue(vault.kin('arabinosiltransferasas', self.VOCABULARY))
        self.assertEqual(vault.kin_word('arabinosiltransferasas', self.VOCABULARY),
                         'arabinofuranosiltransferasas')
        # And the two spellings of one genus, which is the prefix rule and not the tail.
        self.assertTrue(vault.kin('micobacterias', self.VOCABULARY))


class ThePageServedIsTheOneTheTextIsOnTests(unittest.TestCase):
    """Of 13 citations read by hand on the real articles, 5 were one page off (2026-12-25). The cotejo knew it
    and the claim did not, because the page a claim carries is the one the source gave."""

    def test_a_passage_carries_where_its_text_really_is(self):
        pages = ['', '', '', '',
                 'Nothing of the result is on this page of the synthetic fixture, only its methods.',
                 'The synthetic blue counter rose to 93.7 per cent in the treated plates of the fixture.']
        hits = [{'passages': [{'text': 'The synthetic blue counter rose to 93.7 per cent in the treated plates',
                               'page': 5, 'source': {'source_id': 's1'}}]}]
        with patch('ez.vault.page_cache', return_value=pages):
            vault.locate_pages(Path('.'), hits, {'s1': {'source_id': 's1'}})
        passage = hits[0]['passages'][0]
        # The page the source gave stays, and the one the text is on sits beside it.
        self.assertEqual((passage['page'], passage['page_found'], passage['page_level']), (5, 6, 'another_page'))

    def test_a_pdf_that_cannot_be_read_leaves_the_passage_as_it_came(self):
        hits = [{'passages': [{'text': 'A passage of at least six words in this fixture', 'page': 2,
                               'source': {'source_id': 's1'}}]}]
        issues = []
        with patch('ez.vault.page_cache', side_effect=OSError('no such file')):
            vault.locate_pages(Path('.'), hits, {'s1': {'source_id': 's1'}}, issues)
        self.assertNotIn('page_found', hits[0]['passages'][0])
        self.assertEqual(issues[0]['source_id'], 's1')


class AWordTheCorpusDoesNotHoldKeepsItFromSayingCoveredTests(unittest.TestCase):
    """With the base full, «germinación de semillas» and «spike del SARS-CoV-2» both read as covered, because the
    words that were present happened to be the longest ones (bank version 3, 2026-12-25)."""

    def test_a_word_too_short_for_kin_to_compare_is_not_called_absent(self):
        # `kin` no compara palabras de menos de seis caracteres, así que para ellas solo sabe responder por
        # pertenencia exacta: en una base chica eso mandó a `absent` preguntas que el corpus sí respondía, por
        # palabras como «arma», «estos», «debe» o «crio» (bancos v3 y v4, 2026-12-25).
        vocabulary = {'proteoma', 'cultivo', 'temperatura', 'crecimiento'}
        self.assertEqual(vault.corpus_fit(['proteoma', 'cultivo', 'debe'], vocabulary, 0.33, 0.0, [])[0], 'thin')
        # Una palabra larga que el corpus no tiene sigue pesando igual que antes.
        self.assertEqual(vault.corpus_fit(['proteoma', 'cultivo', 'germinacion'], vocabulary, 0.33, 0.0, [])[0],
                         'absent')

    def test_the_language_guard_still_counts_the_short_words(self):
        # Que una palabra corta no cuente como ausente del corpus es una regla del VEREDICTO. La guarda del
        # idioma mide otra cosa, si la pregunta está escrita en otra lengua que los PDF, y ahí las cortas son la
        # señal más clara: al sacarlas de las dos cuentas, «¿Qué dice el artículo con DOI …?» sobre un corpus en
        # inglés y sin afirmaciones entregadas pasó a salir `absent` (2026-12-25).
        vocabulary = {'growth', 'ethambutol', 'medium', 'results'}
        asked = ['que', 'dice', 'el', 'articulo', 'con', 'doi']
        self.assertEqual(vault.corpus_fit(asked, vocabulary, 0.0, 0.0, [], claims=False)[0], 'thin')

    def test_a_question_with_a_word_outside_the_corpus_is_at_most_thin(self):
        vocabulary = {'anticuerpos', 'mutaciones', 'cultivo', 'temperatura', 'crecimiento'}
        asked = ['anticuerpos', 'mutaciones', 'spike', 'sars', 'escapan']
        fit, off = vault.corpus_fit(asked, vocabulary, 0.5, 0.17, [])
        # «sars» y «spike» no cuentan por cortas, así que lo que sostiene el veredicto es «escapan».
        self.assertEqual((fit, off), ('thin', ['escapan']))
        # With every word of the question in the corpus, the verdict is the one it always was.
        held = ['anticuerpos', 'mutaciones', 'cultivo']
        self.assertEqual(vault.corpus_fit(held, vocabulary, 1.0, 0.6, [])[0], 'covered')

    def test_an_ordinary_word_missing_from_a_small_base_does_not_cost_a_covered(self):
        # Scored over the bank with 177 claims: «activo», «enlaces» and «editar» fall outside a base that small,
        # and they are not the subject of anything. What tells them from a subject is how far the corpus reached.
        vocabulary = {'proteoma', 'cultivo', 'temperatura', 'crecimiento', 'micobacterias'}
        asked = ['proteoma', 'micobacterias', 'cultivo', 'activo']
        self.assertEqual(vault.corpus_fit(asked, vocabulary, 0.67, 0.5, [])[0], 'covered')
        # At the floor of covered, the same missing word is enough to hold the verdict back.
        self.assertEqual(vault.corpus_fit(asked, vocabulary, 0.5, 0.25, [])[0], 'thin')

    def test_an_absent_verdict_is_not_softened_into_thin(self):
        vocabulary = {'cultivo', 'temperatura'}
        # The corpus holds the context and not the subject: that is `absent`, and it stays `absent`.
        fit, off = vault.corpus_fit(['microbioma', 'intestinal', 'cultivo'], vocabulary, 0.2, 0.0, [])
        self.assertEqual(fit, 'absent')


class WhatToSearchWhenTheBaseDoesNotAnswerTests(unittest.TestCase):
    """Telling someone that their corpus does not answer leaves them where they started (2026-12-25)."""

    def test_the_suggestion_carries_the_corpus_own_spelling(self):
        from ez.vault import search_suggestion
        asked = {'etambutol', 'arabinosiltransferasa', 'efecto'}
        vocabulary = {'ethambutol', 'arabinofuranosyltransferase', 'growth'}
        suggestion = search_suggestion(asked, vocabulary, 'absent')
        self.assertEqual(suggestion['why'], 'absent')
        self.assertEqual(len(suggestion['queries']), 2)
        self.assertIn('arabinofuranosyltransferase', suggestion['queries'][1])
        self.assertIn('no es evidencia', suggestion['note'].lower())

    def test_a_covered_question_gets_no_suggestion(self):
        from ez.vault import search_suggestion
        self.assertIsNone(search_suggestion({'etambutol'}, {'ethambutol'}, 'covered'))

    def test_one_spelling_only_leaves_one_query(self):
        from ez.vault import search_suggestion
        suggestion = search_suggestion({'ethambutol', 'growth'}, {'ethambutol', 'growth'}, 'thin')
        self.assertEqual(len(suggestion['queries']), 1)
        self.assertEqual(suggestion['terms_in_corpus_language'], {})

    def test_the_shortest_match_wins_over_a_family_compound(self):
        from ez.vault import kin_word
        self.assertEqual(kin_word('proteoma', {'proteomics', 'proteome'}), 'proteome')
        self.assertIsNone(kin_word('xyz', {'proteome'}))
