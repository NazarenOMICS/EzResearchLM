"""What kind of study stands behind each citation.

«It rose 13 %» weighs one thing when the authors decided by lot who did what, and another when people were asked how they think they are doing.
EZ counted both the same, so a statement held by opinion surveys read as solid as one held by an experiment (2026-12-28). A reader says once per
article what its authors did, to whom, and whether what they compare was measured or told; EZ checks that the sentence is on its page and that the
figures are in the article. There is no score, and neither the journal nor the authors count: the person decides what a kind of study is worth in
their field, and can only do it if they are told which one it was.
"""
from collections import Counter
import re

from .contracts import ContractError, digest

# From what lets one say «it is because of this» to what only tells it. It orders the studies of one side; it does not add up.
ORDER = ('experimento al azar', 'sintesis', 'experimento', 'comparacion', 'encuesta', 'entrevistas', 'modelo', 'revision')
SHOWN = {'experimento al azar': ('experimento al azar', 'experimentos al azar'), 'sintesis': ('síntesis de estudios', 'síntesis de estudios'),
         'experimento': ('experimento', 'experimentos'), 'comparacion': ('comparación sin sorteo', 'comparaciones sin sorteo'), 'encuesta': ('encuesta', 'encuestas'),
         'entrevistas': ('estudio de entrevistas o casos', 'estudios de entrevistas o casos'), 'modelo': ('modelo o cálculo', 'modelos o cálculos'),
         'revision': ('revisión sin resultado propio', 'revisiones sin resultado propio')}
MEASURED = {'medido': 'medido', 'dicho': 'según lo que responden las personas', 'no se aplica': ''}
DRAWN = re.compile(r'\b(?:randomly|at random)\s(?:\w+\s)?(?:assign|allocat|divid|split)\w*|\b(?:assign|allocat|divid|split)\w*\s(?:\w+\s){0,4}(?:randomly|at random)\b|'
                   r'\brandomi[sz](?:ed|ation)\b|\b(?:asign|repart|divid)\w*\s(?:\w+\s){0,4}(?:al azar|por sorteo|aleatoriamente)\b', re.I)
# The two that prove most are believed only if their own sentence shows it: an essay on «multiple comprehensive studies» was called a synthesis (2026-12-28).
SHOWS = {'experimento al azar': DRAWN,
         'sintesis': re.compile(r'search|database|inclusion|eligib|PRISMA|meta-?analy|systematic|scopus|web of science|b[uú]squeda|bases? de datos|inclusi[oó]n|sistem[aá]tic', re.I)}
# What a synthesis gathers. «The Google search index for Airbnb» had a word of a search and made a synthesis of a study with its own data (2026-12-29).
GATHERS = re.compile(r'\b(?:stud(?:y|ies)|articles?|papers?|publications?|literature|records|reviews?|PRISMA|scopus|web of science|meta-?analy\w*|estudios?|art[ií]culos?|trabajos|literatura|revisi[oó]n|'
                     r'publicaciones|metaan[aá]lisis)\b', re.I)
OWN = ('found', 'partly', 'contradicts', 'no_effect')
LINE = re.compile(r'\W*([0-9a-f]{8})\W*:\s*([^|]+?)\s*\|\s*([^|]+?)\s*\|\s*([^|]+?)\s*\|\s*(?:p\.?\s*(\d+)(?:\s*[-–,y]\s*p?\.?\s*\d+)?\s*:)?\s*(\S.*?)\s*', re.S | re.I)
FIGURE = re.compile(r'\d{1,3}(?:[., \u202f\xa0]\d{3})+(?!\d)|\d+(?:[.,]\d+)?')
# Where an article says how many took part. «568 employees» about something else is not here, and «47 participants», outside the abstract, is (2026-12-28).
HOW_MANY = re.compile(r'(?:\b[nN]\s?=\s?|\b(?:sample|total|population|involv(?:ing|ed)|left (?:us )?with|muestra|total)\s(?:size\s)?(?:of\s|was\s|with\s|de\s)?)(\d[\d,.]*\d|\d)(?![\d%])|'
                      r'(?<![\d.,])(\d[\d,.]*\d|\d)\s(?:\w+\s)?(?:participants|respondents|subjects|participantes|encuestados)\b')
SIMULATED = re.compile(r'\b(?:simulat\w+|molecular dynamics|monte carlo|finite element|numerical(?:ly)?|simulaci\w+)\b', re.I)
TOUCHED = re.compile(r'\b(?:measur\w+|experiment\w*|specimens?|samples?|fabricat\w+|prepared|synthesi[sz]\w+|participants|tested|medi(?:mos|d[ao]s?|ción|ciones)|ensay\w+)\b', re.I)

READER = '''Encargo: di qué clase de estudio es cada artículo, para que quien lo cite en una tesis sepa cuánto prueba. Cuenta lo que hicieron los
autores: no la fama de la revista, ni lo que sepas del tema, ni cómo llaman ellos a su estudio.

De cada artículo tienes su [xxxxxxxx], cómo empieza y los pasajes donde parece contar cómo trabajó. Si con eso no alcanza, búscalo en su texto entero,
que está por página en {texts}.

1. Clase. La primera de esta lista que describa de dónde sale su resultado principal:
   síntesis             Buscó los estudios de otros de una manera que cuenta (dónde, con qué criterios) y sacó de todos un resultado suyo.
   experimento al azar  Se decidió por sorteo quién o qué recibía cada cosa, y compararon. Elegir al azar a quién preguntarle no es esto.
   experimento          Los autores fijaron las condiciones y compararon, sin sorteo: un ensayo de laboratorio, un banco de prueba, un prototipo.
                        Una simulación no lo es.
   comparación          Compararon grupos o momentos que no asignaron ellos: un antes y después, un cambio que pasó solo, registros ya existentes.
   encuesta             Hicieron preguntas y relacionaron las respuestas entre sí.
   entrevistas          Entrevistas, observación o unos pocos casos contados en detalle, sin medir cuánto.
   modelo               Un cálculo o una simulación, sin datos propios.
   revisión             Cuenta lo que hallaron otros sin decir cómo los buscó, o argumenta.
2. A quiénes o qué estudió y cuántos fueron (personas, empresas, piezas, muestras: no semanas), en doce palabras o menos, en castellano. La cifra es
   la de los que entran en el resultado (no los invitados ni los que empezaron); si no la ves, búscala en su texto entero.
3. De dónde sale el dato de su resultado principal: «medido» si lo registró un aparato, un sistema o una prueba; «dicho» si es lo que las personas
   responden de sí mismas o de otros, aunque sea con puntaje, en cuestionario o en entrevista; o «no se aplica» si no tiene datos propios.
4. La frase del artículo que muestra que es de esa clase, copiada tal cual, en su idioma, de seis palabras o más, con el número de su página. La de una
   síntesis dice cómo buscó los estudios y la de un experimento al azar dice que hubo sorteo: si no la encuentras, no es de esa clase.

Escribe en {verdicts} una línea por cada [xxxxxxxx], con todos, y nada más:
<xxxxxxxx>: <clase> | <a quiénes o qué, y cuántos> | <medido, dicho o no se aplica> | p<N>: <frase>
Después responde solo cuántos hay de cada clase.
'''

# How authors tell what they did, whatever the field.
TOLD = re.compile(r'\b(?:randomi[sz]\w+|random(?:ly)? (?:assign|allocat|select|sampl)\w*|experiment(?:al)? (?:set-?up|design|procedure|apparatus|rig)|we conducted|was conducted|'
                  r'were conducted|control group|treatment group|participants|respondents|questionnaires?|surveys?|sample (?:size|of)|sampling|interview\w*|likert|'
                  r'data (?:were|was|are) (?:collected|obtained|gathered)|data ?set|observations|panel data|difference-in-differences|natural experiment|before and after|'
                  r'cross-sectional|longitudinal|simulat\w+|specimens?|samples were|measured (?:with|using|by)|meta-analy\w+|systematic(?:ally)? (?:review|search)\w*|inclusion criteria|'
                  r'n ?= ?\d+|(?:total|sample) of \d[\d,]*|\d[\d,]* (?:\w+ ){0,2}(?:participants|respondents|subjects|people|individuals|employees|workers|firms|companies|households|students|specimens|samples|observations|cases)|'
                  r'al azar|aleatori\w+|encuest\w+|cuestionario\w*|entrevist\w+|muestra de|participantes|se midi\w+|ensayos?)\b', re.I)


def methods(pages, passages=5, width=520):
    """The places where an article seems to tell how it was done, each with its page: where most of those words come together."""
    from .answers import body_pages
    held = []
    for number, page in body_pages(pages).items():
        text = ' '.join(page.split())
        for start in range(0, len(text), width):
            piece = text[max(0, start - 60):start + width]
            told = {found.group().casefold() for tells in (TOLD, DRAWN, HOW_MANY) for found in tells.finditer(piece)}
            if told:
                held.append((-len(told), number, start, piece))
    held.sort()
    # Whether there was a draw and how many took part decide the card, and where they are said there is often little else.
    first = [row for tells in (DRAWN, HOW_MANY) for row in [row for row in held if tells.search(row[3])][:2]]
    best = sorted(list(dict.fromkeys([*first, *held]))[:passages], key=lambda row: row[1:3])
    return '\n'.join(f'p{number}: …{piece}…' for _, number, _, piece in best) or '(ningún pasaje lo cuenta: busca en el texto entero)'


def key(sha):
    return digest(['study', sha])[:8]


def missing(record, sources, names):
    """The articles that some statement rests on and nobody has said yet what kind of study they are. One that failed twice stays unsorted: the
    answer does not wait for it."""
    done = {*record.get('studies', {}), *(sha for sha, times in record.get('unsorted', {}).items() if times > 1)}
    own = {row['sha'] for row in record['pairs'].values() if row['statement'] in names and row['kind'] in OWN}
    return [source for source in sources if source['content_sha256'] in own - done]


def blocks(root, sources, ids):
    from .themes import opening
    from .vault import page_cache
    found = []
    for source in sources:
        pages = page_cache(root, source)
        found.append(f'[{key(source["content_sha256"])}] ARTÍCULO (texto entero: {ids[source["content_sha256"]]}.txt)\n\nEMPIEZA (p1): {opening(source, pages, 1300)}\n\nCÓMO TRABAJÓ\n{methods(pages)}')
    return found


def plainly(text):
    from .library import plain
    return ' '.join(filter(None, (plain(word) for word in text.split())))


def counted(who, told):
    """Who was studied, without the figures that neither the abstract nor the sentence gives, nor a place that says how many took part. One reader worked out 552 people; another gave as the
    sample a 568 that the article says of something else. What the study is still holds, and asking again brought another figure (2026-12-28)."""
    def bare(text):
        # One digit counts groups or languages, not how many were studied, and the article often spells it out.
        return {digits for figure in FIGURE.findall(text) if len(digits := re.sub(r'\D', '', figure)) > 1}
    parts = [part.strip() for part in re.split(r'[;:()]|,(?!\d)', who) if part.strip()]
    kept = [part for part in parts if bare(part) <= bare(told)]
    return who if kept == parts else ', '.join([*kept, 'a cuántos, sin confirmar'] if not any(map(bare, kept)) else kept)


def of_others(page, quote):
    """Whether the sentence tells how someone else worked. «They (…) compared developers who were randomly assigned», two sentences after «Cui et al.
    (2024) studied», made a randomized experiment of a comparison without a draw (2026-12-28)."""
    from .answers import OTHER_WORK
    from .support import NUMBERED, OWN_VOICE
    text = ' '.join(page.split())
    at = text.find(quote)
    before = re.split(r'(?<!\bal)(?<!\bet)[.!?]\s+(?=[A-Z])', text[max(0, at - 600):at])[-2:]
    lead = '. '.join(before)
    named = [found.end() for pattern in (OTHER_WORK, NUMBERED) for found in pattern.finditer(lead)]
    return at >= 0 and bool(named) and not OWN_VOICE.search(lead[max(named):] + ' ' + quote)


def read(root, sources, known, line):
    """(hash of the article, its card) of one line of a reader, or a refusal that says what is wrong with it."""
    from .answers import body_pages, check_quote
    from .support import as_printed
    from .themes import opening
    from .vault import page_cache
    match = LINE.fullmatch(line)
    if not match:
        raise ContractError(f'«{line[:70]}» no tiene la forma del encargo.')
    name, kind, who, how, page, quote = match[1], plainly(match[2]), ' '.join(match[3].split()), plainly(match[4]), int(match[5] or 1) or 1, match[6]
    how = next((said for said in MEASURED if how.startswith(said)), how)
    if kind not in ORDER:
        raise ContractError(f'{name}: «{match[2]}» no es una de las clases del encargo.')
    if how not in MEASURED:
        raise ContractError(f'{name}: di «medido», «dicho» o «no se aplica».')
    source = known[name]
    page, quote = as_printed(root, source, page, ' '.join(quote.strip().strip('«»"“”').split()), 0.7)
    checked = check_quote(root, sources, f'{source["content_sha256"][:12]}-p{page}: {quote}')
    pages = page_cache(root, source)
    begins = opening(source, pages, 1800)
    who = counted(who, ' '.join([begins, checked['quote'], *(a or b for page in body_pages(pages).values() for a, b in HOW_MANY.findall(' '.join(page.split())))]))
    if kind == 'experimento' and SIMULATED.search(begins[:900]) and not TOUCHED.search(begins[:900]):
        raise ContractError(f'{name}: su resumen habla de una simulación o un cálculo y no de algo que hayan medido: es «modelo», o copia la frase que dice qué midieron.')
    if kind == 'experimento al azar' and of_others(pages[checked['page'] - 1], checked['quote']):
        raise ContractError(f'{name}: esa frase cuenta el sorteo de otro trabajo. Copia la que dice que lo hicieron estos autores, o es otra clase.')
    if kind == 'sintesis' and not GATHERS.search(checked['quote']):
        raise ContractError(f'{name}: esa frase no dice que reúna estudios de otros. Si los reúne, copia la que cuenta cómo los buscó; si midieron o calcularon ellos, es otra clase.')
    if kind in SHOWS and not SHOWS[kind].search(checked['quote']):
        if kind != 'sintesis':
            raise ContractError(f'{name}: esa frase no muestra que sea «{match[2]}». Elige la que lo dice, o es otra clase.')
        # It gathers what others did and does not tell how it looked for them: that is what a review is.
        kind, how = 'revision', 'no se aplica'
    return source['content_sha256'], {'kind': kind, 'who': who, 'how': how, 'page': checked['page'], 'quote': checked['quote']}


ASKED = re.compile(r"\b(?:respondents?|interviewees?|encuestad[oa]s?|entrevistad[oa]s?)\b|\bself-(?:report|assess)|"
                   r"\b(?:participants?|developers?|users?|employees?|workers?|students?|engineers?|managers?|they)\b[^.;,]{0,25}\b(?:said|stated|felt|agreed|reported (?:that|feeling|being)|describe)\b", re.I)


# How a result came out, told by whoever confirms it. The class is of the article, and an article can draw lots in one part and not in another.
IN_PART = 'a cuántos en esta parte, sin confirmar'
CAME = {'sorteo': 'draw', 'medicion': 'measured', 'encuesta': 'asked', 'calculo': 'computed'}


def asked(row):
    """Whether what is cited of a study is what people answered, whatever else the study measured."""
    return row['came_from'] == 'asked' if row.get('came_from') else bool(ASKED.search(row.get('quote') or ''))


def of_quote(record, row):
    """The card of the study a reading is of, for the result it is cited for. «90% respondents stated that (…) reduces the time» came from a trial that also measured,
    and a 30.7% reduction, from the part of a randomized experiment of which its authors say that it «was not randomized (…) and do[es] not support causal claims» (2026-12-29)."""
    card = record.get('studies', {}).get(row['sha'])
    # How many they were is of the whole article too: 151 in two phases, and 76 in the one that gave the result.
    if card and card['how'] == 'medido' and asked(row):
        return {**card, 'how': 'dicho', 'who': IN_PART}
    if card and card['kind'] == 'experimento al azar' and row.get('came_from') == 'measured':
        return {**card, 'kind': 'comparacion', 'who': IN_PART}
    return card


def here(record, row):
    """What to say of a result that did not come out as the class of its article says."""
    card, its = record.get('studies', {}).get(row['sha']), of_quote(record, row)
    return None if card == its else 'es lo que respondieron las personas, no algo medido' if its['how'] != card['how'] else 'esta parte del estudio no se sorteó'


def label(card):
    """«experimento al azar; 1.612 empleados de una empresa; medido»."""
    return '; '.join(filter(None, (SHOWN[card['kind']][0], card['who'], MEASURED[card['how']])))


def weight(card):
    return ORDER.index(card['kind']) if card else len(ORDER)


def told(cards):
    """«1 experimento al azar, 2 encuestas»."""
    count = Counter(card['kind'] if card else None for card in cards)
    return ', '.join(f'{count[kind]} {SHOWN[kind][count[kind] > 1] if kind else "sin clasificar"}' for kind in (*ORDER, None) if count[kind])


def caution(found, partly=(), against=()):
    """What the ones that found it do not allow to say, and how the other side came to know it."""
    cards = found or partly
    if not cards or not all(cards):
        return None

    def told_only(held):
        return all(card['how'] == 'dicho' or card['kind'] in ('entrevistas', 'revision') for card in held)
    said, against = ['Lo sostiene un solo estudio: dilo.'] if len(cards) == 1 else [], [card for card in against if card]
    if all(card['kind'] == 'revision' for card in cards):
        said.append('Sale de lo que cuenta una revisión sin resultado propio: busca al que lo midió.')
    elif told_only(cards):
        said.append('Los que lo hallaron no lo midieron: sale de lo que responden las personas. Escríbelo como «se asocia con» o «dicen que», no como que una cosa causa la otra.')
    elif all(card['kind'] in ('comparacion', 'encuesta', 'entrevistas', 'revision') for card in cards):
        said.append('Ninguno lo decidió por sorteo: otra cosa que cambió a la vez puede explicarlo.')
    elif all(card['kind'] in ('modelo', 'revision') for card in cards):
        said.append('Sale solo de cálculos o simulaciones: di que no se midió.')
    for_it = [card for card in (*found, *partly) if card]
    asked, measured = [card for card in for_it if told_only([card])], [card for card in for_it if not told_only([card])]
    if asked and measured and not told_only(cards):
        # «One experiment and one survey found increases»: in the survey, people said that they do better (2026-12-28).
        said.append(f'De los que están a favor midieron: {told(measured)}. El resto ({told(asked)}) cuenta lo que responden las personas o lo que hallaron otros: no escribas de ellos '
                    '«aumentó» ni «halló un aumento», sino que lo dicen los encuestados o que se asocia.')
    if against and told_only(cards) != told_only(against):
        said.append('Un lado lo midió y el otro lo preguntó: a favor hay ' + told(cards) + '; del otro lado, ' + told(against) + '. Dilo así, porque puede ser lo que los separa.')
    return ' '.join(said) or None
