"""Ask your own bibliography: the article, the page and the exact sentence, or a plain «not found» with a search.

Retrieval compares words and cannot tell a page that answers from one that only talks about the subject: every
lexical measure tried read neighbouring questions as covered (docs/evaluation/recall-v3-2026-12-24.md). So the
verdict is not computed here. find() gives one row per article, every one of them, and answer() keeps an account of
what was decided about each: cited, or set aside with a reason. It was built after an audit in which the agent threw
away a search that showed ten passages without saying that there were more, and in which EZ registered a false «it is
not there» that nobody had read for (docs/evaluation/auditoria-pdfs-propios-2026-12-26/diagnostico.md).

    answered    every sentence quoted is on the page it names, outside the reference list, and every number of
                the answer is in a quoted sentence
    partial     the same, plus what the articles do not say
    not_found   only after at least two formulations and a decision on every article that matches them, with the
                nearest thing found if there is one, and a search in English to get what is missing

Each statement of the answer names the quotation it comes from, and its numbers have to be in that one. Whether it
says the same as the quotation takes a reader: check() hands the pairs to a second one, without the question, and no
answer is ready to deliver until somebody has read them.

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
# Passages shown per article, their length in words, and the characters of a batch: a terminal cuts at 30.000.
PASSAGES, PASSAGE_WORDS, BATCH, CLAIMS = 3, 34, 24000, 4
# How much of one formulation, weighing each word by how rare it is, a passage holds for its article to need a decision.
# On 90 facts of 47 articles 0,30 misses 1 and leaves out seven in ten articles about something else (2026-12-27).
MATCH = 0.30
# From here on an article is set aside with a reason of its own. A review that said «there is no consensus» on the very question went out
# in one reason for thirty articles, «mentions it in passing, measures one size or does not deal with it» (2026-12-27).
STRONG, SHARED = 0.50, 3
MARKER = re.compile(r'\s*\[?(?:EZ:)?(?:pdf-)?([0-9a-f]{6,12})[\s-]*p(\d+)\]?\s*:\s*(.+)', re.S)
SET_ASIDE = re.compile(r'\s*(\S.*?)\s*:\s*((?:[0-9a-f]{6,12}\b[\s,;]*)+)', re.S)
REFERENCE = re.compile(r'\s*((?:\[\d+\]\s*)+)([.;,:]?)')
STATEMENT_WORDS = 60
# The digits of «TiO2», «C60» or «MIL-101» are part of a name: an answer about them was refused for a loose 2 (2026-12-27).
NAME = re.compile(r'\b(?=[^\W\d_]*[A-Z])[^\W\d_]+-?\d\w*')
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


def ids(sources):
    """{content hash: the short name the agent writes for that article}, as long as it needs to be to be only one."""
    hashes = [s['content_sha256'] for s in sources]
    size = next(n for n in range(6, 65) if len({h[:n] for h in hashes}) == len(set(hashes)))
    return {h: h[:size] for h in hashes}


def start_of(root, source, limit=160):
    """How the article begins, for one that has no confirmed record and would otherwise be called like its file: an agent
    passed over «1.4001304», whose first line was the answer to the question (2026-12-27)."""
    from .vault import page_cache
    if source.get('identity_basis') != 'user_file' and source.get('title'):
        return None
    try:
        return ' '.join((page_cache(root, source) or [''])[0].split())[:limit] or None
    except ContractError:
        return None


def names(root, source):
    """What an article is called in a list: its citation and title, or its file and how it begins."""
    start = start_of(root, source)
    return {'citation': about(source)['citation'], **({'starts_with': start} if start else {'title': source.get('title')})}


def texts(root, project, sources):
    """A folder with the text of every article, page by page, as EZ reads it: an agent that wants to look for something its
    own way searches here, and what it copies from here is what check_quote compares with."""
    from .vault import page_cache
    target, held = Path(root) / 'answers' / f'texts-{digest(project)[:16]}', ids(sources)
    target.mkdir(parents=True, exist_ok=True)
    kept = set()
    for source in sources:
        try:
            pages = page_cache(root, source)
        except ContractError:
            continue
        name, body = held[source['content_sha256']], body_pages(pages)
        lines = [f'{name} | {about(source)["citation"]} | {source.get("title") or ""}']
        for number, page in enumerate(pages, 1):
            lines += [f'\n===== {name}-p{number}' + ('' if body[number].strip() or not (page or '').strip() else ' (lista de referencias)')
                      + ' =====', page or '']
        path, content = target / f'{name}.txt', '\n'.join(lines).replace('\r\n', '\n').replace('\r', '\n').encode('utf-8', 'replace')
        kept.add(path.name)
        if not path.exists() or path.read_bytes() != content:
            path.write_bytes(content)
    for path in target.glob('*.txt'):
        if path.name not in kept:
            path.unlink()
    return str(target)


def alike(one, other):
    """Two questions that share half of their words."""
    from .words import plain_words
    one, other = ({word for word in plain_words(text) if len(word) > 3} for text in (one, other))
    return bool(one and other) and len(one & other) * 2 >= len(one | other)


def asked(root, project, question):
    """Every other question already answered here, the last ones first. Whether one is this same question in other words is for
    the agent to see: «adultos mayores» and «viejos» have no word in common (2026-12-25)."""
    rows = []
    for path in folder(root, project).glob('*.json'):
        try:
            record = load(path)
        except (ContractError, OSError, ValueError):
            continue
        if record.get('status') and record['question'] != question:
            rows.append((record['answered_at'], record['question']))
    return [text for _, text in sorted(rows, reverse=True)][:40]


def rank(root, project, sources, formulations):
    """[(match, source, {page: (match, passage)})] of every article with some word of a formulation, best first, and what could
    not be read. The match of an article is its best passage with its best formulation, from 0 to 1."""
    from collections import Counter
    from math import log
    from .vault import pdf_chunks, words
    chunks, issues = [], []
    for source in sources:
        try:
            chunks += [(source, c) for c in pdf_chunks(root, project, [source]) if not c['in_references']]
        except ContractError as exc:
            issues.append({'source_id': source['source_id'], 'problem': str(exc)})
    bags = [set(c['words'] if 'words' in c else words(c['text'])) for _, c in chunks]
    frequency = Counter(word for bag in bags for word in bag)
    weight = {word: log(1 + (len(bags) - n + 0.5) / (n + 0.5)) for word, n in frequency.items()}
    wanted = [{word: weight[word] for word in words(text) if word in weight} for text in formulations]
    best = {}
    for (source, chunk), bag in zip(chunks, bags):
        match, query = max(((sum(w for word, w in query.items() if word in bag) / sum(query.values()), number)
                            for number, query in enumerate(wanted) if query), default=(0, 0))
        if match > 0:
            pages = best.setdefault(source['source_id'], (source, {}))[1]
            if match > pages.get(chunk['page'], (0,))[0]:
                pages[chunk['page']] = (match, chunk['text'], wanted[query])
    rows = [(max(match for match, *_ in pages.values()), source, pages) for source, pages in best.values()]
    return sorted(rows, key=lambda row: (-row[0], row[1]['source_id'])), issues


def excerpt(text, query):
    """The part of a passage that holds most of what was searched: rows for every article leave no room for all of it."""
    from .vault import words
    tokens = text.split()
    if len(tokens) <= PASSAGE_WORDS:
        return text
    held = [{word for word in words(token) if word in query} for token in tokens]
    start = max(range(len(tokens) - PASSAGE_WORDS + 1),
                key=lambda n: sum(query[word] for word in set().union(*held[n:n + PASSAGE_WORDS])))
    return ' '.join(tokens[start:start + PASSAGE_WORDS])


def find(root, project, question, formulations=(), again=False, start=0, new=False):
    """One row per article for a question, searched in each formulation given. Records which articles need a decision."""
    from .vault import bm25, records, verified, words
    path = record_path(root, project, question)
    formulations = [' '.join(f.split()) for f in formulations or () if f and f.strip()]
    sources = library(root, project)
    earlier, previous = load(path) if path.exists() else {}, None
    # Asked before the articles are shown: with them already in hand the agent went over all of it again (2026-12-27).
    if not earlier and not (new or again or start) and (others := asked(root, project, question)):
        return {'kind': 'find', 'project': project, 'question': question, 'asked_before': others,
                'must_do': 'Estas preguntas ya están respondidas en este proyecto. Mira si una pide lo mismo con otras palabras.',
                'next_action': 'Si una es la misma: ez find con ese texto, y entrega lo guardado. Si ninguna lo es: repite este comando con --new.'}
    if earlier.get('status') and not again:
        previous = served(root, sources, earlier)
        if previous['ready'] and not previous['articles_added_since']:
            return {'kind': 'find', 'project': project, 'question': question, 'already_answered': delivery(root, sources, previous),
                    'must_do': 'Ya está respondida y la revisión está completa: los artículos son los mismos, account dice por qué quedó '
                               'afuera cada uno, otro lector comparó cada afirmación con su frase y EZ acaba de comprobar que siguen en su '
                               'página. Volver a revisarlos repite ese trabajo y hace esperar a la persona. Dale esta respuesta con sus '
                               'frases y dile que es la que quedó guardada, y de qué fecha.',
                    'next_action': 'Entrégala ahora. Solo si la persona pide buscarla de nuevo: ez find con --again y --terms.'}
    rows, issues = rank(root, project, sources, formulations or [question])
    held = ids(sources)
    matched = [row for row in rows if row[0] >= MATCH]
    with lock(folder(root, project)):
        record = load(path) if path.exists() else {'project': project, 'question': question, 'searched': []}
        if formulations or 'matched' not in record:
            record['matched'] = sorted({*(record.get('matched') or [] if record.get('by_terms') else []),
                                        *(source['content_sha256'] for _, source, _ in matched)})
            record['strong'] = {**(record.get('strong') or {} if record.get('by_terms') else {}), **{
                source['content_sha256']: sorted(sorted(pages, key=lambda page: (-pages[page][0], page))[:PASSAGES])
                for match, source, pages in matched if match >= STRONG}}
            record['by_terms'] = bool(formulations)
        record['searched'] = list(dict.fromkeys([*record['searched'], *formulations]))
        record['searched_at'] = now()
        save(path, record)
    # What was already decided is not listed again, unless the person asked to search anew.
    decided = set() if again else {*record.get('set_aside', {}), *(q['source']['content_sha256'] for q in record.get('quotes', []))}
    listed = [row for row in matched if row[1]['content_sha256'] not in decided]
    articles, size = [], 0
    for match, source, pages in listed[start:]:
        best = sorted(pages, key=lambda page: (-pages[page][0], page))[:PASSAGES]
        row = {'id': held[source['content_sha256']], **names(root, source), **({'strong': True} if match >= STRONG else {}),
               'passages': [f'p{page}: {excerpt(*pages[page][1:])}' for page in best]}
        size += len(str(row))
        if articles and size > BATCH:
            break
        articles.append(row)
    left = len(listed) - start - len(articles)
    claims, known = [], records(root, project, verify=False)
    scores = bm25(set(words(' '.join([question, *formulations]))), [words(' '.join([r['text'], r['context'] or ''])) for r in known])
    for score, row in sorted(zip(scores, known), key=lambda pair: -pair[0]):
        if score <= 0 or len(claims) == CLAIMS:
            break
        if verified(row, root):
            claims.append({'marker': row['marker'], 'citation': row['citation'], 'text': row['text'],
                           'passages': [{'page': p['page'], 'text': p['text'],
                                         'source_id': (p['source'] or {}).get('source_id')} for p in row['passages'][:2]]})
    others = [] if start else [f'{held[s["content_sha256"]]} {names(root, s).get("starts_with") or about(s)["citation"]}'[:90] for s in sources
                               if s['content_sha256'] not in {*record['matched'], *decided}]
    same = ' '.join(f'--terms "{text}"' for text in formulations)
    batch = f'ez find "{question}" --project {project} {same} --from {start + len(articles)}' + (' --again' if again else '')
    return {'kind': 'find', 'project': project, 'question': question, 'articles_searched': len(sources) - len(issues),
            'matching': len(listed), 'shown': f'{start + 1}-{start + len(articles)}' if articles else '0',
            **({'next_batch': batch} if left else {}), 'texts': texts(root, project, sources),
            **({'already_answered': delivery(root, sources, previous)} if previous else {}),
            'articles': articles, **({'barely_match': others} if others else {}), **({'claims': claims} if claims else {}),
            **({'integrity_issues': issues} if issues else {}),
            'must_do': ('Cada fila es un artículo que coincide con lo buscado, con sus mejores fragmentos: coincidir no es responder. '
                        'Decide sobre todos: o va en la respuesta con su frase, también si contradice a los demás, o queda descartado con '
                        'su motivo; los strong son los que más coinciden y cada uno lleva el suyo. Distingue lo que el artículo halló de lo que cuenta de otros. Para leer las páginas o buscar a tu '
                        'manera, texts tiene un archivo por artículo (<id>.txt, con cada página marcada). barely_match casi no '
                        'coinciden: mira si alguno te suena por el título.'),
            'next_action': ((f'Quedan {left} artículos sin mostrar: sigue con next_batch antes de responder. ' if left else '')
                            + ('Busca otra vez con --terms, al menos dos formulaciones en el idioma de los artículos, con sinónimos y el '
                               'término técnico. ' if len(record['searched']) < 2 else '')
                            + f'Registra: ez answer "<la misma pregunta>" --project {project} --text "<afirmación corta> [1]. <otra> [2]." '
                            '--quote "<id>-p<página>: <frase exacta>" (una por artículo que responda) --set-aside "<motivo>: <id>, <id>" '
                            '(los demás de articles). Si falta algo, suma --missing "<qué>" y --search "<búsqueda en inglés>"; si no está, '
                            'también --not-found.')}


def named(sources, name):
    """The article an id names, or a refusal."""
    found = [s for s in sources if s['content_sha256'].startswith(name)]
    if len(found) != 1:
        raise ContractError(f'{name} ' + ('nombra a más de un artículo: escribe más letras.' if found else 'no es un artículo de este proyecto.'))
    return found[0]


def check_quote(root, sources, given):
    """A quotation with its article and page, or a refusal that says what is wrong with it."""
    from .knowledge import numbers
    from .local_pdf import locate
    from .vault import page_cache, pdf_marker
    match = MARKER.fullmatch(given)
    if not match:
        raise ContractError(f'«{given[:60]}» no tiene la forma "<id>-p<página>: <frase exacta>", con el id que dio ez find.')
    sha12, page, text = match[1], int(match[2]), ' '.join(match[3].strip().strip('«»"“”').split())
    source = named(sources, sha12)
    if len(text.split()) < 6:
        raise ContractError(f'«{text}» necesita al menos seis palabras para poder ubicarse sin dudas.')
    pages = page_cache(root, source)
    if not 1 <= page <= len(pages):
        raise ContractError(f'Ese artículo tiene {len(pages)} páginas; no existe la {page}.')
    found = locate(text, body_pages(pages), page)
    if found['level'] not in CHECKED:
        name = about(source)['citation']
        if locate(text, dict(enumerate(pages, 1)), page)['level'] in CHECKED:
            raise ContractError(f'«{text[:60]}…» está después del título de la lista de referencias de {name}: una entrada de esa lista '
                                'prueba que cita otro trabajo, no lo que halló.')
        where = f' Está en la página {found["page"]}.' if found['level'] == 'another_page' else ''
        raise ContractError(f'«{text[:60]}…» no está tal cual en la página {page} de {name}.{where} Cópiala de texts sin resumir ni '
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


def statements(text, count, problems):
    """[{text, quotes}] of «One thing [1]. Another [2][3].»; every statement with its quotation and none left over."""
    if count == 1 and '[EZ:' not in text and not REFERENCE.search(text):
        text += ' [1]'
    if '[EZ:' in text:
        problems.append('En --text cada afirmación termina en [1], [2]… según el orden de los --quote; el marcador va solo en --quote.')
        return []
    parts, start = [], 0
    for match in REFERENCE.finditer(text):
        written = text[start:match.start()].strip()
        start = match.end()
        if not written:
            problems.append('Hay una referencia sin frase delante. Escribe la afirmación y después su [n].')
            continue
        if len(written.split()) > STATEMENT_WORDS:
            problems.append(f'«{written[:60]}…» pasa de {STATEMENT_WORDS} palabras: pártela, cada una con su [n].')
        parts.append({'text': written + match[2], 'quotes': sorted({int(n) for n in re.findall(r'\d+', match[1])})})
    if re.search(r'\w', text[start:]):
        problems.append(f'«{text[start:].strip()[:80]}» no dice de qué frase sale. Termina cada afirmación con [1], [2]… según '
                        'el orden de los --quote, o quítala.')
    if {n for part in parts for n in part['quotes']} != set(range(1, count + 1)):
        problems.append(f'Las referencias del texto deben ser exactamente de [1] a [{count}], una por cada --quote.')
    return parts


def discarded(sources, given, problems):
    """{content hash: why} of «reason: id, id»."""
    found = {}
    for text in given or ():
        match = SET_ASIDE.fullmatch(text)
        if not match or len(match[1].split()) < 2:
            problems.append(f'«{text[:60]}» no tiene la forma "<motivo en dos palabras o más>: <id>, <id>".')
            continue
        for name in re.findall(r'[0-9a-f]{6,12}', match[2]):
            try:
                found[named(sources, name)['content_sha256']] = ' '.join(match[1].split())
            except ContractError as exc:
                problems.append(str(exc))
    return found


def undecided(record, sources):
    """The articles that match the question and are neither quoted nor set aside with a reason."""
    settled = {*record.get('set_aside', {}), *(q['source']['content_sha256'] for q in record.get('quotes', []))}
    return [s for s in sources if s['content_sha256'] in set(record.get('matched', [])) - settled]


def lumped(root, record, aside, sources):
    """What to say of the articles that match most and went out in a reason shared with many others."""
    count = {}
    for why in aside.values():
        count[why] = count.get(why, 0) + 1
    held, by_hash = ids(sources), {s['content_sha256']: s for s in sources}
    rows = [f'{held[sha]} ({(start_of(root, by_hash[sha]) or about(by_hash[sha])["citation"])[:70]}, páginas {", ".join(map(str, record["strong"][sha]))})'
            for sha, why in aside.items() if sha in record.get('strong', {}) and sha in by_hash and count[why] > SHARED]
    return [f'Estos están entre los que más coinciden y comparten un motivo con muchos otros: {"; ".join(rows)}. Vuelve a mirar esas páginas y da a '
            'cada uno su motivo, o cítalo: una revisión que dice que no hay acuerdo también responde.'] if rows else []


def pair_id(question, part, quotes):
    """The id is of what is read: another wording or another quotation is another pair, still unread."""
    return digest([question, part['text'], [quotes[n - 1]['quote'] for n in part['quotes']]])[:8]


def from_file(path):
    """(text, quotes, set_aside, missing, search, not_found) of an answer written in a file, each statement beside its sentences.
    With thirty sentences the agent wrote a program just to pass them through the terminal (2026-12-27)."""
    import json
    try:
        given = json.loads(Path(path).read_text(encoding='utf-8-sig'))
        pieces, quotes = [], []
        for statement in given.get('statements') or []:
            mine = statement['quotes'] if isinstance(statement['quotes'], list) else [statement['quotes']]
            quotes += [quote for quote in mine if quote not in quotes]
            pieces.append(statement['text'].strip() + ' ' + ''.join(f'[{quotes.index(quote) + 1}]' for quote in mine))
        aside = [f'{why}: {", ".join(names_ if isinstance(names_, list) else [names_])}' for why, names_ in (given.get('set_aside') or {}).items()]
        search = given.get('search') or []
        return (' '.join(pieces), quotes, aside, given.get('missing'), search if isinstance(search, list) else [search],
                bool(given.get('not_found')))
    except OSError:
        raise ContractError(f'No se puede leer {path}.') from None
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        raise ContractError(f'{path} no se entiende ({type(exc).__name__}: {exc}). Es {{"statements": [{{"text": "<afirmación>", "quotes": '
                            '["<id>-p<página>: <frase>"]}], "set_aside": {"<motivo>": ["<id>"]}, "missing": "", "search": [], '
                            '"not_found": false}.') from None


def refuse(problems):
    if problems:
        problems = list(dict.fromkeys(problems))
        raise ContractError(problems[0] if len(problems) == 1 else f'Hay {len(problems)} cosas para corregir, y no se registró nada: '
                            + ' '.join(f'{n}) {problem}' for n, problem in enumerate(problems, 1)))


def answer(root, project, question, text=None, quotes=(), missing=None, search=(), not_found=False, set_aside=()):
    from .knowledge import numbers
    path = record_path(root, project, question)
    if not path.exists():
        raise ContractError('Primero busca esta misma pregunta con ez find: una respuesta sale de lo leído, no de memoria.')
    sources, problems = library(root, project), []
    quotes, missing, text = list(quotes or ()), (missing or '').strip(), (text or '').strip()
    aside, suggested = discarded(sources, set_aside, problems), searches(search)
    only_aside = bool(set_aside) and not (quotes or text or missing or suggested or not_found)
    checked, parts = [], []
    if not only_aside:
        if bool(quotes) != bool(text) or not (quotes or not_found):
            problems.append('Una respuesta lleva --text y al menos un --quote. Si los artículos no lo dicen, usa --not-found; lo más '
                            'cercano que hallaste puede ir con --text y --quote.')
        if not_found or missing:
            if not missing:
                problems.append('Di qué falta con --missing, en las palabras de la persona.')
            if not any(s['english'] for s in suggested):
                problems.append('Suma una búsqueda para conseguir lo que falta con --search, al menos una en inglés: casi toda la '
                                'bibliografía está en ese idioma.')
        for given in quotes:
            try:
                checked.append(check_quote(root, sources, given))
            except ContractError as exc:
                checked.append(None)
                problems.append(str(exc))
        parts = statements(text, len(checked), problems) if text and quotes else []
        years = {s['content_sha256']: str(s.get('year')) for s in sources}
        for part in parts:
            # The year of a cited work may appear in the text; every other number has to come from its own quotation.
            mine = [checked[n - 1] for n in part['quotes'] if 0 < n <= len(checked)]
            if not all(mine):
                continue  # The quotation itself was refused: its numbers are not known.
            held = {n for q in mine for n in q['numbers']} | numbers(question) | {years[q['source']['content_sha256']] for q in mine}
            loose = sorted(numbers(NAME.sub(' ', part['text'])) - held)
            if loose:
                problems.append(f'En «{part["text"][:60]}…» estos números no están en la frase que cita su afirmación: ' + ', '.join(loose)
                                + '. Cita la frase que los trae, o escríbelos como los escribe el artículo.')
    with lock(folder(root, project)):
        record = load(path)
        cited = {q['source']['content_sha256'] for q in checked if q}
        problems += lumped(root, record, {sha: why for sha, why in aside.items() if sha not in cited}, sources)
        if not only_aside and not_found:
            if len(record['searched']) < 2:
                problems.append('Antes de decir que no está, busca con al menos dos formulaciones en el idioma de los artículos: ez find '
                                'con --terms, una por formulación.')
            settled = dict(record, quotes=[q for q in checked if q], set_aside={**record.get('set_aside', {}), **aside})
            if left := undecided(settled, sources):
                held = ids(sources)
                problems.append(f'No se puede decir que no está con {len(left)} artículos que coinciden y nadie decidió: '
                                + '; '.join(f'{held[s["content_sha256"]]} ({(start_of(root, s) or about(s)["citation"])[:70]})' for s in left[:40])
                                + (f' y {len(left) - 40} más' if len(left) > 40 else '')
                                + '. Léelos y descártalos con --set-aside "<motivo>: <id>, <id>", o cítalos.')
        refuse(problems)
        record['set_aside'] = {**record.get('set_aside', {}), **aside}
        if not only_aside:
            read = {pair_id(record['question'], part, record['quotes']): part['reading'] for part in record.get('parts', []) if part.get('reading')}
            for key in ('text', 'parts', 'quotes', 'missing', 'suggested'):
                record.pop(key, None)
            record.update(question=question, status='not_found' if not_found else 'partial' if missing else 'answered',
                          answered_at=now(), corpus=sorted(s['content_sha256'] for s in sources))
            if checked:
                for part in parts:
                    if held := read.get(pair_id(question, part, checked)):
                        part['reading'] = held
                record.update(text=text, parts=parts, quotes=checked)
                for quote in checked:
                    record['set_aside'].pop(quote['source']['content_sha256'], None)
            if missing:
                record.update(missing=missing, suggested=suggested)
        save(path, record)
    if not record.get('status'):
        left = undecided(record, sources)
        return {'kind': 'answer', 'project': project, 'question': question, 'status': 'searching', 'set_aside': len(record['set_aside']),
                'undecided': listed(root, left, sources), 'next_action': (f'Quedan {len(left)} artículos por decidir. ' if left else '')
                + 'Registra la respuesta con ez answer.'}
    page, _ = write_page(root, project)
    result, left = served(root, sources, record), unrecorded(root, project)
    return dict(delivery(root, sources, result), kind='answer', project=project, page_link=page,
                **({'searched_without_outcome': left} if left else {}), **steps(root, project, sources, result),
                **({'to_get_it': f'Si quiere sumar lo que falta: ez research "{question}" --project {project} --plan-only, y arma el plan con '
                    'las búsquedas de suggested: ' + ' '.join(f'--query openalex:"{s["query"]}"' for s in suggested if s['english'])}
                   if missing else {}))


def delivery(root, sources, value):
    """An answer as the agent gets it: whole when it can be delivered, each statement beside its sentences with their marker,
    because one that had to put the markers together wrote them wrong; and before that, only what is missing."""
    if not value['ready']:
        objected = [{'text': part['text'], 'reason': part['reading']['reason']} for part in value.get('parts', []) if part['reading']['state'] == 'differs']
        account = dict(value.get('account') or {}, set_aside=sum(map(len, (value.get('account') or {}).get('set_aside', {}).values())))
        return {**{k: value[k] for k in ('question', 'status', 'ready', 'problem', 'articles_added_since', 'undecided') if k in value},
                'account': account, **({'objected': objected} if objected else {})}
    by_hash = {s['content_sha256']: s for s in sources}

    def sentence(quote):
        source = by_hash[quote['source']['content_sha256']]
        file = (source.get('provenance') or {}).get('original_filename')
        return {'quote': quote['quote'], 'page': quote['page'], 'marker': quote['marker'], **names(root, source), **({'file': file} if file else {}),
                **({'names_other_work': True} if quote.get('names_other_work') else {})}
    return {**{k: v for k, v in value.items() if k not in ('text', 'parts', 'quotes')},
            'statements': [{'text': part['text'], 'quotes': [sentence(value['quotes'][n - 1]) for n in part['quotes']],
                            'read_by': part['reading'].get('reader')} for part in value.get('parts', [])]}


def listed(root, chosen, sources, limit=40):
    held = ids(sources)
    rows = [{'id': held[s['content_sha256']], **names(root, s)} for s in chosen[:limit]]
    return rows + ([f'y {len(chosen) - limit} más'] if len(chosen) > limit else [])


def steps(root, project, sources, value):
    """What is left before the person may hear it, one thing at a time and in order; only then, how to say it."""
    if value['status'] == 'broken':
        return {'next_action': 'Vuelve a buscarla con ez find: una frase ya no está en su PDF.'}
    if value.get('undecided'):
        return {'next_action': f'Todavía no la entregues: hay {value["account"]["undecided"]} artículos que coinciden y no decidiste. Mira sus '
                               'páginas en texts. Descarta con ez answer "<la misma pregunta>" --project ' + project + ' --set-aside "<motivo>: <id>, <id>", '
                               'sin repetir el texto; si alguno responde o contradice, regístrala de nuevo con su frase.'}
    if any(part['reading']['state'] == 'differs' for part in value.get('parts', [])):
        return {'next_action': 'Todavía no la entregues: una segunda lectura objetó lo de objected. Regístrala de nuevo con '
                               'ez answer, con otra redacción u otra frase; lo que no cambies conserva su lectura.'}
    if not value['ready']:
        _, sheet, verdicts = reading_sheet(root, project, sources)
        return {'next_action': 'Todavía no la entregues: falta la segunda lectura. Si vas a responder más preguntas ahora, hazla una vez al '
                               f'final, para todas. Dale a un subagente económico solo esto: «Lee {sheet} y haz lo que dice al comienzo». '
                               f'Después: ez check --project {project} --reader "<quién leyó>" --verdicts "{verdicts}". Sin subagentes, '
                               'léelo tú y dilo en --reader.'}
    return {'must_do': ('Dile a la persona, sin rodeos, que no lo encontraste en sus artículos y qué falta'
                        + (', y lo más cercano con su página y su frase. ' if value.get('quotes') else '. ') if value['status'] == 'not_found' else
                        'Dile a la persona la respuesta con cada artículo, su página, la frase exacta y su marcador. ')
            + ('Ofrécele la búsqueda de suggested para conseguir lo que falta. ' if value.get('missing') else '') + 'No agregues nada de memoria.',
            'next_action': 'Entrega la respuesta y ofrécele la página con todas sus preguntas (page_link).'}


def served(root, sources, record):
    """A saved answer, its sentences looked for again in the PDFs as they are today, and what was decided on each article."""
    kept, lost = [], 0
    for quote in record.get('quotes', []):
        try:
            kept.append(check_quote(root, sources, f'{quote["marker"]}: {quote["quote"]}'))
        except ContractError:
            lost += 1
    corpus, by_hash = {s['content_sha256'] for s in sources}, {s['content_sha256']: s for s in sources}
    value = {'question': record['question'], 'status': record['status'], 'answered_at': record['answered_at'], 'ready': False,
             'searched': record['searched'], 'articles_searched': len(record['corpus']),
             'articles_added_since': len(corpus - set(record['corpus']))}
    if lost:
        # Without all its sentences the text may say more than what is left supports.
        return dict(value, status='broken', problem='Una frase citada ya no se encuentra en su PDF: vuelve a preguntar.')
    if kept:
        value.update(text=record['text'], parts=[dict(part, reading=part.get('reading') or {'state': 'pending'}) for part in record['parts']],
                     quotes=[{k: v for k, v in q.items() if k != 'numbers'} for q in kept])
    value['must_tell'] = LIMITATION if record['status'] != 'not_found' else (
        f'No encontrado en lo buscado: {len(record["corpus"])} artículos, {len(record["searched"])} formulaciones. No prueba que ningún '
        'artículo lo diga.')
    if record.get('missing'):
        value.update(missing=record['missing'], suggested=record['suggested'])
    if 'matched' in record:
        held, left, reasons = ids(sources), undecided(record, sources), {}
        for sha, why in record.get('set_aside', {}).items():
            if sha in by_hash:
                reasons.setdefault(why, []).append(f'{held[sha]} {about(by_hash[sha])["citation"]}')
        cited = {q['source']['content_sha256'] for q in kept}
        value['account'] = {'cited': len(cited), 'set_aside': reasons, 'undecided': len(left),
                            'barely_match': len(corpus - cited - set(record['matched']) - set(record.get('set_aside', {})))}
        if left:
            value['undecided'] = listed(root, left, sources)
    value['ready'] = not value.get('undecided') and all(part['reading']['state'] == 'faithful' for part in value.get('parts', []))
    return value


def unrecorded(root, project):
    """Questions searched whose outcome nobody registered: an agent answering several can drop one without noticing."""
    records = []
    for path in sorted(folder(root, project).glob('*.json')):
        try:
            records.append(load(path))
        except (ContractError, OSError, ValueError):
            continue
    done = [r['question'] for r in records if r.get('status')]
    return [r['question'] for r in records if not r.get('status') and not any(alike(r['question'], other) for other in done)]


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
READER = '''Encargo: compara cada afirmación con las frases que cita. No uses nada que sepas del tema ni abras otros archivos.

Es «fiel» si lo que la afirmación dice que se halló está en sus frases: misma relación y sentido, medida, excepciones y cautela.
El contexto (quiénes, material, diseño, autores) puede venir del comienzo del artículo, que también dice en qué sentido usa cada
palabra. Resumir está bien.
Es «no» si agrega un hallazgo, lo invierte, lo generaliza, lo afirma con más seguridad, traduce mal o da un contexto que el
comienzo contradice. Si el contexto solo no aparece ahí, es fiel.

Escribe en {verdicts} una línea por afirmación, con todas, y nada más:
<id>: fiel
<id>: no: <qué dice de más, de menos o distinto>
Después responde solo cuántas leíste y cuántas son «no».
'''


def pairs(root, project, sources):
    """(path, record, part, id, quotes) of every statement of every answer whose sentences are still there."""
    for path in sorted(folder(root, project).glob('*.json')):
        record = load(path)
        if record.get('parts') and served(root, sources, record)['status'] != 'broken':
            for part in record['parts']:
                yield path, record, part, pair_id(record['question'], part, record['quotes']), [record['quotes'][n - 1] for n in part['quotes']]


def reading_sheet(root, project, sources):
    """(How many statements nobody has read, the file for whoever reads them, the file where they write.) The question is left
    out on purpose: knowing what the person wanted to hear only gets in the way. The start of the article goes in because a word
    on its own can be read in two ways, and because who took part and how is usually there and not in the sentence: without it a
    reader objected 16 of 39 true statements (2026-12-25). It is a file so that the agent hands it over without reading it."""
    from .themes import front
    from .vault import page_cache
    held, by_hash, starts, lines = ids(sources), {s['content_sha256']: s for s in sources}, {}, []
    for _, _, part, name, quotes in pairs(root, project, sources):
        if not part.get('reading'):
            for q in quotes:
                sha = q['source']['content_sha256']
                starts.setdefault(held[sha], front(page_cache(root, by_hash[sha])))
            lines.append('\n'.join([f'{name}', f'  afirma: {part["text"]}',
                                    *(f'  frase, del artículo {held[q["source"]["content_sha256"]]}: {q["quote"]}' for q in quotes)]))
    base = Path(root) / 'answers'
    sheet, verdicts = (base / f'{name}-{digest(project)[:16]}.txt' for name in ('lectura', 'veredictos'))
    if lines:
        sheet.write_text(READER.format(verdicts=verdicts) + '\nAFIRMACIONES\n\n' + '\n\n'.join(lines) + '\n\nCÓMO EMPIEZA CADA ARTÍCULO\n\n'
                         + '\n\n'.join(f'[{name}]\n{text}' for name, text in starts.items()) + '\n', encoding='utf-8')
    return len(lines), str(sheet), str(verdicts)


def check(root, project, verdicts=(), reader=None, file=None, show=False):
    """The second reading: what is left to read, or what a reader found."""
    sources, given, problems = library(root, project), {}, []
    lines = list(verdicts or ())
    if file:
        try:
            lines += [line for line in Path(file).read_text(encoding='utf-8-sig').splitlines() if line.strip()]
        except (OSError, UnicodeDecodeError):
            raise ContractError(f'No se puede leer {file}: ¿el lector lo escribió?') from None
    for verdict in lines:
        match = re.fullmatch(r'\W*([0-9a-f]{8})\W*\s*:?\s*(?:(fiel)\.?|no\s*:\s*(\S.*))\s*', verdict, re.S)
        if match:
            given[match[1]] = {'state': 'faithful' if match[2] else 'differs', **({} if match[2] else {'reason': ' '.join(match[3].split())})}
        else:
            problems.append(f'«{verdict[:60]}» no tiene la forma "<id>: fiel" o "<id>: no: <qué dice de más, de menos o distinto>".')
    if lines and not (reader or '').strip():
        problems.append('Di quién leyó con --reader (por ejemplo «subagente Haiku», o «el mismo agente que escribió»): la página lo muestra.')
    refuse(problems)
    with lock(folder(root, project)):
        held = list(pairs(root, project, sources))
        unknown = sorted(set(given) - {name for _, _, _, name, _ in held})
        if unknown:
            raise ContractError('Estos pares ya no existen, quizá la respuesta cambió: ' + ', '.join(unknown) + '. Pide la lista otra vez.')
        changed = {}
        for path, record, part, name, _ in held:
            if name in given:
                part['reading'] = dict(given[name], reader=' '.join(reader.split()), read_at=now())
                changed[path] = record
        for path, record in changed.items():
            save(path, record)
        if file and given:
            Path(file).unlink()
    left, sheet, target = reading_sheet(root, project, sources)
    objected = [{'question': record['question'], 'text': part['text'], 'reason': part['reading']['reason']}
                for _, record, part, _, _ in held if (part.get('reading') or {}).get('state') == 'differs']
    page, _ = write_page(root, project)
    rows, _ = saved(root, project, sources)
    touched = {record['question'] for record in changed.values()}
    deliver = [delivery(root, sources, row) for row in rows if row['ready'] and row['question'] in touched]
    return {'kind': 'check', 'project': project, 'unread': left, 'objected': objected, **({'deliver': deliver} if deliver else {}),
            'ready': [r['question'] for r in rows if r['ready']], 'not_ready': [r['question'] for r in rows if not r['ready']],
            'page_link': page, **({'sheet': Path(sheet).read_text(encoding='utf-8') if show else sheet} if left else {}),
            'next_action': (f'Dale a un subagente económico solo esto: «Lee {sheet} y haz lo que dice al comienzo». Después: ez check --project '
                            f'{project} --reader "<quién leyó>" --verdicts "{target}". Sin subagentes, léelo tú y dilo en --reader.' if left else
                            f'No cuentes lo de objected como hallazgo: corrígelo con ez answer "<question>" --project {project}, con otra '
                            'redacción u otra frase; lo que no cambies conserva su lectura.' if objected else
                            'En not_ready quedan artículos sin decidir: pide cada una con ez find.' if any(not r['ready'] for r in rows) else
                            'Entrega lo de deliver: cada afirmación con su artículo, la página, la frase exacta y su marcador, copiados de ahí.' if deliver else
                            'Todo tiene segunda lectura. Para entregar una respuesta, pídela con ez find y la misma pregunta.')}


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
            readers = sorted({p['reading'].get('reader') or 'sin decir quién' for p in parts if p['reading']['state'] == 'faithful'})
            notes = (f'<p class="where soft">{READINGS["pending" if "pending" in states else "faithful"]}'
                     + (f' ({escape(", ".join(readers))})' if readers and 'pending' not in states else '') + '.</p>')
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
        account = row.get('account') or {}
        if account.get('undecided'):
            missing += (f'<p class="where objected">Sin terminar: {account["undecided"]} artículos que coinciden con la pregunta y nadie revisó.</p>')
        if account.get('set_aside'):
            missing += ('<details class="where"><summary>Artículos que coinciden con la pregunta y esta respuesta no usa</summary><ul>'
                        + ''.join(f'<li>{escape(why)}: {escape(", ".join(name.split(" ", 1)[1] for name in names_))}</li>'
                                  for why, names_ in account['set_aside'].items()) + '</ul></details>')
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
        if start := start_of(root, source):
            notes.append(f'empieza: {start}')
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
