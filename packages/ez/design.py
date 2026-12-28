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
MEASURED = {'medido': 'medido', 'dicho': 'según lo que responden las personas', 'las dos': 'medido y según lo que responden las personas', 'no se aplica': ''}
OWN = ('found', 'partly', 'contradicts', 'no_effect')
LINE = re.compile(r'\W*([0-9a-f]{8})\W*:\s*([^|]+?)\s*\|\s*([^|]+?)\s*\|\s*([^|]+?)\s*\|\s*p\.?\s*(\d+)(?:\s*[-–,y]\s*p?\.?\s*\d+)?\s*:\s*(\S.*?)\s*', re.S | re.I)
FIGURE = re.compile(r'\d(?:[\d.,  ]*\d)?')

READER = '''Encargo: di qué clase de estudio es cada artículo, para que quien lo cite en una tesis sepa cuánto prueba. Cuenta lo que hicieron los
autores: no la fama de la revista, ni lo que sepas del tema, ni cómo llaman ellos a su estudio.

De cada artículo tienes cómo empieza y los pasajes donde parece contar cómo trabajó. Si con eso no alcanza, busca en {texts}\\<artículo>.txt, que lo
trae entero, por página.

1. Clase. La primera de esta lista que describa de dónde sale su resultado principal:
   síntesis             Reunió los estudios de otros diciendo cómo los buscó, y sacó de todos un resultado suyo.
   experimento al azar  Los autores decidieron por sorteo quién o qué recibía cada cosa, y compararon.
   experimento          Los autores fijaron las condiciones y compararon, sin sorteo: un ensayo de laboratorio, un banco de prueba, un prototipo.
   comparación          Compararon grupos o momentos que no asignaron ellos: un antes y después, un cambio que pasó solo, registros ya existentes.
   encuesta             Hicieron preguntas y relacionaron las respuestas entre sí.
   entrevistas          Entrevistas, observación o unos pocos casos contados en detalle, sin medir cuánto.
   modelo               Un cálculo o una simulación, sin datos propios.
   revisión             Cuenta lo que hallaron otros, o argumenta; no tiene un resultado suyo.
2. A quiénes o qué estudió, y cuántos, en doce palabras o menos, en castellano. La cifra va como está en el artículo. Si no lo dice: «no dice cuántos».
3. Cómo supo lo que compara: «medido» si lo registró un aparato, un sistema, una prueba o un tercero; «dicho» si es lo que las personas responden de sí
   mismas o de otros, aunque sea con puntaje; «las dos»; o «no se aplica» si no tiene datos propios.
4. La frase del artículo que mejor muestra cómo se hizo, copiada tal cual, en su idioma, de seis palabras o más, con el número de su página.

Escribe en {verdicts} una línea por cada [xxxxxxxx], con todos, y nada más:
<xxxxxxxx>: <clase> | <a quiénes o qué, y cuántos> | <medido, dicho, las dos o no se aplica> | p<N>: <frase>
Después responde solo cuántos hay de cada clase.
'''

# How authors tell what they did, whatever the field.
TOLD = re.compile(r'\b(?:randomi[sz]\w+|random(?:ly)? (?:assign|allocat|select|sampl)\w*|experiment(?:al)? (?:set-?up|design|procedure|apparatus|rig)|we conducted|was conducted|'
                  r'were conducted|control group|treatment group|participants|respondents|questionnaires?|surveys?|sample (?:size|of)|sampling|interview\w*|likert|'
                  r'data (?:were|was|are) (?:collected|obtained|gathered)|data ?set|observations|panel data|difference-in-differences|natural experiment|before and after|'
                  r'cross-sectional|longitudinal|simulat\w+|specimens?|samples were|measured (?:with|using|by)|meta-analy\w+|systematic(?:ally)? (?:review|search)\w*|inclusion criteria|'
                  r'al azar|aleatori\w+|encuest\w+|cuestionario\w*|entrevist\w+|muestra de|participantes|se midi\w+|ensayos?)\b', re.I)


def methods(pages, passages=5, width=520):
    """The places where an article seems to tell how it was done, each with its page: where most of those words come together."""
    from .answers import body_pages
    held = []
    for number, page in body_pages(pages).items():
        text = ' '.join(page.split())
        for start in range(0, len(text), width):
            piece = text[max(0, start - 60):start + width]
            if told := {found.group().casefold() for found in TOLD.finditer(piece)}:
                held.append((-len(told), number, start, piece))
    best = sorted(sorted(held)[:passages], key=lambda row: row[1:3])
    return '\n'.join(f'p{number}: …{piece}…' for _, number, _, piece in best) or '(ningún pasaje lo cuenta: busca en el texto entero)'


def key(sha):
    return digest(['study', sha])[:8]


def missing(record, sources, names):
    """The articles that some statement rests on and nobody has said yet what kind of study they are."""
    own = {row['sha'] for row in record['pairs'].values() if row['statement'] in names and row['kind'] in OWN}
    return [source for source in sources if source['content_sha256'] in own and source['content_sha256'] not in record.get('studies', {})]


def blocks(root, sources, ids):
    from .themes import opening
    from .vault import page_cache
    found = []
    for source in sources:
        pages = page_cache(root, source)
        found.append(f'ARTÍCULO {ids[source["content_sha256"]]} [{key(source["content_sha256"])}]\n\nEMPIEZA: {opening(source, pages, 1300)}\n\nCÓMO TRABAJÓ\n{methods(pages)}')
    return found


def plainly(text):
    from .library import plain
    return ' '.join(filter(None, (plain(word) for word in text.split())))


def read(root, sources, known, line):
    """(hash of the article, its card) of one line of a reader, or a refusal that says what is wrong with it."""
    from .answers import check_quote
    from .support import as_printed
    from .vault import page_cache
    match = LINE.fullmatch(line)
    if not match:
        raise ContractError(f'«{line[:70]}» no tiene la forma del encargo.')
    name, kind, who, how, page, quote = match[1], plainly(match[2]), ' '.join(match[3].split()), plainly(match[4]), int(match[5]), match[6]
    if kind not in ORDER:
        raise ContractError(f'{name}: «{match[2]}» no es una de las clases del encargo.')
    if how not in MEASURED:
        raise ContractError(f'{name}: di «medido», «dicho», «las dos» o «no se aplica».')
    source, bare = known[name], lambda text: {re.sub(r'\D', '', figure) for figure in FIGURE.findall(text)}
    if lost := bare(who) - bare(' '.join(page or '' for page in page_cache(root, source))):
        raise ContractError(f'{name}: {", ".join(sorted(lost))} no está en el artículo.')
    page, quote = as_printed(root, source, page, ' '.join(quote.strip().strip('«»"“”').split()))
    checked = check_quote(root, sources, f'{source["content_sha256"][:12]}-p{page}: {quote}')
    return source['content_sha256'], {'kind': kind, 'who': who, 'how': how, 'page': checked['page'], 'quote': checked['quote']}


def label(card):
    """«experimento al azar; 1.612 empleados de una empresa; medido»."""
    return '; '.join(filter(None, (SHOWN[card['kind']][0], card['who'], MEASURED[card['how']])))


def weight(card):
    return ORDER.index(card['kind']) if card else len(ORDER)


def told(cards):
    """«1 experimento al azar, 2 encuestas»."""
    count = Counter(card['kind'] if card else None for card in cards)
    return ', '.join(f'{count[kind]} {SHOWN[kind][count[kind] > 1] if kind else "sin clasificar"}' for kind in (*ORDER, None) if count[kind])


def caution(cards):
    """What the ones that found it do not allow to say, when it holds for all of them."""
    if not cards or not all(cards):
        return None
    said = []
    if len(cards) == 1:
        said.append('Lo sostiene un solo estudio: dilo.')
    if all(card['kind'] in ('encuesta', 'entrevistas') or card['how'] == 'dicho' for card in cards):
        said.append('Sale solo de lo que responden las personas: escríbelo como «se asocia con» o «dicen que», no como que una cosa causa la otra.')
    elif all(card['kind'] == 'comparacion' for card in cards):
        said.append('Son comparaciones sin sorteo: otra cosa que cambió a la vez puede explicarlo.')
    elif all(card['kind'] == 'modelo' for card in cards):
        said.append('Sale solo de cálculos o simulaciones: di que no se midió.')
    elif all(card['kind'] == 'revision' for card in cards):
        said.append('Lo dicen revisiones sin un resultado propio: busca al que lo midió.')
    return ' '.join(said) or None
