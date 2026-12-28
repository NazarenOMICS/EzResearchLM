"""Versioned contracts for plans supplied by the host agent."""
from datetime import datetime, timezone
from hashlib import sha256
import json
from uuid import uuid4



# NotebookLM's free plan accepts 50 sources per notebook; keep room for rescued PDFs.
DEFAULT_MAX_SOURCES = 40


class ContractError(ValueError):
    pass


def now():
    return datetime.now(timezone.utc).isoformat()


def digest(value):
    return sha256(json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()).hexdigest()


def validate(value, kind='research-contract'):
    # Imported here, not at the top: jsonschema and importlib.resources are 90 ms of the 97 ms that importing
    # ez.cli cost, and a command that validates no document (recall, status, wait) paid it on every call, while
    # every call resends the agent's whole context, which is what the account pays for (2026-12-13).
    from importlib.resources import files
    from jsonschema import Draft202012Validator
    schema = json.loads(files('ez').joinpath('schemas', kind + '.json').read_text(encoding='utf-8'))
    errors = sorted(Draft202012Validator(schema).iter_errors(value), key=lambda e: str(e.path))
    if errors:
        raise ContractError('; '.join(f"campo {'.'.join(str(p) for p in e.path) or 'raíz'}: {e.message}" for e in errors))
    if kind == 'source-manifest':
        ids = [s['source_id'] for s in value]
        if len(ids) != len(set(ids)):
            raise ContractError('Duplicate source identifiers')
    if kind == 'research-contract':
        scope = [x['id'] for x in value['scope']]
        if len(set(scope)) != len(scope):
            raise ContractError('Duplicate scope identifiers')
        for field in ('queries', 'notebook_questions'):
            rows = value['plan'][field]
            ids = [x['id'] for x in rows]
            if len(ids) != len(set(ids)):
                raise ContractError(f'Duplicate {field} identifiers')
            for row in rows:
                if not set(row['scope_ids']).issubset(scope):
                    raise ContractError(f'Unknown scope in {field}')
        policy_ids = [p['source_id'] for p in value['source_policies']]
        if len(policy_ids) != len(set(policy_ids)):
            raise ContractError('Duplicate source policy identifiers')
        for policy in value['source_policies']:
            if not set(policy['scope_ids']).issubset(scope):
                raise ContractError('Unknown scope in source policy')
        if value['acquisition']['anna_enabled']:
            raise ContractError("Anna's Archive no está soportado; importa el PDF con ez rescue --import.")
    return value


def draft(question, context):
    return {
        'schema_version': '2.0', 'contract_id': str(uuid4()), 'revision': 1,
        'created_at': now(), 'question': {'original': question, 'language': context.get('language', 'es')},
        'context': context, 'scope': [{'id': 'sq1', 'question': question, 'central': True}],
        # direct: NotebookLM's cited sentences; verified: host review plus a support query per claim.
        'plan': {'status': 'needs_host_plan', 'delivery': 'direct', 'citation_expansion': True, 'queries': [],
                 'notebook_questions': [], 'stop_rule': ''},
        'source_policies': [], 'acquisition': {'anna_enabled': False, 'consent_id': None},
        'budgets': {'run_seconds': 3600, 'source_seconds': 120, 'attempts_per_route': 2, 'max_sources': DEFAULT_MAX_SOURCES},
        'operator': {'name': 'EZ', 'backend': 'host_agent', 'model': 'unknown'},
    }


def require_ready(contract):
    validate(contract)
    plan = contract['plan']
    needs_queries = plan.get('discovery_mode', 'search') != 'reuse_only'
    if plan['status'] != 'ready' or (needs_queries and not plan['queries']) or not plan['notebook_questions'] or not plan['stop_rule'].strip():
        raise ContractError('El agente anfitrión debe completar queries, preguntas NotebookLM y criterio de parada.')
    scopes = {s['id'] for s in contract['scope']}
    if {s for q in plan['notebook_questions'] for s in q['scope_ids']} != scopes:
        raise ContractError('Todas las subpreguntas deben tener QA planificada.')


# What a run cost the host agent's own AI account, measured with Claude Code on Sonnet in December 2026. EZ
# charges nothing and NotebookLM consumes no tokens of that account: what is paid is the context the host agent
# resends on every call, a median of 689.000 tokens. Two runs were measured whole: one over a corpus already
# loaded (7 turns, 16 calls, 3,02 USD) and one that searched and loaded three researches from scratch (12 turns,
# 182 calls, 56,68 USD), whose per-research figures below are that run divided by three, not a run of its own.
# The verification turn of the baseline was 6,52 USD for 10 claims.
MEASURED_COST = {'loaded': {'usd': [1, 4], 'calls': [10, 20]},
                 'from_scratch': {'usd': [15, 25], 'calls': [40, 80]},
                 'verification_usd': [4, 8]}


# A run that answered by reading the articles, measured whole with an outside agent on Sonnet and cheap readers: 23 articles, 7 statements,
# 25 minutes, 5,07 USD (2026-12-28). One run is not a range.
READING_COST = {'usd': 5.07, 'minutes': 25, 'articles': 23}


def cost_estimate(loaded):
    """What the run is expected to cost the person's AI account, from the runs measured whole.

    The plan showed how long a run would take and asked for a yes, and said nothing about money, while a full
    run billed 56,68 USD to the person's own account (2026-12-24). A doctoral student paying their own
    subscription should not find that out afterwards.
    """
    measured = MEASURED_COST['loaded' if loaded else 'from_scratch']
    return {'usd': measured['usd'], 'host_calls': measured['calls'],
            'verification_usd': MEASURED_COST['verification_usd'],
            'who_pays': 'La cuenta de IA de tu agente anfitrión. EZ no cobra y NotebookLM no gasta tokens de esa '
                        'cuenta: lo que se paga es el contexto que el agente reenvía en cada llamada.',
            'basis': 'Medido con Claude Code sobre Sonnet en diciembre de 2026: una corrida sobre el corpus ya '
                     'cargado costó 3,02 USD en 16 llamadas, y una que buscó y cargó tres investigaciones desde '
                     'cero, 56,68 USD en 182 llamadas; el rango por investigación sale de dividir esa corrida '
                     'entre tres. Tu costo depende de tu modelo y de tu plan, y puede ser cero si tu plan lo '
                     'incluye.'}


def estimate(contract, reused=False):
    """Expected NotebookLM questions and wall-clock minutes, from the live runs of October 2026.

    Each NotebookLM question took about one minute; search, download and upload took 2 to 3
    minutes from scratch and under one when the project's PDFs were already loaded.
    """
    from math import ceil
    from .engine import questions_at_once
    questions = len(contract['plan']['notebook_questions'])
    at_once = questions_at_once()
    # The questions go to NotebookLM in groups, and a group waits about as long as its slowest question: two
    # together took 61,5 s against 120 s one after the other (measured live, 2026-12-24), so what counts is how
    # many groups there are, not how many questions.
    groups = ceil(questions / at_once) if questions else 0
    per_group = (0.9, 1.4) if at_once == 1 else (1.0, 1.6)
    loaded = reused or contract['plan'].get('discovery_mode') == 'reuse_only'
    preparation = (0.5, 1.5) if loaded else (2, 4)
    # Downloading and loading PDFs into NotebookLM took most of the live run of 2026-10-12: about 9 s per download and
    # 23 s per upload, 12 minutes for 18 PDFs, while the estimate (6 to 12 minutes in all) left them out.
    pdfs = (0, 0) if loaded else (10, min(30, contract.get('budgets', {}).get('max_sources', DEFAULT_MAX_SOURCES)))
    low = preparation[0] + pdfs[0] * 0.5 + groups * per_group[0]
    high = preparation[1] + pdfs[1] * 0.55 + groups * per_group[1]
    if contract['plan'].get('delivery') == 'articles':
        # Without NotebookLM there is nothing to upload and no question to wait for: only the download, about 9 s per PDF, and the readers.
        low, high = preparation[0] + pdfs[0] * 0.15, preparation[1] + pdfs[1] * 0.2
        return {'notebooklm_questions': 0, 'minutes': [round(low), round(high) + 1],
                'cost': {'measured': READING_COST, 'who_pays': 'La cuenta de IA de tu agente anfitrión. EZ no cobra.',
                         'basis': 'Una sola corrida medida, con Claude Code sobre Sonnet en diciembre de 2026. Depende de tu modelo, de tu plan y de '
                                  'cuántos artículos entren, y puede ser cero si tu plan lo incluye.'},
                'text': f'No usa NotebookLM. Buscar y descargar lleva entre {round(low)} y {round(high) + 1} minutos. Después tus agentes leen los '
                        f'artículos y dicen qué halló cada uno. La única corrida medida, de {READING_COST["articles"]} artículos, tardó '
                        f'{READING_COST["minutes"]} minutos en total y gastó unos {round(READING_COST["usd"])} dólares de la cuenta de IA (no de EZ).'}
    cost = cost_estimate(loaded)
    return {'notebooklm_questions': questions, 'minutes': [round(low), round(high) + 1], 'cost': cost,
            'verification': 'Verificar afirmaciones para redactar suma 1 consulta cada 6 y unos 3 minutos cada 10.',
            'text': f'Unas {questions} consultas a NotebookLM y entre {round(low)} y {round(high) + 1} minutos, '
                    f'y entre {cost["usd"][0]} y {cost["usd"][1]} dólares de tu cuenta de IA (no de EZ; '
                    f'verificar para redactar suma entre {cost["verification_usd"][0]} y '
                    f'{cost["verification_usd"][1]}). '
                    + ('' if loaded else 'Descargar los PDFs y cargarlos en NotebookLM lleva la mayor parte: alrededor de '
                                         'medio minuto por PDF. ')
                    + ('Cada pregunta tarda alrededor de un minuto, igual que en la web de NotebookLM.' if at_once == 1 else
                       f'Las preguntas van de a {at_once} a la vez, así que son {groups} tandas de alrededor de un '
                       'minuto cada una, el tiempo que tarda una pregunta en la web de NotebookLM.')
                    + (' Además habrá una segunda ronda de cribado con los artículos que citan a los incluidos o que ellos '
                       'citan; ese tiempo todavía no está medido.' if contract['plan'].get('citation_expansion')
                       and contract['plan'].get('discovery_mode') != 'reuse_only' else '')}
