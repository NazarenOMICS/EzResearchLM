"""Ask your own bibliography: the article, the page and the exact sentence, or a plain «not found» with a search.

Retrieval compares words and cannot tell a page that answers from one that only talks about the subject: every
lexical measure tried read neighbouring questions as covered (docs/evaluation/recall-v3-2026-12-24.md). So the
verdict is not computed here. The host agent reads the candidates and commits to one of three outcomes, and EZ
refuses the ones it can prove wrong:

    answered    every sentence quoted is on the page it names, outside the reference list, and every number of
                the answer is in a quoted sentence
    partial     the same, plus what the articles do not say
    not_found   only after searching with at least two formulations of its own, and always with a search to get
                what is missing, one of them in English

Each statement of the answer names the quotation it comes from, and its numbers have to be in that one. Whether it
says the same as the quotation takes a reader: check() hands the pairs to a second one, without the question, and
until somebody reads them the page says that nobody did.

What EZ does not check is said in every answer: that the sentence is there does not prove that it answers.
"""
from html import escape
from pathlib import Path
import re
from urllib.parse import quote as url_quote

from .contracts import ContractError, digest, now
from .state import atomic_json, lock, read_json

LIMITATION = ('EZ comprobó que cada frase está en la página que cita. Que la frase responda la pregunta lo juzgó el '
              'agente al leerla: ábrela en su página antes de usarla en tu texto.')
CHECKED = ('literal', 'format', 'spacing', 'spans_pages')
STATUSES = {'answered': 'Respondida', 'partial': 'Respondida en parte', 'not_found': 'No está en tus artículos'}
# Every source is a published work today. A protocol of the person's own will be another kind, and an answer must
# never show one as if it were the other, so the kind travels with each quotation from the start.
SOURCE_KINDS = {'article': 'Artículo', 'protocol': 'Protocolo propio'}
PER_FORMULATION, PER_ARTICLE, CANDIDATES, CLAIMS, ABOUT_IT = 5, 2, 10, 4, 15
MARKER = re.compile(r'\s*\[?(?:EZ:)?pdf-([0-9a-f]{12})-p(\d+)\]?\s*:\s*(.+)', re.S)
REFERENCE = re.compile(r'\s*((?:\[\d+\]\s*)+)([.;,:]?)')
STATEMENT_WORDS = 60
OTHER_WORK = re.compile(r'\([^()]*\b(?:19|20)\d{2}[a-z]?\b[^()]*\)|\b[A-Z][\w\'’-]+(?: et al\.?| and [A-Z][\w\'’-]+)?,? \((?:19|20)\d{2}')
SPANISH = set('de del la el los las en para con que una un sobre entre por como y o'.split())


def folder(root, project):
    return Path(root) / 'answers' / digest(project)[:16]


def record_path(root, project, question):
    from .words import plain_words
    key = ' '.join(plain_words(question))
    if not key:
        raise ContractError('Escribe la pregunta completa.')
    return folder(root, project) / (digest(key)[:24] + '.json')


def load(path):
    record = read_json(path)
    if record.get('hash') != digest({k: v for k, v in record.items() if k != 'hash'}):
        raise ContractError(f'El registro {path.name} cambió fuera de EZ; no se sirve.')
    return record


def save(path, record):
    record = {k: v for k, v in record.items() if k != 'hash'}
    atomic_json(path, dict(record, hash=digest(record)))


def library(root, project):
    from .library import project_sources
    sources = project_sources(root, project)
    if not sources:
        raise ContractError(f'El proyecto «{project}» todavía no tiene PDFs. Agrega una carpeta con ez add, o empieza con ez research.')
    return sources


def about(source):
    from .presenter import short_citation
    kind = source.get('source_kind', 'article')
    return {'source_id': source['source_id'], 'title': source.get('title'), 'doi': source.get('doi'),
            # Without a confirmed record it goes by its own name: an invented author is worse than none.
            'citation': short_citation(source) or source.get('title') or source['source_id'], 'content_sha256': source['content_sha256'],
            'source_kind': kind if kind in SOURCE_KINDS else 'article'}


def body_pages(pages):
    """{page: text} without the reference list: a title there only proves that another work is cited."""
    from .vault import APPENDIX_HEADING, REFERENCES_HEADING
    kept, in_references = {}, False
    for number, text in enumerate(pages, 1):
        parts, offset, text = [], 0, text or ''
        for position, references in sorted([(m.start(), True) for m in REFERENCES_HEADING.finditer(text)]
                                           + [(m.start(), False) for m in APPENDIX_HEADING.finditer(text)]):
            if not in_references:
                parts.append(text[offset:position])
            offset, in_references = position, references
        if not in_references:
            parts.append(text[offset:])
        kept[number] = '\n'.join(parts)
    return kept


def asked_before(root, project, question, about_it):
    """Saved questions that may be this one in other words, with what was answered: they share half of their words, or half
    of the articles on their subject. «Adultos mayores» and «viejos» have no word in common (2026-12-25). In a small
    folder every question has the same articles near, so there only the words count."""
    from .words import plain_words
    def content(text):
        return {word for word in plain_words(text) if len(word) > 3}
    def alike(one, other):
        return bool(one and other) and len(one & other) * 2 >= len(one | other)
    found = []
    for path in sorted(folder(root, project).glob('*.json')):
        try:
            record = load(path)
        except (ContractError, OSError, ValueError):
            continue
        if record.get('status') and record['question'] != question and (
                alike(content(question), content(record['question'])) or
                len(record.get('corpus', [])) >= 2 * ABOUT_IT and alike(set(about_it), set(record.get('about_it', [])))):
            found.append({'question': record['question'], 'status': record['status'],
                          **({'text': record['text']} if record.get('text') else {})})
    return found[:3]


def is_review(root, source):
    """A systematic review or meta-analysis by its own title, which gathers what the single studies left apart."""
    from .themes import DESIGNS
    from .vault import page_cache
    start = str(source.get('title') or '') + ' ' + ' '.join((page_cache(root, source) or [''])[0][:400].split())
    return bool(re.search(DESIGNS[0][1], start, re.I))


def find(root, project, question, formulations=(), again=False):
    """Candidate passages for a question, searched as asked and in each formulation given. Records what was searched."""
    from .themes import abstract_end
    from .vault import bm25, page_cache, pdf_chunks, pdf_marker, records, verified, words
    path = record_path(root, project, question)
    formulations = [' '.join(f.split()) for f in formulations or () if f and f.strip()]
    sources = library(root, project)
    earlier = load(path) if path.exists() else {}
    if earlier.get('status') and not again:
        previous = served(root, sources, earlier)
        if previous['status'] != 'broken' and not previous['articles_added_since']:
            return {'kind': 'find', 'project': project, 'question': question, 'already_answered': previous,
                    'must_do': 'Ya la preguntó sobre estos mismos artículos y EZ volvió a comprobar cada frase en su página. Dale '
                               'esa respuesta con sus frases, y dile que es la guardada.',
                    'next_action': 'Solo si la persona pide buscarla de nuevo: ez find con --again y --terms.'}
    chunks, issues = [], []
    for source in sources:
        try:
            chunks += [c for c in pdf_chunks(root, project, [source]) if not c['in_references']]
        except ContractError as exc:
            issues.append({'source_id': source['source_id'], 'problem': str(exc)})
    bags = [c['words'] if 'words' in c else words(c['text']) for c in chunks]
    ranked = []
    for text in [question, *formulations]:
        rows, seen, per_article = [], set(), {}
        for score, index in sorted(((s, i) for i, s in enumerate(bm25(set(words(text)), bags)) if s > 0),
                                   key=lambda row: (-row[0], row[1])):
            # One long article on the subject would otherwise fill the list by itself and hide the ones that disagree.
            article = chunks[index]['source']['source_id']
            if chunks[index]['marker'] not in seen and per_article.get(article, 0) < PER_ARTICLE:
                seen.add(chunks[index]['marker'])
                per_article[article] = per_article.get(article, 0) + 1
                rows.append((index, text))
            if len(rows) == PER_FORMULATION:
                break
        ranked.append(rows)
    # In turns, one formulation at a time: the question in Spanish over articles in English matches little more than
    # proper names, and its passages would otherwise push out the ones its translation found.
    ranked = ranked[1:] + ranked[:1]
    chosen, taken = [], {}
    for position in range(PER_FORMULATION):
        for rows in ranked:
            if position < len(rows):
                index, text = rows[position]
                marker = chunks[index]['marker']
                if marker in taken:
                    if text not in taken[marker]['found_with']:
                        taken[marker]['found_with'].append(text)
                elif len(chosen) < CANDIDATES:
                    chunk = chunks[index]
                    taken[marker] = {'marker': marker, 'citation': chunk['source']['citation'] or chunk['source']['title'], 'page': chunk['page'],
                                     'title': chunk['source']['title'], 'text': chunk['text'], 'found_with': [text]}
                    chosen.append(taken[marker])
    rows = records(root, project, verify=False)
    query = set(words(' '.join([question, *formulations])))
    scores = bm25(query, [words(' '.join([r['text'], r['context'] or ''])) for r in rows])
    claims = []
    for score, row in sorted(zip(scores, rows), key=lambda pair: -pair[0]):
        if score <= 0 or len(claims) == CLAIMS:
            break
        if verified(row, root):
            claims.append({'marker': row['marker'], 'citation': row['citation'], 'text': row['text'],
                           'passages': [{'page': p['page'], 'text': p['text'],
                                         'source_id': (p['source'] or {}).get('source_id')} for p in row['passages'][:2]]})
    # A passage of the introduction tells what others found, and may say the opposite of the article that carries it.
    own, by_id = {}, {source['source_id']: source for source in sources}
    for index in dict.fromkeys(i for rows_ in ranked for i, _ in rows_ if chunks[i]['marker'] in taken):
        source = by_id[chunks[index]['source']['source_id']]
        name = about(source)['citation']
        if name not in own and (ending := abstract_end(page_cache(root, source))):
            own[name] = ending
    # A passage is found by its words and an article by its subject: the study that contradicts the others may say it in
    # words nobody searched for. First pages, title and abstract, are ranked apart and by all the formulations together
    # (docs/evaluation/bibliografia-propia-2026-12-25.md: 59 of 117 articles on the question reached, 98 with these).
    fronts = {source['source_id']: words((page_cache(root, source) or [''])[0][:4000]) for source in sources
              if source['source_id'] not in {issue['source_id'] for issue in issues}}
    reach = dict.fromkeys(fronts, 0)
    for text in formulations or [question]:
        for source_id, score in zip(fronts, bm25(set(words(text)), list(fronts.values()))):
            reach[source_id] += score
    about_it = []
    for source_id in sorted((s for s in reach if reach[s] > 0), key=lambda s: -reach[s])[:ABOUT_IT]:
        source, name = by_id[source_id], about(by_id[source_id])
        ending = None if name['citation'] in own else abstract_end(page_cache(root, source), 500)
        about_it.append({'marker': pdf_marker(source['content_sha256'], 1), 'citation': name['citation'], 'title': name['title'],
                         **({'review': True} if is_review(root, source) else {}), **({'abstract_end': ending} if ending else {})})
    with lock(folder(root, project)):
        record = load(path) if path.exists() else {'project': project, 'question': question, 'searched': []}
        if formulations or 'about_it' not in record:
            record['about_it'] = [row['marker'][8:20] for row in about_it]
        record['searched'] = list(dict.fromkeys([*record['searched'], *formulations]))
        record['searched_at'] = now()
        save(path, record)
    previous = served(root, sources, record) if record.get('status') else None
    return {'kind': 'find', 'project': project, 'question': question, 'articles_searched': len(sources) - len(issues),
            'formulations': record['searched'], 'candidates': chosen, 'abstract_ends': own, 'about_it': about_it, 'claims': claims,
            **({'already_answered': previous} if previous else {}),
            **({'asked_before': alike} if (alike := asked_before(root, project, question, record.get('about_it', []))) else {}), **({'integrity_issues': issues} if issues else {}),
            'must_do': ('Lee los pasajes: que coincidan palabras no quiere decir que respondan. Distingue lo que el '
                        'artículo halló de lo que cuenta de otros trabajos, y no pases por respuesta un pasaje vecino '
                        '(otra población, otra medida, otro tema parecido). abstract_ends trae el final del resumen de cada '
                        'uno, donde dice qué halló él mismo. about_it trae los artículos cuyo título y resumen tratan el tema, aunque '
                        'ninguna página suya haya salido entre los pasajes: recórrelos todos. Si alguno halló lo contrario, va en '
                        'la respuesta con su frase. '
                        'Para ver la página entera: ez pdf '
                        '--source <id> --pages N. No le contestes a la persona todavía: registra el resultado con ez '
                        'answer, que comprueba las frases.'),
            'next_action': (('Busca otra vez con --terms "<la pregunta en el idioma de los artículos>", al menos dos '
                             'formulaciones con otras palabras (sinónimos, el término técnico). '
                             if len(record['searched']) < 2 else '')
                            + f'Si responden: ez answer "<la misma pregunta>" --project {project} --text "<afirmación '
                            'corta> [1]. <otra> [2]." --quote "[EZ:pdf-…-pN]: <frase exacta>" (una por artículo que responda, también '
                            'los que no coinciden entre sí). Si responden en parte, suma --missing "<lo que falta>" y '
                            '--search. Si no responden: --not-found --missing "<lo que falta>" --search "<búsqueda en '
                            'inglés>".')}


def check_quote(root, sources, given):
    """A quotation with its article and page, or a refusal that says what is wrong with it."""
    from .knowledge import numbers
    from .local_pdf import locate
    from .vault import page_cache, pdf_marker
    match = MARKER.fullmatch(given)
    if not match:
        raise ContractError('Cada --quote es "[EZ:pdf-<12 caracteres>-p<página>]: <frase exacta>", con el marcador que dio ez find.')
    sha12, page, text = match[1], int(match[2]), ' '.join(match[3].strip().strip('«»"“”').split())
    source = next((s for s in sources if s['content_sha256'].startswith(sha12)), None)
    if source is None:
        raise ContractError(f'[EZ:pdf-{sha12}-p{page}] no es un artículo de este proyecto.')
    if len(text.split()) < 6:
        raise ContractError('La frase citada necesita al menos seis palabras para poder ubicarse sin dudas.')
    pages = page_cache(root, source)
    if not 1 <= page <= len(pages):
        raise ContractError(f'Ese artículo tiene {len(pages)} páginas; no existe la {page}.')
    found = locate(text, body_pages(pages), page)
    if found['level'] not in CHECKED:
        name = about(source)['citation']
        if locate(text, dict(enumerate(pages, 1)), page)['level'] in CHECKED:
            raise ContractError(f'Esa frase está en la lista de referencias de {name}: prueba que cita otro trabajo, no lo que halló.')
        where = f' Está en la página {found["page"]}.' if found['level'] == 'another_page' else ''
        raise ContractError(f'Esa frase no está tal cual en la página {page} de {name}.{where} Cópiala sin resumir ni '
                            'traducir ni saltear palabras.')
    return {'quote': text, 'page': page, 'marker': pdf_marker(source['content_sha256'], page), 'level': found['level'],
            'source': about(source), 'numbers': sorted(numbers(text)),
            **({'names_other_work': True} if OTHER_WORK.search(text) else {})}


def searches(texts):
    """Searches the person can open now and EZ can run, each with its links."""
    kept = []
    for text in dict.fromkeys(' '.join(t.split()) for t in texts or () if t and t.strip()):
        words = set(re.findall(r'\w+', text.casefold()))
        kept.append({'query': text, 'english': not (words & SPANISH or re.search('[áéíóúñü¿¡]', text.casefold())),
                     'links': {'OpenAlex': 'https://openalex.org/works?search=' + url_quote(text),
                               'PubMed': 'https://pubmed.ncbi.nlm.nih.gov/?term=' + url_quote(text),
                               'Google Scholar': 'https://scholar.google.com/scholar?q=' + url_quote(text)}})
    return kept


def statements(text, count):
    """[{text, quotes}] of «One thing [1]. Another [2][3].»; every statement with its quotation and none left over."""
    if count == 1 and '[EZ:' not in text and not REFERENCE.search(text):
        text += ' [1]'
    if '[EZ:' in text:
        raise ContractError('En --text cada afirmación termina en [1], [2]… según el orden de los --quote; el marcador [EZ:…] va solo '
                            'en --quote.')
    parts, start = [], 0
    for match in REFERENCE.finditer(text):
        written = text[start:match.start()].strip()
        if not written:
            raise ContractError('Hay una referencia sin frase delante. Escribe la afirmación y después su [n].')
        if len(written.split()) > STATEMENT_WORDS:
            raise ContractError(f'Una afirmación pasa de {STATEMENT_WORDS} palabras: pártela, cada una con su [n].')
        parts.append({'text': written + match[2], 'quotes': sorted({int(n) for n in re.findall(r'\d+', match[1])})})
        start = match.end()
    if re.search(r'\w', text[start:]):
        raise ContractError(f'«{text[start:].strip()[:80]}» no dice de qué frase sale. Termina cada afirmación con [1], [2]… según '
                            'el orden de los --quote, o quítala.')
    named = {n for part in parts for n in part['quotes']}
    if named != set(range(1, count + 1)):
        raise ContractError(f'Las referencias del texto deben ser exactamente de [1] a [{count}], una por cada --quote.')
    return parts


def answer(root, project, question, text=None, quotes=(), missing=None, search=(), not_found=False):
    from .knowledge import numbers
    path = record_path(root, project, question)
    if not path.exists():
        raise ContractError('Primero busca esta misma pregunta con ez find: una respuesta sale de lo leído, no de memoria.')
    sources = library(root, project)
    quotes, missing, text = list(quotes or ()), (missing or '').strip(), (text or '').strip()
    if not_found and (quotes or text):
        raise ContractError('--not-found va sin --text ni --quote. Si una parte sí está, usa --text, --quote y --missing.')
    if not not_found and not (quotes and text):
        raise ContractError('Una respuesta lleva --text y al menos un --quote. Si los artículos no lo dicen, usa --not-found.')
    suggested = searches(search)
    if not_found or missing:
        if not missing:
            raise ContractError('Di qué falta con --missing, en las palabras de la persona.')
        if not any(s['english'] for s in suggested):
            raise ContractError('Suma una búsqueda para conseguir lo que falta con --search, al menos una en inglés: casi '
                                'toda la bibliografía está en ese idioma.')
    checked = [check_quote(root, sources, given) for given in quotes]
    if checked:
        parts, years = statements(text, len(checked)), {s['content_sha256']: str(s.get('year')) for s in sources}
        for part in parts:
            # The year of a cited work may appear in the text; every other number has to come from its own quotation.
            mine = [checked[n - 1] for n in part['quotes']]
            held = {n for q in mine for n in q['numbers']} | numbers(question) | {years[q['source']['content_sha256']] for q in mine}
            loose = sorted(numbers(part['text']) - held)
            if loose:
                raise ContractError('Estos números no están en la frase que cita su afirmación: ' + ', '.join(loose) + '. Cita la '
                                    'frase que los trae, o escríbelos como los escribe el artículo.')
    with lock(folder(root, project)):
        record = load(path)
        if not_found and len(record['searched']) < 2:
            raise ContractError('Antes de decir que no está, busca con al menos dos formulaciones en el idioma de los '
                                'artículos: ez find con --terms, una por formulación.')
        for key in ('text', 'parts', 'quotes', 'missing', 'suggested'):
            record.pop(key, None)
        record.update(question=question, status='not_found' if not_found else 'partial' if missing else 'answered',
                      answered_at=now(), corpus=sorted(s['content_sha256'] for s in sources))
        if checked:
            record.update(text=text, parts=parts, quotes=checked)
        if missing:
            record.update(missing=missing, suggested=suggested)
        save(path, record)
    page, _ = write_page(root, project)
    result, left = served(root, sources, record), unrecorded(root, project)
    reviews = [near['citation'] for near in result.get('not_cited', []) if near.get('review')]
    return dict(result, kind='answer', project=project, page_link=page, **({'searched_without_outcome': left} if left else {}),
                must_do=(('Antes de entregarla: ' + '; '.join(reviews) + ' reúne varios estudios sobre este tema y tu respuesta no lo '
                          'cita. Léelo y, si dice algo distinto, regístrala de nuevo con su frase. ' if reviews else '')
                         + 'Dile a la persona la respuesta con cada artículo, su página y la frase exacta, y su marcador. '
                         if checked else 'Dile a la persona, sin rodeos, que no lo encontraste en sus artículos y qué falta. ')
                + ('Ofrécele la búsqueda de suggested para conseguirlo. ' if missing else '')
                + 'No agregues nada de memoria.'
                + (' not_cited son artículos cercanos al tema que la respuesta no usa: si alguno halló algo distinto de lo que '
                   'dice, regístrala de nuevo con su frase antes de entregarla.' if result.get('not_cited') else '')
                + (' searched_without_outcome son preguntas buscadas sin resultado registrado: si la persona las hizo, regístralas.'
                   if left else '')
                + (' Antes, haz leer lo que escribiste contra sus frases: ez check --project ' + project + ' (sección «Preguntarle '
                   'a la bibliografía propia»).' if checked else ''),
                next_action=(f'Si quiere sumar lo que falta: ez research "{question}" --project {project} --plan-only, y arma '
                             'el plan con las búsquedas de suggested: '
                             + ' '.join(f'--query openalex:"{s["query"]}"' for s in suggested if s['english'])
                             if missing else 'Entrega la respuesta y ofrécele la página con todas sus preguntas (page_link).'))


def served(root, sources, record):
    """A saved answer, its sentences looked for again in the PDFs as they are today."""
    kept, lost = [], 0
    for quote in record.get('quotes', []):
        try:
            kept.append(check_quote(root, sources, f'{quote["marker"]}: {quote["quote"]}'))
        except ContractError:
            lost += 1
    corpus = {s['content_sha256'] for s in sources}
    value = {'question': record['question'], 'status': record['status'], 'answered_at': record['answered_at'],
             'searched': record['searched'], 'articles_searched': len(record['corpus']),
             'articles_added_since': len(corpus - set(record['corpus']))}
    if record['status'] != 'not_found':
        if not kept or lost:
            # Without all its sentences the text may say more than what is left supports.
            return dict(value, status='broken', problem='Una frase citada ya no se encuentra en su PDF: vuelve a preguntar.')
        value.update(text=record['text'], parts=[dict(part, reading=part.get('reading') or {'state': 'pending'}) for part in record['parts']],
                     quotes=[{k: v for k, v in q.items() if k != 'numbers'} for q in kept], must_tell=LIMITATION)
    else:
        value['must_tell'] = (f'No encontrado en lo buscado: {len(record["corpus"])} artículos, '
                              f'{len(record["searched"])} formulaciones. No prueba que ningún artículo lo diga.')
    if record.get('missing'):
        value.update(missing=record['missing'], suggested=record['suggested'])
    cited, held = {q['source']['content_sha256'][:12] for q in record.get('quotes', [])}, {s['content_sha256'][:12]: s for s in sources}
    named = {key: about(source) for key, source in held.items()}
    near = [(named[key], held[key]) for key in record.get('about_it', []) if key in named and key not in cited]
    if near and record['status'] != 'not_found':
        value['not_cited'] = [{'citation': name['citation'], 'title': name['title'],
                               **({'review': True} if is_review(root, source) else {})} for name, source in near]
    return value


def unrecorded(root, project):
    """Questions searched whose outcome nobody registered: an agent answering several can drop one without noticing."""
    left = []
    for path in sorted(folder(root, project).glob('*.json')):
        try:
            record = load(path)
        except (ContractError, OSError, ValueError):
            continue
        if record.get('project') == project and record.get('question') and not record.get('status') and not asked_before(
                root, project, record['question'], record.get('about_it', [])):
            left.append(record['question'])
    return left


def saved(root, project, sources):
    rows, damaged = [], 0
    for path in sorted(folder(root, project).glob('*.json')):
        try:
            record = load(path)
        except (ContractError, OSError, ValueError):
            damaged += 1
            continue
        if record.get('status') and record.get('project') == project:
            rows.append(served(root, sources, record))
    return sorted(rows, key=lambda r: r['answered_at'], reverse=True), damaged


READINGS = {'pending': 'Redacción del agente, sin segunda lectura', 'faithful': 'Una segunda lectura la halló fiel a su frase',
            'differs': 'Una segunda lectura la objeta'}


def check(root, project, verdicts=()):
    """What the answers say beside the sentences they quote, for a second reader, and what that reader found.

    The question is left out on purpose: the reader judges whether one says what the other does, and knowing what the
    person wanted to hear only gets in the way. The start of the article goes in because a word on its own can be read in two
    ways («terms» are not the school's when the article is about definitions), and because who took part and how is
    usually there and not in the sentence: without it a reader objected 16 of 39 true statements (2026-12-25).
    """
    from .themes import front
    from .vault import page_cache
    sources = library(root, project)
    by_hash = {s['content_sha256']: s for s in sources}
    given = {}
    for verdict in verdicts or ():
        match = re.fullmatch(r'\s*([0-9a-f]{16})\s*:\s*(?:(fiel)|no\s*:\s*(\S.*))\s*', verdict, re.S)
        if not match:
            raise ContractError('Cada --verdict es "<id>: fiel" o "<id>: no: <qué dice de más, de menos o distinto>".')
        given[match[1]] = {'state': 'faithful', 'read_at': now()} if match[2] else {
            'state': 'differs', 'reason': ' '.join(match[3].split()), 'read_at': now()}
    pending, objected, known, starts = [], [], set(), {}
    with lock(folder(root, project)):
        for path in sorted(folder(root, project).glob('*.json')):
            record = load(path)
            if not record.get('parts') or served(root, sources, record)['status'] == 'broken':
                continue
            changed = False
            for number, part in enumerate(record['parts']):
                quotes = [record['quotes'][n - 1] for n in part['quotes']]
                # The id is of what is read: another wording or another quotation is another pair, still unread.
                pair = digest([record['question'], number, part['text'], [q['quote'] for q in quotes]])[:16]
                known.add(pair)
                if pair in given:
                    part['reading'], changed = given[pair], True
                reading = part.get('reading') or {'state': 'pending'}
                if reading['state'] == 'differs':
                    objected.append({'question': record['question'], 'text': part['text'], 'reason': reading['reason']})
                elif reading['state'] == 'pending':
                    for q in quotes:
                        sha = q['source']['content_sha256']
                        starts.setdefault(sha[:12], front(page_cache(root, by_hash[sha])))
                    pending.append({'id': pair, 'text': part['text'], 'quotes': [
                        {'quote': q['quote'], 'article': q['source']['content_sha256'][:12]} for q in quotes]})
            if changed:
                save(path, record)
    unknown = sorted(set(given) - known)
    if unknown:
        raise ContractError('Estos pares ya no existen, quizá la respuesta cambió: ' + ', '.join(unknown) + '. Pide la lista otra vez.')
    page, _ = write_page(root, project)
    return {'kind': 'check', 'project': project, 'pending': pending, 'article_starts': starts, 'objected': objected, 'page_link': page,
            'must_do': ('Que los lea otro lector si puedes iniciar uno (un subagente, sin la pregunta ni tu conversación); si no, '
                        'léelos tú. Para cada par, lo que text dice que se halló tiene que estar en sus quotes: misma relación y '
                        'sentido, medida, excepciones y cautela. El contexto (quiénes, material, diseño, autores) puede venir de '
                        'article_starts, el comienzo de ese artículo, que también dice en qué sentido usa cada palabra. Resumir está '
                        'bien. Es «no» si agrega un hallazgo, lo invierte, lo generaliza, lo afirma con más seguridad, traduce mal o '
                        'da un contexto que el comienzo contradice; si el contexto solo no aparece ahí, es fiel.' if pending else
                        'Todo lo escrito tiene segunda lectura.')
            + (' Lo de objected no se lo cuentes a la persona como hallazgo: corrígelo con ez answer.' if objected else ''),
            'next_action': (f'ez check --project {project} --verdict "<id>: fiel" --verdict "<id>: no: <motivo>"' if pending else
                            f'Corrige con ez answer "<question>" --project {project}, con las mismas frases y otra redacción.'
                            if objected else 'Entrega la respuesta.')}


def reference_list(pages):
    """The text a work prints as its references: what body_pages leaves out."""
    body = body_pages(pages)
    return '\n'.join(page or '' for number, page in enumerate(pages, 1) if body[number] != page)


MAP_VERSION = 2


def chart_of(root, project, sources):
    """The map, made again only when the articles change: with hundreds of them it takes longer than an answer."""
    path = Path(root) / 'answers' / f'map-{digest(project)[:16]}.json'
    corpus = digest([MAP_VERSION, sorted([s['source_id'], s['content_sha256'], s.get('title') or ''] for s in sources)])
    try:
        held = load(path)
        if held.get('corpus') == corpus:
            return held['chart']
    except (ContractError, OSError, ValueError):
        pass
    chart = survey(root, sources)
    save(path, {'corpus': corpus, 'chart': chart})
    return chart


def survey(root, sources):
    """The map of a bibliography: its subjects, how each work was done, who cites whom and what they all cite."""
    from .themes import absent_works, survey as themes_of
    from .vault import page_cache
    from .words import plain_words
    pages_of = {}
    for source in sources:
        try:
            pages_of[source['source_id']] = page_cache(root, source)
        except ContractError:
            pages_of[source['source_id']] = []
    references = {source_id: reference_list(pages) for source_id, pages in pages_of.items()}
    joined = {source_id: ''.join(plain_words(text)) for source_id, text in references.items()}
    inside = {}
    for source in sources:
        title = ''.join(plain_words(source.get('title')))
        inside[source['source_id']] = sum(title in text for other, text in joined.items()
                                          if other != source['source_id']) if len(title) >= 25 else 0
    return dict(themes_of(pages_of), cited_inside=inside,
                absent=absent_works(references, [s.get('title') for s in sources],
                                    fronts=[pages[0][:1500] for pages in pages_of.values() if pages]))


STYLE = '''
:root{--ink:#1d2321;--soft:#5c6663;--line:#d9dedb;--paper:#fff;--ground:#f5f7f6;--mark:#fff1b8;--ok:#1f6b4f;--gap:#9a4a12}
@media(prefers-color-scheme:dark){:root{--ink:#e7ecea;--soft:#9aa5a1;--line:#38413e;--paper:#1e2422;--ground:#151a18;--mark:#5a4a12;--ok:#7fcfae;--gap:#f0ab76}}
*{box-sizing:border-box}body{margin:0;background:var(--ground);color:var(--ink);font:17px/1.55 system-ui,sans-serif}
main{max-width:820px;margin:0 auto;padding:32px 16px 64px}h1{font-size:30px;line-height:1.2;margin:0 0 6px}h2{font-size:21px;margin:40px 0 12px}
p{margin:0 0 10px}.soft{color:var(--soft);font-size:15px}input{width:100%;font:inherit;padding:11px 13px;margin-top:18px;border:1px solid var(--line);border-radius:8px;background:var(--paper);color:var(--ink)}
article{background:var(--paper);border:1px solid var(--line);border-radius:10px;padding:18px 20px;margin:0 0 14px}article h3{font-size:18px;line-height:1.35;margin:0 0 8px}
.state{font-size:14px;font-weight:600;color:var(--ok);margin:0 0 4px}.gap .state,.broken .state,.objected{color:var(--gap)}
blockquote{margin:14px 0 0;padding:0 0 0 14px;border-left:3px solid var(--line)}.missing{margin-top:14px}blockquote mark{background:var(--mark);color:inherit;padding:1px 2px}
a{color:inherit;text-underline-offset:3px}.where{font-size:15px;margin:6px 0 0}ul{list-style:none;padding:0;margin:0}li{padding:12px 0;border-top:1px solid var(--line)}
nav{display:flex;flex-wrap:wrap;gap:8px;margin:0 0 12px}nav button{font:inherit;font-size:15px;padding:6px 12px;border:1px solid var(--line);border-radius:8px;background:var(--paper);color:var(--ink);cursor:pointer}
nav button[aria-pressed=true]{background:var(--ok);border-color:var(--ok);color:var(--paper)}a:focus-visible,button:focus-visible,input:focus-visible{outline:3px solid var(--ok);outline-offset:2px}[hidden]{display:none}
'''
FILTER = '''
const box=document.querySelector('input'),none=document.querySelector('#none'),buttons=[...document.querySelectorAll('nav button')];
const plain=t=>t.normalize('NFD').replace(/[\\u0300-\\u036f]/g,'').toLowerCase();
function filter(){const words=plain(box.value).split(/\\s+/).filter(Boolean),on=buttons.find(b=>b.ariaPressed==='true');let shown=0;
document.querySelectorAll('[data-row]').forEach(r=>{const groups=r.dataset.groups;
r.hidden=!words.every(w=>plain(r.textContent).includes(w))||!!(on&&groups!==undefined&&!groups.split(' ').includes(on.dataset.group));shown+=!r.hidden});none.hidden=shown>0}
box.addEventListener('input',filter);
buttons.forEach(b=>b.addEventListener('click',()=>{const on=b.ariaPressed!=='true';buttons.forEach(o=>o.ariaPressed=String(o===b&&on));filter();
if(on)document.querySelector('#articulos').scrollIntoView()}));
'''


def write_page(root, project):
    """The person's own page: what they asked with its sentences, what is missing with its search, and every article."""
    from .library import locate_pdf
    from .workspace import link, project_dir
    sources = library(root, project)
    rows, damaged = saved(root, project, sources)
    by_hash = {s['content_sha256']: s for s in sources}
    chart = chart_of(root, project, sources)
    inside = chart['cited_inside']

    def pdf_link(source, page=None):
        path = locate_pdf(source, root)
        return escape(link(path) + (f'#page={page}' if page else ''), quote=True) if path else None

    def anchor(href, text):
        return f'<a href="{href}">{escape(text)}</a>' if href else escape(text)

    def written(row, several):
        parts = row.get('parts', [])
        text = ' '.join(escape(p['text']) + (f'<sup>{", ".join(map(str, p["quotes"]))}</sup>' if several else '') for p in parts)
        notes = ''.join(f'<p class="where objected">{READINGS["differs"]}: «{escape(p["text"])}» {escape(p["reading"]["reason"])}</p>'
                        for p in parts if p['reading']['state'] == 'differs')
        states = {p['reading']['state'] for p in parts}
        if states and not notes:
            notes = f'<p class="where soft">{READINGS["pending" if "pending" in states else "faithful"]}.</p>'
        return (f'<p>{text}</p>' if text else '') + notes

    used, answered, gaps = {}, [], []
    for row in rows:
        quotes, several = '', len(row.get('quotes', [])) > 1
        for number, q in enumerate(row.get('quotes', []), 1):
            source = by_hash[q['source']['content_sha256']]
            used[source['source_id']] = used.get(source['source_id'], 0) + 1
            kind = '' if q['source']['source_kind'] == 'article' else SOURCE_KINDS[q['source']['source_kind']] + ' · '
            quotes += (f'<blockquote>{f"<b>{number}</b> " if several else ""}<mark>{escape(q["quote"])}</mark><p class="where">{escape(kind)}'
                       + anchor(pdf_link(source, q['page']), f'{q["source"]["citation"]}, página {q["page"]}')
                       + f'<br><span class="soft">{escape(q["source"]["title"] or "")}</span>'
                       + ('<br><span class="soft">La frase nombra otros trabajos: fíjate si el hallazgo es de ellos.</span>'
                          if q.get('names_other_work') else '') + '</p></blockquote>')
        missing = ''
        if row.get('missing'):
            missing = f'<p class="missing"><strong>Falta:</strong> {escape(row["missing"])}</p>' + ''.join(
                f'<p class="where">Para conseguirlo, busca <strong>{escape(s["query"])}</strong> en '
                + ', '.join(anchor(escape(url, quote=True), name) for name, url in s['links'].items()) + '</p>'
                for s in row['suggested'])
        since = row['articles_added_since']
        if since and row['status'] != 'answered':
            missing += f'<p class="where">Sumaste {since} artículo{"s" if since > 1 else ""} desde entonces: vuelve a preguntarlo.</p>'
        state = STATUSES.get(row['status'], 'Hay que volver a preguntarla')
        css = 'gap' if row['status'] == 'not_found' else 'broken' if row['status'] == 'broken' else 'ok'
        if row.get('not_cited'):
            missing += ('<details class="where"><summary>Otros artículos tuyos cercanos al tema, que esta respuesta no cita</summary><ul>'
                        + ''.join(f'<li>{escape(near["citation"])}: {escape(near["title"] or "")}</li>' for near in row['not_cited'])
                        + '</ul></details>')
        note = row.get('problem') or (row['must_tell'] if row['status'] == 'not_found' else '')
        (gaps if css != 'ok' else answered).append(
            f'<article class="{css}" data-row><p class="state">{state}</p><h3>{escape(row["question"])}</h3>'
            + written(row, several) + quotes + missing
            + (f'<p class="soft">{escape(note)}</p>' if note else '') + '</article>')
    groups = [*chart['themes'], *chart['designs']]
    member = {source['source_id']: [n for n, group in enumerate(groups) if source['source_id'] in group['articles']] for source in sources}

    def buttons(kind):
        return '<nav>' + ''.join(f'<button type="button" aria-pressed="false" data-group="{groups.index(group)}">{escape(group["name"])} '
                                 f'({len(group["articles"])})</button>' for group in chart[kind]) + '</nav>'

    overview = ''
    if chart['themes']:
        common = ('Casi todos hablan de ' + ', '.join(chart['common'][:4]) + '. ') if chart['common'] else ''
        overview += (f'<h2>De qué hablan</h2><p class="soft">{escape(common)}Elige un tema para ver sus artículos. Los temas son las '
                     'palabras clave que imprimieron los autores; estar en un tema es nombrarlo varias veces, no tratarlo a fondo.</p>'
                     + buttons('themes'))
    if chart['designs']:
        overview += '<h2>Cómo trabajaron</h2><p class="soft">Según lo que dice el comienzo de cada artículo.</p>' + buttons('designs')
    absent = ''.join(f'<li data-row>{escape(work["title"])} ({work["year"]})<br><span class="soft">Lo citan {len(work["cited_by"])} de tus '
                     f'{len(sources)} artículos · búscalo en ' + ', '.join(anchor(escape(url, quote=True), name)
                     for name, url in searches([work['title']])[0]['links'].items()) + '</span></li>' for work in chart['absent'])
    items = ''
    for source in sorted(sources, key=lambda s: (-inside[s['source_id']], -used.get(s['source_id'], 0), str(s.get('title')))):
        name, times, cites = about(source), used.get(source['source_id'], 0), inside[source['source_id']]
        mine = member[source['source_id']]
        notes = [name['citation']] if name['citation'] != source.get('title') else ['sin autor ni año confirmados']
        if cites:
            notes.append(f'citado por {cites} de tus otros artículos')
        if times:
            notes.append(f'{times} frase{"s" if times > 1 else ""} en tus respuestas')
        items += (f'<li data-row data-groups="{" ".join(map(str, mine))}">{anchor(pdf_link(source), source.get("title") or source["source_id"])}'
                  f'<br><span class="soft">{escape(" · ".join(notes))}'
                  + (f'<br>{escape(", ".join(groups[n]["name"] for n in mine[:5]))}' if mine else '') + '</span></li>')
    html = ('<!DOCTYPE html><html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
            f'<title>Bibliografía: {escape(project)}</title><style>{STYLE}</style></head><body><main>'
            f'<h1>Lo que dicen tus artículos</h1><p class="soft">Proyecto {escape(project)}: {len(sources)} artículos'
            + (f'. Preguntas: {len(answered)} con respuesta y {len(gaps)} sin responder' if rows else '') + '.</p>'
            '<input type="search" aria-label="Filtrar" placeholder="Filtrar por palabra, autor o año">'
            '<p id="none" class="soft" hidden>Nada coincide aquí. Esto filtra lo ya preguntado; una pregunta nueva se la haces a EZ.</p>'
            + ('<h2>Preguntas respondidas</h2>' + ''.join(answered) + f'<p class="soft">{escape(LIMITATION)}</p>' if answered else '')
            + ('<h2>Lo que falta en tu bibliografía</h2>' + ''.join(gaps) if gaps else '')
            + (f'<p class="soft">{damaged} registros dañados no se muestran.</p>' if damaged else '')
            + overview + ('<h2>Lo que tus artículos citan y no tienes</h2><p class="soft">Buscado por su título en las listas de referencias. Que '
               f'muchos lo citen no dice que te haga falta, y puede faltar alguna de título muy corto.</p><ul>{absent}</ul>' if absent else '')
            + f'<h2 id="articulos">Tus artículos</h2><p class="soft">Primero los que más citan los demás.</p><ul>{items}</ul>'
            f'</main><script>{FILTER}</script></body></html>')
    target = project_dir(root, project) / 'bibliografia.html'
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(html, encoding='utf-8')
    return link(target), chart
