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

from . import design
from .contracts import ContractError, digest, now
from .presenter import short_citation
from .state import atomic_json, lock, read_json

KINDS = {'hallo': 'found', 'cita': 'cites', 'cita en contra': 'cites_against', 'contradice': 'contradicts', 'en parte': 'partly', 'menciona': 'mentions', 'dudoso': 'unsure'}
STATES = {'supported': 'Con respaldo propio', 'disputed': 'Hay estudios a favor y en contra', 'partial': 'Respaldada solo en parte',
          'second_hand': 'De segunda mano: falta el estudio original', 'contradicted': 'Los artículos no lo hallaron, o hallaron lo contrario',
          'unsure': 'Dudosa', 'mentioned_only': 'Sin respaldo: los artículos hablan del tema y no lo dicen',
          'absent': 'Ningún artículo del proyecto habla de esto', 'unread': 'Falta leer algún artículo'}
USE = {'supported': 'afírmala según lo que permite caution, y cita a los de found; si hay cites_against, dilo',
       'disputed': 'di las dos cosas: quiénes lo hallaron (found) y quiénes no, con su reason. Separa a los que hallaron lo contrario (contradicts) de los que no '
                   'hallaron ese efecto (no_effect): no es lo mismo. Si de un lado no los citas a todos, di '
                   'cuántos son (count), y nunca decidas por cuántos: un experimento y una encuesta no prueban lo mismo (study). A los de partly nómbralos con el alcance que dice su reason; si nadie más lo halló, son los que están a favor',
       'partial': 'escríbela con el alcance que dice reason, no como está, y cita a los de partly',
       'second_hand': 'cita al original que dice who si está en el proyecto; si no, «citado en», y ofrece conseguirlo',
       'contradicted': 'no la afirmes: cuenta lo que hallaron los de contradicts, y que los de no_effect no hallaron ese efecto, que no es lo mismo que lo contrario',
       'unsure': 'no la uses sin que la persona lea el pasaje', 'mentioned_only': 'no la uses',
       'absent': 'no la uses; ofrece buscar artículos sobre eso', 'unread': 'no la uses hasta que se lea lo que falta'}
# MATCH: how much of a search a passage has to hold for its article to be read, the same as in ez find. The rest is size.
# What an article can bring to a statement that is worth telling, the most serious first.
COUNT = {'found': ('lo halló', 'lo hallaron'), 'partly': ('lo halló en parte', 'lo hallaron en parte'), 'contradicts': ('halló lo contrario', 'hallaron lo contrario'),
         'no_effect': ('no halló ese efecto', 'no hallaron ese efecto'),
         'cites': ('lo toma de otro', 'lo toman de otros'), 'cites_against': ('cita lo contrario', 'citan lo contrario')}
KIND_NAMES = {'found': 'lo halló', 'partly': 'lo halló en parte', 'contradicts': 'halló lo contrario', 'no_effect': 'no halló ese efecto', 'cites': 'lo toma de otro', 'cites_against': 'cita lo contrario',
              'mentions': 'solo lo menciona', 'unsure': 'dudoso'}
NEWS = ['contradicts', 'no_effect', 'cites_against', 'found', 'partly']
MATCH, PAGES, BEFORE, AFTER, SHEET = 0.30, 2, 350, 250, 45000
VERDICT = re.compile(r'\W*([0-9a-f]{8})\W*:\s*(hall[oó]|cita en contra|cita|contradice|en parte|menciona|dudoso)\b\s*(?:a\b)?\s*:?\s*(.*?)\s*'
                     r'(?:[|;]\s*p\.?\s*(\d+)(?:\s*[-–,y]\s*p?\.?\s*\d+)?\s*:\s*(\S.*?))?\s*', re.S | re.I)
# A copy that differs in one of these does not say the same as the page.
TURNS = set('no not nor never neither none without cannot sin nunca tampoco ni'.split())
NUMBERED = re.compile(r'\[\s*\d+(?:\s*[,;–-]\s*\d+)*\s*\]')
AGREES = re.compile(r'\b(?:agree\w*|accord\w*|consistent|in line with|similar to|compar\w+|oppos\w+|contrary to|contrast\w*|unlike)\b', re.I)
OWN_VOICE = re.compile(r"\b(?:we|our|ours|us|(?:this|present|current) (?:study|work|paper|investigation|research|model|analysis|review)|here(?:in)?)\b", re.I)
CONCLUSION = re.compile(r'(?:^|[\r\n])[ \t]*(?:\d+\.?\d*\.?[ \t]*)?(?:conclusions?|concluding remarks|summary and conclusions?|conclusiones)[ \t:.]*(?=[\r\n])', re.I)

READER = '''Encargo: decide qué hace cada artículo con cada afirmación. No uses nada que sepas del tema.

De cada artículo tienes cómo empieza, qué concluye y los pasajes que más se parecen a las afirmaciones, y después las afirmaciones que
te tocan, cada una con su [xxxxxxxx]. Si con eso no alcanza, busca en {texts}\\<artículo>.txt, que lo trae entero, por página.

Para cada afirmación hazte tres preguntas, en este orden:
1. ¿El artículo mismo tiene algo sobre esto: un ensayo, una tabla, una figura, un cálculo, un modelo o, si es una revisión, su propio
   análisis de los estudios que reunió? Si solo lo cuenta de otros (un número de referencia, un autor y año, «se ha reportado») o como
   algo sabido o posible («puede deberse a», «es aceptado que»), es «cita», o «cita en contra» si cuenta lo contrario. Si lo cuenta de
   otros y además lo muestra con lo suyo, vale lo suyo. Si no dice si es así o no, es «menciona».
2. ¿Se dan en lo suyo las condiciones que pone la afirmación (cuando…, si…, a igual…, los que…)? Si no se dieron, no la contradice ni la
   halla: es «menciona».
3. ¿Qué le salió?
   halló       Lo mismo que dice la afirmación. Que haya estudiado un solo material o un solo rango no le quita nada: eso pasa siempre.
   en parte    Lo mismo, pero solo en una parte de lo que midió, o el propio artículo lo pone en duda.
   contradice  Lo contrario, o que no hay tal efecto.
   dudoso      Tiene algo suyo sobre esto y ni con el texto entero queda claro qué le salió. Si no tiene nada suyo, no es dudoso.

Lo tiene que decir el artículo. Si llegas tú, juntando dos datos o por lo que se deduce de otra cosa, no es «halló» ni «contradice».

Escribe en {verdicts} una línea por cada [xxxxxxxx], con todos, y nada más. En <de dónde> va lo propio del artículo de donde sale: la
figura, la tabla, el ensayo o el cálculo. La frase va copiada tal cual del artículo, en su idioma, de seis palabras o más, y tiene que
probarlo por sí sola; p y el número de la página donde está:
<xxxxxxxx>: halló: <de dónde> | p<N>: <frase>
<xxxxxxxx>: en parte: <de dónde>; <en qué parte sí y en cuál no> | p<N>: <frase>
<xxxxxxxx>: contradice: <de dónde>; <qué le salió> | p<N>: <frase>
<xxxxxxxx>: cita a <autor y año, o el número de referencia> | p<N>: <frase>
<xxxxxxxx>: cita en contra a <autor y año, o el número de referencia> | p<N>: <frase>
<xxxxxxxx>: menciona
<xxxxxxxx>: dudoso: <por qué>
Después responde solo cuántos hay de cada clase.
'''
CONFIRM = '''Encargo: otro lector dice que cada uno de estos artículos halló algo, y hay que confirmarlo antes de citarlo en una tesis. Desconfía de lo que
dice. No uses nada que sepas del tema.

De cada artículo tienes cómo empieza y qué concluye. De cada cosa que le atribuye el lector tienes una afirmación, si el artículo quedó A FAVOR
o EN CONTRA de ella, y la frase en que se apoya, entre »« dentro de su página. Si con eso no alcanza, busca en {texts}\\<artículo>.txt, que
lo trae entero, por página.

Antes de decidir mira, en esa página, cómo le salió eso al artículo, qué midió, en quién o en qué, y qué le salió: si es «sí» lo escribes, con sus
palabras, en no más de treinta, y no con las de la afirmación. Un estudio puede tener varias partes (dos fases, un ensayo y una encuesta): di cómo salió ESE resultado y en
cuántos, no la suma; si no queda claro, búscalo en el texto entero. Cómo salió es una de estas cuatro:
   sorteo     repartieron al azar quién recibía qué y compararon
   medición   lo midieron sin ese sorteo
   encuesta   es lo que respondieron las personas
   cálculo    un modelo, una simulación o el análisis de trabajos de otros
Responde «sí» solo si las cuatro que siguen son ciertas:
1. Es un resultado del propio artículo. Vale lo que midió, lo que calculó, lo que le dio un modelo o una simulación suyos y, si es una
   revisión, lo que concluye de su propio análisis. No vale lo que cuenta de otros trabajos, lo que da por sabido, lo que propone como
   explicación posible ni lo que aconseja o advierte.
2. En lo que estudió se dan las condiciones que pone la afirmación (cuando…, si…, a igual…, los que…).
3. A FAVOR: le salió lo que dice la afirmación. EN CONTRA: le salió lo opuesto, o que ese efecto no existe, no fue significativo o es
   despreciable. Lo tiene que decir el artículo, sin que lo deduzcas tú. Que haya estudiado un solo material o un solo rango no importa.
4. Lo que midió es lo que nombra la afirmación, y en quienes ella nombra: si habla de lo que hace una persona, no lo prueba lo que hizo un
   programa; si compara dos grupos, los tuvo que comparar; si compara lo que la gente cree con lo que pasó, tuvo que ver los dos.
   Lo que las personas respondieron en una encuesta o una entrevista vale como resultado, aunque nadie lo haya medido: es «sí» y escribes
   que lo respondieron. Si midió otra cosa que hace de medida de esa (cuánto entregan en vez de cuánto tardan), A FAVOR es «no, en
   parte» y EN CONTRA es «sí», y escribes cuál midió.

Escribe en {verdicts} una línea por cada [xxxxxxxx], con todos, y nada más:
<xxxxxxxx>: sí: <sorteo, medición, encuesta o cálculo>; <qué midió, en quién o en qué, y qué le salió>   (si quedó A FAVOR)
<xxxxxxxx>: sí, al revés: <lo mismo>   (si quedó EN CONTRA y le salió lo opuesto: donde la afirmación dice más, menos)
<xxxxxxxx>: sí, sin efecto: <lo mismo>   (si quedó EN CONTRA y no halló diferencia, no fue significativa o es despreciable)
<xxxxxxxx>: no, cita: <de quién lo toma, o por qué no es suyo>
<xxxxxxxx>: no, menciona: <qué condición no se da, o de qué habla en realidad>
<xxxxxxxx>: no, en parte: <qué dice la afirmación que el artículo no muestra>
Después responde solo cuántos «sí» y cuántos «no».
'''
CONFIRMED = re.compile(r'\W*([0-9a-f]{8})\W*\s*:?\s*(?:(s[ií])\b\W*(al rev[eé]s|sin efecto)?\W*(.*)|no\W+(cita|menciona|en parte)\s*:?\s*(\S.*))', re.S | re.I)
# What is cited as a study's own result, for or against, is what does most harm when it is not: one reader alone got one in four wrong (2026-12-28).
HAS_TO_BE_CONFIRMED = ('found', 'contradicts')

HOW = ('una por línea, así: <afirmación> | <búsqueda>; <otra búsqueda> | <ids de la entrega de donde sale>. Entre 4 y 8, las que responden la '
       'pregunta. Cada una dice una sola cosa que un artículo pudo haber hallado o refutado, con su condición, como iría en la tesis: sin '
       'nombres de artículos ni «algunos estudios». Si hay dos posturas, escribe una y la lectura dirá quién halló lo contrario. Las '
       'búsquedas van en el idioma de los artículos, con las palabras que ellos usarían')


def shelf(root, project):
    return Path(root) / 'support' / (digest(project)[:16] + '.json')


def sealed(record):
    return digest([record.get('statements'), record.get('pairs'), *(record[kind] for kind in ('paragraphs', 'sentences') if record.get(kind))])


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
    from .themes import opening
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
        blocks.append(f'ARTÍCULO {held[sha]}\n\nEMPIEZA: {opening(source, pages, 1800)}\n\nCONCLUYE: {conclusion(pages) or "(sin apartado de conclusiones)"}\n\nPASAJES\n'
                      + '\n'.join(f'p{page}: …{windows(pages[page - 1] if page <= len(pages) else "", by_page[page])}…' for page in sorted(by_page))
                      + '\n\nAFIRMACIONES\n' + '\n'.join(f'[{pair_key(name, sha)}] {record["statements"][name]["text"]}' for name in waiting))
    files = batched(shelf(root, project).parent, 'lectura', label, blocks, READER, texts(root, project, sources) if blocks else '')
    if not files:
        # Only when nobody has anything left to read for the first time: the two kinds of sheet are never given out together.
        files = confirmation(root, project, sources, record, names, label)
        left = sum(pending(record['pairs'][key]) for name in names for sha in speak[name] if (key := pair_key(name, sha)) in record['pairs']) if files else left
        # What kind of study each one is, asked once per article and only of those that something rests on.
        without = design.missing(record, sources, names)
        files += batched(shelf(root, project).parent, 'estudios', label, design.blocks(root, without, held), design.READER, texts(root, project, sources) if without else '', 'e')
        left += len(without)
    return record, left, files, unreadable


def batched(folder, kind, label, blocks, instructions, library, mark=''):
    """The sheets, cut so that several readers can work at once, each with the file where its reader writes."""
    batches, files = [], []
    for block in blocks:
        if not batches or sum(map(len, batches[-1])) + len(block) > SHEET:
            batches.append([])
        batches[-1].append(block)
    for old in folder.glob(f'{kind}-{label}-*.txt'):
        old.unlink()
    for number, batch in enumerate(batches, 1):
        sheet, verdicts = folder / f'{kind}-{label}-{number}.txt', folder / f'veredictos-{label}-{mark}{number}.txt'
        sheet.write_text(instructions.format(verdicts=verdicts, texts=library) + '\n\n' + '\n\n\n'.join(batch) + '\n', encoding='utf-8')
        files.append((str(sheet), str(verdicts)))
    return files


def as_printed(root, source, page, quote, alike=0.85):
    """(page, sentence) as the article prints it. A reader drops a dash, skips a word or gives the page next door, and sending the line back
    for that cost a second reading of one in three (2026-12-28). What is kept is always the page's own text, never the reader's copy."""
    from difflib import SequenceMatcher
    from .answers import CHECKED, body_pages
    from .local_pdf import locate
    from .vault import page_cache
    body = body_pages(page_cache(root, source))
    order = sorted(body, key=lambda number: (abs(number - page), number))
    for number in order:
        if locate(quote, body, number)['level'] in CHECKED:
            return number, quote
    asked = [word.casefold() for word in re.findall(r'\w+', NUMBERED.sub(' ', quote))]
    if len(asked) < 6:
        return page, quote
    for number in order:
        text = ' '.join(body[number].split())
        # The number of a reference is not a word of the sentence, and it comes back with the page's text.
        loose = [match.span() for match in NUMBERED.finditer(text)]
        words = [word for word in re.finditer(r'\w+', text) if not any(a <= word.start() < b for a, b in loose)]
        held = [word[0].casefold() for word in words]
        longest = SequenceMatcher(None, asked, held, autojunk=False).find_longest_match()
        first = max(0, longest.b - longest.a - 3)
        near = held[first:longest.b - longest.a + len(asked) + 3]
        blocks = [block for block in SequenceMatcher(None, asked, near, autojunk=False).get_matching_blocks() if block.size]
        if not blocks or sum(block.size for block in blocks) < alike * len(asked):
            continue
        start, end = blocks[0].b, blocks[-1].b + blocks[-1].size
        same = {n for block in blocks for n in range(block.b, block.b + block.size)}
        kept = {n for block in blocks for n in range(block.a, block.a + block.size)}
        differs = [near[n] for n in range(start, end) if n not in same] + [word for n, word in enumerate(asked) if n not in kept]
        if len(differs) > (1 - alike) * 2 * len(asked) or any(word in TURNS or any(c.isdigit() for c in word) for word in differs):
            continue
        left, right = words[first + start].start(), words[first + end - 1].end()
        left = text.rfind(' ', 0, left) + 1
        right = text.find(' ', right) if text.find(' ', right) >= 0 else len(text)
        return number, text[left:right]
    return page, quote


def borrowed(root, source, page, quote):
    """How the sentence goes on in the page, when it goes on to cite another work: a reader copied a finding up to just before its «[24,26]»."""
    from .answers import OTHER_WORK
    from .vault import page_cache
    text, start = ' '.join((page_cache(root, source)[page - 1] or '').split()), ' '.join(quote.split())
    at = text.find(start)
    # A sentence that ends there takes nothing from what comes next, unless its reference is printed after the full stop.
    if at < 0 or re.match(r'\s*[.?!](?!\s*\[)(?:\s|$)', start[-1] + text[at + len(start):] if start[-1] in '.?!' else text[at + len(start):]):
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
    page, quote = as_printed(root, source, int(page), ' '.join(quote.strip().strip('«»"“”').split()))
    checked = check_quote(root, sources, f'{source["content_sha256"][:12]}-p{page}: {quote}')
    if kind in ('found', 'contradicts') and (OTHER_WORK.search(quote) or NUMBERED.search(quote)) and not OWN_VOICE.search(quote):
        raise ContractError(f'{name}: esa frase cita a otro trabajo. Elige la frase donde el artículo da su propio resultado, o es «cita» o «cita en contra».')
    if kind in ('found', 'contradicts') and (rest := borrowed(root, source, checked['page'], quote)):
        raise ContractError(f'{name}: en la página esa frase sigue «{rest[:120]}»: lo toma de otro trabajo. Es «cita» o «cita en contra», o elige otra frase.')
    return name, dict(row, page=checked['page'], quote=checked['quote'], marker=checked['marker'])


def around(root, source, page, quote, before=BEFORE, after=AFTER):
    """The part of the page where a sentence is, with the sentence marked."""
    from .vault import page_cache
    pages, quote = page_cache(root, source), ' '.join(quote.split())
    text = ' '.join((pages[page - 1] if page <= len(pages) else '').split())
    at = text.find(quote)
    if at < 0:
        return f'»{quote}«'
    end = at + len(quote)
    return f'…{text[max(0, at - before):at]}»{quote}«{text[end:end + after]}…'


def pending(row):
    # What was confirmed with a bare yes is asked again: 9 of the 32 of one project did not hold when it had to say what was measured (2026-12-29).
    return row['kind'] in HAS_TO_BE_CONFIRMED and not row.get('came_from')


def confirmation(root, project, sources, record, names, label):
    """[(what a second reader has to read, where they write)] for the findings that only one has read, by article."""
    from .answers import ids, texts
    from .themes import opening
    from .vault import page_cache
    held, blocks, folder = ids(sources), [], shelf(root, project).parent
    for source in sources:
        rows = [(key, record['pairs'][key]) for name in names if (key := pair_key(name, source['content_sha256'])) in record['pairs'] and pending(record['pairs'][key])]
        if rows:
            pages = page_cache(root, source)
            blocks.append(f'ARTÍCULO {held[source["content_sha256"]]}\n\nEMPIEZA: {opening(source, pages)}\n\nCONCLUYE: {conclusion(pages, 1000) or "(sin apartado de conclusiones)"}\n\n'
                          + '\n\n'.join(f'[{key}] Afirmación: {record["statements"][row["statement"]]["text"]}\n  El lector dice que quedó '
                                        + ('A FAVOR.' if row['kind'] == 'found' else f'EN CONTRA: {row["reason"]}') + '\n'
                                        f'  p{row["page"]}: {around(root, source, row["page"], row["quote"])}' for key, row in rows))
    return batched(folder, 'confirmar', label, blocks, CONFIRM, texts(root, project, sources) if blocks else '')


def confirm(record, line, reader):
    """Apply one line of the second reader: when the two disagree, what claims less stays."""
    match = CONFIRMED.fullmatch(line)
    if not match:
        raise ContractError(f'«{line[:70]}» no tiene la forma del encargo.')
    row = record['pairs'].get(match[1])
    if not row or not pending(row):
        raise ContractError(f'{match[1]} no está entre los que había que confirmar.')
    came = re.match(r'(sorteo|medici[oó]n|encuesta|c[aá]lculo)\b\W*(.*)', match[4] or '', re.S | re.I)
    if match[2] and not came:
        raise ContractError(f'{match[1]}: después de «sí» di cómo salió: sorteo, medición, encuesta o cálculo; y qué midió.')
    if match[2] and len(came[2].split()) < 4:
        # A bare yes costs nothing: the seconds a program took to repair some code were confirmed as what it costs another programmer to change it (2026-12-29).
        raise ContractError(f'{match[1]}: di qué midió, en quién o en qué, y qué le salió.')
    if match[2] and row['kind'] == 'contradicts':
        # «No significant change» told as «found the opposite» is a mistake that a thesis would repeat: 2 of the 3 against one statement (2026-12-28).
        if not match[3]:
            raise ContractError(f'{match[1]}: quedó EN CONTRA; di «sí, al revés» o «sí, sin efecto».')
        row['kind'] = 'contradicts' if match[3].casefold().startswith('al') else 'no_effect'
    row['confirmed_by'] = reader
    if match[2]:
        row.update(reason=' '.join(came[2].split()), came_from=design.CAME[design.plainly(came[1])])
    else:
        less, why = match[5].casefold(), ' '.join(match[6].split())
        for_it = row['kind'] == 'found'
        kind = {'cita': 'cites' if for_it else 'cites_against', 'menciona': 'mentions', 'en parte': 'partly' if for_it else 'unsure'}[less]
        row.update(first_read_as=row['kind'], kind=kind)
        row.pop('reason', None)
        row['who' if less == 'cita' else 'reason'] = why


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
    kept, wrong, second, cards, unsorted, articles = {}, missing, [], {}, set(), {design.key(s['content_sha256']): s for s in sources}
    for line in lines:
        # A heading or a count that the reader left in the file is not a reading.
        if not re.match(r'\W*[0-9a-f]{8}\b', line):
            continue
        try:
            if (found := re.search(r'[0-9a-f]{8}', line)) and found[0] in articles:
                unsorted.add(articles[found[0]]['content_sha256'])
                sha, card = design.read(root, sources, articles, line)
                cards[sha] = dict(card, reader=' '.join(reader.split()), read_at=now())
                continue
            if CONFIRMED.fullmatch(line):
                second.append(line)
                continue
            name, row = judged(root, sources, known, line)
            kept[name] = dict(row, reader=' '.join(reader.split()), read_at=now())
        except ContractError as exc:
            wrong.append(str(exc))

    def apply(record):
        record['pairs'].update(kept)
        if cards:
            record.setdefault('studies', {}).update(cards)
        for sha in unsorted - set(cards):
            record.setdefault('unsorted', {})[sha] = record.get('unsorted', {}).get(sha, 0) + 1
        for line in second:
            try:
                confirm(record, line, ' '.join(reader.split()))
            except ContractError as exc:
                wrong.append(str(exc))
    save(root, project, apply)
    return wrong


def standing(record, name):
    """What a statement is worth with what has been read: its state and, for each kind, the articles with their page, their sentence and what
    kind of study they are."""
    statement, kinds = record['statements'][name], {}
    keys = [pair_key(name, sha) for sha in statement.get('speak', [])]
    rows = [record['pairs'].get(key) for key in keys]
    for key, row in zip(keys, rows):
        if row:
            # The marker names this reading, not the page: a citation has to say what the article is being cited for.
            kinds.setdefault(row['kind'], []).append({**{k: row[k] for k in ('citation', 'page') if row.get(k)}, **({'marker': f'[EZ:{key}]'} if row.get('quote') else {}),
                                                      **{k: row[k] for k in ('quote', 'who', 'reason') if row.get(k)},
                                                      **({'study': design.label(card)} if row['kind'] in design.OWN and (card := design.of_quote(record, row)) else {}),
                                                      **({'here': how} if row['kind'] in design.OWN and (how := design.here(record, row)) else {})})
    cards = {kind: [design.of_quote(record, row) for row in rows if row and row['kind'] == kind] for kind in design.OWN if kind in kinds}
    known = any(card for held in cards.values() for card in held)
    for kind, held in cards.items():
        # The ones that prove more go first: whoever writes takes the first ones.
        kinds[kind] = [row for _, _, row in sorted((design.weight(card), at, row) for at, (card, row) in enumerate(zip(held, kinds[kind])))]
    careful = design.caution(cards.get('found', []), cards.get('partly', []), cards.get('contradicts', []) + cards.get('no_effect', [])) if known else None
    if 'mentions' in kinds:
        kinds['mentions'] = [row['citation'] for row in kinds['mentions']]
    waiting = sum(not row or pending(row) for row in rows)
    # Once settled it keeps its worth while a newer article waits to be read.
    if 'settled' not in statement and (waiting or 'speak' not in statement):
        state = 'unread'
    elif {'found', 'partly'} & set(kinds) and {'contradicts', 'no_effect'} & set(kinds):
        # Four found it in part and one found no effect: called «contradicted», the person was told that nothing supported it (2026-12-28).
        state = 'disputed'
    elif 'found' in kinds:
        state = 'supported'
    else:
        state = next(found for kind, found in (('contradicts', 'contradicted'), ('no_effect', 'contradicted'), ('partly', 'partial'), ('cites', 'second_hand'), ('cites_against', 'mentioned_only'), ('unsure', 'unsure'),
                                               ('mentions', 'mentioned_only'), (None, 'absent')) if kind in kinds or kind is None)
    count = ', '.join(f'{len(kinds[kind])} {words[len(kinds[kind]) > 1]}' for kind, words in COUNT.items() if kind in kinds)
    kinds_of_study = {COUNT[kind][len(held) > 1]: design.told(held) for kind, held in cards.items()} if known else {}
    return {'id': name, 'text': statement['text'], 'state': state, **({'count': count} if count else {}), **({'by_study': kinds_of_study} if kinds_of_study else {}),
            **({'caution': careful} if careful else {}), **kinds, **({'waiting': waiting} if waiting else {}),
            **({'changes': [explained(change) for change in statement['changes']]} if statement.get('changes') else {}),
            'articles_that_do_not_speak_of_it': len(statement.get('searched', [])) - len(rows)}


def weight(kind):
    return NEWS.index(kind) if kind in NEWS else len(NEWS)


def explained(change):
    """A change with no article behind says so: without a reason, an agent told a person that new studies had come in (2026-12-28)."""
    return change if change['articles'] else dict(change, why='No entró ningún artículo ni cambió lo que dice alguno: EZ corrigió cómo resume lo que ya estaba leído.')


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
            rows = {key: row for sha in statement['speak'] if (row := record['pairs'].get(key := pair_key(name, sha)))}
            if before:
                was = before.get('kinds')
                # An article read again that says the same is not news; one that now says something else is, and it did not just arrive.
                news = [{'pair': key, **{k: row[k] for k in ('kind', 'citation', 'page', 'quote', 'who', 'reason') if row.get(k)},
                         **({'before': KIND_NAMES[was[key]]} if was and key in was else {})}
                        for key, row in rows.items() if (row['read_at'] > before['at'] and row['kind'] in NEWS if was is None else
                                                         was.get(key) != row['kind'] and {row['kind'], was.get(key)} & set(NEWS))]
                if not news and found['state'] == before['state']:
                    continue
                change = {'at': at, 'was': before['state'], 'now': found['state'], 'articles': sorted(news, key=lambda row: weight(row['kind']))}
                statement.setdefault('changes', []).append(change)
                changed.append({'id': name, 'text': statement['text'], **explained(change), 'runs': list(statement['runs'])})
            statement['settled'] = {'at': at, 'state': found['state'], 'kinds': {key: row['kind'] for key, row in rows.items()}}
    if shelf(root, project).exists():
        save(root, project, apply)
    return sorted(changed, key=lambda row: (row['was'] == row['now'], min([weight(a['kind']) for a in row['articles']], default=len(NEWS))))


def report_file(root, project, row):
    """Where a delivered paragraph is now. Only its name counts: with the whole path, correcting it in a copy of the folder wrote over the one
    in the original, and moving the folder lost the notice that a new study contradicts it (2026-12-28)."""
    from .workspace import project_dir
    return project_dir(root, project) / 'reports' / row['file'].replace('\\', '/').rpartition('/')[2]


def written_in(root, project, record, name):
    """The cited paragraphs of the project that use a statement."""
    from .workspace import link
    return [link(file) for row in record.get('paragraphs', {}).values() if name in row['statements'] and (file := report_file(root, project, row)).is_file()]


def outgrown(root, project, record):
    """The cited paragraphs that rest on a reading that has changed since: a study they cite for something it is no longer said to have found."""
    from .workspace import link
    found = []
    for row in record.get('paragraphs', {}).values():
        changed = [{'citation': now_['citation'], 'was': KIND_NAMES[kind], 'now': KIND_NAMES[now_['kind']], **({'reason': why} if (why := now_.get('reason') or now_.get('who')) else {})}
                   for name, kind in row.get('pairs', {}).items() if (now_ := record['pairs'][name])['kind'] != kind]
        if changed and (file := report_file(root, project, row)).is_file():
            found.append({'file_link': link(file), 'studies': changed})
    return found


def outdated(root, project, sources=None):
    """{statement: how many articles of the project it has not been compared with} of the ones that already had a worth."""
    from .library import project_sources
    everyone = {s['content_sha256'] for s in (project_sources(root, project) if sources is None else sources)}
    record = load(root, project)
    worth = {name: standing(record, name) for name in record['statements']}
    left = {name: len(everyone - set(record['statements'][name]['searched'])) + row.get('waiting', 0)
            for name, row in worth.items() if row['state'] != 'unread'}
    return {name: count for name, count in left.items() if count}


def settled(root, project, run=None):
    """How many statements of a project, or of one run's answer, already have a worth."""
    record = load(root, project)
    return sum(standing(record, name)['state'] != 'unread' for name, row in record['statements'].items() if run is None or run in row['runs'])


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
    changed, sorted_before = settle(root, project), len(load(root, project).get('studies', {}))
    if verdicts or written_down:
        wrong = record_readings(root, project, sources, verdicts or written_down, reader)
        changed += settle(root, project)
        # Registered: left there, an old reading would be registered again over a newer one.
        for file in () if verdicts else written_down:
            file.unlink()
    record = load(root, project)
    own = [name for name, row in record['statements'].items() if label in row['runs']]
    late = [name for name in outdated(root, project, sources) if name not in own]
    # What was affirmed before EZ asked what kind of study each one is: asked when the project is looked at, not in the middle of another question.
    untold = [] if run else [name for name in record['statements'] if name not in own + late and design.missing(record, sources, [name])]
    names, target = own + late + untold, run or f'--project {project}'
    if not own and (run or not (names or verdicts or written_down)):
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
    rows, counted, redo = of_run(root, project, label), len(late), [] if files else outgrown(root, project, current(root, project, sources))
    confirming, studying = (any(Path(sheet).name.startswith(kind) for sheet, _ in files) for kind in ('confirmar', 'estudios'))
    against = any(row['kind'] in ('contradicts', 'no_effect', 'cites_against') for change in changed for row in change['articles'])
    tell = ('Empieza por changes, antes que nada: son cosas ya afirmadas a las que algo les cambió, y la persona puede haberlas escrito. Di por qué según lo '
            'que trae cada una: un artículo que entró, uno que se volvió a leer (before: lo que se le había anotado) o why. ' + ('Las que traen un estudio en contra van primero: lee esa página con ez pdf y confirma que hable de las mismas condiciones; si no, '
                           'corrige ese juicio con una línea «<pair>: menciona» en un archivo, --verdicts <archivo> --reader "<quién>". ' if against else '')
            + ('Si trae written_in, ya está en un párrafo citado: dile cuál y ofrécele rehacerlo. ' if any(written_in(root, project, record, row['id']) for row in changed) else '')
            + 'Di qué decía (was), qué vale ahora (now) y muestra la frase del artículo. ' if changed else '')
    if redo:
        tell += ('Los párrafos de paragraphs_to_redo ya están escritos y citan un estudio por algo que ya no se sostiene (was, now): dile cuál y qué cita, y ofrécele '
                 'rehacerlo con ez draft. ')
    return {'kind': 'support', 'project': project, 'articles': len(sources), 'unread': left,
            **({'changes': [{**{k: v for k, v in row.items() if k != 'runs'}, **({'written_in': files_} if (files_ := written_in(root, project, record, row['id'])) else {})}
                            for row in changed]} if changed else {}),
            **({'paragraphs_to_redo': redo} if redo else {}),
            **({'affected_runs': sorted({name for row in changed for name in row['runs']} - {label})} if changed else {}),
            **({'also_comparing': f'{counted} afirmaciones de otros días con los artículos que entraron después'} if files and counted else {}),
            **({'rejected': wrong} if wrong else {}), **({'unreadable': sorted(set(unreadable))} if unreadable else {}),
            'statements': [{k: row[k] for k in ('id', 'text', 'state')} for row in rows] if files else rows,
            **({} if files else {'use': {state: USE[state] for state in dict.fromkeys(row['state'] for row in [*rows, *({'state': c['now']} for c in changed)])}}),
            **({'sheets': [Path(sheet).read_text(encoding='utf-8') if show else sheet for sheet, _ in files]} if files else {}),
            'next_action': tell + (('Las líneas de rejected no se guardaron: van otra vez en la lectura. ' if wrong else '')
                            + ('Los de estudios-… preguntan qué clase de estudio es cada artículo que se va a citar; se pregunta una sola vez. ' if studying else '')
                            + ('Falta confirmar lo que un solo lector dio como hallazgo, que es lo que se va a citar. Son pocas y deciden todo: usa un modelo intermedio, no el más '
                               'económico, y no al que leyó. ' if confirming else '')
                            + f'Dale cada archivo de sheets a un subagente{"" if confirming else " económico"}, todos a la vez, con solo esto: «Lee <archivo> y haz lo que dice al '
                            f'comienzo». Después: ez support {target} --reader "<quién leyó>"' if files else
                            ('' if changed else 'Ya se sabe qué clase de estudio es cada uno de los que sostienen lo afirmado: ez recall lo trae en study, by_study y caution. '
                             if len(record.get('studies', {})) > sorted_before else 'Los artículos nuevos no cambian nada de lo que ya estaba afirmado: dilo. ')
                            + f'Para responder algo más con estos artículos: ez support {target} --say <archivo>.' if not rows else
                            'Escribe la respuesta con statements, cada una según lo que use dice de su state, con la cita y la página de sus artículos. No cuentes votos: di con '
                            'qué clase de estudio lo halló cada uno (study, by_study) y cumple caution si lo trae. Los '
                            'de mentions no se citan. Di qué quedó discutido, en parte o sin respaldo, y que lo leyó un lector automático.')}
