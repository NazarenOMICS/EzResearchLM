"""One interface for EZ. Natural-language planning is supplied by the host agent."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys
from uuid import uuid4

from .contracts import ContractError, draft, validate, digest, now
from .audit import CURRENT_PROTOCOLS
from .engine import ARTICLES_IN, Engine
from .doctor import diagnose
from .legacy import inspect_run, preview, migrate
from .paths import data_root, contained, load_environment, runtime_root, load_user_config
from .imports import import_folder, import_pdf
from .state import Store, atomic_json, lock, read_json
from .setup import prepare
from .presenter import render, welcome
from . import __version__


# Repeated in every JSON answer: a host agent whose context was compacted, or a small model, still sees the rules on each call.
OPERATOR_REMINDER = ('Reglas EZ: 1) literatura solo de EZ, con citation y [EZ:…]. 2) Seguimiento: lo entregado, luego ez recall, luego '
                     'para un PDF existente identificado, ez pdf (páginas) y pdf-claim (propuesta con literalidad, no respaldo); '
                     'si no, ez ask; artículos nuevos solo con ez research (uno que nombra la persona, ez add --paper), y cumple el must_do de recall/pdf. 3) Ni web ni memoria; dato externo pedido: «fuente externa, '
                     'no del corpus». 4) Tras la entrega, antes de responder: ez support; un artículo que solo menciona algo no lo respalda. Borradores: ez draft y --check; al verificar, di verification.must_tell tal cual, '
                     'antes de resumir; propuestas locales: pdf-claims --claim y --check, sin dictamen semántico. 5) ez plan / ez screen; no editar la corrida. '
                     '6) No leer docs/history. 7) NotebookLM solo con ez, nunca por su web. 8) Con EZ trabajando, no '
                     'cierres el turno: espera con ez wait, y si podés, delegá esa espera a un subagente barato que no lea nada.')


# For the commands that ask a person's own PDFs: the rules above are about NotebookLM, which has no part in them, and in an
# audit every one of those answers carried them (2026-12-27).
OWN_REMINDER = ('Reglas EZ: lo que digas de estos artículos sale de una frase registrada con ez answer, con su artículo y su página; '
                'nada de memoria ni de la web, y nada se entrega hasta que next_action lo diga.')
FULL = False  # --full: every detail in JSON answers; set by main() for each call
# Details a host agent does not need to decide its next step. Every check re-sends the agent's whole context, and a 56 KB
# status (mostly the works excluded at screening) cost thousands of tokens per check in a live run (2026-10-11).
DETAIL_KEYS = ('fulltext_receipts', 'verification_receipts', 'inbox_import', 'snapshot_only')


VERDICT_KEYS = ('mode', 'verdict', 'stated_verdict', 'reason', 'grounding', 'protocol', 'delivery', 'human_check',
                'batch_size', 'sha256')


def verdict_digest(verdict):
    """A claim's verification without the passages it cited and the whole of its rationale.

    Measured on a delivery of 49 claims (2026-12-12): the answer weighed 277 KB, of which the text of the
    claims — the only part the person reads — was 12 KB, and this block 225 KB, 86 % of it. The agent needs
    the verdict to decide, not the evidence again: that is in the report and in `--full`.
    """
    if not isinstance(verdict, dict):
        return verdict
    digest = {k: verdict[k] for k in VERDICT_KEYS if k in verdict}
    # It only says something when the verification stated one thing and EZ read another.
    if 'stated_verdict' in digest and digest['stated_verdict'] == digest.get('verdict'):
        del digest['stated_verdict']
    rationale = verdict.get('rationale') or ''
    if rationale:
        digest['rationale'] = rationale if len(rationale) <= 200 else rationale[:200].rsplit(' ', 1)[0] + ' …'
        if len(rationale) > 200:
            digest['rationale_truncated'] = True
    if verdict.get('passages'):
        digest['passages'] = len(verdict['passages'])
        digest['omitted_passages'] = len(verdict['passages'])
    if verdict.get('quote'):
        digest['quote_source_id'] = (verdict['quote'] or {}).get('source_id')
    return digest


def thin_exclusion(entry):
    """A work left out, with what the person acts on: its name, its DOI and why.

    The routes an acquisition tried and the whole screening note rode along in `status` and again in the
    delivery: 7.940 bytes in a run of eight claims, 39 % of the answer with the withheld ones (2026-12-12).
    """
    thin = {k: entry[k] for k in ('source_id', 'doi', 'reason') if k in entry}
    title = entry.get('title') or ''
    if title:
        thin['title'] = title if len(title) <= 120 else title[:120].rsplit(' ', 1)[0] + ' …'
    detail = entry.get('detail') or ''
    if detail:
        thin['detail'] = detail if len(detail) <= 160 else detail[:160].rsplit(' ', 1)[0] + ' …'
    if entry.get('routes'):
        thin['routes_tried'] = len(entry['routes'])
    return thin


def claim_sources(references):
    """The works a claim cites, once each with their pages, not once per passage.

    One entry per passage repeated the work's citation as many times as it had passages, and after the
    verification block was trimmed this became the heaviest part of a delivery: 18.533 bytes of 60.117,
    more than the text of the claims themselves (2026-12-12).
    """
    from .presenter import short_citation
    grouped = {}
    for ref in references:
        source = ref.get('source') or {}
        key = ref.get('source_id') or source.get('source_id')
        entry = grouped.setdefault(key, {'source_id': key, 'citation': short_citation(source), 'pages': [],
                                         'passages': 0})
        entry['passages'] += 1
        if ref.get('page') is not None and ref['page'] not in entry['pages']:
            entry['pages'].append(ref['page'])
    for entry in grouped.values():
        entry['pages'] = sorted(entry['pages'])
        if not entry['citation']:
            del entry['citation']
    return list(grouped.values())


# Characters of passage text one compact recall may carry: enough that what it shows can be quoted as it stands.
PASSAGE_BUDGET = 20000


def compact(value, complete_claims=False, claim_access=False):
    """The answer without bulky detail; manual review keeps one complete passage per claim."""
    from collections import Counter
    from .presenter import short_citation
    value = {k: v for k, v in value.items() if k not in DETAIL_KEYS}
    exclusions = value.get('corpus_exclusions')
    if isinstance(exclusions, list) and exclusions:
        value['corpus_exclusions_summary'] = dict(Counter(e.get('reason') for e in exclusions))
        # Works left out at screening are a decision already taken; the ones the person can act on stay listed.
        value['corpus_exclusions'] = [thin_exclusion(e) for e in exclusions
                                      if e.get('reason') != 'excluded_by_screening'][:15]
        value['omitted_exclusions'] = len(exclusions) - len(value['corpus_exclusions'])
        # A count cannot answer «¿y tal paper quedó afuera?»: 89 of 104 exclusions never reached the operator
        # (2026-12-12). Their names are cheap, about 25 bytes each, and the whole entry is in --full.
        shown = {e.get('source_id') for e in value['corpus_exclusions']}
        value['omitted_exclusion_ids'] = [e.get('doi') or e.get('source_id') for e in exclusions
                                          if e.get('source_id') not in shown][:200]
    claims = value.get('claims')
    if not complete_claims and isinstance(claims, list) and claims and isinstance(claims[0], dict) and 'references' in claims[0]:
        # The manual sample asks the person to read a passage: omitting every one sent the operator back to the report.
        kept = 1 if value.get('kind') == 'verify_sample' else 0
        value['claims'] = [dict({k: (verdict_digest(c[k]) if k == 'verification' else c[k])
                                 for k in ('id', 'marker', 'citation', 'context', 'text', 'scope_ids', 'warnings', 'verification', 'human_check') if k in c},
                                passages=len(c.get('references', [])),
                                omitted_passages=max(0, len(c.get('references', [])) - kept),
                                **({'references': c.get('references', [])[:kept]} if kept else {}),
                                passage_sources=claim_sources(c.get('references', [])),
                                pages=sorted({r['page'] for r in c.get('references', []) if r.get('page')}))
                           for c in claims]
        value['detail'] = ('Para los pasajes, fuentes y verificación íntegros de una afirmación, usa este mismo comando '
                           'con --claim <id>. Para la respuesta entera sin recortes, usa --full.' if claim_access else
                           'Un pasaje completo por afirmación, con su fuente y PDF; los restantes: este mismo comando con --full.'
                           if kept else 'Pasajes y fuentes completos, y el detalle de cada verificación con sus pasajes y su '
                           'razonamiento entero: report_path, o este mismo comando con --full.')
    if value.get('kind') in ('recall', 'ask_local'):
        # Each passage carried its whole source record: a recall weighed 31 to 39 KB, more than any other answer, and again
        # 14 to 18 KB after the audit fixes (2026-10-12). A passage names its work by id and citation; --full has the rest.
        clip = lambda text, size: text if len(text) <= size else text[:size].rsplit(' ', 1)[0] + ' …'
        # A passage clipped to 250 characters cannot be quoted literally, which is what rule 1 asks for, so the
        # operator went to --full and read a 73.5 KB file whole (harness run of 2026-12-19). The passages now share a
        # character budget: a PDF passage comes whole while half the budget lasts, past the four always shown, and
        # what is left of the budget is divided among the claims' passages. Omissions are still counted.
        pdf_shown, pdf_used = [], 0
        for passage in value.get('pdf_passages', []):
            if len(pdf_shown) >= 4 and pdf_used + len(passage['text']) > PASSAGE_BUDGET // 2:
                break
            pdf_shown.append(passage)
            pdf_used += len(passage['text'])
        allowance = max(250, (PASSAGE_BUDGET - pdf_used) // max(1, len(value.get('hits', []))))
        value['hits'] = [dict({k: h[k] for k in ('marker', 'citation', 'context', 'text') if h.get(k)},
                              question=clip(h.get('question') or '', 120), passages=len(h.get('passages', [])),
                              delivery=h.get('delivery'),
                              # Flags only when they say something: verification repeated delivery in every hit.
                              **({'question_truncated': True} if len(h.get('question') or '') > 120 else {}),
                              **({'human_check': h['verification']['human_check']}
                                 if (h.get('verification') or {}).get('human_check') else {}),
                              **({'omitted_passages': len(h['passages']) - 1} if len(h.get('passages', [])) > 1 else {}),
                              passage=next(({'page': p.get('page'), 'text': clip(p['text'], allowance),
                                             'source': {'source_id': (p.get('source') or {}).get('source_id'),
                                                        'citation': short_citation(p.get('source') or {})},
                                             'truncated': len(p['text']) > allowance,
                                             'omitted_characters': max(0, len(p['text']) - len(clip(p['text'], allowance).removesuffix(' …')))}
                                            for p in h.get('passages', [])), None))
                         for h in value.get('hits', [])]
        value['omitted_pdf_passages'] = max(0, len(value.get('pdf_passages', [])) - len(pdf_shown))
        value['pdf_passages'] = [dict({k: p[k] for k in ('marker', 'page', 'in_references', 'text')},
                                      source_id=p['source'].get('source_id'),
                                      citation=p['source'].get('citation'), title=clip(p['source'].get('title') or '', 90))
                                 for p in pdf_shown]
        value['detail'] = ('Un pasaje con truncated: false está entero y se puede citar palabra por palabra sin pedir nada '
                           'más. Lo recortado está contado en omitted_passages, omitted_characters y '
                           'omitted_pdf_passages: no uses evidencia omitida, amplíala con --full (MCP: full=true).')
    return value


def select_answer_claim(answer, claim_id):
    """Select one deliverable claim after status has checked the whole answer's integrity.

    Global limits stay global; selecting a claim never turns an omitted or withheld one into evidence.
    """
    withheld = answer.get('withheld_claims', [])
    if any(c.get('id') == claim_id for c in withheld):
        raise ContractError(f'La afirmación {claim_id} está retenida y no se puede entregar como confirmada. '
                            'Consulta verification y withheld_claims con status --answer.')
    claims = answer.get('claims', [])
    selected = [c for c in claims if c.get('id') == claim_id]
    if len(selected) != 1:
        raise ContractError(f'No hay una afirmación entregable única con id {claim_id}. Usa el id exacto de status --answer.')
    return dict(answer, claims=selected,
                selection={'claim_id': claim_id, 'total_claims': len(claims), 'selected_claims': 1,
                           'omitted_claims': len(claims) - 1, 'total_withheld_claims': len(withheld),
                           'references': len(selected[0].get('references', [])), 'omitted_references': 0},
                detail='La afirmación seleccionada incluye todas sus referencias y su verificación sin recortes. '
                       'Los límites y conteos de verification corresponden a la respuesta entera. '
                       '--full conserva además todos los metadatos globales; no amplía la selección de afirmaciones.')


def answer_by_question(claims, report):
    """Each subquestion with the markers that answer it, its state and what was withheld from it.

    After a delivery the agent went back to the report 24 times, in 12 reads and 12 searches, for the answer to
    each subquestion, for what the corpus does not cover and for which works got in: 14,3 M of context resent to
    add 110 kB of text (2026-12-24). The join was the missing part, not the data: the claims carry `scope_ids`
    and `coverage` carries the questions, and nobody had put the two together.
    """
    rows = []
    for scope in report.get('coverage', []):
        inside = [c for c in claims if scope.get('scope_id') in (c.get('scope_ids') or [])]
        held = [w for w in report.get('withheld_claims', []) if scope.get('scope_id') in (w.get('scope_ids') or [])]
        rows.append({k: scope[k] for k in ('scope_id', 'question', 'status') if k in scope}
                    | {'markers': [c['marker'] for c in inside], 'claims': len(inside),
                       **({'withheld': len(held)} if held else {})})
    return rows


def sources_answering(claims):
    """Every work the delivery cites, with its citation and how many claims cite it: «¿entró tal artículo?»."""
    from .presenter import short_citation
    counted = {}
    for claim in claims:
        for source_id in {(ref.get('source') or {}).get('source_id') or ref.get('source_id')
                          for ref in claim.get('references', [])}:
            if not source_id:
                continue
            entry = counted.setdefault(source_id, {'source_id': source_id, 'claims': 0})
            entry['claims'] += 1
            if 'citation' not in entry:
                citation = short_citation(next((ref.get('source') or {} for ref in claim.get('references', [])
                                                if ((ref.get('source') or {}).get('source_id')
                                                    or ref.get('source_id')) == source_id), {}))
                if citation:
                    entry['citation'] = citation
    return sorted(counted.values(), key=lambda row: (-row['claims'], row['source_id']))


def answer_view(report, direct_total=None, claim_id=None):
    """Pure presentation shared by checked status and offline snapshot size measurements."""
    from .presenter import claim_citation
    from .deliver import verification_summary
    shown = dict(report, claims=[dict(c, citation=claim_citation(c), marker=f'[EZ:{c["id"]}]')
                                 for c in report.get('claims', [])])
    if shown['claims'] or report.get('coverage'):
        shown['by_question'] = answer_by_question(shown['claims'], report)
        shown['sources_answering'] = sources_answering(shown['claims'])
    summary = verification_summary(report, direct_total)
    if claim_id is not None or summary['withheld'] or summary['not_audited']:
        shown['verification'] = summary
    if summary['withheld'] or summary['not_audited']:
        shown['next_action'] = summary['must_tell'] + ' ' + (report.get('next_action') or
                                                          'Entrega con marcador y cita cada afirmación.')
    return select_answer_claim(shown, claim_id) if claim_id is not None else shown


def with_support(folder, shown):
    """The delivery with what can be affirmed from it, or how to get there: NotebookLM's sentences are only the panorama."""
    from .support import of_run
    statements = of_run(folder.parent, run_project(folder), folder.name)
    if statements:
        return dict(shown, statements=statements)
    # A verified answer and a single claim have their own thing to say first.
    if shown.get('delivery') != 'direct' or shown.get('selection'):
        return shown
    return dict(shown, next_action='Esto es lo que NotebookLM cuenta del corpus, y que cite un artículo no quiere decir que ese artículo lo haya hallado. '
                                   f'Antes de responder: ez support {folder.name} --json.')


def answered_here(folder, state):
    """What `ez status` adds to a run without NotebookLM's answer whose question was already answered by reading the articles."""
    from .support import settled
    if (state.get('answer') or {}).get('status') in ('complete', 'partial') or state.get('phase') not in ARTICLES_IN or run_busy(folder):
        return {}
    root, project = folder.parent, run_project(folder)
    own, saved = settled(root, project, folder.name), settled(root, project)
    if not own and not saved:
        return {}
    target = folder.name if own else f'--project {project}'
    return {'answered_statements': own or saved,
            'next_action': f'{"Esta pregunta" if own else "Este proyecto"} ya tiene {own or saved} afirmaciones cotejadas con sus artículos, sin NotebookLM: '
                           f'responde con ez support {target}, y el párrafo citado con ez draft {target}.'
                           + ('' if state.get('phase') == 'reading' else ' Lo que quedó pendiente es solo la parte de NotebookLM: '
                              + str(state.get('next_action') or ''))}


def run_project(folder):
    return read_json(folder / 'research-contract.json').get('context', {}).get('project') or 'general'


# The guide section an agent reads at each pause, so it reads the guide by parts and only when it needs them.
GUIDE_FOR_SIGNAL = {
    'NEEDS_PLAN': ('docs/agent/corpus.md', 'El plan'),
    'NEEDS_SCREENING': ('docs/agent/corpus.md', 'Cribado (`NEEDS_SCREENING`)'),
    'NEEDS_KEY_PDFS': ('docs/agent/corpus.md', 'PDFs y bandeja'),
    'NEEDS_USER_PDFS': ('docs/agent/corpus.md', 'PDFs y bandeja'),
    'NEEDS_SOURCE_RESCUE': ('docs/agent/corpus.md', 'PDFs y bandeja'),
    'NEEDS_SOURCE_REVIEW': ('docs/agent/corpus.md', 'Identidad (`NEEDS_IDENTITY_CONFIRMATION`)'),
    'NEEDS_IDENTITY_CONFIRMATION': ('docs/agent/corpus.md', 'Identidad (`NEEDS_IDENTITY_CONFIRMATION`)'),
    'NEEDS_CORPUS': ('docs/agent/corpus.md', 'Procesamiento en NotebookLM'),
    'NEEDS_READING': ('docs/agent/entrega.md', 'Qué se puede afirmar, y con qué estudios'),
    'waiting_on_processing': ('docs/agent/corpus.md', 'Procesamiento en NotebookLM'),
    'quota_exhausted': ('docs/agent/corpus.md', 'Procesamiento en NotebookLM'),
    'corpus_limit': ('docs/agent/corpus.md', 'Cribado (`NEEDS_SCREENING`)'),
    'NEEDS_QA_REVIEW': ('docs/agent/referencia.md', 'Modo verificado (solo si la persona lo pide)'),
    'NEEDS_MORE_QA': ('docs/agent/entrega.md', 'La entrega directa'),
    'NEEDS_TRACEABILITY_REPAIR': ('docs/agent/referencia.md', 'Estados'),
    'remote_reconciliation': ('docs/agent/referencia.md', 'Notebook por proyecto'),
    'remote_corpus_drift': ('docs/agent/referencia.md', 'Notebook por proyecto'),
    'invalid_notebooklm_output': ('docs/agent/referencia.md', 'Estados'),
}


def guide_for(value):
    """«docs/agent/corpus.md, sección «Cribado»» for the first signal that has one; a delivered answer points to delivery."""
    for signal in value.get('legacy_signals') or value.get('signals') or []:
        if signal in GUIDE_FOR_SIGNAL:
            path, section = GUIDE_FOR_SIGNAL[signal]
            return f'{path}, sección «{section}»'
    if (value.get('answer') or {}).get('status') in ('complete', 'partial'):
        return 'docs/agent/entrega.md, sección «La entrega directa»'
    return None


def emit(value, machine=False, reminder=True, complete_claims=False, claim_access=False):
    if machine and isinstance(value, dict):
        section = guide_for(value)
        if section and 'read' not in value:
            value = dict(value, read=section)
        value = value if FULL else compact(value, complete_claims=complete_claims, claim_access=claim_access)
        if reminder:
            value = dict(value, operator_reminder=reminder if isinstance(reminder, str) else OPERATOR_REMINDER)
    # No indentation: an agent reads compact JSON as well, and indentation added about a third more tokens.
    print(json.dumps(value, ensure_ascii=False, separators=(',', ':')) if machine else render(value))


def run_busy(folder):
    """True while another ez process holds the run (continue, ask, verify). The probe takes the lock for an instant."""
    if not Path(folder).is_dir():
        return False  # The probe must not create the folder: ez wait <id> left empty run folders in the agent's directory.
    try:
        with lock(folder):
            return False
    except ContractError:
        return True


def run_folder(root, run):
    """A run given by id lives under the runs root; only a path names a folder elsewhere.

    ez wait <id> resolved the id against the agent's current directory (2026-10-12).
    """
    path = Path(run)
    if path.is_absolute() or len(path.parts) > 1:
        return path.resolve()
    return contained(root, run)


def progress(folder, state):
    """«fase qa, preguntas 2 de 5»: where a run is, in words."""
    contract = read_json(folder / 'research-contract.json') if (folder / 'research-contract.json').exists() else {}
    total = len(contract.get('plan', {}).get('notebook_questions', []))
    answered = len([p for p in (folder / 'qa').glob('*.json') if p.name != 'manifest.json']) if (folder / 'qa').is_dir() else 0
    phase = f'fase {state.get("phase") or "inicial"}'
    return phase + (f', preguntas a NotebookLM {min(answered, total)} de {total}' if total and state.get('phase') == 'qa' else '')


def stopped(folder, state):
    """A run whose state says running while no process holds it: the process died (the live test's ended at 02:50)."""
    return (state.get('execution') or {}).get('status') == 'running' and not run_busy(folder)


def stopped_action(folder, state):
    return (f'El proceso de EZ se detuvo sin terminar ({progress(folder, state)}); lo ya hecho quedó guardado. Relanza una sola '
            f'vez ez continue {folder.name} y espera con ez wait {folder.name} --seconds 570. Avísale a la persona.')


def latest_run(root, project):
    from .context import history
    rows = history(root, project, limit=1)
    if not rows:
        raise ContractError(f'El proyecto «{project}» no tiene investigaciones.')
    return Path(rows[0]['path'])


def wait_command(root, args):
    """Block until the run pauses or finishes, or for --seconds; answer in one short line.

    Agents with short tool calls (Codex returns after about 30 s) check again with this command alone, so each check
    adds a few hundred characters to their context instead of a full status.
    """
    import time
    folder = run_folder(root, args.run) if args.run else latest_run(root, args.project)
    if not (folder / 'research-contract.json').exists():
        raise ContractError(f'No se encontró la corrida {args.run} en {root}. Usa su identificador o su ruta completa.')
    deadline = time.monotonic() + max(1, args.seconds)
    busy = run_busy(folder)
    while busy and time.monotonic() < deadline:
        time.sleep(min(2.0, max(0.1, deadline - time.monotonic())))
        busy = run_busy(folder)
    state = Store(folder).state() or {}
    contract = read_json(folder / 'research-contract.json') if (folder / 'research-contract.json').exists() else {}
    total = len(contract.get('plan', {}).get('notebook_questions', []))
    answered = len([p for p in (folder / 'qa').glob('*.json') if p.name != 'manifest.json']) if (folder / 'qa').is_dir() else 0
    value = {'kind': 'wait', 'run': str(folder), 'running': busy, 'phase': state.get('phase'),
             'signals': state.get('legacy_signals', []), 'answer_status': (state.get('answer') or {}).get('status'),
             # The line for the person, who sees nothing while EZ works. Say it when it changes, not at every check.
             **({'progress': state['progress']} if state.get('progress') else {})}
    if total and contract['plan'].get('delivery') != 'articles':
        value['notebooklm_questions'] = f'{min(answered, total)} de {total}'
    if busy:
        value['next_action'] = ('EZ sigue trabajando. Vuelve a correr este mismo ez wait; no relances la corrida ni '
                                'consultes procesos, y no le escribas a la persona en cada espera. Si progress.say '
                                'cambió desde lo último que le dijiste, dile esa línea tal cual, una sola vez.')
    elif stopped(folder, state):
        value.update(stopped=True, next_action=stopped_action(folder, state))
    else:
        value['next_action'] = state.get('next_action') or 'Lee ez status <corrida> --json.'
    # Always JSON: only an agent waits, and the guide tells it to repeat this while `running` is true. The plain text never said so, and a
    # subagent that ran it as the guide spells it kept asking about a run that had already stopped (2026-12-28).
    emit(value, True, reminder=not busy)
    return 0


def pending_passage_review(state):
    """Read-only view of a historical answer awaiting the current support check."""
    return dict(state, phase='audit', execution={'status': 'waiting_user'},
                answer={'status': 'unavailable'}, integrity={'status': 'pending'},
                legacy_signals=sorted(set(state.get('legacy_signals', [])) | {'NEEDS_QA_REVIEW'}),
                next_action='La respuesta histórica requiere verificar sus pasajes con el protocolo actual. Usa ez continue; se conservan sus registros.')


def context_path(root, project):
    return contained(root.parent / 'contexts', project + '.json')


def create_run(root, question, context, contract=None):
    run_id = 'ez-' + uuid4().hex[:16]
    folder = contained(root, run_id)
    folder.mkdir(parents=True, exist_ok=False)
    value = validate(contract or draft(question, context))
    with lock(folder):
        from .workspace import ensure
        state = {'run_id': run_id, 'phase': 'plan', 'contract_hash': digest(value), 'execution': {'status': 'waiting_user'},
                 'answer': {'status': 'unavailable'}, 'next_action': 'El agente anfitrión arma el plan con ez plan y, con el visto bueno del usuario, continúa esta corrida.',
                 'workspace': ensure(root, value.get('context', {}).get('project') or 'general')}
        store = Store(folder)
        store.append('decision', {'actor': 'user', 'kind': 'research_requested', 'question': question, 'backend': 'host_agent'})
        state = store.commit(state, {'research-contract.json': value, 'contracts/1.json': value})
    request = ('# Solicitud para el agente anfitrión EZ\n\n'
               + 'Guía operativa: ' + str(runtime_root() / 'docs/ez-host-operator.md') + '\n\n'
               +
               'Arma el plan con ez plan <run> --qa "pregunta" (una por subpregunta, entre 3 y 5) y --query proveedor:texto '
               '(pubmed, europepmc, openalex, semantic, crossref); no escribas el contrato a mano. Muéstrale al usuario la '
               'estimación y, con su visto bueno, sigue el comando que indica. No inventes referencias ni respuestas. NotebookLM es el motor de evidencia. '
               'No edites los artefactos canónicos directamente. Tras QA revisa sus citas y límites antes de sintetizar.\n')
    (folder / 'host-request.md').write_text(request, encoding='utf-8')
    return folder, state


def import_contract(folder, proposal, accept_policy_change=False, dry_run=False):
    store = Store(folder)
    state = store.state()
    old = read_json(folder / 'research-contract.json')
    value = validate(read_json(proposal))
    if value['contract_id'] != old['contract_id']:
        raise ContractError('La propuesta debe conservar contract_id.')
    if value['context'] != old['context']:
        raise ContractError('El contexto conserva la revisión original. Para cambiarlo actualiza el contexto y crea una corrida nueva.')
    old_scopes = {s['id']: s for s in old['scope']}
    new_scopes = {s['id']: s for s in value['scope']}
    if state.get('discovery_complete') and new_scopes != old_scopes:
        raise ContractError('Cambiar el alcance después del descubrimiento requiere una corrida nueva.')
    if state.get('discovery_complete') and (value['plan']['queries'] != old['plan']['queries'] or value['question'] != old['question']):
        raise ContractError('Una búsqueda o pregunta distinta requiere una corrida nueva; no se reutilizan resultados incompatibles.')
    for policy in old['source_policies']:
        replacement = next((p for p in value['source_policies'] if p['source_id'] == policy['source_id']), None)
        if state.get('discovery_complete') and replacement and replacement.get('pmc_version') != policy.get('pmc_version'):
            raise ContractError('Cambiar la versión PMC después del descubrimiento requiere una corrida nueva.')
        scope_changed = any(new_scopes.get(scope_id) != old_scopes[scope_id] for scope_id in policy['scope_ids'])
        if policy.get('locked_by_user') and (policy not in value['source_policies'] or scope_changed) and not accept_policy_change:
            raise ContractError('Una obligación del usuario cambió. Requiere --accept-policy-change explícito.')
    value['revision'] = old['revision'] + 1
    value['parent_contract_hash'] = digest(old)
    if dry_run:
        return value
    store.append('decision', {'actor': 'host_agent', 'kind': 'contract_revision', 'before': digest(old), 'after': digest(value),
                              'policy_change_authorized': accept_policy_change})
    state.update(contract_hash=digest(value), answer={'status': 'unavailable'})
    store.commit(state, {'research-contract.json': value, f'contracts/{value["revision"]}.json': value})


def rescue(folder, args):
    store = Store(folder)
    state = store.state()
    sources = read_json(folder / 'sources.json') if (folder / 'sources.json').exists() else []
    if state.get('sources_hash') and digest(sources) != state['sources_hash']:
        raise ContractError('El manifiesto de fuentes no coincide con el registro.')
    if not args.import_pdf and not args.import_folder and not args.confirm_identity and not args.retry:
        contract = read_json(folder / 'research-contract.json')
        missing = [p for p in contract['source_policies'] if not any(s['source_id'] == p['source_id'] for s in sources)]
        return {'sources': sources, 'unresolved_requirements': missing,
                'next_action': 'Importa un PDF con --import y --source, o una carpeta entera con --import-folder; verifica '
                               'identidad con --confirm-identity (acepta varios IDs separados por comas) o reintenta con --retry.'}
    summary = None
    if args.import_folder:
        summary = import_folder(folder, store, sources, args.import_folder, args)
    ids = [x.strip() for x in (args.source or '').split(',') if x.strip()]
    if (args.import_pdf or args.retry) and len(ids) != 1:
        raise ContractError('--import y --retry requieren un solo --source.')
    for source_id in ids:
        source = next((s for s in sources if s['source_id'] == source_id), None)
        if not source:
            contract = read_json(folder / 'research-contract.json')
            policy = next((s for s in contract['source_policies'] if s['source_id'] == source_id), None)
            if not policy:
                raise ContractError(f'Selecciona un source_id registrado en fuentes o políticas: {source_id}.')
            source = {'source_id': source_id, 'title': policy.get('title', ''), 'doi': policy.get('doi', ''), 'notebook_status': 'pending',
                      'validation_status': 'unknown', 'identity_status': 'unknown', 'acquisition_status': 'pending'}
            sources.append(source)
        if args.import_pdf:
            import_pdf(folder, store, source, args.import_pdf, args)
        if args.confirm_identity:
            if source.get('validation_status') != 'valid':
                raise ContractError(f'Primero importa o recupera un PDF válido para {source_id}.')
            if sha256(Path(source['pdf_path']).read_bytes()).hexdigest() != source['content_sha256']:
                raise ContractError('El PDF cambió después de validarlo; importa la versión correcta.')
            source['identity_status'] = 'verified'
            store.append('decision', {'actor': args.reviewer, 'kind': 'identity_confirmed', 'source_id': source_id, 'sha256': source['content_sha256']})
        if args.retry:
            source['acquisition_status'] = 'pending'
    if args.confirm_identity and not ids:
        raise ContractError('--confirm-identity requiere --source con uno o varios IDs.')
    state.update(sources_hash=digest(sources), answer={'status': 'unavailable'}, execution={'status': 'waiting_user'},
                 integrity={'status': 'pending'}, phase='acquire', blockers=[], legacy_signals=[],
                 next_action='Fuente registrada. Continúa la corrida para reconciliar NotebookLM y QA.')
    validate(sources, 'source-manifest')
    state = store.commit(state, {'sources.json': sources})
    return dict(state, import_folder=summary) if summary is not None else state


def check_proposal(folder, args):
    """Dry run: report what an import would reject, without writing or calling services."""
    if sum(bool(x) for x in (args.contract, args.review, args.screening)) != 1:
        raise ContractError('Usa --check con --contract, --review o --screening.')
    if args.screening:
        result = Engine(folder).apply_screening(read_json(args.screening), dry_run=True)
        return {'kind': 'check', 'target': 'screening', 'valid': True, **result,
                'next_action': 'El cribado es válido. Aplícalo con el mismo comando sin --check.'}
    if args.contract:
        value = import_contract(folder, args.contract, args.accept_policy_change, dry_run=True)
        try:
            from .contracts import require_ready
            require_ready(value)
            pending = None
        except ContractError as exc:
            pending = str(exc)
        from .contracts import estimate
        guess = estimate(value, reused=bool(Store(folder).state().get('reused_from'))) if pending is None else None
        return {'kind': 'check', 'target': 'contract', 'valid': True, 'ready': pending is None, 'estimate': guess,
                'next_action': pending or ('La propuesta es válida y está lista. Antes de importarla, dile al usuario: '
                                           + guess['text'] + ' Luego impórtala con ez continue --contract.')}
    from .audit import check_review_version, load_answers, review_claims
    state = Store(folder).state()
    contract = read_json(folder / 'research-contract.json')
    sources = read_json(folder / 'sources.json') if (folder / 'sources.json').exists() else []
    review = read_json(args.review)
    check_review_version(review, state)
    claims = review_claims(review, state, contract, sources, load_answers(folder, state, contract, sources))
    return {'kind': 'check', 'target': 'review', 'valid': True, 'claims': len(claims),
            'next_action': 'La revisión es válida. Impórtala con ez continue --review; EZ verificará cada afirmación con NotebookLM.'}


PROVIDERS = ('pubmed', 'europepmc', 'openalex', 'semantic', 'crossref')
DEFAULT_STOP_RULE = 'Detenerse cuando cada pregunta QA tenga respuesta con citas del corpus o quede declarada como laguna.'


def plan_command(folder, args):
    """Build the plan from flags, so the host agent never writes contract JSON; validate it and return the estimate."""
    contract = read_json(folder / 'research-contract.json')
    questions = [q.strip() for q in args.qa or [] if q.strip()]
    if not questions:
        raise ContractError('Indica las preguntas QA con --qa "texto", una por subpregunta (entre 3 y 5).')
    queries = []
    for raw in args.query or []:
        provider, _, text = raw.partition(':')
        if provider.strip().lower() not in PROVIDERS or not text.strip():
            raise ContractError(f'Cada --query va como proveedor:texto, con proveedor en {", ".join(PROVIDERS)}: {raw!r}.')
        queries.append((provider.strip().lower(), text.strip()))
    if not queries and not args.reuse_only:
        raise ContractError('Indica al menos una búsqueda con --query proveedor:texto, o usa --reuse-only para responder '
                            'solo con los PDFs ya verificados.')
    scopes = [{'id': f'sq{i}', 'question': text, 'central': True} for i, text in enumerate(questions, 1)]
    ids = [s['id'] for s in scopes]
    contract['scope'] = scopes
    contract['plan'] = dict(contract['plan'], status='ready', delivery=args.delivery or contract['plan'].get('delivery', 'direct'),
                            discovery_mode='reuse_only' if args.reuse_only else 'search',
                            citation_expansion=not args.reuse_only and not args.no_citations,
                            queries=[{'id': f'q{i}', 'provider': p, 'text': t, 'scope_ids': ids, 'max_results': args.max_results}
                                     for i, (p, t) in enumerate(queries, 1)],
                            notebook_questions=[{'id': f'qa{i}', 'scope_ids': [f'sq{i}'], 'text': t} for i, t in enumerate(questions, 1)],
                            stop_rule=args.stop_rule or DEFAULT_STOP_RULE)
    for policy in contract['source_policies']:
        policy['scope_ids'] = [i for i in policy['scope_ids'] if i in ids] or ids
    text = json.dumps(contract, ensure_ascii=False, indent=2)
    path = contained(folder, f'proposals/contract-{sha256(text.encode()).hexdigest()[:16]}.json')
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding='utf-8')
    args.contract, args.review, args.screening = path, None, None
    result = check_proposal(folder, args)
    advice = []
    if len({t.casefold() for _, t in queries}) < 2 and not args.reuse_only:
        advice.append('Todas las búsquedas usan una sola formulación. Agrega al menos otra por subpregunta: sinónimos, el '
                      'grupo taxonómico o la población más amplia, el nombre del mecanismo o del método.')
    else:
        advice += narrow_search_advice([t for _, t in queries])
    if args.delivery == 'verified':
        advice.append('La entrega verificada exige que revises a mano cada respuesta de NotebookLM. Salvo que la persona '
                      'lo pida, planea la entrega directa: ez support <corrida> hace leer qué estudio respalda cada '
                      'cosa.')
    if args.max_results < 25 and not args.reuse_only:
        advice.append(f'Pediste {args.max_results} resultados por búsqueda; con menos de 25 se pierden artículos relevantes.')
    if advice:
        result['search_advice'] = advice
    if result['ready']:
        result['next_action'] = ('Plan válido. Muéstrale al usuario en pocas líneas las preguntas, dónde se busca y esto: '
                                 + result['estimate']['text'] + ' Con su visto bueno, ez continue ' + str(folder)
                                 + ' --contract ' + str(path) + '. Para cambiarlo, vuelve a usar ez plan.')
        result['choices'] = [{'label': 'Empezar', 'action': f'ez continue {folder} --contract {path}'},
                             {'label': 'Cambiar las preguntas', 'action': 'ez plan'},
                             *([] if contract['plan']['delivery'] == 'articles' else
                               [{'label': 'Sin NotebookLM', 'action': 'ez plan con las mismas opciones y --delivery articles'}])]
    return dict(result, proposal=str(path))


def split_group(raw):
    """'s1,s2: razón' -> (['s1', 's2'], 'razón')."""
    ids, _, reason = raw.partition(':')
    return [i.strip() for i in ids.split(',') if i.strip()], reason.strip()


def narrow_search_advice(texts):
    """Warn when the searches are one formulation in disguise: in a live run (2026-10-11) the second search only added words
    to the first, both kept the same organism and intervention, and four key works outside that intersection never came up."""
    import re
    from .workspace import topic_words
    terms, advice = {}, []
    for text in texts:
        if re.search(r'\b(?:OR|NOT)\b|\|', text):
            continue  # A union or an exclusion is not an intersection of its words.
        # AND, parentheses and quotes keep the intersection; field tags such as [tiab] are not topic words.
        words = frozenset(topic_words(re.sub(r'\[[^\]]*\]', ' ', text)))
        if words and words in terms and terms[words] != text:
            advice.append(f'«{text}» y «{terms[words]}» tienen los mismos términos: son una sola formulación.')
        terms.setdefault(words, text)
    terms = {words: text for words, text in terms.items() if words}
    narrowed = [(wide, narrow) for wide in terms for narrow in terms if wide < narrow]
    if narrowed:
        wide, narrow = narrowed[0]
        advice.append(f'«{terms[narrow]}» contiene todos los términos de «{terms[wide]}»: agregar palabras estrecha la '
                      'búsqueda y no cuenta como otra formulación.')
    core = frozenset.intersection(*terms) if len(terms) > 1 else frozenset()
    if len(core) >= 2:
        from .words import plain_words
        shared = ' '.join(dict.fromkeys(w for w in plain_words(next(iter(terms.values()))) if w in core))
        # The 2026-10-11 losses came from this; but a species or a binomial can be the agreed scope itself (audit H13).
        advice.append(f'Todas las búsquedas comparten «{shared}», así que solo traen artículos con todos esos términos. '
                      f'Si «{shared}» es el alcance acordado (una especie, un binomio), está bien; si no, agrega una '
                      'formulación que saque uno: el grupo o la población cercana con la misma intervención, o el blanco o '
                      'el mecanismo sin el organismo.')
    return advice


def close_candidates(candidates, queries):
    """Protect every nonempty search, including legitimate one-word queries, from blanket exclusion."""
    from .workspace import topic_words
    from .words import plain_words
    # Topic ranking drops short tokens; an exact one-word query such as DNA must still be protected.
    searches = [s for s in (set(plain_words(q['text'])) if len(plain_words(q['text'])) == 1
                           else topic_words(q['text']) for q in queries) if s]
    return [c for c in candidates
            if any(s <= set(plain_words((c.get('title') or '') + ' ' + (c.get('abstract') or ''))) for s in searches)]


def screen_document(folder, args):
    """Screening decisions from flags, checked against the current screening-request.json."""
    request_path = folder / 'screening-request.json'
    if not request_path.exists():
        raise ContractError('Esta corrida no espera cribado: no hay screening-request.json.')
    request = read_json(request_path)
    candidates = [c['source_id'] for c in request['candidates']]
    # In the second round one that is already in can leave its place to a better one.
    entered = {c['source_id'] for c in request.get('included', [])}
    decisions = {}
    for decision, groups in (('include', args.include), ('exclude', args.exclude), ('uncertain', args.uncertain)):
        for raw in groups or []:
            ids, reason = split_group(raw)
            if not ids or not reason:
                raise ContractError(f'Cada --{decision} va como "id1,id2: razón breve": {raw!r}.')
            for source_id in ids:
                if source_id not in candidates and not (decision == 'exclude' and source_id in entered):
                    raise ContractError(f'{source_id} no es un candidato de screening-request.json.')
                if source_id in decisions:
                    raise ContractError(f'{source_id} tiene más de una decisión.')
                decisions[source_id] = {'source_id': source_id, 'decision': decision, 'reason': reason}
    if args.exclude_rest:
        # A candidate that contains every term of one of the plan's searches is too close to the question to leave out in
        # bulk: in a live run (2026-10-11) a key work went out with 68 others under one generic reason.
        queries = read_json(folder / 'research-contract.json')['plan'].get('queries', [])
        close = [c for c in close_candidates(request['candidates'], queries) if c['source_id'] not in decisions]
        if close:
            listed = '; '.join(f'{c["source_id"]} ({(c.get("title") or "")[:80]})' for c in close[:25])
            raise ContractError(f'{len(close)} candidatos contienen todos los términos de una búsqueda del plan y no se excluyen '
                                f'en bloque: {listed}. Decide cada uno con su razón (--include o --exclude "id: razón") y '
                                'usa --exclude-rest para el resto.')
        for source_id in candidates:
            decisions.setdefault(source_id, {'source_id': source_id, 'decision': 'exclude', 'reason': args.exclude_rest.strip()})
    for source_id in [i.strip() for i in ','.join(args.key or []).split(',') if i.strip()]:
        if decisions.get(source_id, {}).get('decision') != 'include':
            raise ContractError(f'--key solo marca candidatos incluidos: {source_id}.')
        decisions[source_id]['key'] = True
    undecided = [i for i in candidates if i not in decisions]
    if undecided:
        raise ContractError(f'Faltan decidir {len(undecided)} candidatos: {", ".join(undecided[:20])}. Decídelos o usa '
                            '--exclude-rest "razón".')
    document = {'schema_version': '2.0', 'sources_hash': request['sources_hash'], 'decisions': list(decisions.values())}
    text = json.dumps(document, ensure_ascii=False, indent=2)
    path = contained(folder, f'proposals/screening-{sha256(text.encode()).hexdigest()[:16]}.json')
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding='utf-8')
    return path


def update_proposal(previous, question, context):
    """A new contract that keeps the previous plan, scope and source policies for the same question."""
    from copy import deepcopy
    old = read_json(previous / 'research-contract.json')
    if old['question']['original'] != question:
        raise ContractError('--update conserva la pregunta. Para otra pregunta usa ez research --reuse.')
    value = deepcopy(old)
    value.update(contract_id=str(uuid4()), revision=1, created_at=now(), context=context)
    value.pop('parent_contract_hash', None)
    return value


def verify_command(folder, args):
    """A person reads delivered claims against their passages; EZ records the judgement."""
    from .contracts import digest as hash_value
    state = Store(folder).state()
    answer = read_json(folder / 'answer.json') if (folder / 'answer.json').exists() else {}
    if not answer.get('claims'):
        raise ContractError('No hay afirmaciones entregadas para revisar.')
    if args.claim:
        if not args.judgement:
            raise ContractError('Indica --judgement supported, partial o unsupported.')
        with lock(folder):
            code = Engine(folder).apply_human_check(args.claim, args.judgement, args.note)
            emit(dict(Store(folder).state(), next_action='Revisión registrada. ' + ('La afirmación se retiró de la respuesta.'
                      if args.judgement == 'unsupported' else 'La afirmación conserva su lugar con tu revisión.')), args.json)
        return 0 if code in (0, 2) else code
    checked = state.get('human_checks', {})
    pending = sorted((c for c in answer['claims'] if c['id'] not in checked), key=lambda c: hash_value(c['id']))[:5]
    emit({'kind': 'verify_sample', 'checked': len(checked), 'claims': pending,
          'next_action': 'Lee cada pasaje en su PDF y registra: ez verify <corrida> --claim <id> --judgement supported|partial|unsupported.'},
         args.json)
    return 0


def recall_project(root, args):
    """The project and question of a recall: --project, a run id before the question, or the only project there is.

    A project name before the question is no longer read as the project: it ate the question's first word (audit H14)."""
    from .workspace import project_names
    names = project_names(root)
    words, project = list(args.question), args.project
    if len(words) > 1 and project is None:
        first = words[0]
        run = Path(root) / Path(first).name / 'research-contract.json'
        if Path(first).name.startswith('ez-') and run.is_file():
            project, words = read_json(run).get('context', {}).get('project') or 'general', words[1:]
    if project is None and len(names) == 1:
        project = next(iter(names))
    form = 'ez recall "<pregunta>" --project <proyecto>'
    if project is None:
        raise ContractError(f'Indica el proyecto: {form}. Proyectos: {", ".join(sorted(names)) or "ninguno todavía"}.')
    if project not in names:
        raise ContractError(f'No hay un proyecto «{project}». Proyectos: {", ".join(sorted(names)) or "ninguno todavía"}. '
                            f'Forma: {form}.')
    return project, ' '.join(words)


def recall_command(root, args):
    """Search the project's delivered claims and their passages; no NotebookLM query, no new text."""
    from .vault import recall
    args.project, args.question = recall_project(root, args)
    result = recall(root, args.project, args.question, args.limit)
    from .support import related
    settled = related(root, args.project, args.question)
    pdf_hint = (' Los pdf_passages son pasajes literales de los PDFs del proyecto, con página: cita cada uno con su marcador '
                '[EZ:pdf-…] y su autor y año, solo para lo que dicen textualmente. Uno con in_references es una cita a otro '
                'trabajo, no un resultado del artículo.')
    if result['named_works_absent']:
        hint = (', '.join(result['named_works_absent']) + ' no está entre las fuentes del proyecto: no digas qué encontró ni lo '
                'completes con memoria. Un pdf_passage con in_references que lo nombre solo prueba que otro artículo lo cita. '
                'Responde con lo que sí hay, si sirve, y ofrece sumarlo con una investigación nueva (ez research).')
    elif result.get('corpus_fit') == 'absent':
        # The subject, not only a named work, is outside the corpus: the generic hint sent the operator to NotebookLM
        # with a corpus that never mentions it, and sounded the same as for a covered question (2026-12-08).
        hint = ('El corpus no menciona el tema de la pregunta' + (': falta ' + ', '.join(result['off_corpus_words'][:6])
                if result.get('off_corpus_words') else '') + '. Lo recuperado es lo más parecido que hay, no una '
                'respuesta: no la completes con memoria ni con ez ask, que consultaría el mismo corpus. Dilo así a la '
                'persona y ofrece sumar bibliografía con una investigación nueva (ez research).')
    elif result.get('corpus_fit') == 'thin':
        hint = ('El corpus roza el tema pero puede no responder la pregunta' + (': falta ' +
                ', '.join(result['off_corpus_words'][:6]) if result.get('off_corpus_words') else '') + '. Lee lo '
                'recuperado: si responde literalmente, contesta con su marcador; si no, dilo y ofrece ez ask para '
                'preguntarle al corpus, o ez research para sumar bibliografía.')
    elif result['hits'] or result['pdf_passages']:
        hint = ('Se recuperaron coincidencias; EZ no juzga si responden la pregunta. Si una afirmación o un pasaje la '
                'responde literalmente, con el alcance y el contexto pedidos, contesta con ellos y su marcador, sin consultar '
                'NotebookLM; amplía con --full si hay recortes. Si no hay respuesta explícita, usa ez ask "<pregunta>" '
                '--project ' + args.project + '.')
    else:
        hint = 'No se recuperaron coincidencias. Eso no prueba ausencia de respuesta. Usa ez ask "<pregunta>" --project ' + args.project + '.'
    # Four questions next to the corpus («proteómica temporal a escala de proteoma») were scored `covered` by
    # every lexical measure tried, coverage and focus alike, with no answer in the corpus (2026-12-12). Retrieval
    # cannot tell the difference, so the verdict stops being something the operator can pass on as an answer:
    # a marker, or the plain sentence that the corpus does not answer.
    # It is an instruction to the operator, not a sentence to relay, so it is not called must_tell: the
    # verification's must_tell is said word for word, and one name for both would mix them up.
    # The second harness run (2026-12-19) said «el corpus no la menciona» straight after a recall whose must_do was
    # empty, because the obligation only existed for covered/thin with hits. The operator obeys must_do and skips the
    # same words in next_action, so the obligation not to assert absence now exists on every recall.
    pdf_route = ('léela con ez pdf "<pregunta>" --project ' + args.project + ' --source <id> y di solo «no encontrado '
                 'en lo consultado», con las páginas que devolvió')
    # Cualquier número de obras sale de sources_in_project, nunca de contar lo servido (corrida del 2026-12-25).
    how_many = (' Si hablas de cuántos artículos tiene la base, el número es ' + str(result['sources_in_project'])
                + ' (sources_in_project); lo servido son los mejores, no todos.'
                ) if 'sources_in_project' in result else ''
    must_do = ('No afirmes ausencia: esto es coincidencia de palabras, no una lectura del corpus. Di qué palabras no '
               'aparecieron, y si tienes que hablar de una fuente, ' + pdf_route + '.' + how_many)
    if result.get('corpus_fit') in ('covered', 'thin') and (result['hits'] or result['pdf_passages']):
        must_do = ('El veredicto es sobre el alcance del corpus, no sobre la respuesta: nombra el marcador de la '
                   'afirmación o del pasaje que responde literalmente la pregunta, o dile a la persona que su corpus '
                   'no la responde. No presentes el veredicto como respuesta. Tampoco digas que una fuente no dice '
                   'algo: esto son coincidencias léxicas, no la lectura de esa fuente. Para hablar de una fuente, '
                   + pdf_route + '.' + how_many)
        hint = must_do + ' ' + hint
    if result.get('named_works_unresolved') and not result['named_works_absent']:
        # Added, not replacing the hint: «Smith 2019» alone must not hide what recall did find (2026-10-12).
        hint += (' No se pudo identificar de forma inequívoca: ' + ', '.join(result['named_works_unresolved']) + '. '
                 'Puede ser un autor, una sigla o un término técnico con año; no declares presencia ni ausencia sin '
                 'identificarlo.')
    moved = [p for hit in result['hits'] for p in hit.get('passages', [])
             if p.get('page_found') and p['page_found'] != p.get('page')]
    if moved:
        # Of 13 citations read by hand on the real articles, 5 were one page off (2026-12-25): the page a claim
        # carries is the one the source gave, and a thesis would cite it as it stands.
        hint += (' Hay ' + str(len(moved)) + ' pasaje(s) cuyo texto está en otra página que la citada: cita '
                 'page_found, no page, y dilo así si la diferencia importa.')
    if result['pdf_passages']:
        hint += pdf_hint
    if result.get('low_lexical_overlap'):
        # Questions in Spanish over a corpus in English: 35 of 37 questions of the bank held words the corpus
        # never contains, the subject's own name among them. Giving recall those terms was measured against the
        # bank and did NOT improve its verdict (0,750 against 0,812), so they are offered where they did pay:
        # the local reader found the bank's own page in 11 of 22 questions with them and 5 without (2026-12-24).
        hint += (' Hay poca coincidencia léxica, probablemente porque los artículos están en otro idioma que la '
                 'pregunta. El veredicto no mejora por traducir la pregunta, así que no lo tomes como ausencia: '
                 'si hay una fuente que leer, léela con ez pdf --terms "<los términos de la pregunta en el idioma '
                 'del artículo, separados por comas>", que ahí sí ordena mejor las páginas.')
    if result.get('suggested_search'):
        # Telling the person that their corpus does not answer leaves them where they started; the next step is a
        # search, and its words are not the ones they asked with (2026-12-25).
        suggestion = result['suggested_search']
        hint += (' Si el corpus no alcanza, dile a la persona qué buscaría EZ: ' + ' / '.join(suggestion['queries'])
                 + '. Es una sugerencia, no evidencia; los artículos nuevos entran solo con ez research (uno que nombró la persona, con ez add --paper) '
                   '"<pregunta>" --project ' + args.project + ' --plan-only, y el plan se le muestra antes de gastar.')
    if result.get('integrity_issues'):
        hint = ('Hay evidencia omitida por integridad (PDFs ausentes o cambiados, o una corrida cuyo journal no '
                'verifica): lo omitido NO está en lo recuperado, así que no lo tomes como ausencia. Revisa '
                'integrity_issues antes de usar el corpus. ') + hint
    if settled:
        if any(row.get('articles_not_compared') for row in settled):
            hint = (f'Entraron artículos que todavía no se compararon con esto (articles_not_compared): corre ez support --project {args.project} antes de '
                    'responder. ') + hint
        if any(row.get('changes') for row in settled):
            hint = ('Alguna cambió desde que se afirmó (changes, con su fecha): díselo a la persona, que puede haberla escrito como estaba, con su motivo: '
                    'el artículo que entró, el que se volvió a leer (before) o why; no digas que hubo estudios nuevos si no los hubo. ') + hint
        hint = ('Empieza por statements: son afirmaciones de este proyecto que ya se cotejaron con cada artículo. Si responden, usa esas, según su '
                'state, con los mismos estudios de la otra vez. ') + hint
    emit(dict(result, kind='recall', project=args.project, **({'statements': settled} if settled else {}),
              **({'must_do': must_do} if must_do else {}), next_action=hint), args.json)
    return 0


def ask_locally(root, args):
    """The project's own base, before a minute of NotebookLM: a covered question is answered from it.

    Every follow-up opened a run and asked NotebookLM again, even where the base already held the answer,
    and the operator paid a second call to find that out. A covered verdict is not an answer, which is why
    the must_do stands; and --notebook asks NotebookLM anyway, in one call, when it is not enough.
    """
    from .vault import recall
    result = recall(root, args.project, args.question)
    from .support import related
    settled = related(root, args.project, args.question)
    if result.get('corpus_fit') != 'covered' or not (result['hits'] or result['pdf_passages']):
        return None
    emit(dict(result, kind='ask_local', project=args.project, **({'statements': settled} if settled else {}),
              must_do=('Esto es lo que ya tiene la base del proyecto, sin consultar NotebookLM. Nombra el marcador de '
                       'la afirmación o del pasaje que responde literalmente la pregunta; si ninguno la responde, dilo '
                       f'y vuelve a preguntar con ez ask "{args.question}" --project {args.project} --notebook, que sí '
                       'consulta NotebookLM. No presentes el veredicto como respuesta y no afirmes ausencia.'),
              next_action=(('Empieza por statements: ya se cotejaron con cada artículo. ' if settled else '')
                           + 'Responde con estos marcadores si responden la pregunta. Si no, una sola llamada más con '
                           '--notebook le pregunta a NotebookLM con los mismos PDFs, en uno o dos minutos.')),
         args.json)
    return 0


def ask_command(root, args):
    """A follow-up question answered by NotebookLM from the project's verified PDFs: no search, no download."""
    from .library import project_sources
    from .presenter import claim_citation
    if not project_sources(root, args.project):
        raise ContractError(f'El proyecto «{args.project}» todavía no tiene PDFs verificados. Empieza con ez research.')
    from .context import history
    # The same question left unanswered (a dropped connection, a closed terminal) resumes in its own run instead of
    # opening another: in a live test (2026-10-11) three retries made three runs.
    pending = next((Path(r['path']) for r in history(root, args.project, limit=500) if r['follow_up']
                    and r['question'] == args.question and r['saved_answer_status'] == 'unavailable'), None)
    if pending and run_busy(pending):
        emit({'kind': 'ask', 'path': str(pending), 'running': True,
              'next_action': f'Esta pregunta ya se está respondiendo. Espera con ez wait {pending} --seconds 570.'}, args.json)
        return 2
    if pending:
        folder = pending
    else:
        cpath = context_path(root, args.project)
        context = read_json(cpath) if cpath.exists() else {'language': 'es', 'project': args.project}
        contract = draft(args.question, dict(context, project=args.project, follow_up=True))
        contract['plan'].update(status='ready', delivery='direct', discovery_mode='reuse_only', queries=[],
                                notebook_questions=[{'id': 'ask1', 'scope_ids': ['sq1'], 'text': args.question}],
                                stop_rule='Pregunta de seguimiento respondida solo con la biblioteca del proyecto.')
        folder, _ = create_run(root, args.question, contract['context'], contract)
    with lock(folder):
        engine = Engine(folder)
        code = engine.execute()
        state = engine.state
    answer = read_json(folder / 'answer.json') if (folder / 'answer.json').exists() else {}
    evidence = sufficiency(answer)
    extra = {}
    if evidence != 'sufficient':
        command = f'ez research "{args.question}" --project {args.project} --plan-only'
        extra['choices'] = [{'label': 'Buscar artículos nuevos sobre esto', 'action': command + ' y luego ez plan'},
                            {'label': 'Quedarme con lo que hay', 'action': 'ninguna'}]
        extra['next_action'] = (
            ('La biblioteca del proyecto no responde esta pregunta. ' if evidence == 'insufficient' else
             'La biblioteca responde solo en parte: NotebookLM dice que a sus fuentes les falta algo. ')
            + 'Dile al usuario qué responde el corpus (con marcadores) y qué no, sin completar con memoria ni búsqueda web, y '
            'ofrécele buscar artículos nuevos con las opciones de choices.')
    else:
        extra['next_action'] = ('La biblioteca del proyecto responde la pregunta. Responde solo con estas afirmaciones y sus '
                                'marcadores [EZ:<id>]; no hace falta buscar artículos nuevos.')
    emit(dict(state, path=str(folder), kind='ask', evidence=evidence,
              claims=[{'id': c['id'], 'text': c['text'], 'citation': claim_citation(c), 'marker': f'[EZ:{state["run_id"]}/{c["id"]}]',
                       **({'context': c['context']} if c.get('context') else {})}
                      for c in answer.get('claims', [])],
              uncited_statements=answer.get('uncited_statements', []), **extra), args.json)
    return code


# NotebookLM says so in an uncited sentence when its sources lack what was asked.
MISSING_PHRASES = ('no se menciona', 'no mencionan', 'no menciona', 'no contiene', 'no contienen', 'no se describe',
                   'no describen', 'no hay información', 'no proporciona', 'no proporcionan', 'no se encontr', 'no incluye',
                   'no incluyen', 'no aborda', 'no abordan', 'not mention', 'no information', 'not described', 'not provide',
                   'do not contain', 'does not contain', 'not discussed', 'not addressed')


def sufficiency(answer):
    """insufficient: no cited claim; partial: claims, but NotebookLM states its sources lack part of it; else sufficient."""
    if not answer.get('claims'):
        return 'insufficient'
    notes = ' '.join(n.get('text', '') for n in answer.get('uncited_statements', [])).casefold()
    return 'partial' if any(phrase in notes for phrase in MISSING_PHRASES) else 'sufficient'


def export_command(folder, args):
    """Read-only: write bibliography.bib or bibliography.ris next to the report."""
    from .deliver import bibliography, export_bibliography
    sources = read_json(folder / 'sources.json') if (folder / 'sources.json').exists() else []
    if args.all:
        chosen = [s for s in sources if s.get('notebook_status') == 'ready']
    else:
        answer = read_json(folder / 'answer.json') if (folder / 'answer.json').exists() else {}
        by_id = {s['source_id']: s for s in sources}
        chosen = [by_id.get(key, source) for key, (_, source, _) in sorted(bibliography(answer).items(), key=lambda i: i[1][0])
                  if source or key in by_id]
    if not chosen:
        raise ContractError('Todavía no hay fuentes citadas para exportar; usa --all para exportar el corpus.')
    path = folder / ('bibliography.' + ('ris' if args.format == 'ris' else 'bib'))
    path.write_text(export_bibliography(chosen, args.format), encoding='utf-8')
    emit({'kind': 'export', 'path': str(path), 'format': args.format, 'sources': len(chosen),
          'next_action': 'Importa ese archivo en Zotero, Mendeley o tu gestor de referencias.'}, args.json)
    return 0


def support_command(root, args):
    """What can be affirmed for a question and which studies stand behind each thing."""
    from .support import review
    project = run_project(run_folder(root, args.run)) if args.run and run_folder(root, args.run).is_dir() else args.project
    if project:
        from .adding import crossref
        from .library import completed, project_sources
        completed(root, project_sources(root, project), crossref, retry=False)
    if not args.run:
        if not args.project:
            raise ContractError('Di la corrida, o --project si son los PDFs de un proyecto.')
        value = review(root, args.project, say=args.say, verdicts=args.verdicts, reader=args.reader, show=args.show)
        emit(refresh_reports(root, value), args.json)
        return 0
    from .vault import valid_answer
    folder = run_folder(root, args.run)
    answer = valid_answer(folder)[0] if folder.is_dir() else None
    if not answer:
        # NotebookLM gives the panorama; the articles are read here. Without it there is still an answer.
        state = (Store(folder).state() if folder.is_dir() else None) or {}
        if run_busy(folder):
            raise ContractError(f'La investigación sigue en curso ({progress(folder, state)}). Espera con ez wait {folder.name} --seconds 570.')
        if state.get('phase') not in ARTICLES_IN:
            raise ContractError('Esa corrida todavía no terminó de reunir sus artículos. Sigue con ez continue.')
        value = review(folder.parent, run_project(folder), folder.name, None, args.say, args.verdicts, args.reader, args.show)
        value['question'] = read_json(folder / 'research-contract.json')['question']['original']
        value['without_notebooklm'] = 'Se responde con los artículos leídos por EZ; NotebookLM no intervino.'
        if args.reader:
            from .workspace import write_index
            write_index(root, run_project(folder))
        emit(refresh_reports(root, value), args.json)
        return 0
    with lock(folder):
        engine = Engine(folder)
        value = review(folder.parent, engine.project(), folder.name, answer, args.say, args.verdicts, args.reader, args.show)
        if (args.reader or args.say) and not rewrite_report(folder, engine, answer):
            value['reports_edited_by_hand'] = [str(folder / 'report.md')]
        value['report_link'] = (engine.state.get('workspace') or {}).get('report_link')
    emit(refresh_reports(root, value), args.json)
    return 0


def rewrite_report(folder, engine, answer):
    """False, and nothing written, when the person changed the report or its copy in the project."""
    copies = [folder / 'report.md', Path((engine.state.get('workspace') or {}).get('report') or folder / 'report.md')]
    if any(path.is_file() and sha256(path.read_bytes()).hexdigest() != engine.state.get('report_sha256') for path in copies):
        return False
    engine.write_report(answer)
    return True


def refresh_reports(root, value):
    """Write again the reports of other days that say something a new article changed, except the ones the person edited."""
    from .vault import valid_answer
    updated, edited = [], value.get('reports_edited_by_hand', [])
    for run in value.pop('affected_runs', []):
        folder = Path(root) / run
        answer = valid_answer(folder)[0] if folder.is_dir() else None
        if not answer:
            continue
        with lock(folder):
            engine = Engine(folder)
            written = rewrite_report(folder, engine, answer)
            (updated if written else edited).append((engine.state.get('workspace') or {}).get('report_link') or str(folder / 'report.md'))
    if updated:
        value['reports_updated'] = updated
    if edited:
        value['reports_edited_by_hand'] = edited
        value['next_action'] = 'EZ no tocó los de reports_edited_by_hand: dile a la persona que ahí quedó lo de antes. ' + value['next_action']
    return value


def project_draft(root, args):
    """The material of a project and its cited paragraph, without a run: also for the person's own PDFs."""
    if not args.project:
        raise ContractError('Di la corrida, o --project para escribir con lo que ya está afirmado en un proyecto.')
    from .answers import library
    from .paragraph import material
    sources = library(root, args.project)
    if args.check:
        return cited_paragraph(root, args.project, args, sources, args.project)
    value = material(root, args.project, sources, None)
    value['next_action'] += f' Compruébalo con ez draft --project {args.project} --check <archivo>.'
    emit(value, args.json)
    return 0


def cited_paragraph(root, project, args, sources, label, title=None):
    from .adding import crossref
    from .paragraph import compose
    value = compose(root, project, args.check.read_text(encoding='utf-8-sig'), sources, label, crossref, title, args.reader, args.verdicts, args.show)
    emit(value, args.json)
    return 0 if value['valid'] else 4


def paragraph_of_run(folder, args):
    """The cited paragraph of a research, or the material to write it from: its statements, with or without NotebookLM's answer."""
    from .answers import library
    from .paragraph import material
    from .support import of_run
    root, project = folder.parent, run_project(folder)
    sources = library(root, project)
    if args.check:
        return cited_paragraph(root, project, args, sources, folder.name, read_json(folder / 'research-contract.json')['question']['original'])
    value = material(root, project, sources, [row['id'] for row in of_run(root, project, folder.name)])
    value['next_action'] += f' Compruébalo con ez draft {folder.name} --check <archivo>.'
    emit(dict(value, **({'report_path': str(folder / 'report.md')} if (folder / 'report.md').is_file() else {})), args.json)
    return 0


def draft_command(folder, args):
    """Read-only: the verified claims to write from, or a check of a draft that cites them as [EZ:<id>]."""
    from .deliver import check_draft, fingerprint as claim_fingerprint
    from .presenter import claim_citation
    from .support import of_run
    state = Store(folder).state()
    if not state or state.get('answer', {}).get('status') not in ('complete', 'partial'):
        if run_busy(folder):
            # In the live test the agent wrote the paragraph anyway, from NotebookLM's web page, while EZ was still answering.
            raise ContractError(f'La investigación sigue en curso ({progress(folder, state or {})}). Espera con ez wait '
                                f'{folder.name} --seconds 570 y redacta cuando termine; no escribas el borrador por otra vía.')
        if state and of_run(folder.parent, run_project(folder), folder.name):
            return paragraph_of_run(folder, args)
        raise ContractError('Todavía no hay afirmaciones verificadas para redactar' + (f': empieza por ez support {folder.name}.' if state and state.get('phase') in ARTICLES_IN else '.'))
    answer = read_json(folder / 'answer.json')
    if answer.get('contract_hash') != state['contract_hash'] or answer.get('corpus_hash') != state.get('corpus_hash') \
            or answer.get('support_protocol') not in CURRENT_PROTOCOLS:
        raise ContractError('La respuesta guardada no corresponde a la versión vigente; usa ez continue.')
    from .vault import check_claim_pdfs
    for claim in answer.get('claims', []):
        check_claim_pdfs(claim, folder.parent)
    from .paragraph import MARK
    statements = of_run(folder.parent, run_project(folder), folder.name)
    if args.check and MARK.search(args.check.read_text(encoding='utf-8-sig')):
        return paragraph_of_run(folder, args)
    if args.check:
        project = read_json(folder / 'research-contract.json').get('context', {}).get('project') or 'general'

        def other_run(run_id):
            # Only researches of the same project, still valid for their corpus.
            from .vault import valid_answer
            try:
                other = contained(folder.parent, run_id)
                contract = read_json(other / 'research-contract.json')
            except (ContractError, OSError, ValueError):
                return None
            if (contract.get('context', {}).get('project') or 'general') != project:
                return None
            answer = valid_answer(other)[0]
            for claim in (answer or {}).get('claims', []):
                check_claim_pdfs(claim, folder.parent)
            return answer
        def pdf_page(sha12, page):
            # A literal passage of a verified PDF of the project, found by ez recall.
            from .library import project_sources
            from .vault import page_cache
            for source in project_sources(folder.parent, project):
                if source['content_sha256'].startswith(sha12):
                    return 1 <= page <= len(page_cache(folder.parent, source))
            return False
        # The direct delivery a verification replaced is where a marker already copied into a draft came from.
        earlier = folder / 'direct' / 'answer.json'
        previous = {c['id']: c.get('fingerprint') or claim_fingerprint(c)
                    for c in read_json(earlier).get('claims', [])} if earlier.is_file() else None
        from .local_pdf import load_claims, validate_claim, LIMITATION
        local = None
        def local_claim(cid):
            nonlocal local
            if local is None:
                local = load_claims(folder.parent, project)
            return validate_claim(folder.parent, project, local[cid]) if cid in local else None
        result = check_draft(answer, Path(args.check).read_text(encoding='utf-8-sig'), other_run, pdf_page, previous,
                             local_claim=local_claim)
        if any(cid.startswith('local-') for cid in result['claims_used']):
            result['must_tell'] = LIMITATION
        emit(result, args.json)
        return 0 if result['valid'] else 4
    # Three withheld claims of a run were never named to the person, because the obligation to name them
    # appeared only at the moment of the verification and never came back (2026-12-13).
    from .deliver import verification_summary
    direct = folder / 'direct' / 'answer.json'
    summary = verification_summary(answer, len(read_json(direct).get('claims', [])) if direct.is_file() else None)
    if statements:
        # What was read against every article is the material; NotebookLM's sentences stay in the report.
        return paragraph_of_run(folder, args)
    emit({'kind': 'draft_material', 'report_path': str(folder / 'report.md'),
          **({'verification': summary} if summary['withheld'] or summary['not_audited'] else {}),
          'claims': [{'id': c['id'], 'marker': f'[EZ:{c["id"]}]', 'citation': claim_citation(c), 'text': c['text'],
                      **({'context': c['context']} if c.get('context') else {}),
                      'scope_ids': c['scope_ids']} for c in answer['claims']],
          **({'unverified': ('Estas afirmaciones son la entrega directa: no pasaron la verificación de respaldo. Antes '
                               'de redactar para una tesis o un artículo, corre ez support ' + folder.name + '.')}
             if answer.get('delivery') == 'direct' else {}),
          'next_action': ((summary['must_tell'] + ' ') if summary['withheld'] or summary['not_audited'] else '')
                         + 'Redacta solo con estas afirmaciones; cita cada una con su autor y año (citation) seguido de su '
                           'marcador, y comprueba el borrador con ez draft <corrida> --check <archivo>.'}, args.json)
    return 0


# Commands that can run for minutes. They run in a worker detached from the agent's terminal: in the live test of
# 2026-10-12 the agent's tool ended ez continue with its turn, after the first of five questions, and the run sat
# eleven hours as «running».
BACKGROUND_COMMANDS = ('continue', 'screen', 'ask')
FOREGROUND_SECONDS = 25


def spawn_worker(root, argv):
    """Start `ez <argv>` as its own process, outside the caller's console and job, with its output in a log file."""
    import os
    import subprocess
    import time
    logs = root.parent / 'workers'
    logs.mkdir(parents=True, exist_ok=True)
    log = logs / f'{time.strftime("%Y%m%dT%H%M%S")}-{os.getpid()}-{uuid4().hex[:6]}.log'
    env = dict(os.environ, EZRESEARCH_WORKER='1', PYTHONIOENCODING='utf-8')
    command = [sys.executable, '-m', 'ez.cli', *argv, '--root', str(root)]
    with log.open('wb') as output:
        options = dict(stdin=subprocess.DEVNULL, stdout=output, stderr=subprocess.STDOUT, env=env, close_fds=True)
        if os.name == 'nt':
            flags = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
            try:
                # Leaving the agent's job object, when it allows it, is what keeps the worker alive after the agent's call.
                process = subprocess.Popen(command, creationflags=flags | subprocess.CREATE_BREAKAWAY_FROM_JOB, **options)
            except OSError:
                process = subprocess.Popen(command, creationflags=flags, **options)
        else:
            process = subprocess.Popen(command, start_new_session=True, **options)
    return process, log


def in_background(root, argv, args):
    """Run a long command in a worker; answer as the command would if it ends soon, else say it keeps running.

    Answering «sigue corriendo» costs the caller a second call, and 20 of the 34 `ez continue` of a measured run
    came back that way: 10,39 M of context resent for nothing (2026-12-24). With `--seconds` the call waits here
    instead, so a stage costs one call. The worker is detached, so a caller whose own timeout is shorter loses
    only its wait, never the stage.
    """
    import time
    process, log = spawn_worker(root, argv)
    wait_seconds = getattr(args, 'seconds', None)
    deadline = time.monotonic() + (FOREGROUND_SECONDS if wait_seconds is None else max(wait_seconds, 0))
    while process.poll() is None and time.monotonic() < deadline:
        time.sleep(0.2)
    if process.poll() is not None:
        print(log.read_text(encoding='utf-8', errors='replace'), end='')
        return process.returncode
    target = f'--project {args.project}' if args.command == 'ask' else Path(args.run).name
    emit({'kind': 'background', 'command': args.command, 'running': True, 'pid': process.pid, 'log': str(log),
          'next_action': f'EZ sigue trabajando en un proceso propio, que no depende de esta terminal. Espera con ez wait {target} '
                         '--seconds 570, o 290 si tu herramienta no espera más de 300 s, y en la próxima llamada a este mismo '
                         'comando pásale --seconds con esa misma espera, para que la etapa te cueste una llamada y no dos, '
                         'porque cada comprobación '
                         'reenvía tu contexto entero y es lo que más cuesta de una corrida; no cierres tu turno, no relances el '
                         'comando y no consultes NotebookLM por otra vía. Si tu herramienta lanza subagentes, delegá esta espera '
                         'a uno barato que solo repita ese ez wait y te devuelva su phase, signals y next_action tal cual, sin '
                         'leer el informe ni ninguna afirmación. Avísale a la persona solo cuando cambie de etapa.'},
         getattr(args, 'json', False), reminder=False)
    return 0


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, 'reconfigure'):
            stream.reconfigure(encoding='utf-8')
    parser = argparse.ArgumentParser(prog='ez', description='EZ: investigación trazable con el agente anfitrión y NotebookLM.')
    parser.add_argument('--version', action='version', version='EZ ' + __version__)
    parser.add_argument('--guide', action='store_true', help='Leer la guía de primer uso, sin conexión ni cambios.')
    parser.add_argument('--root', type=Path, default=None, help='Carpeta de corridas (o EZRESEARCH_RUNS_ROOT).')
    parser.add_argument('--json', action='store_true', help='Salida estructurada.')
    parser.add_argument('--full', action='store_true', help='Con --json, todos los detalles (exclusiones, pasajes, recibos).')
    sub = parser.add_subparsers(dest='command')
    p = sub.add_parser('setup', help='Preparar el entorno y comprobar el acceso.'); p.add_argument('--check', action='store_true'); p.add_argument('--install-notebooklm', action='store_true')
    p.add_argument('--login', action='store_true', help='Abrir el acceso a NotebookLM con tu cuenta de Google.')
    p.add_argument('--unpaywall-email', help='Correo de contacto que Unpaywall exige para consultar acceso abierto.')
    p.add_argument('--projects-dir', help='Carpeta visible donde guardar los proyectos (informes, bandeja, notas).')
    p = sub.add_parser('context', help='Guardar preferencias y consultar investigaciones anteriores.'); p.add_argument('--project', default='general'); p.add_argument('--set', nargs=2, action='append', metavar=('FIELD', 'VALUE'))
    p = sub.add_parser('research', help='Iniciar una investigación con una pregunta.'); p.add_argument('question'); p.add_argument('--project', default='general'); p.add_argument('--plan-only', action='store_true'); p.add_argument('--contract', type=Path); p.add_argument('--reuse'); p.add_argument('--require-complete', action='store_true')
    p.add_argument('--update', metavar='CORRIDA', help='Actualizar una investigación anterior: reutiliza sus PDFs verificados, su plan y sus decisiones.')
    p = sub.add_parser('continue', help='Retomar una investigación guardada.'); p.add_argument('run'); p.add_argument('--contract', type=Path); p.add_argument('--accept-policy-change', action='store_true'); p.add_argument('--review', type=Path); p.add_argument('--require-complete', action='store_true')
    p.add_argument('--screening', type=Path, help='Decisiones del anfitrión sobre los candidatos de screening-request.json.')
    p.add_argument('--check', action='store_true', help='Validar la propuesta o la revisión sin modificar la corrida ni consultar servicios.')
    p.add_argument('--skip-missing', action='store_true', help='Seguir sin los PDFs que no se pudieron descargar.')
    p.add_argument('--accept-chat-reset', action='store_true',
                   help='La persona autoriza borrar la conversación del chat del notebook, que cada pregunta de '
                        'EZ reinicia sin vuelta atrás. Las fuentes no se tocan.')
    p.add_argument('--seconds', type=int, default=None, metavar='SEGUNDOS',
                   help='Esperar hasta tantos segundos a que la etapa termine antes de responder, en vez de '
                        'responder «sigue corriendo» y obligar a un ez wait (570 si tu herramienta lo permite).')
    p.add_argument('--verify', nargs='?', const='', metavar='IDS', help='Verificar afirmaciones de la entrega directa: '
                   'sin IDS, las 10 respaldadas por más fuentes, que es una selección parcial; o IDs de '
                   'afirmación o de pregunta del plan (qa2), separados por comas.')
    p = sub.add_parser('plan', help='Armar el plan de una corrida con preguntas QA y búsquedas, sin escribir JSON.'); p.add_argument('run')
    p.add_argument('--qa', action='append', metavar='PREGUNTA', help='Pregunta que hay que responder, una por subpregunta (repetible).')
    p.add_argument('--query', action='append', metavar='PROVEEDOR:TEXTO', help='Búsqueda, p. ej. pubmed:"seed germination temperature" (repetible).')
    p.add_argument('--delivery', choices=['direct', 'articles', 'verified'], help='articles: responder leyendo los artículos, para quien no usa NotebookLM.'); p.add_argument('--stop-rule')
    p.add_argument('--reuse-only', action='store_true', help='Responder solo con los PDFs ya verificados, sin buscar.')
    p.add_argument('--max-results', type=int, default=25, choices=range(1, 101), metavar='1-100',
                   help='Resultados por búsqueda y proveedor (25 por defecto).')
    p.add_argument('--no-citations', action='store_true', help='No ampliar con los artículos que citan a los incluidos o que ellos citan.')
    p.add_argument('--accept-policy-change', action='store_true')
    p = sub.add_parser('screen', help='Decidir los candidatos del cribado sin escribir JSON.'); p.add_argument('run')
    p.add_argument('--include', action='append', metavar='"IDS: RAZÓN"'); p.add_argument('--exclude', action='append', metavar='"IDS: RAZÓN"')
    p.add_argument('--uncertain', action='append', metavar='"IDS: RAZÓN"'); p.add_argument('--exclude-rest', metavar='RAZÓN')
    p.add_argument('--key', action='append', metavar='IDS', help='Incluidos centrales para responder, separados por comas.')
    p.add_argument('--check', action='store_true', help='Validar sin modificar la corrida.')
    p.add_argument('--seconds', type=int, default=None, metavar='SEGUNDOS',
                   help='Esperar hasta tantos segundos a que el cribado termine antes de responder.')
    p = sub.add_parser('status', help='Ver el avance y el siguiente paso.'); p.add_argument('run'); p.add_argument('--answer', action='store_true')
    p.add_argument('--claim', help='Con --answer, una afirmación entregable con todas sus referencias y verificación.')
    p = sub.add_parser('wait', help='Esperar a que la corrida se pause o termine (hasta --seconds).'); p.add_argument('run', nargs='?')
    p.add_argument('--project', default='general'); p.add_argument('--seconds', type=int, default=25)
    p = sub.add_parser('draft', help='El párrafo citado: de qué escribirlo y, con --check, comprobarlo y ponerle sus citas y referencias.'); p.add_argument('run', nargs='?'); p.add_argument('--check', type=Path, metavar='BORRADOR')
    p.add_argument('--project', help='En vez de una corrida: lo que ya está afirmado en un proyecto.')
    p.add_argument('--reader', metavar='QUIÉN', help='Con --check: quién comparó cada oración con sus estudios; registra lo que escribió.')
    p.add_argument('--verdicts', metavar='ARCHIVO', help='Lo que escribió ese lector, si no está donde EZ le dijo.')
    p.add_argument('--show', action='store_true', help='Devolver lo que hay que comparar en la respuesta en vez de en un archivo.')
    p = sub.add_parser('support', help='Qué se puede afirmar y qué estudio lo respalda: quién lo halló, quién lo toma de otro y quién halló lo contrario.')
    p.add_argument('run', nargs='?'); p.add_argument('--project', help='En vez de una corrida: los PDFs de un proyecto.')
    p.add_argument('--say', metavar='ARCHIVO', help='Lo que se puede afirmar, una por línea: <afirmación> | <búsqueda>; <otra> | <ids de la entrega>.')
    p.add_argument('--reader', metavar='QUIÉN', help='Quién leyó, por ejemplo «subagente Haiku»: registra lo que escribieron los lectores.')
    p.add_argument('--verdicts', action='append', metavar='ARCHIVO', help='Lo que escribió un lector, si no está donde EZ le dijo (repetible).')
    p.add_argument('--show', action='store_true', help='Devolver la lectura en la respuesta en vez de en un archivo.')
    p = sub.add_parser('ask', help='Pregunta de seguimiento respondida solo con los PDFs ya verificados del proyecto.')
    p.add_argument('question'); p.add_argument('--project', default='general')
    p.add_argument('--notebook', action='store_true', help='Preguntar a NotebookLM sin consultar antes la base local.')
    p.add_argument('--seconds', type=int, default=None, metavar='SEGUNDOS',
                   help='Esperar hasta tantos segundos a que la respuesta llegue antes de responder.')
    p = sub.add_parser('pdf', help='Leer páginas de un único PDF existente del proyecto, sin NotebookLM.')
    p.add_argument('question'); p.add_argument('--project', required=True); p.add_argument('--source')
    p.add_argument('--pages'); p.add_argument('--offset', type=int, default=0); p.add_argument('--max-chars', type=int, default=8000)
    p.add_argument('--terms', help='La pregunta en el idioma del artículo, separada por comas.')
    p = sub.add_parser('pdf-claim', help='Conservar propuesta del lector con pasaje localizado, sin dictamen semántico.')
    p.add_argument('text'); p.add_argument('--project', required=True); p.add_argument('--source', required=True)
    p.add_argument('--question', required=True); p.add_argument('--page', type=int, required=True); p.add_argument('--quote', required=True)
    p = sub.add_parser('pdf-claims', help='Recuperar propuestas locales o comprobar sus marcadores sin respuesta NotebookLM.')
    p.add_argument('--project', required=True); p.add_argument('--claim')
    group = p.add_mutually_exclusive_group(); group.add_argument('--check', type=Path); group.add_argument('--check-text')
    p = sub.add_parser('knowledge', help='Mapa de lo que la base local del proyecto ya sabe y dónde tiene huecos.')
    p.add_argument('--project', required=True); p.add_argument('--limit', type=int, default=20)
    p = sub.add_parser('curate', help='Plan de extracción por fuente: qué se le preguntaría a NotebookLM, sin preguntarlo.')
    p.add_argument('--project', required=True); p.add_argument('--source'); p.add_argument('--plan', action='store_true')
    p.add_argument('--run', action='store_true', help='Extraer UNA fuente preguntándole a NotebookLM (un minuto por pregunta).')
    p.add_argument('--limit', type=int, help='Hacer solo las primeras preguntas del plan.')
    p.add_argument('--thin', type=int, metavar='N', help='Planear también las fuentes con N afirmaciones o menos.')
    p = sub.add_parser('add', help='Agregar a un proyecto todos los PDFs de una carpeta, sin NotebookLM.')
    p.add_argument('path', type=Path, nargs='?', help='Carpeta (con sus subcarpetas) o un PDF.'); p.add_argument('--project', required=True)
    p.add_argument('--paper', metavar='CUÁL', help='En vez de un archivo, un estudio que nombró la persona: autores y título, o su DOI. EZ busca su copia abierta.')
    p.add_argument('--separate', action='store_true', help='Cargarlos aunque ya estén en otro proyecto.')
    p.add_argument('--doi', help='La ficha de ese PDF, cuando la persona confirmó cuál es.')
    p = sub.add_parser('find', help='Buscar en los artículos del proyecto los pasajes que podrían responder una pregunta.')
    p.add_argument('question'); p.add_argument('--project', required=True)
    p.add_argument('--terms', action='append', metavar='FORMULACIÓN', help='La pregunta con las palabras y el idioma de los artículos (repetible).')
    p.add_argument('--again', action='store_true', help='Buscar de nuevo una pregunta ya respondida.')
    p.add_argument('--new', action='store_true', help='Ninguna de las preguntas ya respondidas es esta misma.')
    p.add_argument('--from', type=int, default=0, dest='start', metavar='N', help='Seguir la lista de artículos desde el número N (lo da next_batch).')
    p = sub.add_parser('answer', help='Registrar la respuesta a una pregunta ya buscada: EZ comprueba cada frase en su página.')
    p.add_argument('question'); p.add_argument('--project', required=True); p.add_argument('--text')
    p.add_argument('--quote', action='append', metavar='"MARCADOR: FRASE"', help='"<id>-p<página>: <frase exacta>", con el id de ez find (repetible).')
    p.add_argument('--set-aside', action='append', metavar='"MOTIVO: ID, ID"', help='Artículos que coinciden y no responden, con el motivo (repetible; también solo, sin --text).')
    p.add_argument('--file', metavar='ARCHIVO', help='La respuesta escrita en un archivo JSON, cada afirmación junto a sus frases, en lugar de --text y --quote.')
    p.add_argument('--missing', help='Lo que los artículos no dicen.'); p.add_argument('--not-found', action='store_true')
    p.add_argument('--search', action='append', metavar='BÚSQUEDA', help='Búsqueda para conseguir lo que falta, al menos una en inglés (repetible).')
    p = sub.add_parser('check', help='Comparar lo escrito en cada respuesta con las frases que cita, para una segunda lectura.')
    p.add_argument('--project', required=True)
    p.add_argument('--verdict', action='append', metavar='"ID: fiel"', help='Lo que halló el lector: "<id>: fiel" o "<id>: no: <motivo>" (repetible).')
    p.add_argument('--verdicts', metavar='ARCHIVO', help='El archivo donde el lector escribió una línea por afirmación.')
    p.add_argument('--reader', metavar='QUIÉN', help='Quién leyó; la página lo muestra.')
    p.add_argument('--show', action='store_true', help='Devolver lo que hay que leer en la respuesta, además de en el archivo.')
    p = sub.add_parser('recall', help='Recuperar afirmaciones entregadas y pasajes; la coincidencia no prueba suficiencia.')
    p.add_argument('question', nargs='+', help='Pregunta completa; no se consume una palabra como proyecto.'); p.add_argument('--project', help='Proyecto explícito; se elige automáticamente sólo si hay uno.')
    p.add_argument('--limit', type=int, default=8, help='Afirmaciones a devolver (8 por defecto).')
    p = sub.add_parser('projects', help='Ver los proyectos y cuál se relaciona con una pregunta.')
    p.add_argument('--suggest', metavar='PREGUNTA', help='Ordenar los proyectos según su relación con esta pregunta.')
    p = sub.add_parser('export', help='Exportar la bibliografía a BibTeX o RIS.'); p.add_argument('run')
    p.add_argument('--format', choices=['bibtex', 'ris'], default='bibtex'); p.add_argument('--all', action='store_true', help='Todo el corpus, no solo lo citado.')
    p = sub.add_parser('verify', help='Revisar en persona afirmaciones entregadas.'); p.add_argument('run'); p.add_argument('--claim'); p.add_argument('--judgement', choices=['supported', 'partial', 'unsupported']); p.add_argument('--note')
    p = sub.add_parser('doctor', help='Diagnosticar problemas de una investigación.'); p.add_argument('run'); p.add_argument('--migration-preview', action='store_true'); p.add_argument('--migrate', metavar='PREVIEW_HASH'); p.add_argument('--remote', action='store_true'); p.add_argument('--metrics', action='store_true')
    p = sub.add_parser('rescue', help='Ver documentos pendientes o incorporar un PDF.'); p.add_argument('run'); p.add_argument('--import', dest='import_pdf'); p.add_argument('--import-folder'); p.add_argument('--source'); p.add_argument('--confirm-identity', action='store_true'); p.add_argument('--retry', action='store_true')
    p.add_argument('--origin'); p.add_argument('--origin-provider', choices=['repository', 'institution', 'publisher', 'user_import']); p.add_argument('--license'); p.add_argument('--source-version')
    p.add_argument('--reviewer', choices=['user', 'host_agent'], default='user')
    for command_parser in sub.choices.values():
        command_parser.add_argument('--json', action='store_true', default=argparse.SUPPRESS)
        command_parser.add_argument('--full', action='store_true', default=argparse.SUPPRESS)
        command_parser.add_argument('--root', type=Path, default=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    global FULL
    FULL = getattr(args, 'full', False)
    load_environment()
    root = (args.root or data_root()).expanduser().resolve()
    load_user_config(root)
    import os
    if args.command == 'ask' and not args.notebook and not os.environ.get('EZRESEARCH_WORKER'):
        # Before the background job and its minute: the base of the project itself, in seconds.
        answered = ask_locally(root, args)
        if answered is not None:
            return answered
    if args.command in BACKGROUND_COMMANDS and not os.environ.get('EZRESEARCH_WORKER') \
            and not os.environ.get('EZRESEARCH_FOREGROUND') and not getattr(args, 'check', False):
        return in_background(root, list(sys.argv[1:] if argv is None else argv), args)
    try:
        if args.command == 'status' and args.claim is not None and not args.answer:
            raise ContractError('--claim requiere --answer: usa ez status <corrida> --answer --claim <id> --json.')
        guide = runtime_root() / 'docs/ez-user-guide.md'
        if args.guide:
            emit({'kind': 'user_guide', 'path': str(guide), 'text': guide.read_text(encoding='utf-8-sig')}, args.json)
            return 0
        if not args.command:
            emit(welcome(root, guide), args.json)
            return 0
        if args.command == 'setup' and args.login:
            from .setup import start_login
            emit(start_login(), args.json)
            return 0
        if args.command == 'setup':
            emit(prepare(root, args.check, args.install_notebooklm, args.unpaywall_email, args.projects_dir), args.json)
            return 0
        if args.command == 'projects':
            from .workspace import projects
            rows = projects(root, args.suggest)
            related = [r for r in rows if r.get('relatedness', 0) >= 0.3]
            if not args.suggest:
                hint = 'Proyectos guardados.' if rows else 'Todavía no hay proyectos; la primera pregunta crea uno.'
                if any(row.get('answered_statements') for row in rows):
                    hint += ' Los que traen answered_statements ya tienen afirmaciones cotejadas con sus estudios: ante una pregunta de eso, ez support ' \
                            '--project <proyecto>; para un párrafo citado, ez draft --project <proyecto>.'
            elif related:
                top = related[0]
                hint = (f'La pregunta parece parte del proyecto «{top["project"]}» ({top["researches"]} investigaciones, '
                        f'{top["library_pdfs"]} PDFs verificados). Pregúntale al usuario si la suma ahí, reutilizando su '
                        'notebook y sus PDFs, o si prefiere un proyecto nuevo.')
            else:
                hint = 'Ningún proyecto existente se parece a esta pregunta. Propón un proyecto nuevo con un nombre corto.'
            emit({'kind': 'projects', 'projects': rows, 'next_action': hint}, args.json)
            return 0
        if args.command == 'context':
            path = context_path(root, args.project)
            context = read_json(path) if path.exists() else {'schema_version': '2.0', 'project': args.project, 'language': 'es', 'revision': 0}
            if args.set:
                allowed = {'language', 'discipline', 'goal', 'preferences', 'inclusions', 'exclusions', 'date_range', 'budget'}
                if any(k not in allowed for k, _ in args.set):
                    raise ContractError('Campo de contexto no reconocido.')
                with lock(path.parent):
                    if path.exists():
                        context = read_json(path)
                        atomic_json(path.parent / 'history' / args.project / f'{context["revision"]}.json', context)
                    context.update(dict(args.set)); context['revision'] += 1
                    atomic_json(path, context)
            from .context import history
            from .workspace import ensure
            emit(dict(context, research_history=history(root, args.project), workspace=ensure(root, args.project)), args.json)
            return 0
        if args.command == 'ask':
            return ask_command(root, args)
        if args.command in ('pdf', 'pdf-claim', 'pdf-claims'):
            from . import local_pdf
            if args.command == 'pdf':
                result = local_pdf.read(root, args.project, args.question, args.source, args.pages, args.offset,
                                        args.max_chars, (getattr(args, 'terms', None) or '').split(','))
            elif args.command == 'pdf-claim':
                result = local_pdf.register(root, args.project, args.source, args.question, args.text, args.page, args.quote)
            else:
                if args.claim and (args.check or args.check_text is not None):
                    raise ContractError('--claim y --check/--check-text son operaciones separadas.')
                text = args.check.read_text(encoding='utf-8-sig') if args.check else args.check_text
                result = local_pdf.proposals(root, args.project, args.claim, text)
            emit(result, args.json)
            return 4 if result.get('valid') is False else 0
        if args.command == 'add':
            from .adding import add, named
            if bool(args.path) == bool(args.paper):
                raise ContractError('Da la carpeta o el PDF, o --paper con el estudio que nombró la persona.')
            if args.paper:
                emit(named(root, args.project, args.paper), args.json)
                return 0
            emit(add(root, args.project, args.path, separate=args.separate, doi=args.doi), args.json, reminder=OWN_REMINDER)
            return 0
        if args.command == 'check':
            from .answers import check
            emit(check(root, args.project, args.verdict, args.reader, args.verdicts, args.show), args.json, reminder=OWN_REMINDER)
            return 0
        if args.command in ('find', 'answer'):
            from . import answers
            if args.command == 'find':
                emit(answers.find(root, args.project, args.question, args.terms, args.again, args.start, args.new), args.json, reminder=OWN_REMINDER)
                return 0
            text, quotes, aside, missing, search, absent = args.text, args.quote or [], args.set_aside or [], args.missing, args.search, args.not_found
            if args.file:
                if text or quotes:
                    raise ContractError('La respuesta va en --file o en --text y --quote, no en los dos.')
                text, quotes, more, held, wanted, none = answers.from_file(args.file)
                aside, missing, search, absent = [*aside, *more], missing or held, search or wanted, absent or none
            emit(answers.answer(root, args.project, args.question, text, quotes, missing, search, absent, aside), args.json, reminder=OWN_REMINDER)
            return 0
        if args.command == 'curate':
            from .knowledge import extract, extraction_plan
            if args.plan == args.run:
                raise ContractError('Elige una: --plan arma las preguntas sin preguntar nada, --run extrae una sola '
                                    'fuente preguntándole a NotebookLM, y eso necesita el visto bueno de la persona.')
            if args.run:
                emit(extract(root, args.project, args.source, args.limit), args.json)
                return 0
            emit(extraction_plan(root, args.project, args.source, args.thin), args.json)
            return 0
        if args.command == 'knowledge':
            from .knowledge import survey
            emit(survey(root, args.project, args.limit), args.json)
            return 0
        if args.command == 'draft' and not args.run:
            return project_draft(root, args)
        if args.command == 'support':
            return support_command(root, args)
        if args.command == 'recall':
            return recall_command(root, args)
        if args.command == 'wait':
            return wait_command(root, args)
        if args.command == 'research':
            cpath = context_path(root, args.project)
            context = read_json(cpath) if cpath.exists() else {'language': 'es', 'project': args.project}
            proposal = read_json(args.contract) if args.contract else None
            previous = None
            if args.update:
                if args.contract or args.reuse:
                    raise ContractError('--update ya reutiliza el plan y las fuentes; no lo combines con --contract ni --reuse.')
                previous = Path(args.update).resolve() if Path(args.update).is_dir() else contained(root, args.update)
                proposal = update_proposal(previous, args.question, context)
            if proposal and proposal['question']['original'] != args.question:
                raise ContractError('La pregunta del contrato debe coincidir con la solicitada.')
            folder, state = create_run(root, args.question, context, proposal)
            if args.require_complete:
                with lock(folder):
                    state['require_complete'] = True
                    state = Store(folder).update(state)
            if args.reuse or previous:
                from .context import reuse_sources
                origin = previous or (Path(args.reuse).resolve() if Path(args.reuse).is_dir() else contained(root, args.reuse))
                reuse_sources(origin, folder)
                state = Store(folder).state()
            if previous:
                with lock(folder):
                    store = Store(folder); state = store.state()
                    old_state = Store(previous).state()
                    state['previous_run'] = {'run_id': old_state['run_id'], 'path': str(previous)}
                    documents = {}
                    if (previous / 'answer.json').exists():
                        documents['previous-answer.json'] = read_json(previous / 'answer.json')
                    state = store.commit(state, documents)
                emit(dict(state, path=str(folder), next_action='Actualización creada con el plan y las fuentes verificadas de '
                          + old_state['run_id'] + '. Ajusta el plan con ez continue --contract si hace falta, o continúa.'), args.json)
                return 0
            if args.plan_only or not proposal:
                from .support import related
                settled = [{k: row[k] for k in ('id', 'text', 'state')} for row in related(root, args.project, args.question)]
                emit(dict(state, path=str(folder), **({'affirmed_before': settled, 'next_action': (
                    'Este proyecto ya tiene afirmaciones con sus estudios que tocan esta pregunta (affirmed_before). Míralas antes de planificar: si la '
                    f'responden, trae sus estudios con ez recall "<pregunta>" --project {args.project} y pregúntale a la persona si le alcanza o quiere buscar '
                    'artículos nuevos, que se compararán con ellas. ' + (state.get('next_action') or ''))} if settled else {})), args.json)
                return 0 if args.plan_only else 2
        else:
            folder = run_folder(root, args.run)
            if not folder.is_dir():
                raise ContractError('No se encontró la corrida. Usa su identificador o ruta.')
            if not (folder / 'research-contract.json').exists():
                if args.command == 'status' and args.claim is not None:
                    raise ContractError('No hay una respuesta canónica con contrato para seleccionar una afirmación. '
                                        'Consulta ez doctor para revisar el formato de la corrida.')
                if args.command == 'doctor' and args.migrate:
                    emit(migrate(folder, root, args.migrate), args.json)
                else:
                    emit(preview(folder) if args.command == 'doctor' and args.migration_preview else inspect_run(folder), args.json)
                return 0 if args.command in ('status', 'doctor') else 2
        if args.command == 'draft':
            return draft_command(folder, args)
        if args.command == 'verify':
            return verify_command(folder, args)
        if args.command == 'export':
            return export_command(folder, args)
        if args.command == 'plan':
            with lock(folder):
                emit(plan_command(folder, args), args.json)
            return 0
        if args.command == 'screen':
            with lock(folder):
                args.screening = screen_document(folder, args)
            args.contract = args.review = args.verify = None
            args.command, args.skip_missing, args.require_complete, args.accept_policy_change = 'continue', False, False, False
        if args.command in ('status', 'doctor'):
            if args.command == 'status' and not args.answer:
                state = Store(folder).state()
                validate(state, 'run-state')
                if state.get('answer', {}).get('status') in ('complete', 'partial'):
                    answer_path = folder / 'answer.json'
                    report = read_json(answer_path) if answer_path.exists() else {}
                    if report.get('support_protocol') not in CURRENT_PROTOCOLS:
                        emit(dict(pending_passage_review(state), snapshot_only=True), args.json)
                        return 2
                if stopped(folder, state):
                    emit(dict(state, snapshot_only=True, stopped=True, next_action=stopped_action(folder, state)), args.json)
                    return 0
                emit(dict(state, snapshot_only=True, **answered_here(folder, state)), args.json)
                return 0
            if args.command == 'status' and run_busy(folder):
                # status --answer took the run's lock and failed with «escritor activo» while EZ was answering (2026-10-12).
                state = Store(folder).state() or {}
                emit(dict(state, snapshot_only=True, running=True,
                          next_action=f'EZ sigue trabajando ({progress(folder, state)}). Espera con ez wait {folder.name} '
                                      '--seconds 570; la respuesta aparece cuando termine. No consultes NotebookLM por otra vía.'),
                     args.json)
                return 0
            with lock(folder):
                if args.command == 'doctor':
                    if args.metrics:
                        from .metrics import collect
                        emit(collect(folder), args.json)
                        return 0
                    diagnosis = diagnose(folder, args.remote)
                    emit(diagnosis, args.json)
                    return 0 if diagnosis['healthy'] else 4
                store = Store(folder)
                pending = store.recover()
                state = store.state()
                if not state:
                    raise ContractError('La corrida no tiene un journal válido.')
                if pending:
                    emit(dict(state, next_action='Hay una escritura interrumpida; ez continue recuperará la transacción confirmada.', pending_projections=pending), args.json)
                    return 2
                if digest(read_json(folder / 'research-contract.json')) != state['contract_hash']:
                    raise ContractError('El contrato difiere del registro canónico.')
                if args.command == 'status' and args.answer and state.get('answer', {}).get('status') in ('complete', 'partial'):
                    diagnosis = diagnose(folder)
                    if not diagnosis['healthy']:
                        emit(diagnosis, args.json)
                        return 4
                    report = read_json(folder / 'answer.json')
                    if report['contract_hash'] != state['contract_hash'] or report['corpus_hash'] != state['corpus_hash']:
                        raise ContractError('La respuesta guardada pertenece a otra versión.')
                    if report.get('support_protocol') not in CURRENT_PROTOCOLS:
                        emit(pending_passage_review(state), args.json)
                        return 2
                    extra = {'report_path': str(folder / 'report.md')} if (folder / 'report.md').exists() else {}
                    # The obligation to name the withheld ones used to appear once, at the verification, and a later
                    # reading of the answer said nothing about them (2026-12-13).
                    direct = folder / 'direct' / 'answer.json'
                    shown = answer_view(report, len(read_json(direct).get('claims', [])) if direct.is_file() else None,
                                        args.claim)
                    shown = with_support(folder, shown)
                    emit(dict(shown, **extra, **({'workspace': state['workspace']} if state.get('workspace') else {})),
                         args.json, complete_claims=args.claim is not None, claim_access=True)
                else:
                    if args.claim is not None:
                        raise ContractError('No hay una respuesta entregable para seleccionar una afirmación.')
                    emit(state, args.json)
                return 0
        with lock(folder):
            Store(folder).recover(repair=True)
            if args.command == 'continue' and args.skip_missing:
                store = Store(folder); state = store.state()
                # Acknowledges the pause in force: the key-work request before downloads, PDFs whose identity could not be
                # confirmed, or the missing-PDF list after downloads.
                signals = state.get('legacy_signals', [])
                if 'NEEDS_KEY_PDFS' in signals and not state.get('key_pdfs_acknowledged'):
                    flag, kind = 'key_pdfs_acknowledged', 'continue_without_key_pdfs'
                elif 'NEEDS_IDENTITY_CONFIRMATION' in signals and not state.get('identities_acknowledged'):
                    flag, kind = 'identities_acknowledged', 'continue_without_unconfirmed_pdfs'
                else:
                    flag, kind = 'missing_pdfs_acknowledged', 'continue_without_missing_pdfs'
                store.append('decision', {'kind': kind, 'actor': 'user'})
                state[flag] = True
                store.update(state)
            if args.command == 'continue' and getattr(args, 'accept_chat_reset', False):
                # The person was asked because the notebook's chat held turns EZ did not write; the journal keeps
                # who allowed deleting them.
                store = Store(folder); state = store.state()
                store.append('decision', {'kind': 'chat_reset_allowed', 'actor': 'user'})
                state['chat_reset_allowed'] = True
                store.update(state)
            if args.command == 'continue' and args.require_complete:
                state = Store(folder).state()
                state['require_complete'] = True
                Store(folder).update(state)
            if args.command == 'rescue':
                emit(rescue(folder, args), args.json)
                return 0
            if args.command == 'continue' and args.check:
                emit(check_proposal(folder, args), args.json)
                return 0
            if args.command == 'continue' and args.contract:
                import_contract(folder, args.contract, args.accept_policy_change)
            if read_json(folder / 'research-contract.json')['plan']['status'] == 'needs_host_plan':
                state = Store(folder).state()
                emit(dict(state, legacy_signals=['NEEDS_PLAN'], next_action='El agente anfitrión debe completar e importar el plan antes de consultar servicios.'), args.json)
                return 2
            engine = Engine(folder)
            review = read_json(args.review) if args.command == 'continue' and args.review else None
            if args.command == 'continue' and args.verify is not None:
                review = engine.review_from_direct([x.strip() for x in args.verify.split(',') if x.strip()] or None)
            screening = read_json(args.screening) if args.command == 'continue' and args.screening else None
            result = engine.execute(review, screening)
            emit(engine.state, args.json)
            return result
    except (ContractError, ValueError, OSError, KeyError) as exc:
        emit({'error': type(exc).__name__, 'next_action': str(exc), 'answer': {'status': 'unavailable'}}, args.json,
             reminder=OWN_REMINDER if args.command in ('add', 'find', 'answer', 'check') else True)
        return 4 if isinstance(exc, ContractError) else 1


if __name__ == '__main__':
    raise SystemExit(main())
