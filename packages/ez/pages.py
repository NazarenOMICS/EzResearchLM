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


def find_page(passage, pages, width=6):
    """1-based page where a cited passage appears; None when no page holds a run of its words.

    NotebookLM's passage and the PDF's extracted text differ in hyphenation and spacing, so the
    match is on plain word sequences, never on the raw text.

    La página se elige por CUÁNTOS tramos del pasaje comparte, no por ser la primera que comparte uno.
    Antes bastaba un tramo de seis palabras del comienzo, del medio o del final, y ganaba la página más
    temprana: en una tesis el epígrafe de una figura está también en la lista de figuras y el título de
    una sección en el sumario, así que la cita terminaba apuntando a las páginas preliminares. Medido
    sobre las 6.365 citas de las 30 fuentes del corpus real: 264 citas de 22 obras apuntaban a otra
    página, 59 de ellas en una sola tesis, y contar tramos las devuelve a la suya (en una figura, la
    lista comparte 13 tramos y la página de verdad 165).

    El pasaje que empieza en una página y sigue en la otra se cita por donde EMPIEZA, que es lo que un
    lector busca: por eso, si el comienzo del pasaje está en la página anterior y NO en la ganadora, se
    devuelve la anterior. Sin esa salvedad, contar tramos movía 8 citas que ya estaban bien. La condición
    es que la ganadora no tenga el comienzo, y no que la anterior tenga algo: una frase repetida en la
    página de antes (una entrada de tabla, una remisión) no se lleva la cita, porque en ese caso el pasaje
    entero, comienzo incluido, está en la ganadora.
    """
    words = plain_words(passage)
    if len(words) < width or not pages:
        return None
    probes = {' '.join(words[i:i + width]) for i in range(len(words) - width + 1)}
    shared = {}
    for number, text in enumerate(pages, 1):
        padded = ' ' + text + ' '
        held = sum(1 for probe in probes if ' ' + probe + ' ' in padded)
        if held:
            shared[number] = held
    if not shared:
        return None
    most = max(shared.values())
    page = min(number for number, held in shared.items() if held == most)
    opening = ' ' + ' '.join(words[:width]) + ' '
    before = page - 1
    if before >= 1 and opening not in ' ' + pages[page - 1] + ' ' and opening in ' ' + pages[before - 1] + ' ':
        return before
    return page
