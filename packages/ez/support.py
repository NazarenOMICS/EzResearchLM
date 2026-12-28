"""What can be affirmed, and which studies stand behind each thing: they found it, take it from others, say the opposite or only mention it.

NotebookLM gives the panorama of a corpus, and its citations are not support: it cites a source because it talks about the
subject. In a real run the sentences it backed most were headings, and the passages it gave as proof included the licence of
the journal (2026-12-28). So the unit here is not its sentence but a statement: one idea, written by the agent from that
panorama as it would go in a thesis. EZ looks for it in every article of the project, not only in those NotebookLM cited, and
a second reader who does not know the question says article by article what it does with it. EZ checks what a program can
check: that the sentence the reader chose is on that page, and that a finding is not read off a sentence that cites others.

Statements and readings belong to the project and not to the run: asked another day, the same statement keeps its studies. An
article that arrives later is compared with everything already affirmed, and what it changes is dated and kept with the
statement, because somebody may have written it down as it was.
"""
from pathlib import Path
import re

from .contracts import ContractError, digest, now
from .presenter import short_citation
from .state import atomic_json, lock, read_json

KINDS = {'hallo': 'found', 'cita': 'cites', 'cita en contra': 'cites_against', 'contradice': 'contradicts', 'en parte': 'partly', 'menciona': 'mentions', 'dudoso': 'unsure'}
STATES = {'supported': 'Con respaldo propio', 'disputed': 'Hay estudios a favor y en contra', 'partial': 'Respaldada solo en parte',
          'second_hand': 'De segunda mano: falta el estudio original', 'contradicted': 'Los artículos hallaron lo contrario',
          'unsure': 'Dudosa', 'mentioned_only': 'Sin respaldo: los artículos hablan del tema y no lo dicen',
          'absent': 'Ningún artículo del proyecto habla de esto', 'unread': 'Falta leer algún artículo'}
USE = {'supported': 'afírmala y cita a los de found; si hay cites_against, dilo',
       'disputed': 'di las dos cosas: quiénes lo hallaron (found) y quiénes hallaron lo contrario (contradicts), con su reason. Si de un lado no los citas a todos, di '
                   'cuántos son (count); los de partly solo hacen falta si su reason aclara cuándo vale',
       'partial': 'escríbela con el alcance que dice reason, no como está, y cita a los de partly',
       'second_hand': 'cita al original que dice who si está en el proyecto; si no, «citado en», y ofrece conseguirlo',
       'contradicted': 'no la afirmes: cuenta lo que hallaron los de contradicts',
       'unsure': 'no la uses sin que la persona lea el pasaje', 'mentioned_only': 'no la uses',
       'absent': 'no la uses; ofrece buscar artículos sobre eso', 'unread': 'no la uses hasta que se lea lo que falta'}
# MATCH: how much of a search a passage has to hold for its article to be read, the same as in ez find. The rest is size.
# What an article can bring to a statement that is worth telling, the most serious first.
COUNT = {'found': ('lo halló', 'lo hallaron'), 'partly': ('lo halló en parte', 'lo hallaron en parte'), 'contradicts': ('halló lo contrario', 'hallaron lo contrario'),
         'cites': ('lo toma de otro', 'lo toman de otros'), 'cites_against': ('cita lo contrario', 'citan lo contrario')}
NEWS = ['contradicts', 'cites_against', 'found', 'partly']
MATCH, PAGES, BEFORE, AFTER, SHEET = 0.30, 2, 350, 250, 45000
VERDICT = re.compile(r'\W*([0-9a-f]{8})\W*:\s*(hall[oó]|cita en contra|cita|contradice|en parte|menciona|dudoso)\b\s*(?:a\b)?\s*:?\s*(.*?)\s*'
                     r'(?:\|\s*p\.?\s*(\d+)\s*:\s*(\S.*?))?\s*', re.S | re.I)
NUMBERED = re.compile(r'\[\s*\d+(?:\s*[,;–-]\s*\d+)*\s*\]')
AGREES = re.compile(r'\b(?:agree\w*|accord\w*|consistent|in line with|similar to|compar\w+|oppos\w+|contrary to|contrast\w*|unlike)\b', re.I)
OWN_VOICE = re.compile(r"\b(?:we|our|ours|us|(?:this|present|current) (?:study|work|paper|investigation|research|model|analysis|review)|here(?:in)?)\b", re.I)
CONCLUSION = re.compile(r'(?:^|[\r\n])[ \t]*(?:\d+\.?\d*\.?[ \t]*)?(?:conclusions?|concluding remarks|summary and conclusions?|conclusiones)[ \t:.]*(?=[\r\n])', re.I)

READER = '''Encargo: decide qué hace cada artículo con cada afirmación. No uses nada que sepas del tema.

De cada artículo tienes cómo empieza, qué concluye y los pasajes que más se parecen a las afirmaciones, y después las afirmaciones que
te tocan, cada una con su [xxxxxxxx]. Si con eso no alcanza, busca en {texts}\\<artículo>.txt, que lo trae entero, por página.

halló       El propio artículo lo midió, lo calculó o lo concluye de sus datos o de su modelo. Una revisión solo «halló» lo que
            resulta de analizar ella los estudios que reunió.
contradice  El propio artículo halló lo contrario, y en las condiciones que pone la afirmación. Si sus condiciones son otras, no contradice.
en parte    Lo halló, pero la afirmación dice más: otra condición, más general, más segura u otra medida.
cita        Lo dice, pero como hallazgo de otro trabajo (un número de referencia, un autor y año, «se ha reportado») o como algo ya
            sabido o posible («puede deberse a»), sin dato suyo. Una introducción que cuenta lo que hallaron otros es «cita».
cita en contra   Lo mismo, cuando lo que cuenta de otros es lo contrario.
menciona    No lo estudió: habla del tema y no dice si es así o no. También si no midió eso o lo midió en un solo caso y no compara.
dudoso      Dice algo sobre eso y no queda claro si lo sostiene o no. Es mejor que adivinar.

Lo tiene que decir el artículo. Si llegas tú, juntando dos datos o por lo que se deduce de otra cosa, no es «halló» ni «contradice».

Escribe en {verdicts} una línea por cada [xxxxxxxx], con todos, y nada más. La frase va copiada tal cual del artículo, en su idioma, de
seis palabras o más, y tiene que probarlo por sí sola; p y el número de la página donde está:
<xxxxxxxx>: halló | p<N>: <frase>
<xxxxxxxx>: cita a <autor y año, o el número de referencia> | p<N>: <frase>
<xxxxxxxx>: cita en contra a <autor y año, o el número de referencia> | p<N>: <frase>
<xxxxxxxx>: contradice: <qué halló> | p<N>: <frase>
<xxxxxxxx>: en parte: <qué dice de más la afirmación> | p<N>: <frase>
<xxxxxxxx>: menciona
<xxxxxxxx>: dudoso: <por qué>
Después responde solo cuántos hay de cada clase.
'''

HOW = ('una por línea, así: <afirmación> | <búsqueda>; <otra búsqueda> | <ids de la entrega de donde sale>. Entre 4 y 8, las que responden la '
       'pregunta. Cada una dice una sola cosa que un artículo pudo haber hallado o refutado, con su condición, como iría en la tesis: sin '
       'nombres de artículos ni «algunos estudios». Si hay dos posturas, escribe una y la lectura dirá quién halló lo contrario. Las '
       'búsquedas van en el idioma de los artículos, con las palabras que ellos usarían')


def shelf(root, project):
    return Path(root) / 'support' / (digest(project)[:16] + '.json')


def sealed(record):
    return digest([record.get('statements'), record.get('pairs'), *([record['paragraphs']] if record.get('paragraphs') else [])])


def load(root, project):
    path = shelf(root, project)
    if not path.exists():
        return {'project': project, 'statements': {}, 'pairs': {}}
    record = read_json(path)
    if record.get('hash') != sealed(record):
        raise ContractError(f'El registro {path.name} cambió fuera de EZ; no se sirve.')
    return record


def save(root, project, change):
    """Apply one change to the registry with nobody else writing it."""
    path = shelf(root, project)
    path.parent.mkdir(parents=True, exist_ok=True)
    with lock(path.parent):
        record = load(root, project)
        change(record)
        record['hash'] = sealed(record)
        atomic_json(path, record)
    return record


def pair_key(statement, sha):
    return digest([statement, sha])[:8]


def cite(source):
    return short_citation(source) or source.get('title') or source['content_sha256'][:12]


def current(root, project, sources=None):
    """The registry with every article cited as its record says today: one that entered without author may have got it since."""
    from .library import project_sources
    record = load(root, project)
    if not record['pairs']:
        return record
    names = {source['content_sha256']: cite(source) for source in (project_sources(root, project) if sources is None else sources)}
    for row in record['pairs'].values():
        row['citation'] = names.get(row['sha'], row['citation'])
    for statement in record['statements'].values():
        for change in statement.get('changes', []):
            for row in change['articles']:
                row['citation'] = record['pairs'].get(row['pair'], row)['citation']
    return record


def written(path, known, delivered):
    """{statement id: {text, terms, from}} of the file where the agent wrote what can be said, or everything wrong with it at once."""
    try:
        lines = [line.strip().lstrip('-•').strip() for line in Path(path).read_text(encoding='utf-8-sig').splitlines() if line.strip()]
    except (OSError, UnicodeDecodeError):
        raise ContractError(f'No se puede leer {path}.') from None
    given, wrong = {}, []
    for line in lines:
        text, terms, origin = ([part.strip() for part in line.split('|')] + ['', ''])[:3]
        text, terms = ' '.join(text.split()), [' '.join(t.split()) for t in terms.split(';') if t.strip()]
        origin = [x for x in re.split(r'[\s,;]+', origin) if x]
        if text in known:
            given[text] = {'text': known[text]['text'], 'terms': terms, 'from': origin}
            continue
        if len(text.split()) < 5:
            wrong.append(f'«{text}»: no es una afirmación entera ni el id de una guardada.')
        if len(terms) < 2:
            wrong.append(f'«{text[:60]}»: le faltan búsquedas; van dos o más después de |, separadas por punto y coma.')
        if lost := [x for x in origin if delivered is not None and x not in delivered]:
            wrong.append(f'«{text[:60]}»: no están en la entrega: {", ".join(lost)}.')
        given[digest(text)[:8]] = {'text': text, 'terms': terms, 'from': origin}
    if not given and not wrong:
        wrong.append(f'{path} está vacío.')
    if wrong:
        raise ContractError(' '.join(wrong) + ' El archivo lleva las afirmaciones ' + HOW + '.')
    return given


def cited_passages(answer, names):
    """{content hash: [(page, passage)]} that NotebookLM gave for some sentences of its answer."""
    found = {}
    for claim in (answer or {}).get('claims', []):
        for ref in claim.get('references', []) if claim['id'] in names else []:
            sha = (ref.get('source') or {}).get('content_sha256')
            if sha:
                found.setdefault(sha, []).append((ref.get('page'), ref.get('cited_text') or ''))
    return found


def search(root, project, sources, record, names):
    """({statement: articles that speak of it}, {(statement, article): passages}) over the articles each one has not been looked for in.
    The ones it already had stay: what a word weighs changes with every article that enters, and a study must not leave for that."""
    from .answers import index, ranked
    held, speak, passages = index(root, project, sources), {}, {}
    by_hash = {s['content_sha256'] for s in sources}
    for name in names:
        row = record['statements'][name]
        cited = {sha: given for sha, given in row['cited'].items() if sha in by_hash}
        had, looked = set(row.get('speak', [])) & by_hash, set(row.get('searched', []))
        speak[name] = had | set(cited)
        for match, source, pages in ranked(held, row['terms']):
            sha = source['content_sha256']
            if sha in speak[name] or (match >= MATCH and sha not in looked):
                speak[name].add(sha)
                best = sorted(pages, key=lambda page: (-pages[page][0], page))[:PAGES]
                passages[name, sha] = [(page, pages[page][1]) for page in best]
        for sha, given in cited.items():
            # A fragment of three words or one with no page proves nothing and shows nothing.
            passages.setdefault((name, sha), []).extend((page, text) for page, text in given if page and len(text.split()) >= 12)
    return speak, passages


def windows(text, passages):
    """The passages inside their page, each part of the page once however many statements look for it."""
    text, spans, loose = ' '.join((text or '').split()), [], []
    for passage in dict.fromkeys(passages):
        tokens = passage.split()
        hits = [m for n in range(0, max(1, len(tokens) - 5), 3) if (m := re.search(re.escape(' '.join(tokens[n:n + 6])), text))]
        if not hits:
            loose.append(' '.join(tokens))
            continue
        start = min(m.start() for m in hits)
        end = min(max(m.end() for m in hits), start + len(passage) + 200)
        spans.append((max(0, start - BEFORE), min(len(text), end + AFTER)))
    merged = []
    for start, end in sorted(spans):
        if merged and start <= merged[-1][1]:
            merged[-1][1] = max(end, merged[-1][1])
        else:
            merged.append([start, end])
    return ' … '.join([text[start:end] for start, end in merged] + loose)


def conclusion(pages, limit=1500):
    from .answers import body_pages
    body = body_pages(pages)
    for number in sorted(body, reverse=True):
        if headings := list(CONCLUSION.finditer(body[number])):
            return f'p{number}: ' + ' '.join((body[number][headings[-1].end():] + ' ' + body.get(number + 1, '')).split())[:limit]
    return ''


def sheets(root, project, sources, record, names, label):
    """(pairs nobody has read, [(what a reader has to read, where they write)]), by article and cut so that several can read at once."""
    from .answers import ids, texts
    from .themes import front
    from .vault import page_cache
    speak, passages = search(root, project, sources, record, names)
    everyone = sorted(s['content_sha256'] for s in sources)

    def seen(kept):
        for name in names:
            kept['statements'][name].update(speak=sorted(speak[name]), searched=everyone)
    record = save(root, project, seen)
    held, blocks, left, unreadable = ids(sources), [], 0, []
    for source in sources:
        sha = source['content_sha256']
        waiting = [name for name in names if sha in speak[name] and pair_key(name, sha) not in record['pairs']]
        if not waiting:
            continue
        left += len(waiting)
        try:
            pages = page_cache(root, source)
        except ContractError:
            unreadable.append(cite(source))
            continue
        by_page = {}
        for name in waiting:
            for page, passage in passages.get((name, sha), []):
                by_page.setdefault(page, []).append(passage)
        blocks.append(f'ARTÍCULO {held[sha]}\n\nEMPIEZA: {front(pages, 1800)}\n\nCONCLUYE: {conclusion(pages) or "(sin apartado de conclusiones)"}\n\nPASAJES\n'
                      + '\n'.join(f'p{page}: …{windows(pages[page - 1] if page <= len(pages) else "", by_page[page])}…' for page in sorted(by_page))
                      + '\n\nAFIRMACIONES\n' + '\n'.join(f'[{pair_key(name, sha)}] {record["statements"][name]["text"]}' for name in waiting))
    batches = []
    for block in blocks:
        if not batches or sum(map(len, batches[-1])) + len(block) > SHEET:
            batches.append([])
        batches[-1].append(block)
    files, folder = [], shelf(root, project).parent
    for old in folder.glob(f'lectura-{label}-*.txt'):
        old.unlink()
    library = texts(root, project, sources) if batches else ''
    for number, batch in enumerate(batches, 1):
        sheet, verdicts = (folder / f'{name}-{label}-{number}.txt' for name in ('lectura', 'veredictos'))
        sheet.write_text(READER.format(verdicts=verdicts, texts=library) + '\n\n' + '\n\n\n'.join(batch) + '\n', encoding='utf-8')
        files.append((str(sheet), str(verdicts)))
    return record, left, files, unreadable


def borrowed(root, source, page, quote):
    """How the sentence goes on in the page, when it goes on to cite another work: a reader copied a finding up to just before its «[24,26]»."""
    from .answers import OTHER_WORK
    from .vault import page_cache
    text, start = ' '.join((page_cache(root, source)[page - 1] or '').split()), ' '.join(quote.split())
    at = text.find(start)
    if at < 0 or start.endswith(('.', '?', '!')) and not re.match(r'\s*\[', text[at + len(start):]):
        return None
    rest = re.split(r'(?<=[.!?])\s+(?=[A-Z])', text[at + len(start):at + len(start) + 300])[0]
    cited = (NUMBERED.search(rest) or OTHER_WORK.search(rest)) and not OWN_VOICE.search(start + rest)
    # «…, in agreement with [12]» or «…, as opposed to [21]» is the article's own result beside another's.
    return ' '.join(rest.split()) if cited and not AGREES.search(f'{start} {rest}') else None


def judged(root, sources, known, line):
    """(pair, reading) of one line of a reader, or a refusal that says what is wrong with it."""
    from .answers import OTHER_WORK, check_quote
    match = VERDICT.fullmatch(line)
    if not match:
        raise ContractError(f'«{line[:70]}» no tiene la forma del encargo.')
    name, word, note, page, quote = match[1], match[2].casefold().replace('ó', 'o'), ' '.join(match[3].split()), match[4], match[5]
    if name not in known:
        raise ContractError(f'{name} no es un par de esta lectura.')
    kind, (statement, source) = KINDS[word], known[name]
    if kind in ('contradicts', 'partly', 'unsure') and not note:
        raise ContractError(f'{name}: di por qué es «{word}».')
    row = {'kind': kind, 'statement': statement, 'sha': source['content_sha256'], 'source_id': source.get('source_id'), 'citation': cite(source)}
    if note:
        row['who' if kind in ('cites', 'cites_against') else 'reason'] = note
    if kind in ('mentions', 'unsure'):
        return name, row
    if not quote:
        raise ContractError(f'{name}: falta la frase que lo prueba, con su página.')
    checked = check_quote(root, sources, f'{source["content_sha256"][:12]}-p{page}: {quote}')
    if kind in ('found', 'contradicts') and (OTHER_WORK.search(quote) or NUMBERED.search(quote)) and not OWN_VOICE.search(quote):
        raise ContractError(f'{name}: esa frase cita a otro trabajo. Elige la frase donde el artículo da su propio resultado, o es «cita» o «cita en contra».')
    if kind in ('found', 'contradicts') and (rest := borrowed(root, source, checked['page'], quote)):
        raise ContractError(f'{name}: en la página esa frase sigue «{rest[:120]}»: lo toma de otro trabajo. Es «cita» o «cita en contra», o elige otra frase.')
    return name, dict(row, page=checked['page'], quote=checked['quote'], marker=checked['marker'])


def record_readings(root, project, sources, files, reader):
    """Keep what is right and give back what is not, so that one bad line does not cost the whole reading again."""
    if not (reader or '').strip():
        raise ContractError('Di quién leyó con --reader (por ejemplo «subagente Haiku»): el informe lo muestra.')
    lines, missing = [], []
    for file in files:
        try:
            lines += [line.strip() for line in Path(file).read_text(encoding='utf-8-sig').splitlines() if line.strip()]
        except (OSError, UnicodeDecodeError):
            missing.append(f'No se puede leer {file}: ¿el lector lo escribió?')
    if missing and not lines:
        raise ContractError(' '.join(missing))
    known = {pair_key(name, s['content_sha256']): (name, s) for name in load(root, project)['statements'] for s in sources}
    kept, wrong = {}, missing
    for line in lines:
        try:
            name, row = judged(root, sources, known, line)
            kept[name] = dict(row, reader=' '.join(reader.split()), read_at=now())
        except ContractError as exc:
            wrong.append(str(exc))
    save(root, project, lambda record: record['pairs'].update(kept))
    return wrong


def standing(record, name):
    """What a statement is worth with what has been read: its state and, for each kind, the articles with their page and sentence."""
    statement, kinds = record['statements'][name], {}
    keys = [pair_key(name, sha) for sha in statement.get('speak', [])]
    rows = [record['pairs'].get(key) for key in keys]
    for key, row in zip(keys, rows):
        if row:
            # The marker names this reading, not the page: a citation has to say what the article is being cited for.
            kinds.setdefault(row['kind'], []).append({**{k: row[k] for k in ('citation', 'page') if row.get(k)}, **({'marker': f'[EZ:{key}]'} if row.get('quote') else {}),
                                                      **{k: row[k] for k in ('quote', 'who', 'reason') if row.get(k)}})
    if 'mentions' in kinds:
        kinds['mentions'] = [row['citation'] for row in kinds['mentions']]
    waiting = len(rows) - len(list(filter(None, rows)))
    # Once settled it keeps its worth while a newer article waits to be read.
    if 'settled' not in statement and (waiting or 'speak' not in statement):
        state = 'unread'
    elif 'found' in kinds:
        state = 'disputed' if 'contradicts' in kinds else 'supported'
    else:
        state = next(found for kind, found in (('contradicts', 'contradicted'), ('partly', 'partial'), ('cites', 'second_hand'), ('cites_against', 'mentioned_only'), ('unsure', 'unsure'),
                                               ('mentions', 'mentioned_only'), (None, 'absent')) if kind in kinds or kind is None)
    count = ', '.join(f'{len(kinds[kind])} {words[len(kinds[kind]) > 1]}' for kind, words in COUNT.items() if kind in kinds)
    return {'id': name, 'text': statement['text'], 'state': state, **({'count': count} if count else {}), **kinds, **({'waiting': waiting} if waiting else {}),
            **({'changes': statement['changes']} if statement.get('changes') else {}),
            'articles_that_do_not_speak_of_it': len(statement.get('searched', [])) - len(rows)}


def settle(root, project):
    """Date what each statement is worth once everything about it is read, and return what changed in the ones that already had
    a worth: a study that says the opposite of something already written matters more than the statement itself."""
    changed = []

    def apply(record):
        for name, statement in record['statements'].items():
            found = standing(record, name)
            if 'speak' not in statement or found.get('waiting'):
                continue
            before, at = statement.get('settled'), now()
            if before:
                rows = {pair_key(name, sha): record['pairs'].get(pair_key(name, sha)) for sha in statement['speak']}
                news = [{'pair': key, **{k: row[k] for k in ('kind', 'citation', 'page', 'quote', 'who', 'reason') if row.get(k)}}
                        for key, row in rows.items() if row and row['read_at'] > before['at'] and row['kind'] in NEWS]
                if not news and found['state'] == before['state']:
                    continue
                change = {'at': at, 'was': before['state'], 'now': found['state'], 'articles': sorted(news, key=lambda row: NEWS.index(row['kind']))}
                statement.setdefault('changes', []).append(change)
                changed.append({'id': name, 'text': statement['text'], **change, 'runs': list(statement['runs'])})
            statement['settled'] = {'at': at, 'state': found['state']}
    if shelf(root, project).exists():
        save(root, project, apply)
    return sorted(changed, key=lambda row: (row['was'] == row['now'], min([NEWS.index(a['kind']) for a in row['articles']], default=len(NEWS))))


def written_in(record, name):
    """The cited paragraphs of the project that use a statement."""
    from .workspace import link
    return [link(row['file']) for row in record.get('paragraphs', {}).values() if name in row['statements'] and Path(row['file']).is_file()]


def outdated(root, project, sources=None):
    """{statement: how many articles of the project it has not been compared with} of the ones that already had a worth."""
    from .library import project_sources
    everyone = {s['content_sha256'] for s in (project_sources(root, project) if sources is None else sources)}
    record = load(root, project)
    worth = {name: standing(record, name) for name in record['statements']}
    left = {name: len(everyone - set(record['statements'][name]['searched'])) + row.get('waiting', 0)
            for name, row in worth.items() if row['state'] != 'unread'}
    return {name: count for name, count in left.items() if count}


def of_run(root, project, run):
    """What can be said to answer a run's question, in the order it was written."""
    record = current(root, project)
    names = [name for name, row in record['statements'].items() if run in row['runs']]
    return [standing(record, name) for name in sorted(names, key=lambda name: record['statements'][name]['runs'][run])]


def related(root, project, question, limit=6):
    """The statements of the project that speak of a question, with their studies: what was already settled another day."""
    from .vault import bm25
    from .workspace import topic_words
    record = current(root, project)
    names = list(record['statements'])
    asked = topic_words(question)
    if not names or not asked:
        return []
    scores = bm25(set(asked), [sorted(topic_words(record['statements'][name]['text'])) for name in names])
    late = outdated(root, project)
    return [dict(standing(record, name), **({'articles_not_compared': late[name]} if name in late else {}))
            for score, name in sorted(zip(scores, names), key=lambda pair: -pair[0]) if score > 0][:limit]


def review(root, project, run=None, answer=None, say=None, verdicts=(), reader=None, show=False):
    """What can be affirmed for a question: write it, have it read against every article, and get it back with its studies."""
    from .answers import library
    sources, label, wrong = library(root, project), run or digest(project)[:8], []
    if not sources:
        raise ContractError(f'El proyecto {project} no tiene PDFs verificados para cotejar.')
    written_down = sorted(shelf(root, project).parent.glob(f'veredictos-{label}-*.txt'))
    if written_down and not reader:
        raise ContractError(f'Los lectores ya escribieron lo que leyeron y falta registrarlo: ez support {run or f"--project {project}"} --reader "<quién leyó>".')
    if say:
        given = written(say, load(root, project)['statements'], {c['id'] for c in answer['claims']} if answer else None)

        def add(record):
            # The file is the whole list: what is no longer in it stays in the project and leaves this answer.
            for row in record['statements'].values():
                row['runs'].pop(label, None)
            for order, (name, row) in enumerate(given.items()):
                kept = record['statements'].setdefault(name, {'text': row['text'], 'terms': [], 'cited': {}, 'runs': {}, 'written_at': now()})
                terms = list(dict.fromkeys([*kept['terms'], *row['terms']]))
                if terms != kept['terms']:
                    # Another way of looking for it may find it in articles where it was not found.
                    kept.update(terms=terms, searched=[])
                kept['runs'][label] = order
                for sha, passages in cited_passages(answer, set(row['from'])).items():
                    kept['cited'][sha] = [list(x) for x in dict.fromkeys(tuple(x) for x in [*kept['cited'].get(sha, []), *passages])]
        save(root, project, add)
    if reader and not verdicts:
        # Where the readers wrote is known: listing seven paths in a command is seven chances to get one wrong.
        if not written_down:
            raise ContractError('Ningún lector escribió todavía lo que leyó. Dale a cada uno su archivo de sheets.')
    changed = settle(root, project)
    if verdicts or written_down:
        wrong = record_readings(root, project, sources, verdicts or written_down, reader)
        changed += settle(root, project)
        # Registered: left there, an old reading would be registered again over a newer one.
        for file in () if verdicts else written_down:
            file.unlink()
    record = load(root, project)
    own = [name for name, row in record['statements'].items() if label in row['runs']]
    late = [name for name in outdated(root, project, sources) if name not in own]
    names, target = own + late, run or f'--project {project}'
    if not own and (run or not (late or verdicts or written_down)):
        path = shelf(root, project).parent / f'afirmaciones-{label}.txt'
        path.parent.mkdir(parents=True, exist_ok=True)
        saved = [{'id': name, 'text': row['text'], 'state': standing(record, name)['state']} for name, row in record['statements'].items()]
        settled = sum(row['state'] != 'unread' for row in saved)
        return {'kind': 'support', 'project': project, 'statements': [], **({'saved_in_project': saved} if saved else {}), 'write_to': str(path),
                'next_action': (f'No hay nada nuevo que comparar: {settled} cosas afirmadas ya se cotejaron con los {len(sources)} artículos del proyecto. '
                                'Para responder algo más: ' if settled and not run else '')
                               + f'Escribe en write_to lo que se puede afirmar para responder, {HOW}.'
                               + (' Si una de saved_in_project ya lo dice, pon su id en lugar del texto: conserva sus estudios.' if saved else '')
                               + f' Después: ez support {target} --say "{path}"'}
    record, left, files, unreadable = sheets(root, project, sources, record, names, label)
    changed += settle(root, project)
    rows, counted = of_run(root, project, label), len(late)
    against = any(row['kind'] in ('contradicts', 'cites_against') for change in changed for row in change['articles'])
    tell = ('Empieza por changes, antes que nada: es lo que los artículos nuevos le cambian a cosas que ya estaban afirmadas, y la persona puede haberlas '
            'escrito. ' + ('Las que traen un estudio en contra van primero: lee esa página con ez pdf y confirma que hable de las mismas condiciones; si no, '
                           'corrige ese juicio con una línea «<pair>: menciona» en un archivo, --verdicts <archivo> --reader "<quién>". ' if against else '')
            + ('Si trae written_in, ya está en un párrafo citado: dile cuál y ofrécele rehacerlo. ' if any(written_in(record, row['id']) for row in changed) else '')
            + 'Di qué decía (was), qué vale ahora (now) y muestra la frase del artículo. ' if changed else '')
    return {'kind': 'support', 'project': project, 'articles': len(sources), 'unread': left,
            **({'changes': [{**{k: v for k, v in row.items() if k != 'runs'}, **({'written_in': files_} if (files_ := written_in(record, row['id'])) else {})}
                            for row in changed]} if changed else {}),
            **({'affected_runs': sorted({name for row in changed for name in row['runs']} - {label})} if changed else {}),
            **({'also_comparing': f'{counted} afirmaciones de otros días con los artículos que entraron después'} if files and counted else {}),
            **({'rejected': wrong} if wrong else {}), **({'unreadable': sorted(set(unreadable))} if unreadable else {}),
            'statements': [{k: row[k] for k in ('id', 'text', 'state')} for row in rows] if files else rows,
            **({} if files else {'use': {state: USE[state] for state in dict.fromkeys(row['state'] for row in [*rows, *({'state': c['now']} for c in changed)])}}),
            **({'sheets': [Path(sheet).read_text(encoding='utf-8') if show else sheet for sheet, _ in files]} if files else {}),
            'next_action': tell + (('Las líneas de rejected no se guardaron: van otra vez en la lectura. ' if wrong else '')
                            + 'Dale cada archivo de sheets a un subagente económico, todos a la vez, con solo esto: «Lee <archivo> y haz lo que dice al '
                            f'comienzo». Después: ez support {target} --reader "<quién leyó>"' if files else
                            ('' if changed else 'Los artículos nuevos no cambian nada de lo que ya estaba afirmado: dilo. ')
                            + f'Para responder algo más con estos artículos: ez support {target} --say <archivo>.' if not rows else
                            'Escribe la respuesta con statements, cada una según lo que use dice de su state, con la cita y la página de sus artículos. Los '
                            'de mentions no se citan. Di qué quedó discutido, en parte o sin respaldo, y que lo leyó un lector automático.')}
