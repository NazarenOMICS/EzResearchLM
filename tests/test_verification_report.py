"""What the verification checked must reach the person, and verifying must follow what they asked."""
import json
from pathlib import Path
import tempfile
import types
import unittest

from ez.deliver import verification_summary
from ez.engine import Engine

VERIFIED = 'mechanical_traceability_and_notebooklm_support'


def answer(kind=VERIFIED, claims=3, withheld=()):
    return {'audit_kind': kind, 'claims': [{'id': f'qa1-{i}', 'marker': f'[EZ:qa1-{i}]'} for i in range(claims)],
            'withheld_claims': [dict(w, marker='[EZ:' + w['id'] + ']') for w in withheld]}


class VerificationSummaryTests(unittest.TestCase):
    def test_a_direct_delivery_never_reads_as_verified(self):
        summary = verification_summary(answer(kind='notebooklm_native_citations'))
        self.assertEqual((summary['mode'], summary['audited']), ('direct', 0))
        self.assertIn('Ninguna afirmación pasó verificación automática', summary['must_tell'])

    def test_the_claims_left_unchecked_are_counted_against_the_whole_delivery(self):
        # 2026-12-08: 8 of 120 claims were audited and the person was told nothing about the other 112.
        summary = verification_summary(answer(claims=8), direct_total=120)
        self.assertEqual((summary['audited'], summary['not_audited']), (8, 112))
        self.assertIn('Se verificaron 8 afirmaciones de 120.', summary['must_tell'])
        self.assertIn('Las 112 restantes no se verificaron', summary['must_tell'])

    def test_a_withheld_claim_is_named_with_its_marker_and_cannot_be_cited(self):
        summary = verification_summary(answer(claims=2, withheld=[
            {'id': 'qa2-23', 'reason': 'verdict_unsupported', 'verification': {'verdict': 'unsupported'}}]))
        self.assertEqual(summary['withheld'], [{'id': 'qa2-23', 'marker': '[EZ:qa2-23]', 'reason': 'verdict_unsupported',
                                                'verdict': 'unsupported'}])
        self.assertIn('1 no quedó respaldada y no se puede citar: [EZ:qa2-23].', summary['must_tell'])

    def test_a_withheld_claim_carries_what_has_to_be_said_about_it(self):
        # Naming only the marker sent the operator back to report.md: 12,6 M cache tokens of a live run (2026-12-14).
        summary = verification_summary(answer(claims=2, withheld=[
            {'id': 'qa1-6', 'text': 'El etambutol no altera AftA/B/C/D.', 'context': 'c ' * 400,
             'reason': 'verdict_partial', 'verification': {'verdict': 'partial'}}]))
        entry = summary['withheld'][0]
        self.assertEqual(entry['text'], 'El etambutol no altera AftA/B/C/D.')
        self.assertEqual(len(entry['context']), 300)  # bounded: the claim is what must be said, not its whole context

    def test_a_clean_verification_says_so_instead_of_staying_silent(self):
        summary = verification_summary(answer(claims=4), direct_total=4)
        self.assertEqual(summary['not_audited'], 0)
        self.assertIn('Ninguna de las verificadas quedó sin respaldo.', summary['must_tell'])


class PublishedStateTests(unittest.TestCase):
    def publish(self, report, direct_total=None):
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp)
            if direct_total is not None:
                (folder / 'direct').mkdir()
                (folder / 'direct' / 'answer.json').write_text(
                    json.dumps({'claims': [{'id': str(i)} for i in range(direct_total)]}), encoding='utf-8')
            engine = types.SimpleNamespace(folder=folder, state={}, store=None)
            captured = {}
            engine.publish = types.MethodType(Engine.publish.__wrapped__ if hasattr(Engine.publish, '__wrapped__')
                                              else Engine.publish, engine)
            engine.store = types.SimpleNamespace(commit=lambda *a, **k: captured.setdefault('committed', True))
            engine.checkpoint = lambda **k: None
            try:
                engine.publish(report, report['claims'], {'answer': {'status': 'partial'}}, None, 'Guardado.')
            except (OSError, KeyError, AttributeError, TypeError):
                pass  # publish also writes the report; the state it set is what this test reads
            return engine.state

    def test_what_the_operator_must_say_goes_first_in_next_action(self):
        report = answer(claims=8, withheld=[{'id': 'qa2-23', 'reason': 'verdict_unsupported', 'verification': {}}])
        state = self.publish(report, direct_total=120)
        # 8 supported and 1 withheld make 9 reviewed, so 111 of the delivery stayed unchecked.
        self.assertEqual((state['verification']['audited'], state['verification']['not_audited']), (9, 111))
        self.assertTrue(state['next_action'].startswith('Dile esto a la persona antes de resumir:'))
        self.assertIn('[EZ:qa2-23]', state['next_action'])

    def test_a_complete_clean_verification_does_not_shout(self):
        state = self.publish(answer(claims=3), direct_total=3)
        self.assertEqual(state['verification']['withheld'], [])
        self.assertFalse(state['next_action'].startswith('Dile esto'))


class VerifyByQuestionTests(unittest.TestCase):
    """`--verify qa2` is how a person asks for «los puntos 2 y 3»."""
    def review(self, ids):
        claims = [{'id': 'qa1-1', 'text': 'a', 'question_id': 'qa1', 'citation_numbers': [], 'scope_ids': ['s1']},
                  {'id': 'qa2-1', 'text': 'b', 'question_id': 'qa2', 'citation_numbers': [], 'scope_ids': ['s1']},
                  {'id': 'qa2-2', 'text': 'c', 'question_id': 'qa2', 'citation_numbers': [], 'scope_ids': ['s1']}]
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp)
            (folder / 'answer.json').write_text(json.dumps(
                {'delivery': 'direct', 'corpus_hash': 'c', 'contract_hash': 'h', 'claims': claims}), encoding='utf-8')
            (folder / 'report.md').write_text('informe', encoding='utf-8')
            engine = types.SimpleNamespace(
                folder=folder, state={'corpus_hash': 'c', 'contract_hash': 'h'},
                contract={'plan': {'notebook_questions': [{'id': 'qa1', 'scope_ids': ['s1']}, {'id': 'qa2', 'scope_ids': ['s1']}]},
                          'scope': [{'id': 's1'}]})
            engine.review_from_direct = types.MethodType(Engine.review_from_direct, engine)
            return engine.review_from_direct(ids)

    def test_a_question_id_stands_for_every_claim_of_that_question(self):
        self.assertEqual([c['id'] for c in self.review(['qa2'])['claims']], ['qa2-1', 'qa2-2'])

    def test_claim_ids_and_question_ids_mix_without_repeating_a_claim(self):
        self.assertEqual([c['id'] for c in self.review(['qa2', 'qa2-1'])['claims']], ['qa2-1', 'qa2-2'])

    def test_an_unknown_name_says_which_questions_exist(self):
        from ez.contracts import ContractError
        with self.assertRaises(ContractError) as caught:
            self.review(['qa9'])
        self.assertIn('qa1, qa2', str(caught.exception))


if __name__ == '__main__':
    unittest.main()


class MarkerIdentityTests(unittest.TestCase):
    """A marker copied into a thesis must not come to name another claim (2026-12-08)."""
    def setUp(self):
        from ez.deliver import fingerprint
        self.fingerprint = fingerprint

    def claim(self, claim_id, text, source='s1'):
        return {'id': claim_id, 'text': text, 'references': [{'source_id': source}]}

    def test_the_same_claim_keeps_its_fingerprint_and_another_claim_does_not(self):
        first = self.claim('qa2-23', 'El fármaco bajó la tasa de crecimiento.')
        renumbered = self.claim('qa2-8', 'El fármaco  bajó la TASA de crecimiento.')
        self.assertEqual(self.fingerprint(first), self.fingerprint(renumbered))
        self.assertNotEqual(self.fingerprint(first), self.fingerprint(self.claim('qa2-23', 'Otra afirmación distinta.')))
        self.assertNotEqual(self.fingerprint(first), self.fingerprint(self.claim('qa2-23', first['text'], source='s2')))

    def test_a_renumbered_marker_in_a_draft_is_refused_with_what_to_do(self):
        from ez.deliver import check_draft
        answer = {'claims': [self.claim('qa2-23', 'Afirmación nueva en este lugar.')]}
        previous = {'qa2-23': self.fingerprint(self.claim('qa2-23', 'La afirmación que la persona copió.'))}
        result = check_draft(answer, 'Como se midió antes [EZ:qa2-23], el efecto es claro.', previous=previous)
        self.assertEqual(result['moved_markers'], ['qa2-23'])
        self.assertFalse(result['valid'])
        self.assertNotIn('qa2-23', result['claims_used'])
        self.assertIn('renumeró', result['next_action'])

    def test_an_unchanged_marker_stays_valid(self):
        from ez.deliver import check_draft
        claim = self.claim('qa2-23', 'La misma afirmación de siempre.')
        result = check_draft({'claims': [claim]}, 'Dice esto [EZ:qa2-23].',
                             previous={'qa2-23': self.fingerprint(claim)})
        self.assertEqual((result['moved_markers'], result['valid'], result['claims_used']), ([], True, ['qa2-23']))


class VerdictDigestTests(unittest.TestCase):
    """The verdict of each claim travelled with the passages it cited: 86 % of a delivery (2026-12-12)."""
    VERDICT = {'verdict': 'supported', 'stated_verdict': 'supported', 'batch_size': 10, 'grounding': 'passage',
               'rationale': 'Respaldo ' + 'largo ' * 80,
               'passages': [{'source_id': 's1', 'cited_text': 'x' * 900}, {'source_id': 's2', 'cited_text': 'y' * 900}]}

    def digest(self, **extra):
        from ez.cli import verdict_digest
        return verdict_digest(dict(self.VERDICT, **extra))

    def test_the_verdict_survives_and_the_evidence_does_not(self):
        digest = self.digest()
        self.assertEqual((digest['verdict'], digest['grounding'], digest['passages']), ('supported', 'passage', 2))
        self.assertNotIn('x' * 900, json.dumps(digest))
        self.assertEqual(digest['omitted_passages'], 2)

    def test_a_long_rationale_is_clipped_and_says_so(self):
        digest = self.digest()
        self.assertTrue(digest['rationale_truncated'])
        self.assertLess(len(digest['rationale']), 210)

    def test_a_short_rationale_travels_whole(self):
        digest = self.digest(rationale='Respaldo [1]')
        self.assertEqual(digest['rationale'], 'Respaldo [1]')
        self.assertNotIn('rationale_truncated', digest)

    def test_a_withheld_claim_keeps_the_reason_that_explains_it(self):
        digest = self.digest(verdict='unverified', reason='verdict_unsupported')
        self.assertEqual((digest['verdict'], digest['reason']), ('unverified', 'verdict_unsupported'))

    def test_a_whole_delivery_shrinks_several_times_over(self):
        from ez.cli import compact
        claims = [{'id': f'qa1-{n}', 'marker': f'[EZ:r/qa1-{n}]', 'text': 'Una afirmación.', 'references': [],
                   'verification': dict(self.VERDICT)} for n in range(1, 11)]
        before = len(json.dumps(claims, ensure_ascii=False))
        after = len(json.dumps(compact({'claims': claims})['claims'], ensure_ascii=False))
        self.assertLess(after * 3, before)


class StatedVerdictTests(unittest.TestCase):
    """It is worth bytes only when EZ read something other than what the verification stated."""
    def digest(self, verdict):
        from ez.cli import verdict_digest
        return verdict_digest(verdict)

    def test_the_echo_of_the_verdict_does_not_travel(self):
        self.assertNotIn('stated_verdict', self.digest({'verdict': 'supported', 'stated_verdict': 'supported'}))

    def test_a_disagreement_travels(self):
        digest = self.digest({'verdict': 'unverified', 'stated_verdict': 'partial'})
        self.assertEqual(digest['stated_verdict'], 'partial')

    def test_a_verdict_without_the_field_is_left_alone(self):
        self.assertEqual(self.digest({'verdict': 'supported'}), {'verdict': 'supported'})


class TheObligationComesBackTests(unittest.TestCase):
    """Three withheld claims were never named, because the obligation appeared once and never again (2026-12-13)."""
    ANSWER = {'audit_kind': 'mechanical_traceability_and_notebooklm_support', 'contract_hash': 'c', 'corpus_hash': 'x',
              'support_protocol': None, 'claims': [{'id': 'qa1-2', 'text': 'T', 'references': [], 'scope_ids': ['s']}],
              'withheld_claims': [{'id': 'qa1-6', 'marker': '[EZ:r/qa1-6]', 'reason': 'verdict_partial',
                                   'verification': {'verdict': 'unverified', 'stated_verdict': 'partial'}}]}

    def test_a_partial_verdict_is_told_as_partial_and_not_as_unsupported(self):
        from ez.deliver import verification_summary
        must = verification_summary(self.ANSWER)['must_tell']
        self.assertIn('respaldo parcial', must)
        self.assertIn('[EZ:r/qa1-6]', must)
        self.assertNotIn('no quedó respaldada', must)

    def test_the_withheld_one_keeps_what_the_verification_stated(self):
        from ez.deliver import verification_summary
        self.assertEqual(verification_summary(self.ANSWER)['withheld'][0]['stated_verdict'], 'partial')

    def test_drafting_repeats_the_obligation_instead_of_assuming_it_was_said(self):
        import tempfile
        from argparse import Namespace
        from contextlib import redirect_stdout
        from io import StringIO
        from pathlib import Path
        from unittest.mock import patch
        from ez import cli
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp) / 'ez-run'
            folder.mkdir()
            state = {'contract_hash': 'c', 'corpus_hash': 'x', 'answer': {'status': 'complete'}}
            answer = dict(self.ANSWER, support_protocol=sorted(cli.CURRENT_PROTOCOLS)[0], delivery='verified')
            out = StringIO()
            with patch('ez.cli.Store') as store, patch('ez.cli.read_json', return_value=answer), \
                    patch('ez.vault.check_claim_pdfs'), redirect_stdout(out):
                store.return_value.state.return_value = state
                cli.draft_command(folder, Namespace(check=None, json=True, full=False))
        material = json.loads(out.getvalue())
        self.assertIn('respaldo parcial', material['next_action'])
        self.assertEqual(material['verification']['withheld'][0]['id'], 'qa1-6')
