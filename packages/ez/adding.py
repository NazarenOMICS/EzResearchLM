"""Point EZ at a folder of PDFs and ask: no search, no NotebookLM, no form to fill in.

A file the person already has needs no proof of being the file they have. What can be wrong is its bibliographic
record, and a wrong author under a right sentence is the worst citation there is. So a record is only taken from
Crossref when the PDF prints the same title and DOI; otherwise the article goes in under its own name, without
author or year, and is reported so that nobody cites it as if it had them.
"""
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path
import re
import shutil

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
    """Title, authors and year of a DOI, or None when it cannot be asked or is not there."""
    from urllib.parse import quote
    import requests
    try:
        response = requests.get('https://api.crossref.org/works/' + quote(doi, safe=''), timeout=15,
                                headers={'User-Agent': 'EZresearchLM', 'Accept': 'application/json'})
        response.raise_for_status()
        item = response.json()['message']
        authors = [{'family': a['family'], 'given': a.get('given') or ''} if a.get('family') else {'literal': a['name']}
                   for a in item.get('author') or [] if a.get('family') or a.get('name')]
        # «issued» is the first date, often the online one; the volume and the citation carry the year in print.
        dates = next((held[0] for name in ('published-print', 'issued')
                      if (held := (item.get(name) or {}).get('date-parts')) and held[0] and held[0][0]), [None])
        title = ' '.join(re.sub(r'<[^>]+>', '', (item.get('title') or [''])[0]).split())
        subtitle = ' '.join(re.sub(r'<[^>]+>', '', (item.get('subtitle') or [''])[0]).split())
        if not title:
            return None
        return {'title': title, 'authors': authors, 'year': dates[0] if dates else None, 'doi': item.get('DOI') or doi,
                'journal': (item.get('container-title') or [''])[0], **({'subtitle': subtitle} if subtitle else {})}
    except (requests.RequestException, ValueError, KeyError, TypeError, IndexError):
        return None


def describe(path, lookup):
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
    if found:
        record.update({k: v for k, v in found.items() if v}, identity_basis='title_and_doi_printed')
    else:
        # The PDF's own title only if the page prints it: many carry the name of a template or of another file.
        title = ' '.join(str(metadata.get('Title') or '').split())
        printed = len(plain_words(title)) >= 3 and ''.join(plain_words(title)) in ''.join(plain_words(text[:6000]))
        record.update(title=title if printed else path.stem, identity_basis='user_file')
    return {'file': path.name, 'path': path, 'record': record, 'searchable': searchable}


def elsewhere(root, project, hashes):
    """Another project that already holds most of these files. What was asked before lives in its project: an agent loaded the same
    folder under a new name in a new conversation, and there none of it is found (2026-12-27)."""
    from .library import project_sources
    from .workspace import projects
    for row in projects(root):
        if row['project'] != project and 2 * len(hashes & {s['content_sha256'] for s in project_sources(root, row['project'])}) >= len(hashes):
            return row['project']
    return None


def add(root, project, given, lookup=crossref, separate=False):
    from .cli import context_path, create_run
    from .library import project_sources
    from .words import normalize_doi
    given = Path(given).expanduser()
    if given.is_dir():
        files = sorted(p for p in given.rglob('*') if p.is_file() and p.suffix.lower() == '.pdf')
    elif given.is_file():
        files = [given]
    else:
        raise ContractError(f'No existe {given}.')
    if not files:
        raise ContractError(f'No hay ningún PDF en {given}.')
    held = {s['content_sha256']: s for s in project_sources(root, project)}
    dois = {normalize_doi(s['doi']) for s in held.values() if s.get('doi')}
    with ThreadPoolExecutor(4) as pool:
        described = list(pool.map(lambda path: describe(path, lookup), files))
    hashes = {row['record']['content_sha256'] for row in described if 'record' in row}
    if not held and hashes and not separate and (other := elsewhere(root, project, hashes)):
        raise ContractError(f'Estos PDFs ya están en el proyecto «{other}», con lo que la persona ya preguntó. Usa --project {other} para '
                            'agregar lo nuevo y preguntar. Solo si la persona quiere otro proyecto con los mismos artículos: --separate.')
    fresh, repeated, problems, scanned = [], [], [], []
    for row in described:
        if 'problem' in row:
            problems.append({'file': row['file'], 'problem': row['problem']})
            continue
        record, known = row['record'], held.get(row['record']['content_sha256'])
        # A file added before without a record is taken again only when this time its record was confirmed.
        improves = known and known.get('identity_basis') == 'user_file' and record['identity_basis'] != 'user_file'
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
                                identity_status='verified', notebook_status='pending', pdf_source='user_import',
                                provenance={'method': 'user_folder', 'original_filename': row['file'], 'imported_at': now()}))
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
