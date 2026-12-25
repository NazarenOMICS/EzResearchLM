"""Offline presentation replay on read-only answer snapshots; prints only sizes, counts and provenance.

Does not run status/doctor or validate a run: snapshots have no journals/PDFs. No services are called.
Bytes incorporated once are measured; later context carry depends on subsequent calls, not measured here.
For a few claims use selection; for all evidence use --full once. Summing selections is not carry cost.
Run from the harness with its packages on PYTHONPATH:
    python scripts/profile_claim_access.py --snapshots <folder> --manifest <snapshot-manifest.json>
"""
import argparse
from contextlib import redirect_stdout
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path
from statistics import median

from ez import cli


def distribution(values):
    return {'count': len(values), 'min': min(values), 'median': median(values), 'max': max(values)} if values else {'count': 0}


def presentation_bytes(report, folder, state, direct_total, claim_id=None, full=False):
    """Use exactly the status presentation and JSON emitter, without pretending to validate snapshots."""
    shown = cli.answer_view(report, direct_total, claim_id)
    shown['report_path'] = str(folder / 'report.md')
    if state.get('workspace'):
        shown['workspace'] = state['workspace']
    output = StringIO()
    previous = cli.FULL
    try:
        cli.FULL = full
        with redirect_stdout(output):
            cli.emit(shown, machine=True, complete_claims=claim_id is not None, claim_access=True)
    finally:
        cli.FULL = previous
    return len(output.getvalue().encode('utf-8'))


def verify_inputs(snapshots, manifest):
    hashes = {}
    for row in manifest['runs']:
        if not {'answer.json', 'run-state.json', 'research-contract.json'} <= row['files'].keys():
            raise ValueError('Required snapshot files are missing from manifest.')
        folder = snapshots / row['run']
        if folder.parent.resolve() != snapshots.resolve():
            raise ValueError('Snapshot run path escapes the evidence folder.')
        for name, expected in row['files'].items():
            if name not in ('answer.json', 'run-state.json', 'research-contract.json', 'direct/answer.json'):
                raise ValueError('Unexpected snapshot file.')
            raw = (folder / name).read_bytes()
            actual = sha256(raw).hexdigest()
            if actual != expected['sha256'] or len(raw) != expected['bytes']:
                raise ValueError('Snapshot hash/size differs from manifest.')
            hashes[f'{row["run"]}/{name}'] = actual
    return hashes


def profile(snapshots, manifest_path):
    snapshots, manifest_path = Path(snapshots), Path(manifest_path)
    manifest_bytes = manifest_path.read_bytes()
    manifest = json.loads(manifest_bytes)
    before = verify_inputs(snapshots, manifest)
    rows = []
    for row in manifest['runs']:
        folder = snapshots / row['run']
        raw = (folder / 'answer.json').read_bytes()
        report = json.loads(raw)
        state = json.loads((folder / 'run-state.json').read_bytes())
        if report.get('answer', {}).get('status') not in ('complete', 'partial'):
            rows.append({'run': row['run'], 'claims': len(report.get('claims', [])),
                         'withheld': len(report.get('withheld_claims', [])), 'answer_file_bytes': len(raw),
                         'presentation_skipped': True, 'reason': 'answer_unavailable'})
            continue
        direct = folder / 'direct' / 'answer.json'
        total = len(json.loads(direct.read_bytes()).get('claims', [])) if 'direct/answer.json' in row['files'] else None
        claims = report.get('claims', [])
        base = presentation_bytes(report, folder, state, total)
        full = presentation_bytes(report, folder, state, total, full=True)
        selected = [presentation_bytes(report, folder, state, total, c['id']) for c in claims]
        selected_full = [presentation_bytes(report, folder, state, total, c['id'], full=True) for c in claims]
        rows.append({'run': row['run'], 'claims': len(claims), 'withheld': len(report.get('withheld_claims', [])),
                     'references': distribution([len(c.get('references', [])) for c in claims]),
                     'answer_file_bytes': len(raw), 'status_answer_bytes': base, 'status_answer_full_bytes': full,
                     'selected_bytes': distribution(selected), 'selected_full_bytes': distribution(selected_full),
                     'selected_minus_compact_bytes': distribution([n - base for n in selected]),
                     'selected_minus_full_bytes': distribution([n - full for n in selected]),
                     'all_selected_calls_bytes': sum(selected)})
    after = verify_inputs(snapshots, manifest)
    if before != after or manifest_path.read_bytes() != manifest_bytes:
        raise ValueError('Evidence changed during measurement.')
    source_files = [Path(cli.__file__), Path(__file__), Path(cli.__file__).with_name('deliver.py'),
                    Path(cli.__file__).with_name('presenter.py')]
    return {'kind': 'offline_snapshot_presentation_replay', 'run_integrity_validated': False,
            'network_calls': 0, 'llm_calls': 0, 'input_hashes_unchanged': True,
            'manifest_sha256': sha256(manifest_bytes).hexdigest(), 'input_sha256': before,
            'source_sha256': {p.name: sha256(p.read_bytes()).hexdigest() for p in source_files},
            'rows': rows}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--snapshots', required=True, type=Path)
    parser.add_argument('--manifest', required=True, type=Path)
    args = parser.parse_args(argv)
    print(json.dumps(profile(args.snapshots, args.manifest), ensure_ascii=False, indent=2))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
