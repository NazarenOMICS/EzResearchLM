"""What the project's local base already knows, and where it has holes.

A map, never evidence: every row carries the marker of the claim it points at, and the text is clipped.
To answer a person, the claim is retrieved with ez recall or ez status --answer, which check its PDFs.
"""
from pathlib import Path

from .contracts import ContractError

CLIP = 200
NEAR_DUPLICATE = 0.9
WORTH_CHECKING = 0.4


def clip(text):
    text = ' '.join((text or '').split())
    return (text, False) if len(text) <= CLIP else (text[:CLIP].rsplit(' ', 1)[0] + ' …', True)


def overlap(first, second):
    """Jaccard over normalized words: enough to group what reads the same, never to judge meaning."""
    return len(first & second) / len(first | second) if first or second else 0.0


def pages_of(claim):
    return sorted({p['page'] for p in claim['passages'] if p.get('page')})


def sources_of(claim):
    return sorted({(p.get('source') or {}).get('source_id') for p in claim['passages']
                   if (p.get('source') or {}).get('source_id')})


def groups(rows, low, high):
    """Groups of claims whose wording overlaps inside [low, high), largest first; each claim in one group."""
    found, taken = [], set()
    for index, row in enumerate(rows):
        if index in taken:
            continue
        group = [index]
        for other in range(index + 1, len(rows)):
            if other not in taken and low <= overlap(rows[index]['bag'], rows[other]['bag']) < high:
                group.append(other)
                taken.add(other)
        if len(group) > 1:
            taken.add(index)
            found.append(group)
    return sorted(found, key=len, reverse=True)


def survey(runs_root, project, limit=20):
    from .library import project_sources
    from .presenter import short_citation
    from .context import history
    from .vault import records, words
    runs = history(runs_root, project, limit=500)
    if not runs:
        raise ContractError(f'El proyecto «{project}» todavía no tiene corridas. Empieza con ez research.')
    issues = []
    rows = [dict(row, bag=set(words(' '.join([row['text'], row.get('context') or '']))))
            for row in records(runs_root, project, issues, runs)]
    sources = project_sources(runs_root, project, runs=runs)
    by_source = {}
    for row in rows:
        for source_id in sources_of(row):
            by_source.setdefault(source_id, []).append(row)
    shown = []
    for source in sources:
        held = by_source.get(source['source_id'], [])
        shown.append({'source_id': source['source_id'], 'citation': short_citation(source),
                      'title': clip(source.get('title') or '')[0], 'claims': len(held),
                      'pages_with_evidence': sorted({page for row in held for page in pages_of(row)}),
                      'extracted': bool(held)})
    shown.sort(key=lambda row: (row['claims'], row['source_id']))
    duplicates = [{'claims': [{'marker': rows[i]['marker'], 'citation': rows[i]['citation'],
                               'run_id': rows[i]['run_id'], 'text': clip(rows[i]['text'])[0],
                               'truncated': clip(rows[i]['text'])[1]} for i in group]}
                  for group in groups(rows, NEAR_DUPLICATE, 1.01)[:limit]]
    to_check = []
    for source_id, held in sorted(by_source.items()):
        for page in sorted({page for row in held for page in pages_of(row)}):
            same = [row for row in held if page in pages_of(row)]
            for group in groups(same, WORTH_CHECKING, NEAR_DUPLICATE):
                to_check.append({'source_id': source_id, 'page': page,
                                 'claims': [{'marker': same[i]['marker'], 'citation': same[i]['citation'],
                                             'text': clip(same[i]['text'])[0], 'truncated': clip(same[i]['text'])[1]}
                                            for i in group]})
    without = [row['source_id'] for row in shown if not row['extracted']]
    return {'kind': 'knowledge', 'project': project,
            'totals': {'sources': len(sources), 'sources_without_claims': len(without), 'claims': len(rows),
                       'researches': len(runs), 'near_duplicate_groups': len(duplicates),
                       'groups_worth_checking': len(to_check)},
            'sources': shown, 'sources_without_claims': without,
            'questions': [clip(row['question'])[0] for row in runs][:limit],
            'near_duplicates': duplicates, 'worth_checking': to_check[:limit],
            **({'integrity_issues': issues} if issues else {}),
            'must_do': ('Este mapa no es evidencia y su texto está recortado: no cites nada de aquí. Para responder, '
                        'recupera la afirmación con ez recall o ez status <corrida> --answer, que comprueban sus PDFs. '
                        'Los grupos de worth_checking son candidatos a cotejar, no contradicciones comprobadas: EZ '
                        'compara palabras, no significados, y quien decide es la persona leyendo los pasajes.'),
            'next_action': ('Di qué cubre la base y qué no. Las fuentes con extracted: false están cargadas y sin '
                            'conocimiento extraído: ahí es donde preguntar rinde. Amplía una fuente con '
                            f'ez pdf "<pregunta>" --project {project} --source <id>.')}


# Asked once per source, when it enters the project, so that a source leaves knowledge without anyone
# having to ask about it. They are deliberately about what a work says of itself: objective, material,
# result with its numbers, method, and the limits it declares. The sixth is the project's own subject,
# because fixed questions do not cover what is particular to each thesis.
EXTRACTION_QUESTIONS = (
    ('objetivo', '¿Cuál es el objetivo declarado de este trabajo y qué pregunta responde?'),
    ('material', '¿Qué organismo, cepa, material o población estudia, y en qué condiciones?'),
    ('resultado', '¿Cuál es el resultado principal, con sus números y unidades tal como el trabajo los informa?'),
    ('metodo', '¿Con qué métodos y controles sostiene ese resultado?'),
    ('limites', '¿Qué limitaciones declara el propio trabajo?'),
    ('tema', '¿Qué dice este trabajo sobre {subject}, si dice algo?'),
)


def extraction_plan(runs_root, project, selector=None):
    """What would be asked of NotebookLM, per source, without asking anything.

    Nothing here spends a minute or a token: it exists so the questions can be read and corrected before
    any extraction runs, and so the person decides. The gate for what the answers leave behind is the same
    literal check as a local proposal: a claim whose passage is not found in its page does not enter the
    base as knowledge.
    """
    from .cli import context_path
    from .state import read_json
    survey_now = survey(runs_root, project)
    subject = project
    path = context_path(Path(runs_root), project)
    if path.exists():
        context = read_json(path)
        subject = context.get('goal') or context.get('discipline') or project
    holes = [row for row in survey_now['sources']
             if (selector in (None, row['source_id'])) and not row['extracted']]
    questions = [{'id': name, 'text': text.format(subject=subject)} for name, text in EXTRACTION_QUESTIONS]
    return {'kind': 'extraction_plan', 'project': project, 'subject': subject,
            'sources_to_extract': [{'source_id': row['source_id'], 'citation': row['citation']} for row in holes],
            'questions': questions,
            'estimate': {'sources': len(holes), 'questions_per_source': len(questions),
                         'notebook_questions': len(holes) * len(questions),
                         'minutes_about': len(holes) * len(questions),
                         'tokens': 'ninguno: NotebookLM corre en el navegador y no consume tokens de la cuenta'},
            'applied': False,
            'must_do': ('Esto es un plan y no preguntó nada. Muéstrale a la persona las preguntas y el tiempo '
                        'estimado, y no lo ejecutes: ejecutar la extracción todavía no está construido y necesita '
                        'su visto bueno. Lo que las respuestas dejen solo entra a la base como conocimiento si su '
                        'pasaje se encuentra literalmente en la página que dice; lo demás queda sin verificar y no '
                        'se puede citar.'),
            'next_action': ('Revisa las preguntas con la persona: son las que se harán una vez por fuente. Las '
                            f'fuentes sin conocimiento extraído son {len(holes)} de '
                            f"{survey_now['totals']['sources']}.")}
