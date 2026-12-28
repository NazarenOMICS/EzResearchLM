"""What can be affirmed, and which studies stand behind each thing: they found it, take it from others, say the opposite or only mention it.

NotebookLM gives the panorama of a corpus, and its citations are not support: it cites a source because it talks about the
subject. In a real run the sentences it backed most were headings, and the passages it gave as proof included the licence of
the journal (2026-12-28). So the unit here is not its sentence but a statement: one idea, written by the agent from that
panorama as it would go in a thesis. EZ looks for it in every article of the project, not only in those NotebookLM cited, and
a second reader who does not know the question says article by article what it does with it. EZ checks what a program can
check: that the sentence the reader chose is on that page, and that a finding is not read off a sentence that cites others.

Statements and readings belong to the project and not to the run: asked another day, the same statement keeps its studies, and
an article that arrived since is the only one left to read.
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
       'disputed': 'di las dos cosas: quiénes lo hallaron (found) y quiénes hallaron lo contrario (contradicts), con su reason',
       'partial': 'escríbela con el alcance que dice reason, no como está, y cita a los de partly',
       'second_hand': 'cita al original que dice who si está en el proyecto; si no, «citado en», y ofrece conseguirlo',
       'contradicted': 'no la afirmes: cuenta lo que hallaron los de contradicts',
       'unsure': 'no la uses sin que la persona lea el pasaje', 'mentioned_only': 'no la uses',
       'absent': 'no la uses; ofrece buscar artículos sobre eso', 'unread': 'no la uses hasta que se lea lo que falta'}
# MATCH: how much of a search a passage has to hold for its article to be read, the same as in ez find. The rest is size.
MATCH, PAGES, BEFORE, AFTER, SHEET = 0.30, 2, 350, 250, 45000
VERDICT = re.compile(r'\W*([0-9a-f]{8})\W*:\s*(hall[oó]|cita en contra|cita|contradice|en parte|menciona|dudoso)\b\s*(?:a\b)?\s*:?\s*(.*?)\s*'
                     r'(?:\|\s*p\.?\s*(\d+)\s*:\s*(\S.*?))?\s*', re.S | re.I)
NUMBERED = re.compile(r'\[\s*\d+(?:\s*[,;–-]\s*\d+)*\s*\]')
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


def load(root, project):
    path = shelf(root, project)
    if not path.exists():
        return {'project': project, 'statements': {}, 'pairs': {}}
    record = read_json(path)
    if record.get('hash') != digest([record.get('statements'), record.get('pairs')]):
        raise ContractError(f'El registro {path.name} cambió fuera de EZ; no se sirve.')
    return record


def save(root, project, change):
    """Apply one change to the registry with nobody else writing it."""
    path = shelf(root, project)
    path.parent.mkdir(parents=True, exist_ok=True)
    with lock(path.parent):
        record = load(root, project)
        change(record)
        record['hash'] = digest([record['statements'], record['pairs']])
        atomic_json(path, record)
    return record


def pair_key(statement, sha):
    return digest([statement, sha])[:8]


def cite(source):
    return short_citation(source) or source.get('title') or source['content_sha256'][:12]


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
    """({statement: articles that speak of it}, {(statement, article): passages}) over every article of the project."""
    from .answers import index, ranked
    held, speak, passages = index(root, project, sources), {}, {}
    by_hash = {s['content_sha256'] for s in sources}
    for name in names:
        row = record['statements'][name]
        cited = {sha: given for sha, given in row['cited'].items() if sha in by_hash}
        speak[name] = set(cited)
        for match, source, pages in ranked(held, row['terms']):
            sha = source['content_sha256']
            if match >= MATCH or sha in cited:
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
    library = texts(root, project, sources) if batches else ''
    for number, batch in enumerate(batches, 1):
        sheet, verdicts = (folder / f'{name}-{label}-{number}.txt' for name in ('lectura', 'veredictos'))
        # What a reader wrote for the previous sheet would pass for what this one is going to write.
        verdicts.unlink(missing_ok=True)
        sheet.write_text(READER.format(verdicts=verdicts, texts=library) + '\n\n' + '\n\n\n'.join(batch) + '\n', encoding='utf-8')
        files.append((str(sheet), str(verdicts)))
    return record, left, files, unreadable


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
    rows = [record['pairs'].get(pair_key(name, sha)) for sha in statement.get('speak', [])]
    for row in filter(None, rows):
        kinds.setdefault(row['kind'], []).append({k: row[k] for k in ('citation', 'page', 'marker', 'quote', 'who', 'reason') if row.get(k)})
    if 'mentions' in kinds:
        kinds['mentions'] = [row['citation'] for row in kinds['mentions']]
    waiting = len(rows) - len(list(filter(None, rows)))
    if waiting or 'speak' not in statement:
        state = 'unread'
    elif 'found' in kinds:
        state = 'disputed' if 'contradicts' in kinds else 'supported'
    else:
        state = next(found for kind, found in (('contradicts', 'contradicted'), ('partly', 'partial'), ('cites', 'second_hand'), ('cites_against', 'mentioned_only'), ('unsure', 'unsure'),
                                               ('mentions', 'mentioned_only'), (None, 'absent')) if kind in kinds or kind is None)
    return {'id': name, 'text': statement['text'], 'state': state, **kinds, **({'waiting': waiting} if waiting else {}),
            'articles_that_do_not_speak_of_it': len(statement.get('searched', [])) - len(rows)}


def of_run(root, project, run):
    """What can be said to answer a run's question, in the order it was written."""
    record = load(root, project)
    names = [name for name, row in record['statements'].items() if run in row['runs']]
    return [standing(record, name) for name in sorted(names, key=lambda name: record['statements'][name]['runs'][run])]


def related(root, project, question, limit=6):
    """The statements of the project that speak of a question, with their studies: what was already settled another day."""
    from .vault import bm25
    from .workspace import topic_words
    record = load(root, project)
    names = list(record['statements'])
    asked = topic_words(question)
    if not names or not asked:
        return []
    scores = bm25(set(asked), [sorted(topic_words(record['statements'][name]['text'])) for name in names])
    return [standing(record, name) for score, name in sorted(zip(scores, names), key=lambda pair: -pair[0]) if score > 0][:limit]


def review(root, project, run=None, answer=None, say=None, verdicts=(), reader=None, show=False):
    """What can be affirmed for a question: write it, have it read against every article, and get it back with its studies."""
    from .answers import library
    sources, label, wrong = library(root, project), run or digest(project)[:8], []
    if not sources:
        raise ContractError(f'El proyecto {project} no tiene PDFs verificados para cotejar.')
    if say:
        given = written(say, load(root, project)['statements'], {c['id'] for c in answer['claims']} if answer else None)

        def add(record):
            # The file is the whole list: what is no longer in it stays in the project and leaves this answer.
            for row in record['statements'].values():
                row['runs'].pop(label, None)
            for order, (name, row) in enumerate(given.items()):
                kept = record['statements'].setdefault(name, {'text': row['text'], 'terms': [], 'cited': {}, 'runs': {}, 'written_at': now()})
                kept['terms'] = list(dict.fromkeys([*kept['terms'], *row['terms']]))
                kept['runs'][label] = order
                for sha, passages in cited_passages(answer, set(row['from'])).items():
                    kept['cited'][sha] = [list(x) for x in dict.fromkeys(tuple(x) for x in [*kept['cited'].get(sha, []), *passages])]
        save(root, project, add)
    if reader and not verdicts:
        # Where the readers wrote is known: listing seven paths in a command is seven chances to get one wrong.
        verdicts = sorted(shelf(root, project).parent.glob(f'veredictos-{label}-*.txt'))
        if not verdicts:
            raise ContractError('Ningún lector escribió todavía lo que leyó. Dale a cada uno su archivo de sheets.')
    if verdicts:
        wrong = record_readings(root, project, sources, verdicts, reader)
    record = load(root, project)
    names = [name for name, row in record['statements'].items() if label in row['runs']]
    target = run or f'--project {project}'
    if not names:
        path = shelf(root, project).parent / f'afirmaciones-{label}.txt'
        path.parent.mkdir(parents=True, exist_ok=True)
        saved = [{'id': name, 'text': row['text'], 'state': standing(record, name)['state']} for name, row in record['statements'].items()]
        return {'kind': 'support', 'project': project, 'statements': [], **({'saved_in_project': saved} if saved else {}), 'write_to': str(path),
                'next_action': f'Escribe en write_to lo que se puede afirmar para responder, {HOW}.'
                               + (' Si una de saved_in_project ya lo dice, pon su id en lugar del texto: conserva sus estudios.' if saved else '')
                               + f' Después: ez support {target} --say "{path}"'}
    record, left, files, unreadable = sheets(root, project, sources, record, names, label)
    rows = of_run(root, project, label)
    return {'kind': 'support', 'project': project, 'articles': len(sources), 'unread': left,
            **({'rejected': wrong} if wrong else {}), **({'unreadable': sorted(set(unreadable))} if unreadable else {}),
            'statements': [{k: row[k] for k in ('id', 'text', 'state')} for row in rows] if files else rows,
            **({} if files else {'use': {state: USE[state] for state in dict.fromkeys(row['state'] for row in rows)}}),
            **({'sheets': [Path(sheet).read_text(encoding='utf-8') if show else sheet for sheet, _ in files]} if files else {}),
            'next_action': (('Las líneas de rejected no se guardaron: van otra vez en la lectura. ' if wrong else '')
                            + 'Dale cada archivo de sheets a un subagente económico, todos a la vez, con solo esto: «Lee <archivo> y haz lo que dice al '
                            f'comienzo». Después: ez support {target} --reader "<quién leyó>"' if files else
                            'Escribe la respuesta con statements, cada una según lo que use dice de su state, con la cita y la página de sus artículos. Los '
                            'de mentions no se citan. Di qué quedó discutido, en parte o sin respaldo, y que lo leyó un lector automático.')}
