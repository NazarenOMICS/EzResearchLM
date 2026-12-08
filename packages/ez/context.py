"""Research context links point to verifiable runs, never to memory-only claims."""
from copy import deepcopy
from hashlib import sha256
from pathlib import Path

from .contracts import ContractError, digest
from .doctor import diagnose
from .state import Store, link_or_copy, lock, read_json


_RUNS = {}  # per process: every run already read, while no run's contract or journal has changed


def runs_seen(root):
    """Every run under the folder, read once per process: run_id, project, question and saved state.

    Reading the history replays each run's journal, and a journal reached 95 MB in a live run. Listing the
    projects read the history twice per project, so the scan grew with the number of projects: `ez projects
    --json` took 14,9 s, more than a recall (2026-12-08). The key is the size and time of each contract and
    journal, so a run written meanwhile is read again.
    """
    paths = sorted(Path(root).glob('ez-*/research-contract.json'))

    def stamp(path):
        try:
            info = path.stat()
            return info.st_size, info.st_mtime_ns
        except OSError:
            return None
    key = (str(Path(root)), tuple((str(p), stamp(p), stamp(p.parent / 'events.jsonl')) for p in paths))
    if _RUNS.get('key') == key:
        return _RUNS['rows']
    rows = []
    for path in paths:
        try:
            contract = read_json(path)
            state = Store(path.parent).state()
            if not state or digest(contract) != state.get('contract_hash'):
                continue
            rows.append({'project': contract.get('context', {}).get('project') or 'general',
                         'run_id': state['run_id'], 'question': contract['question']['original'],
                         # ez ask marks its runs; earlier ones are known by the stop rule it always wrote.
                         'follow_up': bool(contract.get('context', {}).get('follow_up')) or contract.get('plan', {}).get(
                             'stop_rule') == 'Pregunta de seguimiento respondida solo con la biblioteca del proyecto.',
                         'saved_answer_status': state['answer']['status'], 'updated_at': state['updated_at'],
                         'path': str(path.parent.resolve()), 'evidence_must_be_rechecked': True})
        except (OSError, ValueError, KeyError):
            continue
    _RUNS.update(key=key, rows=rows)
    return rows


def history(root, project, limit=20):
    rows = [{k: v for k, v in row.items() if k != 'project'} for row in runs_seen(root) if row['project'] == project]
    return sorted(rows, key=lambda r: r['updated_at'], reverse=True)[:limit]


def reuse_sources(origin, destination):
    """Copy verified bytes into a new run; do not mutate/reuse the old remote notebook."""
    origin, destination = Path(origin).resolve(), Path(destination).resolve()
    if origin == destination:
        raise ContractError('La reutilización requiere dos corridas distintas.')
    with lock(origin):
        if Store(origin).recover():
            raise ContractError('Completa la recuperación de la corrida anterior con ez continue antes de reutilizarla.')
        diagnosis = diagnose(origin)
        if not diagnosis['healthy']:
            raise ContractError('La corrida de origen necesita reparación antes de reutilizar evidencia.')
        old_state = Store(origin).state()
        old_sources = read_json(origin / 'sources.json') if (origin / 'sources.json').exists() else []
        sources = []
        decisions = []
        for old in old_sources:
            if old.get('screening') in ('exclude', 'uncertain'):
                # Keep screening decisions as provenance so an update does not ask about them again.
                kept = {k: old[k] for k in ('source_id', 'title', 'authors', 'year', 'journal', 'doi', 'pmid', 'pmcid',
                                            'screening', 'screening_reason') if old.get(k)}
                kept.update(acquisition_status='pending', validation_status='unknown', identity_status='unknown',
                            notebook_status='pending', reused_from={'run_id': old_state['run_id'], 'sources_hash': old_state['sources_hash']})
                decisions.append(kept)
                continue
            if old.get('validation_status') != 'valid' or old.get('identity_status') != 'verified':
                continue
            source = deepcopy(old)
            path = Path(source['pdf_path'])
            blob = destination / 'reused' / (source['content_sha256'] + '.pdf')
            blob.parent.mkdir(exist_ok=True)
            if not blob.exists():
                link_or_copy(path, blob)
            if sha256(blob.read_bytes()).hexdigest() != source['content_sha256']:
                raise ContractError('La copia de evidencia no conserva el hash original.')
            source['reused_from'] = {'run_id': old_state['run_id'], 'sources_hash': old_state['sources_hash'],
                                     'notebook_source_id': source.get('notebook_source_id')}
            for key in ('notebook_source_id', 'upload_pending', 'anna_consent', 'consent_id'):
                source.pop(key, None)
            source.update(pdf_path=str(blob), notebook_status='pending')
            sources.append(source)
    if not sources:
        raise ContractError('La corrida anterior no tiene PDFs con identidad verificada para reutilizar.')
    sources += decisions
    with lock(destination):
        store = Store(destination); state = store.state()
        if state.get('sources_hash') or state.get('notebook_id'):
            raise ContractError('La reutilización requiere una corrida nueva sin corpus previo.')
        state.update(sources_hash=digest(sources), reused_from=old_state['run_id'])
        store.append('decision', {'kind': 'reuse_verified_evidence', 'actor': 'host_agent', 'origin_run_id': old_state['run_id'],
                                  'origin_sources_hash': old_state['sources_hash'], 'source_count': len(sources)})
        store.commit(state, {'sources.json': sources})
