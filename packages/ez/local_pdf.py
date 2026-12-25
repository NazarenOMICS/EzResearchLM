"""Read one existing project PDF and preserve host proposals, without a model or a new run.

The small part recovered from library-v7 is explicit source selection and a literal
passage gate. A located quotation is never a semantic verdict on the host's proposal.
"""
from pathlib import Path
import json
import re

from .contracts import ContractError, digest, validate
from .state import Store, lock, read_json

LIMITATION = ('EZ comprobó bytes, identidad registrada y pasaje literal en página; no evaluó si la propuesta se sigue '
              'del pasaje. Conserva atribución y contexto: una cita de otro trabajo no es un resultado de este PDF.')


def canonical_state(store):
    """Use Store's integrity/rollback gate, but never a snapshot's unbound state fields.

    Read only the trailing journal blocks needed to find its latest committed state;
    do not decode or replay every historical projection for a directed PDF read.
    """
    store.state()
    try:
        with store.journal.open('rb') as stream:
            position = stream.seek(0, 2)
            pending, discard_tail = b'', True
            while position or pending:
                if position:
                    size = min(position, 65536)
                    position -= size
                    stream.seek(position)
                    parts = (stream.read(size) + pending).split(b'\n')
                    pending = parts.pop(0)
                else:
                    parts, pending = [pending], b''
                for line in reversed(parts):
                    if discard_tail:
                        # Empty after a final newline, or an interrupted uncommitted append.
                        discard_tail = False
                        continue
                    event = json.loads(line)
                    if not isinstance(event, dict):
                        raise ValueError
                    if event.get('kind') not in ('state', 'transaction'):
                        continue
                    body = {k: v for k, v in event.items() if k != 'event_hash'}
                    if event.get('schema_version') != '2.0' or type(event.get('seq')) is not int \
                            or event['seq'] < 1 or event.get('event_hash') != digest(body):
                        raise ValueError
                    payload = event.get('payload')
                    state = payload.get('state') if event['kind'] == 'transaction' and isinstance(payload, dict) else payload
                    if not isinstance(state, dict):
                        raise ValueError
                    return state
    except (OSError, ValueError, UnicodeError) as exc:
        raise ContractError('No se pudo leer el estado canónico del journal.') from exc
    raise ContractError('El journal no tiene un estado canónico comprometido.')


def usable(source):
    return (source.get('validation_status') == 'valid' and source.get('identity_status') == 'verified'
            and bool(source.get('content_sha256')))


def matches(source, selector):
    """Whether a manifest entry answers this selector: source id, DOI, or a 12+ character hash prefix."""
    from .words import normalize_doi
    if not selector:
        return True
    return bool(source.get('source_id') == selector
                or (source.get('doi') and normalize_doi(source['doi']) == normalize_doi(selector))
                or (re.fullmatch('[0-9a-f]{12,64}', selector)
                    and str(source.get('content_sha256') or '').startswith(selector)))


def sources(root, project, origin=None, selector=None):
    """Only canonical manifests in this project; never accept an arbitrary PDF path.

    With a selector, a run whose manifest holds no entry for it is skipped before the integrity gate:
    Store.state() reads and hashes the whole journal, which on a real project was most of the cost of a
    directed read (173 MB over five runs, measured 2026-12-19). What is served is still gated: the
    manifest decides only which runs to verify, and nothing from an unverified manifest is returned.
    """
    found = {}
    for path in sorted(Path(root).glob('ez-*/research-contract.json')):
        if origin is not None and path.parent.name != origin:
            continue
        contract = read_json(path)
        if (contract.get('context', {}).get('project') or 'general') != project:
            continue
        manifest = read_json(path.parent / 'sources.json') if (path.parent / 'sources.json').exists() else []
        validate(manifest, 'source-manifest')
        if selector is not None and not any(usable(s) and matches(s, selector) for s in manifest):
            continue
        store = Store(path.parent)
        state = canonical_state(store)
        if not state or digest(contract) != state.get('contract_hash'):
            raise ContractError('El contrato no coincide con el journal de la corrida.')
        if digest(manifest) != state.get('sources_hash'):
            raise ContractError('El manifiesto de fuentes no coincide con el journal.')
        for source in manifest:
            if usable(source):
                # Keep origin: a later registration/check must validate this exact manifest again.
                entry = dict(source, origin_run=state['run_id'])
                found[(entry['content_sha256'], entry['source_id'], entry['origin_run'])] = entry
    return list(found.values())


def about(source):
    from .presenter import short_citation
    return {**{k: source.get(k) for k in ('source_id', 'title', 'doi', 'content_sha256', 'origin_run')},
            'citation': short_citation(source)}


def select(root, project, selector=None, origin=None):
    selected = [s for s in sources(root, project, origin, selector) if matches(s, selector)]
    by_hash = {}
    for source in selected:
        by_hash.setdefault(source['content_sha256'], source)
    if len(by_hash) == 1:
        return next(iter(by_hash.values())), None
    # Nothing is served here, so the whole project is listed to choose from, gate and all.
    return None, ([about(s) for s in by_hash.values()] if selected
                  else [about(s) for s in sources(root, project, origin)])


def checked_pages(root, source, numbers=None):
    from .library import check_pdf_integrity
    from .pdftext import selected_page_texts
    try:
        return selected_page_texts(check_pdf_integrity(source, root), numbers)
    except ContractError:
        raise
    except Exception as exc:
        raise ContractError('No se pudo extraer el texto del PDF; no se sirve evidencia.') from exc


def page_numbers(spec):
    if spec is None:
        return None
    numbers = set()
    try:
        for group in spec.split(','):
            ends = group.split('-')
            first, last = int(ends[0]), int(ends[-1])
            if len(ends) > 2 or first < 1 or last < first or last - first > 4:
                raise ValueError
            numbers.update(range(first, last + 1))
        if not numbers or len(numbers) > 5:
            raise ValueError
    except (ValueError, AttributeError):
        raise ContractError('Usa --pages 2,4-5: de una a cinco páginas por lectura.') from None
    return sorted(numbers)


def read(root, project, question, selector=None, pages=None, offset=0, max_chars=8000, terms=None):
    """`terms` are the question's words as the articles write them: the page ranking compares words, and a
    question in one language over articles in another matches almost nothing (26 of 30 pages that justified a
    verdict of the bank needed the corpus's own language, 2026-12-24)."""
    from .vault import bm25, words, pdf_marker
    terms = [t.strip() for t in (terms or []) if t.strip()]
    if not question.strip() or offset < 0 or not 1 <= max_chars <= 30000:
        raise ContractError('Indica una pregunta; offset >= 0 y max-chars entre 1 y 30000.')
    source, candidates = select(root, project, selector)
    if source is None:
        return {'kind': 'pdf_selection', 'project': project, 'candidates': candidates,
                'next_action': 'Elige un único PDF del proyecto con --source (id, DOI o hash de al menos 12 caracteres).'}
    requested = page_numbers(pages)
    total, texts = checked_pages(root, source, requested)
    retrieval = {'method': 'explicit_pages', 'semantic_assessment': False, 'terms_supplied': terms}
    if requested is None:
        scores = bm25(set(words(question)) | set(words(' '.join(terms))),
                      [words(texts[n]) for n in sorted(texts)])
        ranked = sorted(zip(sorted(texts), scores), key=lambda row: (-row[1], row[0]))
        chosen = [n for n, score in ranked if score > 0][:3]
        retrieval = {'method': 'lexical_page_ranking', 'semantic_assessment': False,
                     'matching_pages': sum(score > 0 for _, score in ranked), 'fallback_first_page': not bool(chosen),
                     'terms_supplied': terms}
        requested = chosen or [1]
    rows = []
    for number in requested:
        text = texts[number]
        if offset > len(text):
            raise ContractError('offset supera el texto de una página seleccionada; usa el offset indicado en su salida.')
        end = min(len(text), offset + max_chars)
        rows.append({'page': number, 'text': text[offset:end], 'offset': offset, 'end_offset': end,
                     'total_chars': len(text), 'truncated': offset > 0 or end < len(text),
                     'next_offset': end if end < len(text) else None, 'empty_text': not bool(text.strip()),
                     'marker': pdf_marker(source['content_sha256'], number)})
    complete = [r['page'] for r in rows if not r['truncated'] and not r['empty_text']]
    return {'kind': 'pdf_reading', 'project': project, 'question': question, 'source': about(source),
            'pages': rows, 'retrieval': retrieval,
            'coverage': {'total_pages': total, 'returned_pages': requested, 'complete_text_pages': complete,
                         'whole_document_returned': len(complete) == total, 'absence_assessed': False},
            'must_do': 'Lee contexto y atribución antes de proponer una respuesta. Ranking léxico no prueba suficiencia. '
                       'Sin respuesta: di solo «no encontrado en lo consultado»; ni texto vacío ni falta de coincidencias '
                       'prueban ausencia. No registres ausencias. ' + pages_read(complete, total),
            'next_action': 'Amplía con --pages y, si hay recorte, --offset next_offset sin saltar caracteres. '
                           'Si el artículo está en otro idioma que la pregunta, repite con --terms "<los términos en '
                           'el idioma del artículo, separados por comas>", que es lo que el orden de páginas compara. '
                           'Para conservar una propuesta usa pdf-claim con --question, --page y --quote literal; '
                           'EZ comprueba localización, no respaldo semántico.'}


def registry(root, project):
    return Path(root) / 'local-readings' / digest(project)


def load_claims(root, project):
    store = Store(registry(root, project))
    if store.recover():
        raise ContractError('Registro local incompleto; no se sirve evidencia.')
    store.state()  # Preserve Store's snapshot/journal rollback gates; ignore the snapshot's content.
    # The journal is canonical. A state snapshot is an acceleration, never an authority
    # for host-written proposals (including a snapshot with self-consistent forged ids).
    for event in reversed(store.events()):
        if event['kind'] == 'transaction':
            return event['payload']['state'].get('claims', {})
    return {}


def pages_read(complete, total):
    """La obligación de decir QUÉ páginas se leyeron, con el número entero a la vista.

    En la corrida del arnés del 2026-12-25 el operador afirmó una ausencia sobre una obra de 83 páginas habiendo
    leído 3, y en otro turno le dijo a la persona que había releído cada página pedida, que era falso. Las dos
    cosas eran indecibles con lo que tenía, y el dato que lo muestra ya estaba en `coverage`: lo que faltaba era
    que la obligación lo dijera con las páginas y el total adentro, para que no haya que calcularlo.
    """
    if not complete:
        return 'No leíste ninguna página entera de esta obra: no digas nada sobre lo que dice o deja de decir.'
    which = ', '.join(str(page) for page in complete)
    if len(complete) == total:
        return ('Leíste las ' + str(total) + ' páginas de esta obra. Cuando hables de ella, dilo así, con el '
                'número, y cita la página de cada afirmación.')
    return ('Leíste ' + str(len(complete)) + ' de las ' + str(total) + ' páginas de esta obra (' + which + '). '
            'Cuando hables de ella, di qué páginas leíste; no digas ni des a entender que leíste más, y no digas '
            'que la obra no trae algo, que con ' + str(total - len(complete)) + ' páginas sin leer es indecible.')


def literal(quote, page):
    # Only layout whitespace changes: case, accents, numbers and punctuation remain significant.
    # Whole whitespace-delimited tokens also prevent accepting 10 from -10 at an edge.
    return re.search(r'(?<!\S)' + r'\s+'.join(re.escape(word) for word in quote.split()) + r'(?!\S)', page)


# How a quote may differ from the page and still be the same quote. Measured in the extraction pilot over 950
# citations of six articles (2026-12-24): literal as `literal` demands it matched 19, normalising the format
# matched 610, and of the 340 left, 321 were located by their words on the cited page, the next one or another
# page of the same PDF. NotebookLM reads columns, tables and figure captions in an order pypdf does not.
FORMAT = {'\u00ad': '', '\u2010': '-', '\u2011': '-', '\u2012': '-', '\u2013': '-', '\u2014': '-',
          '\u2018': "'", '\u2019': "'", '\u201a': "'", '\u201c': '"', '\u201d': '"', '\u00a0': ' '}
WORDS_ON_THE_PAGE = 0.7


def as_format(text):
    """The same text with only its format levelled: case, accents, digits and signs stay as they are."""
    for character, instead in FORMAT.items():
        text = text.replace(character, instead)
    # A word cut by a line break keeps no hyphen; a hyphen inside a line is part of the word and stays.
    return ' '.join(re.sub(r'-[ \t]*\n[ \t]*', '', text).split())


def as_spacing(text):
    """The same text with no whitespace at all, because NotebookLM also joins words that the page separates.

    Measured over the pilot's 950 citations: 367 of the 485 that failed differ only by a space that is missing
    or left over («31 August 2022CITATIONWu Z», «resistance in Mtb.Association of», «mRNAupregulation»), and
    ignoring every space puts 506 of them on the page they cite. Nothing else is levelled: a digit, a sign, a
    letter's case and a point still have to match (2026-12-24).
    """
    return re.sub(r'\s+', '', as_format(text))


# How far apart two pieces of the same quote may sit, and how short a piece may be. What splits a quote on its
# own page is a running head, a page number or a figure label glued into the text («Chapter 3observation that…»),
# which is tens of characters, not hundreds. Of the 1.380 citations that only matched by their words in the
# extraction of 2026-12-25, 829 held almost the whole passage on the page they cite; once the pieces have to be
# in order, close together and parted by nothing that carries a letter, 37 of them are found. The rest are in
# another order on the page, or dropped a sign between figures («10-20» read as «1020»), and are rightly refused.
PIECE_GAP, LEAST_PIECE, MOST_PIECES = 60, 12, 3


SENTENCE_MARKS = '.,;:)('


def is_a_number_of_the_page(gap):
    """Is this gap a page's own number, and not a figure of its text?

    Of the 23 gaps with digits that the pieces accepted over the extraction of 2026-12-25, 22 are a plain whole
    number, sometimes in brackets: 66, 156, 160, 165, (2), (3). The odd one out was a row of a table, «1.55 −111»,
    which a quote skipped when it glued two rows together and lost both values of that row. A point or a sign is
    what tells a measurement from a page's number, so a gap with either is no longer the page's own.
    """
    return ''.join(gap.split()).strip('()[]').isdigit()


def beside_prose(quote, at, away):
    """Is this side of a cut prose, and not a figure: a letter, or a mark of the sentence with no digit behind it.

    A page number falls in the middle of a sentence, after a letter or a comma. «[1,2-14C]acetate» read as
    «[1,2-C]acetate» falls beside a hyphen that joins two figures, which is why a sign of a number never counts
    as prose and a point or a comma only counts when what it follows is not a digit.
    """
    character = quote[at]
    if character.isalpha():
        return True
    if character not in SENTENCE_MARKS:
        return False
    beyond = at + away
    return not (0 <= beyond < len(quote) and quote[beyond].isdigit())


def cut_is_an_insert(quote, at, gap):
    """Is what sits in this cut something the page itself puts in, and not a word or a number the quote dropped?

    A gap may hold NO LETTER, and that is the whole rule. What a cut skips is always text of the page, because
    the quote is consumed whole, but «text of the page» covers two things that no position can tell apart: a
    running head the page glues in, and a word of the page that the quote left out. Measured on the stored
    answers of 2026-12-25: a page that says «did not increase» and a quote that says «did increase» read as two
    pieces with «not» in the gap, so a letter in the gap can reverse a finding and still count as checked. That
    costs 7 of the 76 real gaps, and it is not a price worth paying for them.

    What is left is the page's own furniture with no letters in it: a page number dropped into the prose, a
    hyphen or a bracket the quote did not keep. A number stays out of it too, because «from 2» against a page
    that says «from -2» also reads as two pieces, with the sign in the gap, so no gap of signs may touch a digit.

    A gap that holds digits is the page number itself, and that one is told apart by where it falls: a page
    number lands in the middle of prose and is a whole number. Measured on the same answers: «[1,2-14C]acetate»
    on the page and «[1,2-C]acetate» in the quote passed as checked, because the cut fell between a sign and a
    letter with the lost «14» in the gap (3 of 152 gaps, and one more out of a table). Asking for letters on
    both sides closes that and keeps the page numbers.
    """
    if any(character.isalpha() for character in gap):
        return False
    if any(character.isdigit() for character in gap):  # a page number sits in prose; a lost figure does not
        return is_a_number_of_the_page(gap) and beside_prose(quote, at - 1, -1) and beside_prose(quote, at, 1)
    return not (quote[at - 1].isdigit() or quote[at].isdigit())


def in_pieces(quote, page, most=MOST_PIECES, gap=PIECE_GAP, least=LEAST_PIECE):
    """How many ordered pieces of the page the quote takes, when something is glued into the middle of it.

    Nothing is loosened: the pieces are compared with every space ignored, as `as_spacing` already allows, and a
    digit, a sign, an accent and a point still have to match. What this adds is that the page may carry
    something of its own INSIDE the passage, which is why each gap is bounded and a piece cannot be a scrap:
    three distant fragments stitched into a sentence are not a passage, and must not pass as one.

    The cut itself is bounded too, and that is what keeps a changed digit out: a quote that says «from 2» where
    the page says «from -2» can always be read as two pieces with the sign left in the gap, and a quote that
    drops a «not» reads the same way, so `cut_is_an_insert` allows in the gap only what has no letter in it and
    touches no digit. Measured, that is 37 of the 1.380 citations that only matched by their words, which is why
    this level answers a measurement and is not worth pushing further.
    """
    asked, held = as_spacing(quote), as_spacing(page)
    if not asked or not held:
        return None
    at, cursor, pieces = 0, 0, 0
    while at < len(asked):
        pieces += 1
        if pieces > most:
            return None
        low, high, found = 1, len(asked) - at, None
        while low <= high:  # the longest prefix of what is left that the page still holds, after the last piece
            middle = (low + high) // 2
            position = held.find(asked[at:at + middle], cursor)
            if position >= 0:
                found, low = (position, middle), middle + 1
            else:
                high = middle - 1
        if not found:
            return None
        position, length = found
        if length < least and at + length < len(asked):
            return None
        if pieces > 1 and position - cursor > gap:
            return None
        if at and not cut_is_an_insert(asked, at, held[cursor:position]):
            return None
        at, cursor = at + length, position + length
    return pieces


def locate(quote, pages, cited_page, offset=0):
    """Where a quote sits, and how surely, without loosening what `literal` means.

    `literal` is the gate of a claim and does not move: a sign or a digit out of place is a different quote.
    This says something else, for the cross-check of an extraction: whether the quote is on the page it names,
    on another page of the same PDF, or only as the same words in another order. Every level but `literal` and
    `format` says that the passage was NOT checked where it was cited.

    `in_pieces` is the page's own text cutting the passage in two or three: a running head, a page number or a
    figure label glued in the middle. It counts as found on its page, with the same characters as every other
    level, because what sits between the pieces belongs to the page and not to the quote.
    """
    page = pages.get(cited_page + offset) or ''
    if literal(quote, page):
        return {'level': 'literal', 'page': cited_page + offset}
    wanted = as_format(quote)
    if wanted and as_format(page).find(wanted) >= 0:
        return {'level': 'format', 'page': cited_page + offset}
    tight = as_spacing(quote)
    if tight and as_spacing(page).find(tight) >= 0:
        return {'level': 'spacing', 'page': cited_page + offset}
    taken = in_pieces(quote, page)
    if taken and taken > 1:
        return {'level': 'in_pieces', 'page': cited_page + offset, 'pieces': taken}
    # A passage that begins on the page it cites and runs into the next one is cited right: 29 of the pilot's
    # 340 unmatched citations were that. It only counts when the match starts before the page ends.
    following = pages.get(cited_page + offset + 1)
    if tight and following:
        held = as_spacing(page)
        position = as_spacing(page + ' ' + following).find(tight)
        if 0 <= position < len(held):
            return {'level': 'spans_pages', 'page': cited_page + offset, 'continues_on': cited_page + offset + 1}
    # Y el que EMPIEZA en la página de antes y termina en la citada: desde que la página citada es la del
    # grueso del pasaje (`page_span`), ese caso es el de las citas que cruzan el corte, y sin mirar atrás se
    # quedaban sin comprobar aunque su texto esté entero entre las dos páginas (8 citas de Birch 2011 y
    # Trötschel 2013, 2026-12-25). Se informa con la página donde empieza, que es la que el pasaje cruza.
    previous = pages.get(cited_page + offset - 1)
    if tight and previous:
        held = as_spacing(previous)
        position = as_spacing(previous + ' ' + page).find(tight)
        # Tiene que CRUZAR de verdad: si el pasaje entero está en la página de antes, eso es `another_page` y
        # no un pasaje partido, así que se pide que empiece antes del final de esa página y termine después.
        if 0 <= position < len(held) < position + len(tight):
            return {'level': 'spans_pages', 'page': cited_page + offset - 1, 'continues_on': cited_page + offset}
    from .vault import words as tokens
    asked = set(tokens(quote))
    if not asked:
        return {'level': None, 'page': None}
    for number in sorted(pages):
        text = pages[number] or ''
        if literal(quote, text) or (tight and as_spacing(text).find(tight) >= 0):
            return {'level': 'another_page', 'page': number}
    share, where = 0.0, None
    for number in sorted(pages):
        held = len(asked & set(tokens(pages[number] or ''))) / len(asked)
        if held > share:
            share, where = held, number
    if share >= WORDS_ON_THE_PAGE:
        return {'level': 'words_only', 'page': where, 'share': round(share, 2)}
    return {'level': None, 'page': None, 'share': round(share, 2)}


# A constant distance between the page a source cites and the page its text sits on was looked for and is not
# there: in the pilot only 6 of Wu's 151 citations were off by +3, 3 by +1 and 2 by +7, while 506 were on the
# page they cite, so there is nothing constant to correct. `another_page` says where the text is instead.


def bibliography_overlap(pages, page, start, end):
    """Whether any part of a page interval belongs to a references section."""
    from .vault import REFERENCES_HEADING, APPENDIX_HEADING
    in_refs = False
    for number in sorted(pages):
        cursor = 0
        for heading, value in sorted([(m.start(), True) for m in REFERENCES_HEADING.finditer(pages[number])]
                                     + [(m.start(), False) for m in APPENDIX_HEADING.finditer(pages[number])]):
            if number == page and in_refs and max(cursor, start) < min(heading, end):
                return True
            in_refs = value
            cursor = heading
        if number == page:
            return in_refs and max(cursor, start) < end
    return False


def validate_claim(root, project, entry):
    if entry.get('project') != project or entry.get('id') != 'local-' + digest({k: v for k, v in entry.items() if k != 'id'})[:24]:
        raise ContractError('La propuesta local fue alterada.')
    source, _ = select(root, project, entry['sha256'], entry['origin_run'])
    if source is None or source['source_id'] != entry['source_id'] or about(source) != entry['source']:
        raise ContractError('La propuesta no pertenece al manifiesto vigente del proyecto.')
    _, pages = checked_pages(root, source)
    location = literal(entry['quote'], pages.get(entry['page'], ''))
    if not location:
        raise ContractError('El pasaje ya no aparece literalmente en su página.')
    if bibliography_overlap(pages, entry['page'], location.start(), location.end()):
        raise ContractError('El pasaje incluye bibliografía: no se sirve como propuesta sobre este PDF.')
    return dict(entry, marker=f'[EZ:{entry["id"]}]', citation=entry['source']['citation'],
                verification={'mode': 'local_proposal', 'grounding': 'literal_passage_on_page',
                              'semantic_assessment': False}, must_tell=LIMITATION)


def register(root, project, selector, question, text, page, quote):
    if not question.strip() or not text.strip() or len(quote.split()) < 6:
        raise ContractError('Indica pregunta y propuesta; el pasaje literal necesita al menos seis palabras.')
    source, _ = select(root, project, selector)
    if source is None:
        raise ContractError('La selección del PDF es inexistente o ambigua; elige primero con ez pdf.')
    _, pages = checked_pages(root, source, [page])
    if not literal(quote, pages[page]):
        raise ContractError('El pasaje no aparece literalmente en la página indicada; no se registra.')
    location = literal(quote, pages[page])
    position = location.start()
    entry = {'project': project, 'question': question, 'text': text, 'quote': quote, 'page': page,
             'sha256': source['content_sha256'], 'source_id': source['source_id'],
             'origin_run': source['origin_run'], 'source': about(source),
             'context': {'before': pages[page][max(0, position - 500):position],
                         'after': pages[page][location.end():location.end() + 500],
                         'before_truncated': position > 500,
                         'after_truncated': len(pages[page]) > location.end() + 500,
                         'expand': {'command': 'pdf', 'question': question, 'project': project,
                                    'source': source['content_sha256'], 'pages': str(page)}}}
    entry['id'] = 'local-' + digest(entry)[:24]
    checked = validate_claim(root, project, entry)
    with lock(registry(root, project)):
        claims = load_claims(root, project)
        claims[entry['id']] = entry
        Store(registry(root, project)).commit({'claims': claims}, {'claims.json': claims})
    return {'kind': 'pdf_proposal', 'proposal': checked, 'must_tell': LIMITATION,
            'next_action': 'Entrega como propuesta de lectura con citation y marcador, conservando pregunta y contexto. '
                           'Recupera con pdf-claims --claim; comprueba marcadores con pdf-claims --check <borrador>.'}


def proposals(root, project, claim_id=None, check_text=None):
    claims = load_claims(root, project)
    def resolve(cid):
        entry = claims.get(cid)
        return validate_claim(root, project, entry) if entry else None
    if check_text is not None:
        from .deliver import check_draft
        result = check_draft({}, check_text, local_claim=resolve)
        return dict(result, must_tell=LIMITATION)
    if claim_id is not None:
        entry = resolve(claim_id)
        if entry is None:
            raise ContractError('No existe esa propuesta local en este proyecto.')
        return {'kind': 'pdf_proposals', 'proposal': entry, 'must_tell': LIMITATION}
    return {'kind': 'pdf_proposals', 'project': project,
            'proposals': [{'id': cid, 'question': entry['question'], 'page': entry['page'],
                           'source_id': entry['source_id'], 'evidence_rechecked': False}
                          for cid, entry in claims.items()],
            'next_action': 'Este índice no sirve afirmaciones ni evidencia comprobada. '
                           'Usa --claim <id> para recuperar propuesta, cita y pasaje con controles vigentes.'}
