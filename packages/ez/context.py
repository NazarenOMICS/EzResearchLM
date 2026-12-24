"""Research context links point to verifiable runs, never to memory-only claims."""
from copy import deepcopy
from hashlib import sha256
from pathlib import Path

from .contracts import ContractError, digest
from .doctor import diagnose
from .state import Store, link_or_copy, lock, read_json


_CONTRACTS, _ROWS = {}, {}  # per process: each run's contract and its row, while that run's files have not changed


def stamp(path):
    try:
        info = path.stat()
        return info.st_size, info.st_mtime_ns
    except OSError:
        return None


def run_row(path, project, issues=None):
    """The history row of one run, or None when it is another project's, unreadable or out of step.

    A run whose journal does not verify is left out, which is what has to happen, but leaving it out in
    silence told the caller the same thing as a project that never had that run: a `recall` over an altered
    journal served nothing from it and said the corpus barely touched the subject (2026-12-24). So the reason
    is appended to `issues` when the caller passes a list, and it is kept with the cached row so that a second
    read of the history reports it too.

    Replaying a journal is the expensive part, and a journal reached 95 MB in a live run, so the contract
    is read first and a run of another project costs nothing. Both reads are kept per process, keyed by the
    size and time of the file they came from, which is what makes reading the history twice free: listing
    the projects did exactly that, once per project (2026-12-08).
    """
    contract_key = (str(path), stamp(path))
    if _CONTRACTS.get(str(path), (None,))[0] != contract_key[1]:
        try:
            _CONTRACTS[str(path)] = (contract_key[1], read_json(path))
        except (OSError, ValueError):
            _CONTRACTS[str(path)] = (contract_key[1], None)
    contract = _CONTRACTS[str(path)][1]
    if not contract or (contract.get('context', {}).get('project') or 'general') != project:
        return None
    journal_key = stamp(path.parent / 'events.jsonl')
    cached = _ROWS.get(str(path))
    if cached and cached[0] == (contract_key[1], journal_key):
        if issues is not None and cached[2]:
            issues.append(dict(cached[2]))
        return cached[1]
    row, problem = None, None
    try:
        state = Store(path.parent).state()
        if state and digest(contract) != state.get('contract_hash'):
            # A run still being planned has no state at all; one whose state answers another contract is a
            # run that cannot be served, and saying so is the point.
            problem = {'run_path': str(path.parent.resolve()),
                       'problem': 'journal_out_of_step: el estado no corresponde al contrato de la corrida.'}
        if state and digest(contract) == state.get('contract_hash'):
            row = {'run_id': state['run_id'], 'question': contract['question']['original'],
                   # ez ask marks its runs; earlier ones are known by the stop rule it always wrote.
                   'follow_up': bool(contract.get('context', {}).get('follow_up')) or contract.get('plan', {}).get(
                       'stop_rule') == 'Pregunta de seguimiento respondida solo con la biblioteca del proyecto.',
                   'saved_answer_status': state['answer']['status'], 'updated_at': state['updated_at'],
                   'path': str(path.parent.resolve()), 'evidence_must_be_rechecked': True}
    except (OSError, ValueError, KeyError) as exc:
        row, problem = None, {'run_path': str(path.parent.resolve()),
                              'problem': f'journal_unreadable: {exc or type(exc).__name__}'}
    _ROWS[str(path)] = ((contract_key[1], journal_key), row, problem)
    if issues is not None and problem:
        issues.append(dict(problem))
    return row


def history(root, project, limit=20, issues=None):
    rows = [row for path in sorted(Path(root).glob('ez-*/research-contract.json'))
            if (row := run_row(path, project, issues)) is not None]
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
