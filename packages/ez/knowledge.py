"""What the project's local base already knows, and where it has holes.

A map, never evidence: every row carries the marker of the claim it points at, and the text is clipped.
To answer a person, the claim is retrieved with ez recall or ez status --answer, which check its PDFs.
"""
from pathlib import Path
import re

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
    from .vault import EXTRACTION_PREFIX, records, words
    issues = []
    runs = history(runs_root, project, limit=500, issues=issues)
    if not runs:
        raise ContractError(f'El proyecto «{project}» todavía no tiene corridas. Empieza con ez research.')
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
                      'claims_from_extraction': sum(bool(row.get('from_extraction')) for row in held),
                      # `extracted` used to be «this source left at least one claim», so a source that answered
                      # one question of one research counted as extracted and the 30 of a real project all read
                      # as done (2026-12-25). It now means what it says: an extraction went over this source.
                      'extracted': any(row.get('from_extraction') for row in held)})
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
    without = [row['source_id'] for row in shown if not row['claims']]
    unextracted = [row['source_id'] for row in shown if not row['extracted']]
    return {'kind': 'knowledge', 'project': project,
            'totals': {'sources': len(sources), 'sources_without_claims': len(without), 'claims': len(rows),
                       'claims_from_extraction': sum(bool(row.get('from_extraction')) for row in rows),
                       'sources_not_extracted': len(unextracted),
                       'researches': len(runs), 'near_duplicate_groups': len(duplicates),
                       'groups_worth_checking': len(to_check)},
            'sources': shown, 'sources_without_claims': without, 'sources_not_extracted': unextracted,
            'questions': [clip(row['question'])[0] for row in runs][:limit],
            'near_duplicates': duplicates, 'worth_checking': to_check[:limit],
            **({'integrity_issues': issues} if issues else {}),
            'must_do': ('Este mapa no es evidencia y su texto está recortado: no cites nada de aquí. Para responder, '
                        'recupera la afirmación con ez recall o ez status <corrida> --answer, que comprueban sus PDFs. '
                        'Los grupos de worth_checking son candidatos a cotejar, no contradicciones comprobadas: EZ '
                        'compara palabras, no significados, y quien decide es la persona leyendo los pasajes.'),
            'next_action': ('Di qué cubre la base y qué no. Las fuentes con extracted: false están cargadas y sin '
                            'extracción propia, aunque alguna haya dejado afirmaciones sueltas de otra pregunta '
                            '(eso es claims_from_extraction contra claims): ahí es donde preguntar rinde. Amplía una fuente con '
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


def extraction_plan(runs_root, project, selector=None, thin=None):
    """What would be asked of NotebookLM, per source, without asking anything.

    Nothing here spends a minute or a token: it exists so the questions can be read and corrected before
    any extraction runs, and so the person decides. The gate for what the answers leave behind is the same
    literal check as a local proposal: a claim whose passage is not found in its page does not enter the
    base as knowledge.

    «Extracted» only means that a source left at least one claim of some earlier research, which is a low
    bar: in the real corpus 29 of 30 sources cleared it and the plan listed one (2026-12-24). `thin` also
    lists the sources with that many claims or fewer, so a plan can be made over the thinnest of them.
    """
    from .cli import context_path
    from .state import read_json
    survey_now = survey(runs_root, project)
    # The project's name is an identifier, not a subject: asking NotebookLM «¿qué dice sobre etambutol-cglutamicum?»
    # asks about a slug, which is not a question anyone would ask (found in the pilot's plan, 2026-12-24).
    subject = None
    path = context_path(Path(runs_root), project)
    if path.exists():
        context = read_json(path)
        subject = (context.get('goal') or context.get('discipline') or '').strip() or None
    holes = [row for row in survey_now['sources']
             if (selector in (None, row['source_id']))
             and (not row['extracted'] or (thin is not None and row['claims'] <= thin))]
    questions = [{'id': name, 'text': text.format(subject=subject)} for name, text in EXTRACTION_QUESTIONS
                 if subject or '{subject}' not in text]
    return {'kind': 'extraction_plan', 'project': project, 'subject': subject,
            'subject_missing': subject is None,
            'sources_to_extract': [{'source_id': row['source_id'], 'citation': row['citation'],
                                    'claims': row['claims']} for row in holes],
            'thin_at_most': thin,
            'questions': questions,
            'estimate': {'sources': len(holes), 'questions_per_source': len(questions),
                         'notebook_questions': len(holes) * len(questions),
                         'minutes_about': len(holes) * len(questions),
                         'tokens': 'ninguno: NotebookLM corre en el navegador y no consume tokens de la cuenta'},
            'applied': False,
            'must_do': ('Esto es un plan y no preguntó nada. Muéstrale a la persona las preguntas y el tiempo '
                        'estimado, y no lo ejecutes sin su visto bueno: ejecutarlo es ez curate --run, una fuente '
                        'por vez. Lo que las respuestas dejen solo cuenta como conocimiento comprobado si su '
                        'pasaje se encuentra literalmente en la página que dice; lo demás queda sin cotejar y se '
                        'dice como lo que es. Que una fuente figure extraída solo significa que dejó al menos una '
                        'afirmación en alguna investigación anterior, no que se le haya preguntado todo esto.'),
            'next_action': ('Revisa las preguntas con la persona: son las que se harán una vez por fuente. Las '
                            f'fuentes a extraer son {len(holes)} de '
                            f"{survey_now['totals']['sources']}"
                            + (f', contando las que tienen {thin} afirmaciones o menos.' if thin is not None else
                               ', contando solo las que no dejaron ninguna afirmación; con --thin N entran también '
                               'las que dejaron pocas, que es lo que conviene para una muestra.')
                            + ('' if subject else ' El proyecto no tiene tema declarado en su contexto, así que la '
                               'pregunta por el tema no se hace: no se le pregunta a NotebookLM por el nombre '
                               'interno del proyecto. Pregúntale a la persona de qué trata y guárdalo con '
                               'ez context --project <proyecto> --set goal "<el tema en sus palabras>" si quieres esa pregunta.'))}


# What NotebookLM writes when it claims a work lacks something. MISSING_PHRASES is what it says in an uncited
# note; a claim says it in other words, and the pilot's sample had about 9 of 40 such claims where these phrases
# caught 2 (2026-12-24). The list still only catches what it catches: it is a floor, not a filter.
ABSENCE_PHRASES = ('solo se indican', 'el texto disponible', 'no es posible', 'al contar únicamente',
                   'tampoco', 'sin correcciones', 'no hay correcciones', 'no forman parte', 'no forma parte',
                   'ausente en el corpus', 'ausentes en el corpus', 'no está disponible', 'no se dispone')

# The verbs of REPORTING, which is what an absence claim denies: «el artículo no reporta la desviación». The
# fixed phrases above only had the «no se …» forms, so the plain ones («no reporta», «no presenta», «no detalla»,
# «no incluye») went unmarked: of 6 absence claims in the sample of 2026-12-25, EZ marked 1. Over the 458 claims
# of that extraction the wider rule marks 64 against 30, with about one of those over.
#
# The verbs of OBSERVING are deliberately left out — observar, detectar, encontrar, hallar, diferir — because
# «no se observaron diferencias» is a RESULT of the work, which its page can hold and support, while «no reporta
# la desviación» is about what the work does not say, and no page proves that.
#
# Read by hand over the 25 sources that were NOT used to write this rule, of the extraction of 2026-12-25: of 50
# claims marked, 3 were over and 1 doubtful (a limit the work tells of itself, «no se incluyeron las
# interacciones… porque»), and of 50 not marked, 9 carried a negation that this rule missed and 4 were doubtful.
# The forms that escaped were «no evalúa», «ni compara», «no formula», «no enuncia», «no forman parte del
# texto», «ausente en el corpus», «sin precisar», «sin incluir», «sin identificación»; they are here now. The
# limit a work tells of itself is still marked: it is an absence all the same, and marking it only keeps it from
# counting as checked, which is the safe side and the only one that can be defended without a rule nobody
# measured. Read again over the 25 sources once the forms above were in (2026-12-25): it now marks about three
# of every four absences, and about one in ten of what it marks is over. «identificar» had to come OUT of the
# negated verbs, because «no identificado» is mostly an adjective of the data itself («péptidos no
# identificados») and not the work failing to say something; «sin identificación» stays, below, which is the form
# that does deny. The four that still escaped are in: «no explica», «no valida», «no realiza», «no aporta».
ABSENCE_VERBS = ('analiz', 'estudi', 'indic', 'detall', 'report', 'especific', 'present', 'inclu', 'mencion',
                 'describ', 'declar', 'document', 'cuantific', 'precis', 'aclar', 'defin', 'discut', 'inform',
                 'consign', 'desglos', 'muestra', 'muestran', 'provee', 'proporcion', 'ofrec', 'brind',
                 'evalú', 'evalu', 'compar', 'formul', 'enunci', 'explicit', 'detalla', 'explic', 'valid',
                 'realiz', 'aport')
ABSENCE_PATTERN = re.compile(r'\b(?:no|ni)\s+(?:se\s+|lo\s+|los\s+|las\s+|le\s+|les\s+|nos\s+)*(?:' +
                             '|'.join(ABSENCE_VERBS) + r')', re.IGNORECASE)
# «sin precisar la cepa», «sin incluir el control», «sin identificación de la fuente»: the same denial written
# without a “no”, which the pattern above cannot see because it has no verb to deny.
WITHOUT_PATTERN = re.compile(r'\bsin\s+(?:identific|' + '|'.join(ABSENCE_VERBS) + r')', re.IGNORECASE)


def asserts_absence(text, extra=()):
    """Does this claim say that the work does not bring something?

    A page cannot prove that: of the 13 claims judged «respalda en parte» in the second pilot's sample, 9
    asserted that the article lacks a value, a table or a population (2026-12-24), and in the sample of
    2026-12-25 the only claim no reader supported was an absence that the cited page refuted.
    """
    lowered = (text or '').casefold()
    return (any(phrase in lowered for phrase in tuple(extra) + ABSENCE_PHRASES)
            or bool(ABSENCE_PATTERN.search(lowered)) or bool(WITHOUT_PATTERN.search(lowered)))


def numbers(text):
    """Every number of a text, as digits, with the decimal mark levelled so 36,7 and 36.7 are the same number."""
    return {match.group(0).replace(',', '.') for match in re.finditer(r'\d+(?:[.,]\d+)?', text or '')}


def extract(runs_root, project, selector, limit=None):
    """Ask NotebookLM the extraction questions of ONE source, and check each passage against its own PDF.

    This is the «cotejo»: the engine delivers claims whose passages NotebookLM cites, and here each of those
    passages is looked for literally in the page of the PDF it names. A passage that is not found is not a
    forgery by itself (NotebookLM normalises spacing, hyphens and line breaks), but it is not checked either,
    so it is reported apart and never counted as knowledge of the base.

    One source at a time, on purpose: the questions cost no tokens, but they cost about a minute each of the
    person's own NotebookLM, and nothing here loads, changes or deletes a source in their notebook.
    """
    from . import local_pdf
    from .cli import context_path, create_run
    from .contracts import draft
    from .engine import Engine
    from .context import history
    from .state import lock, read_json
    from .vault import EXTRACTION_PREFIX
    source, candidates = local_pdf.select(runs_root, project, selector)
    if source is None:
        raise ContractError('Elige una sola fuente para extraer: ' + (
            ', '.join(c['source_id'] for c in candidates) if candidates else 'el proyecto no tiene ninguna verificada.'))
    plan = extraction_plan(runs_root, project, source['source_id'])
    questions = plan['questions'][:limit] if limit else plan['questions']
    citation = local_pdf.about(source)['citation']
    asked = EXTRACTION_PREFIX + citation
    # The same source left unanswered resumes in its own run instead of opening another, as ez ask does.
    pending = next((Path(row['path']) for row in history(Path(runs_root), project, limit=500)
                    if row['follow_up'] and row['question'] == asked
                    and row['saved_answer_status'] == 'unavailable'), None)
    if pending:
        folder = pending
    else:
        path = context_path(Path(runs_root), project)
        context = read_json(path) if path.exists() else {'language': 'es', 'project': project}
        contract = draft(asked, dict(context, project=project, follow_up=True))
        contract['plan'].update(
            status='ready', delivery='direct', discovery_mode='reuse_only', queries=[], extraction=True,
            notebook_questions=[{'id': q['id'], 'scope_ids': ['sq1'],
                                 # The prose does not hold: the question is asked over this source alone.
                                 **({'sources': [source['notebook_source_id']]}
                                    if source.get('notebook_source_id') else {}),
                                 'text': f'Sobre «{citation}» solamente: ' + q['text']} for q in questions],
            stop_rule='Extracción de una sola fuente, respondida solo con la biblioteca del proyecto.')
        folder, _ = create_run(Path(runs_root), asked, contract['context'], contract)
    with lock(folder):
        engine = Engine(folder)
        engine.execute()
    answer = read_json(folder / 'answer.json') if (folder / 'answer.json').exists() else {}
    # A reference names the source by NotebookLM's own id, not by the local one (the pilot's 989 citations all
    # read as «other source» until they were translated, 2026-12-24).
    names = {name for name in (source['source_id'], source.get('notebook_source_id')) if name}
    try:
        _, pages = local_pdf.checked_pages(runs_root, source)
    except ContractError as exc:
        raise ContractError(f'No se pudo leer el PDF de esta fuente para cotejar: {exc}')
    from .cli import MISSING_PHRASES
    found, checked, unchecked, denials, off_page = [], [], [], [], []
    for claim in answer.get('claims', []):
        # A page cannot prove that a work does not say something: of the 13 claims judged «respalda en parte» in
        # the second pilot's sample, 9 asserted that the article lacks a value, a table or a population, and so
        # did one of the two that no reader supported (2026-12-24).
        denied = asserts_absence(claim.get('text'), MISSING_PHRASES)
        if denied:
            denials.append({'claim_id': claim.get('id')})
        # The numbers of a claim are looked for in ALL of its passages and their pages, not one at a time: a claim
        # that cites two passages takes its numbers from both, and comparing each on its own marked 116 of 164
        # claims whose numbers were all there (second pilot, 2026-12-24).
        held = set()
        for reference in claim.get('references', []):
            held |= numbers(reference.get('cited_text') or '') | numbers(pages.get(reference.get('page')) or '')
        off_claim = numbers(claim.get('text')) - held
        if off_claim and not denied:
            off_page.append({'claim_id': claim.get('id'), 'numbers': sorted(off_claim)})
        for reference in claim.get('references', []):
            page, quote = reference.get('page'), reference.get('cited_text') or ''
            row = {'claim_id': claim.get('id'), 'cited_page': page, 'source_id': reference.get('source_id')}
            if off_claim and not denied:
                # The three claims of the first pilot's sample that a reader judged unsupported were numbers on
                # neither the passage nor its page, cited from a supplementary figure legend (2026-12-24).
                unchecked.append(dict(row, level='numbers_off_the_page',
                                      why='La afirmación trae números que no están en ninguno de sus pasajes ni '
                                          'en sus páginas: ' + ', '.join(sorted(off_claim)) + '.'))
                continue
            if denied:
                unchecked.append(dict(row, level='asserts_absence',
                                      why='La afirmación dice que el trabajo NO trae algo, y una página no prueba '
                                          'una ausencia.'))
                continue
            if reference.get('source_id') not in names:
                unchecked.append(dict(row, why='La cita apunta a otra fuente, no a la que se extrajo.'))
                continue
            if not page or len(quote.split()) < 6:
                unchecked.append(dict(row, why='La cita no trae página y pasaje para poder cotejarla.'))
                continue
            found.append(dict(row, quote=quote, **local_pdf.locate(quote, pages, page)))
    for row in found:
        row = {key: value for key, value in row.items() if key != 'quote'}
        if row['level'] in ('literal', 'format', 'spacing', 'in_pieces', 'spans_pages'):
            checked.append(row)
        else:
            why = {'another_page': 'El pasaje está en otra página del mismo PDF, no en la citada.',
                   'words_only': 'En esa página están casi todas sus palabras, pero no el pasaje tal cual.',
                   None: 'El pasaje no se encontró en ninguna página de este PDF.'}[row['level']]
            unchecked.append(dict(row, why=why))
    return {'kind': 'extraction', 'project': project, 'source': local_pdf.about(source), 'path': str(folder),
            'questions_asked': [q['id'] for q in questions], 'claims': len(answer.get('claims', [])),
            'passages_checked': checked, 'passages_unchecked': unchecked, 'applied': True,
            'semantic_assessment': False, 'claims_asserting_absence': denials,
            'claims_with_numbers_off_the_page': off_page,
            'levels': {level: sum(row.get('level') == level for row in found)
                       for level in ('literal', 'format', 'spacing', 'in_pieces', 'spans_pages', 'another_page',
                                     'words_only', None)},
            'must_do': ('Di lo que esta fuente aportó solo con sus marcadores y su cita. Un pasaje en '
                        'passages_checked se encontró en la página que cita: literal, con el formato nivelado, '
                        'con los espacios ignorados, partido en dos o tres tramos por algo que la página mete '
                        'en el medio (un encabezado, un número de página) o empezando ahí y siguiendo en la '
                        'página de al lado '
                        '(espacios, cortes de palabra y comillas; los números y los signos no se tocan). Uno en '
                        'passages_unchecked no está comprobado ahí, aunque diga en qué otra página aparecen sus '
                        'palabras: si lo usas, dilo así y lee esa página con ez pdf --source. Encontrar el pasaje '
                        'no dice que responda la pregunta: eso lo juzgas tú al leerlo. Las de '
                        'claims_asserting_absence dicen que el trabajo no trae algo: eso no se puede comprobar en '
                        'una página y no se dice como si estuviera comprobado. Las de '
                        'claims_with_numbers_off_the_page traen un número que no está ni en el pasaje ni en su '
                        'página: no repitas ese número sin leer la página, y si viene de una figura o de material '
                        'suplementario puede no estar en el texto extraído.'),
            'next_action': (f'Se comprobaron {len(checked)} pasajes de {len(checked) + len(unchecked)} en el PDF de '
                            'esta fuente'
                            + '. Sigue con la próxima fuente del plan (ez curate --plan) de a una, y detente si '
                            'NotebookLM pide iniciar sesión o avisa de un límite de uso.')}
