"""Page of the local PDF where a cited passage appears, so a reader can check it quickly."""
import re

from .words import plain_words
from . import pdftext


def page_text(text):
    """Plain words of one page, joining words split by a hyphen at the end of a line."""
    return ' '.join(plain_words(re.sub(r'(\w)-\s*\n\s*(\w)', r'\1\2', text or '')))


def page_texts(path):
    try:
        return [page_text(text) for text in pdftext.page_texts(path)]
    except Exception:
        return []


def shared_runs(passage, pages, width=6):
    """Cuántos tramos de `width` palabras del pasaje tiene cada página, por número de página."""
    words = plain_words(passage)
    if len(words) < width or not pages:
        return {}, words
    probes = {' '.join(words[i:i + width]) for i in range(len(words) - width + 1)}
    shared = {}
    for number, text in enumerate(pages, 1):
        padded = ' ' + text + ' '
        held = sum(1 for probe in probes if ' ' + probe + ' ' in padded)
        if held:
            shared[number] = held
    return shared, words


def find_page(passage, pages, width=6):
    """1-based page where a cited passage appears; None when no page holds a run of its words.

    NotebookLM's passage and the PDF's extracted text differ in hyphenation and spacing, so the
    match is on plain word sequences, never on the raw text.

    La página es la que comparte MÁS tramos del pasaje, no la primera que comparte uno. Antes bastaba un
    tramo de seis palabras del comienzo, del medio o del final, y ganaba la página más temprana: en una
    tesis el epígrafe de una figura está también en la lista de figuras y el título de una sección en el
    sumario, así que la cita apuntaba a las preliminares. Medido sobre las 6.365 citas de las 30 fuentes
    del corpus real: 264 citas de 22 obras apuntaban a otra página y contar tramos las devuelve a la suya,
    sin mover ninguna de las 3.983 que ya estaban bien (2026-12-25).

    El pasaje que empieza en una página y sigue en la otra se cita por donde está el grueso del texto, y
    dónde empieza se dice aparte con `starts_on` (ver `page_span`). Devolver la página del comienzo se
    probó y se descartó con números: decidía 414 citas, y en 184 mandaba a una página con menos del 10 %
    del pasaje; es el caso que una lectura a mano ya había encontrado, cuatro fragmentos citados en la
    página 5 cuyo texto estaba entero en la 6.
    """
    shared, _ = shared_runs(passage, pages, width)
    if not shared:
        return None
    most = max(shared.values())
    return min(number for number, held in shared.items() if held == most)


def page_span(passage, pages, width=6):
    """(página donde está el grueso del pasaje, página donde empieza), o None cuando no se ubica.

    Las dos coinciden salvo cuando el pasaje cruza el corte de página. Ninguna regla que elija UNA sola
    sirve para los dos casos: si gana el comienzo, la cita manda a una página que casi no tiene el texto;
    si gana el grueso, se pierde dónde empieza. Por eso se dicen las dos.
    """
    shared, words = shared_runs(passage, pages, width)
    if not shared:
        return None
    most = max(shared.values())
    page = min(number for number, held in shared.items() if held == most)
    opening = ' ' + ' '.join(words[:width]) + ' '
    if opening in ' ' + pages[page - 1] + ' ':
        # El pasaje empieza en la misma página donde está su grueso: no cruza nada, y una frase suya repetida
        # antes (una entrada de tabla, una remisión) no es dónde empieza.
        return page, page
    # La MÁS CERCANA ANTES de la citada, no la primera del documento: `starts[0]` repetía el problema del
    # sumario en el otro extremo, y de las 434 citas con `starts_on` señalaba mal 39 (35 apuntaban cinco o más
    # páginas antes, como la 9 en vez de la 138, y 4 apuntaban DESPUÉS de la página citada). Si no hay ninguna
    # antes, no se informa nada: un comienzo que aparece después no es dónde empieza el pasaje.
    before = [number for number in sorted(shared) if number < page and opening in ' ' + pages[number - 1] + ' ']
    return page, (before[-1] if before else page)
