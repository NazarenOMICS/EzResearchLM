"""Point EZ at a folder of PDFs and ask: no search, no NotebookLM, no form to fill in.

A file the person already has needs no proof of being the file they have. What can be wrong is its bibliographic
record, and a wrong author under a right sentence is the worst citation there is. So a record is only taken from
Crossref when the PDF prints the same title and DOI, or the same title and all its authors, or when the person says which
one it is; otherwise the article goes in under its own name, without author or year, and is reported so that nobody cites
it as if it had them.
"""
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from html import unescape
from pathlib import Path
import re
import shutil
from threading import Lock
from time import sleep

from .contracts import ContractError, digest, draft, now
from .state import Store, lock, read_json

QUESTION = 'Artículos agregados desde una carpeta'
DOI = re.compile(r'10\.\d{4,9}/[^\s<>\'"]+')


# «Supplemental Material: https://doi.org/…» above the article's own DOI is another work's.
SUPPLEMENT = re.compile(r'(?:supplement\w*\s+(?:material|data|file)\w*|presentation\s+video)\s*:?\s*https?://(?:dx\.)?doi\.org/\S+', re.I)


# Some publishers print it only at the end, in the line that says how to cite the article: that one is always its own.
OWN_DOI = re.compile(r'\bdoi\W{1,3}(10\.\d{4,9}/[^\s<>\'"]+)\s+cite this article as\b'
                     r'|\bcite this article(?: as)?\s*:.{0,600}?\bdoi\W{1,3}(?:org/)?(10\.\d{4,9}/[^\s<>\'"]+)', re.I | re.S)


def printed_dois(text, metadata):
    """The first DOIs the PDF declares, in its own information and on its first page: a template may put another before."""
    from .acquisition import DOI_AT_LINE_END, FIRST_PAGE
    held = '\n'.join([*(str(value) for value in metadata.values()), DOI_AT_LINE_END.sub(r'\1', text)[:FIRST_PAGE]])
    return list(dict.fromkeys(match.rstrip('.,;:)]}') for match in DOI.findall(held)))[:3]


def crossref(doi):
    """Title, authors and year of a DOI; {} when it is not registered there and None when it could not be asked."""
    from urllib.parse import quote
    import requests
    try:
        for last in (False, True):
            response = requests.get('https://api.crossref.org/works/' + quote(doi, safe=''), timeout=15,
                                    headers={'User-Agent': 'EZresearchLM', 'Accept': 'application/json'})
            if response.status_code != 429 or last:
                break
            sleep(2)
        if response.status_code == 404:
            return {}
        response.raise_for_status()
        return crossref_record(response.json()['message'], doi)
    except (requests.RequestException, ValueError, KeyError, TypeError, IndexError):
        return None


def crossref_record(item, doi=None):
    from .presenter import without_workplaces
    try:
        authors = [{'family': a['family'], 'given': a.get('given') or ''} if a.get('family') else {'literal': a['name']}
                   for a in item.get('author') or [] if a.get('family') or a.get('name')]
        authors = without_workplaces(authors)
        # «issued» is the first date, often the online one; the volume and the citation carry the year in print.
        dates = next((held[0] for name in ('published-print', 'issued')
                      if (held := (item.get(name) or {}).get('date-parts')) and held[0] and held[0][0]), [None])
        # Some publishers register «&amp;amp;»: escaped twice.
        clean = lambda field: ' '.join(re.sub(r'<[^>]+>', '', unescape(unescape((item.get(field) or [''])[0]))).split())
        title, subtitle = clean('title'), clean('subtitle')
        if not title:
            return None
        return {'title': title, 'authors': authors, 'year': dates[0] if dates else None, 'doi': item.get('DOI') or doi,
                'journal': clean('container-title'), **({'subtitle': subtitle} if subtitle else {}),
                **{name: str(item[key]) for name, key in (('volume', 'volume'), ('issue', 'issue'), ('pages', 'page'), ('article_number', 'article-number'))
                   if item.get(key)}}
    except (ValueError, KeyError, TypeError, IndexError, AttributeError):
        return None


ONE_SEARCH = Lock()


def crossref_titles(text, rows=6):
    """The published works whose title is most like the first words of an article, each with its record and kind."""
    import time
    import requests
    try:
        for wait in (2, 5, 0):
            # It takes one search at a time and refuses the others: four at once left articles without a record, a different one each time.
            with ONE_SEARCH:
                response = requests.get('https://api.crossref.org/works', timeout=20, params={'query.bibliographic': text, 'rows': rows},
                                        headers={'User-Agent': 'EZresearchLM', 'Accept': 'application/json'})
            if response.status_code != 429 or not wait:
                break
            time.sleep(wait)
        response.raise_for_status()
        return [(record, item.get('type')) for item in response.json()['message']['items'] if (record := crossref_record(item))]
    except (requests.RequestException, ValueError, KeyError, TypeError):
        return []


def by_title(text, dois, search):
    """(record, None) of an article that prints no DOI, as an author's own copy does: the one work whose whole title and every author are
    on its first page. (None, record) when every author is there and the title is not quite the same: the journal may have changed it, or it
    may be another work of theirs, and only the person can tell."""
    from .acquisition import ABOUT_ANOTHER, signed
    from .presenter import surname
    from .words import normalize_doi, plain_words
    head = text[:4000]
    page, words = ''.join(plain_words(head)), re.sub(r'^\W*(?:page\s+)?\d*\s+', '', head, flags=re.I).split()
    if len(words) < 5:
        return None, None
    fits, near, there = [], None, set(plain_words(head))
    # The title and little else: with the affiliation it finds other works of the same university. A long title needs the second try.
    for record, kind in (held for size in (12, 25) if not fits for held in search(' '.join(words[:size]))):
        title, names = plain_words(record['title']), [''.join(plain_words(surname(author))) for author in record['authors']]
        if len(title) < 5 or not names or not all(name and name in page for name in names):
            continue
        # A comment prints the title of what it comments on, sometimes by the same authors.
        if ABOUT_ANOTHER.search(text[:600]) and not ABOUT_ANOTHER.search(record['title']):
            continue
        if dois and normalize_doi(record['doi']) not in {normalize_doi(doi) for doi in dois}:
            continue
        if signed(text, record):
            fits.append((record, kind))
        elif len(names) > 1 and sum(word in there for word in title) >= 0.9 * len(title):
            near = near or record
    journals = [record for record, kind in fits if kind == 'journal-article'] or [record for record, _ in fits]
    longest = max((len(record['title']) for record in journals), default=0)
    journals = [record for record in journals if len(record['title']) == longest]
    return (journals[0], None) if len({normalize_doi(record['doi']) for record in journals}) == 1 else (None, near)


def describe(path, lookup, search=lambda text: [], doi=None):
    """One PDF as a source record, or the reason it cannot be one."""
    from .acquisition import header_identity
    from .pdf import validate_pdf_bounded
    from .pdftext import header, page_texts
    from .words import plain_words
    if path.is_symlink():
        return {'file': path.name, 'problem': 'es un acceso directo; copia el archivo original'}
    report = validate_pdf_bounded(path)
    if report['status'] != 'valid':
        return {'file': path.name, 'problem': 'no se puede leer como PDF (' + str(report.get('reason')) + ')'}
    try:
        text, metadata = header(path)
        pages = page_texts(path)
        searchable = any((page or '').strip() for page in pages)
    except Exception:
        return {'file': path.name, 'problem': 'no se pudo extraer su texto'}
    text = SUPPLEMENT.sub('', text)
    if not printed_dois(text, metadata) and (own := OWN_DOI.search('\n'.join(page or '' for page in pages[-2:]))):
        text = f'doi: {(own[1] or own[2]).rstrip(".,;:)]}")}\n{text}'
    record = {'title': None, 'source_id': 'pdf-' + report['sha256'][:12], 'content_sha256': report['sha256']}
    found = next((held for doi in printed_dois(text, metadata) if (held := lookup(doi)) and held['authors']
                  and header_identity(text, metadata, held) == 'verified'), None)
    maybe = None
    if doi:
        found, basis = lookup(doi), 'confirmed_by_person'
        if not found or not found['authors']:
            raise ContractError(f'Crossref no tiene la ficha de {doi} con sus autores, o no hay conexión.')
        if header_identity(text, metadata, found) != 'verified':
            record['read_copy'] = 'una versión con otro título u otro DOI en su primera página'
    elif found:
        basis = 'title_and_doi_printed'
    else:
        found, maybe = by_title(text, printed_dois(text, metadata), search)
        basis = 'title_and_authors_printed'
    if found:
        record.update({k: v for k, v in found.items() if v}, identity_basis=basis)
    else:
        # The PDF's own title only if the page prints it: many carry the name of a template or of another file.
        title = ' '.join(str(metadata.get('Title') or '').split())
        printed = len(plain_words(title)) >= 3 and ''.join(plain_words(title)) in ''.join(plain_words(text[:6000]))
        record.update(title=title if printed else path.stem, identity_basis='user_file')
    return {'file': path.name, 'path': path, 'record': record, 'searchable': searchable, 'maybe': maybe}


def elsewhere(root, project, hashes):
    """Another project that already holds most of these files. What was asked before lives in its project: an agent loaded the same
    folder under a new name in a new conversation, and there none of it is found (2026-12-27)."""
    from .library import project_sources
    from .workspace import projects
    for row in projects(root):
        if row['project'] != project and 2 * len(hashes & {s['content_sha256'] for s in project_sources(root, row['project'])}) >= len(hashes):
            return row['project']
    return None


def fetch(folder, record, seconds=100):
    """The open copy of one work, downloaded and compared with its record like those of a research."""
    import sys
    from .process import run
    from .state import atomic_json
    atomic_json(folder / 'record.json', record)
    run([sys.executable, '-m', 'ez.acquisition', '--record', str(folder / 'record.json'), '--output', str(folder / 'result.json'),
         '--seconds', str(seconds), '--attempts', '2'], timeout=seconds + 40, cwd=folder)
    return read_json(folder / 'result.json') if (folder / 'result.json').exists() else {}


def cards(said, found):
    """The works that may be the one a person named, one card for all the versions of each: the journal's when there is one. A tutor's
    study came back as a 2021 working paper while its journal version, of 2023, was the seventh result (2026-12-28)."""
    from .presenter import surname
    from .words import plain_words
    words, kept = set(plain_words(said)), []
    rows = [(record, [' '.join(plain_words(surname(author))) for author in record['authors']], set(plain_words(record['title'])),
             kind == 'journal-article' and 'ssrn' not in str(record.get('journal')).casefold()) for record, kind in found if record.get('doi') and record['authors']]
    signed_by = [row for row in rows if all(set(name.split()) <= words for name in row[1])]
    for row in sorted(signed_by or rows, key=lambda row: not row[3]):
        if not any(row[1] == other[1] and len(row[2] & other[2]) >= 0.6 * min(len(row[2]), len(other[2])) for other in kept):
            kept.append(row)
    order = [row[0]['doi'] for row in rows]
    return sorted(((record, journal) for record, _, _, journal in kept), key=lambda row: order.index(row[0]['doi']))[:6]


def named(root, project, said, lookup=crossref, search=lambda text: crossref_titles(text, 20), get=fetch):
    """One study the person names («my tutor told me about one by…»): its record, its open copy, and into the project, where it is
    compared with everything already affirmed. Without this an agent proposed a whole new research, with four questions to NotebookLM and
    an estimate of 5 to 12 dollars, for one article (2026-12-28)."""
    from tempfile import TemporaryDirectory
    from .library import matching, project_sources
    from .presenter import short_citation
    from .words import normalize_doi
    from .workspace import ensure
    again = lambda doi: f'ez add --paper "{doi}" --project {project}'
    held = project_sources(root, project)
    printed = DOI.search(said)
    if not printed:
        found = cards(said, search(' '.join(said.split())))
        if not found:
            raise ContractError(f'Crossref no encontró «{said}», o no hay conexión. Prueba con el título entero y los apellidos, o con el DOI.')
        return {'kind': 'paper', 'project': project, 'candidates': [
            {'title': record['title'], 'citation': short_citation(record), 'journal': record.get('journal'), 'doi': record['doi'],
             **({} if journal else {'not_in_a_journal': True}), **({'already_in_project': True} if matching(held, record) else {})} for record, journal in found],
            'next_action': 'Todavía no entró nada. Si uno es sin duda el que nombró la persona, por sus autores y su tema, sigue con ese: '
                           + again('<doi>') + '. Si hay más de uno posible, o ninguno coincide en todo, muéstraselos y pregúntale cuál es.'}
    doi = printed[0].rstrip('.,;:)]}')
    record = lookup(doi)
    if not record or not record['authors']:
        raise ContractError(f'Crossref no tiene la ficha de {doi} con sus autores, o no hay conexión.')
    cited = {'citation': short_citation(record), 'title': record['title'], 'doi': record['doi']}
    if matching(held, record):
        return {'kind': 'paper', 'project': project, 'added': 0, 'already_there': cited,
                'next_action': f'Ese artículo ya está en el proyecto. Lo que dice de cada cosa afirmada está en ez support --project {project}.'}
    with TemporaryDirectory(ignore_cleanup_errors=True) as temporary:
        got = get(Path(temporary), {**record, 'source_id': 'pdf-named'})
        path = Path(got['pdf_path']) if got.get('validation_status') == 'valid' and got.get('pdf_path') else None
        by_hand = f'ez add "<ruta del PDF>" --project {project} --doi {record["doi"]}'
        if path is None:
            # An open copy that did not answer EZ usually opens in the person's browser.
            shut = list(dict.fromkeys(a['url'] for a in got.get('attempts', []) if a.get('url') and a.get('result') == 'failed' and a.get('provider') != 'doi'
                                      and '/api.' not in a['url'] and '//doi.org/' not in a['url']))[:3]
            return {'kind': 'paper', 'project': project, 'added': 0, 'without_pdf': dict(cited, link=f'https://doi.org/{record["doi"]}', **({'open_copies': shut} if shut else {})),
                    'next_action': ('Hay copia abierta y no se dejó bajar por EZ: dale los enlaces de open_copies para que la descargue. ' if shut else
                                    'EZ no encontró una copia de acceso abierto. Dile cuál es, dale el enlace y pídele el PDF si lo consigue, por su biblioteca o '
                                    'escribiéndole a un autor. ') + f'Con la ruta, {by_hand}. No digas qué halló: nadie lo leyó.'}
        if got.get('identity_status') != 'verified':
            kept = Path(ensure(root, project)['project']) / 'por-confirmar' / (normalize_doi(record['doi']).replace('/', '_') + '.pdf')
            kept.parent.mkdir(exist_ok=True)
            shutil.copyfile(path, kept)
            from .pdftext import header
            return {'kind': 'paper', 'project': project, 'added': 0, 'to_confirm': dict(cited, file=str(kept), first_page=' '.join(header(kept)[0].split())[:500]),
                    'next_action': 'EZ bajó un PDF y no pudo confirmar solo que sea ese trabajo. Compara el título y los autores de first_page: si es ese o una versión anterior suya, '
                                   f'ez add "{kept}" --project {project} --doi {record["doi"]}; si no, dilo y pídele el PDF a la persona.'}
        result = add(root, project, path, lookup=lambda _: record, doi=record['doi'],
                     origin={'identity_basis': 'title_and_authors_printed', 'pdf_source': got.get('pdf_source'), 'provenance': got.get('provenance')})
    late = result.get('affirmed_before')
    return {'kind': 'paper', 'project': project, 'added': result['added'], 'article': cited, 'articles_in_project': result['articles_in_project'],
            **({'affirmed_before': late} if late else {}), 'page_link': result.get('page_link'),
            'next_action': (f'Entró, y nadie lo leyó todavía. ez support --project {project} lo compara con las {late} cosas ya afirmadas y dice qué cambia: hazlo '
                            'antes de responder.' if late else f'Entró, y nadie lo leyó todavía. Para saber qué dice, ez find "<pregunta>" --project {project}, como '
                            'dice docs/agent/pdfs-propios.md.')}


def add(root, project, given, lookup=crossref, separate=False, search=None, doi=None, origin=None):
    from .cli import context_path, create_run
    from .library import project_sources
    from .words import normalize_doi
    given = Path(given).expanduser()
    # Another lookup means no Crossref: a title is not sent there either.
    search = search or (crossref_titles if lookup is crossref else lambda text: [])
    if given.is_dir():
        files = sorted(p for p in given.rglob('*') if p.is_file() and p.suffix.lower() == '.pdf')
    elif given.is_file():
        files = [given]
    else:
        raise ContractError(f'No existe {given}.')
    if not files:
        raise ContractError(f'No hay ningún PDF en {given}.')
    if doi and len(files) != 1:
        raise ContractError('--doi es la ficha de un solo artículo: da la ruta de ese PDF.')
    held = {s['content_sha256']: s for s in project_sources(root, project)}
    dois = {normalize_doi(s['doi']) for s in held.values() if s.get('doi')}
    # What is already in with its record has nothing to be asked about: repeating a folder took as long as the first time.
    settled = {sha for sha, source in held.items() if source.get('identity_basis') != 'user_file'} if not doi else set()
    known_files = [path for path in files if settled and not path.is_symlink() and sha256(path.read_bytes()).hexdigest() in settled]
    files = [path for path in files if path not in set(known_files)]
    with ThreadPoolExecutor(4) as pool:
        described = list(pool.map(lambda path: describe(path, lookup, search, doi), files))
    hashes = {row['record']['content_sha256'] for row in described if 'record' in row}
    if not held and hashes and not separate and (other := elsewhere(root, project, hashes)):
        raise ContractError(f'Estos PDFs ya están en el proyecto «{other}», con lo que la persona ya preguntó. Usa --project {other} para '
                            'agregar lo nuevo y preguntar. Solo si la persona quiere otro proyecto con los mismos artículos: --separate.')
    fresh, repeated, problems, scanned = [], [path.name for path in known_files], [], []
    for row in described:
        if 'problem' in row:
            problems.append({'file': row['file'], 'problem': row['problem']})
            continue
        record, known = row['record'], held.get(row['record']['content_sha256'])
        # A file added before without a record is taken again only when this time its record was confirmed.
        improves = known and (known.get('identity_basis') == 'user_file' and record['identity_basis'] != 'user_file' or bool(doi))
        if (known and not improves) or (record.get('doi') and normalize_doi(record['doi']) in dois):
            repeated.append(row['file'])
            continue
        held[record['content_sha256']] = record
        if record.get('doi'):
            dois.add(normalize_doi(record['doi']))
        if not row['searchable']:
            scanned.append(row['file'])
        fresh.append(row)
    result = {'kind': 'add', 'project': project, 'added': len(fresh), 'articles_in_project': len(held),
              'already_there': repeated, 'problems': problems, 'without_text': scanned,
              # Also the ones already there: a missing author stays missing until it is confirmed.
              'without_record': sorted({row['file'] for row in described if 'problem' not in row
                                        and held.get(row['record']['content_sha256'], {}).get('identity_basis') == 'user_file'})}
    maybe = [{'file': row['file'], 'title': row['maybe']['title'], 'year': row['maybe']['year'], 'doi': row['maybe']['doi']}
             for row in described if row.get('maybe') and row['file'] in result['without_record']]
    if maybe:
        result['maybe'] = maybe
    if fresh:
        path = context_path(Path(root), project)
        context = read_json(path) if path.exists() else {'language': 'es', 'project': project}
        # follow_up keeps it out of the count of researches: nothing was investigated.
        contract = draft(QUESTION, dict(context, project=project, follow_up=True))
        folder, state = create_run(Path(root), QUESTION, contract['context'], contract)
        sources = []
        for row in fresh:
            blob = folder / 'imports' / (row['record']['content_sha256'] + '.pdf')
            blob.parent.mkdir(exist_ok=True)
            shutil.copyfile(row['path'], blob)
            if sha256(blob.read_bytes()).hexdigest() != row['record']['content_sha256']:
                raise ContractError(f'{row["file"]} cambió mientras se copiaba; vuelve a intentarlo.')
            sources.append(dict(row['record'], pdf_path=str(blob), acquisition_status='downloaded', validation_status='valid',
                                identity_status='verified', notebook_status='pending', **{
                                    'pdf_source': 'user_import', 'provenance': {'method': 'user_folder', 'original_filename': row['file'], 'imported_at': now()},
                                    **{key: value for key, value in (origin or {}).items() if value}}))
        with lock(folder):
            store = Store(folder)
            store.append('decision', {'actor': 'user', 'kind': 'folder_added', 'count': len(sources)})
            state['sources_hash'] = digest(sources)
            store.commit(state, {'sources.json': sources})
    from .answers import write_page
    if held:
        result['page_link'], _ = write_page(root, project)
    result['must_do'] = ('Dile cuántos artículos quedaron para preguntar y nombra los de problems, without_text (escaneados: '
                         'EZ no puede buscar adentro) y without_record (entran con el nombre del archivo, sin autor ni año: '
                         'no les pongas ninguno de memoria; al repetir el comando con conexión EZ vuelve a buscar su ficha). '
                         + ('Los de maybe tienen los mismos autores y otro título que el publicado: muéstrale los dos y pregúntale si es el mismo trabajo. Solo si '
                            f'dice que sí: ez add "<ese PDF>" --project {project} --doi <doi>. ' if maybe else '') +
                         'Dale page_link: ahí tiene sus artículos por tema y las obras que varios citan y no están en la carpeta. Los '
                         'temas cuentan palabras: no son evidencia de lo que halló ningún artículo.')
    from .support import outdated
    late = outdated(root, project) if fresh else {}
    if late:
        result['affirmed_before'] = len(late)
    result['next_action'] = ((f'Este proyecto ya tiene {len(late)} cosas afirmadas con sus estudios: antes de seguir, ez support --project {project} compara los '
                              'artículos nuevos con cada una y dice si alguno la apoya o la contradice. Después: ' if late else '') + 'Pregúntale qué quiere saber de sus artículos y lee docs/agent/pdfs-propios.md antes de buscar: es todo lo que '
                             f'necesitas para responderle con ez find "<pregunta>" --project {project}.')
    return result
