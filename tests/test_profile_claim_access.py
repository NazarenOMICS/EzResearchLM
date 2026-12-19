"""Size replay does not expose literature or call commands; it verifies input hashes before/after."""
from hashlib import sha256
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from scripts.profile_claim_access import distribution, profile


class ClaimProfileTests(unittest.TestCase):
    def fixture(self, root):
        folder = root / 'evidence' / 'ez-test'
        folder.mkdir(parents=True)
        claim = {'id': 'c1', 'text': 'PRIVATE CLAIM', 'references': [
            {'source_id': 's', 'cited_text': 'PRIVATE PASSAGE', 'page': 1, 'source': {'title': 'PRIVATE TITLE'}}]}
        payloads = {'answer.json': {'answer': {'status': 'partial'}, 'claims': [claim], 'withheld_claims': [], 'delivery': 'direct'},
                    'run-state.json': {}, 'research-contract.json': {}}
        files = {}
        for name, value in payloads.items():
            raw = json.dumps(value, indent=2).encode('utf-8')
            (folder / name).write_bytes(raw)
            files[name] = {'sha256': sha256(raw).hexdigest(), 'bytes': len(raw)}
        manifest = root / 'manifest.json'
        manifest.write_text(json.dumps({'runs': [{'run': 'ez-test', 'files': files}]}), encoding='utf-8')
        return root / 'evidence', manifest

    def test_replay_emits_only_metrics_and_preserves_inputs_without_calling_cli(self):
        with tempfile.TemporaryDirectory() as temp:
            snapshots, manifest = self.fixture(Path(temp))
            before = {p: p.read_bytes() for p in Path(temp).rglob('*.json')}
            with patch('ez.cli.main', side_effect=AssertionError('No command replay allowed')):
                result = profile(snapshots, manifest)
            self.assertEqual(before, {p: p.read_bytes() for p in Path(temp).rglob('*.json')})
        encoded = json.dumps(result)
        self.assertNotIn('PRIVATE', encoded)
        self.assertTrue(result['input_hashes_unchanged'])
        self.assertFalse(result['run_integrity_validated'])
        row = result['rows'][0]
        self.assertEqual(row['selected_bytes']['count'], 1)
        self.assertEqual(row['selected_minus_compact_bytes']['min'],
                         row['selected_bytes']['min'] - row['status_answer_bytes'])
        self.assertEqual(row['references'], distribution([1]))

    def test_changed_snapshot_is_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            snapshots, manifest = self.fixture(Path(temp))
            (snapshots / 'ez-test' / 'answer.json').write_text('{}', encoding='utf-8')
            with self.assertRaisesRegex(ValueError, 'hash/size'):
                profile(snapshots, manifest)

    def test_required_snapshot_inputs_must_be_manifested(self):
        with tempfile.TemporaryDirectory() as temp:
            snapshots, manifest = self.fixture(Path(temp))
            value = json.loads(manifest.read_bytes())
            del value['runs'][0]['files']['answer.json']
            manifest.write_text(json.dumps(value), encoding='utf-8')
            with self.assertRaisesRegex(ValueError, 'missing from manifest'):
                profile(snapshots, manifest)

    def test_unmanifested_direct_snapshot_is_not_read(self):
        with tempfile.TemporaryDirectory() as temp:
            snapshots, manifest = self.fixture(Path(temp))
            direct = snapshots / 'ez-test' / 'direct'
            direct.mkdir()
            (direct / 'answer.json').write_text('untrusted and not JSON', encoding='utf-8')
            result = profile(snapshots, manifest)
            self.assertTrue(result['input_hashes_unchanged'])

    def test_mutation_during_replay_is_rejected(self):
        from scripts import profile_claim_access
        with tempfile.TemporaryDirectory() as temp:
            snapshots, manifest = self.fixture(Path(temp))
            original = profile_claim_access.presentation_bytes
            def mutate(*args, **kwargs):
                result = original(*args, **kwargs)
                (snapshots / 'ez-test' / 'research-contract.json').write_text('changed', encoding='utf-8')
                return result
            with patch.object(profile_claim_access, 'presentation_bytes', side_effect=mutate):
                with self.assertRaisesRegex(ValueError, 'hash/size'):
                    profile_claim_access.profile(snapshots, manifest)
