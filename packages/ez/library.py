"""A project's library: the verified PDFs of its earlier researches, reusable without downloading again."""
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from hashlib import sha256
from pathlib import Path
import unicodedata

from .contracts import ContractError
from .state import atomic_json, link_or_copy, read_json


_DIGESTS, _STORED, _RESOLVED = {}, {}, {}


def digest(path):
    """SHA-256 of a file, once per process for the same path, size and modification time.

    ez recall checked every passage of every claim: the same 15 PDFs were read and hashed some 650 times per call.
    """
    stat = path.stat()
    key = (str(path), stat.st_size, stat.st_mtime_ns)
    if key not in _DIGESTS:
        _DIGESTS[key] = sha256(path.read_bytes()).hexdigest()
    return _DIGESTS[key]


def stored_pdfs(runs_root):
    """Every PDF under the runs folder, by the hash that names it, scanned once per process.

    The scan used to run per hash, two globs of the whole tree each time: 0,111 s per source, and
    `recall` asked for 29 of them while reading 177 delivered claims, so about 3,2 s of a 27 s call
    (2026-12-13). One scan of the same tree takes 0,186 s and answers for every hash.
    """
    key = str(runs_root)
    if key not in _STORED:
        root = Path(runs_root)
        found = {}
        for path in sorted([*root.glob('*/*/*.pdf'), *root.glob('*/*/*/*.pdf')]):
            found.setdefault(path.stem, []).append(path)
        _STORED[key] = found
    return _STORED[key]


def locate_pdf(source, runs_root=None):
    """The PDF a source records, if its bytes still have the recorded hash.

    Sources keep absolute paths; when the runs folder moves (a backup, another disk, a synced folder) the same bytes
    are looked up by hash under runs_root, where EZ stores every PDF as <run>/…/<sha256>.pdf.
    """
    expected = source.get('content_sha256')
    if not expected:
        return None
    candidates = [Path(source['pdf_path'])] if source.get('pdf_path') else []
    if runs_root is not None:
        candidates += stored_pdfs(runs_root).get(expected, [])
    # The same bytes are stored once per run, so one hash was asked of every copy: 98 files and 504 MB hashed
    # for 30 sources, 1,03 s of a 4,6 s recall (2026-12-13). The copy that answered first is tried first the
    # next time. It is not trusted on its word: digest() is keyed by path, size and modification time, so a file
    # replaced meanwhile is hashed again and falls through to the other copies, as it did before.
    first = _RESOLVED.get((str(runs_root), expected))
    if first is not None:
        candidates = [first] + [path for path in candidates if path != first]
    # `digest` stats the file and reads it, so it already fails on a missing path or a directory: the extra
    # is_file() was a second stat on every call, and a claim's every reference asks for one. Reading the 707
    # claims of the real corpus made 1.777 of these checks over 30 files, about 0,48 ms each, and half of that
    # was this stat (2026-12-24). What is NOT cached away is the check itself: each call still hashes.
    for path in candidates:
        try:
            if digest(path) == expected:
                _RESOLVED[(str(runs_root), expected)] = path
                return path
        except OSError:
            continue
    return None


def check_pdf_integrity(source, runs_root=None):
    """A recorded identity is not proof that the bytes on disk are still that PDF; returns the checked bytes."""
    path = locate_pdf(source, runs_root)
    try:
        data = path.read_bytes() if path else None
    except OSError:
        data = None
    if data is None or sha256(data).hexdigest() != source.get('content_sha256'):
        raise ContractError('pdf_integrity_error: PDF ausente o cambiado; no se sirve evidencia ni caché.')
    return data


def verify_pdf(source, runs_root=None):
    """Like check_pdf_integrity, without reading the bytes again when this process already hashed that file."""
    if locate_pdf(source, runs_root) is None:
        raise ContractError('pdf_integrity_error: PDF ausente o cambiado; no se sirve evidencia ni caché.')


def plain(text):
    text = unicodedata.normalize('NFKD', str(text or '').casefold())
    return ''.join(c for c in text if c.isalnum())


def registered(source, record):
    """The source as its publisher registered it. Volume and pages come whole from one record: an index's pages next to the
    publisher's article number would be neither. A record of another title is a wrong DOI in an index, and changes nothing."""
    if not (record and record.get('authors') and source.get('title')
            and (plain(record['title']) in plain(source['title']) or plain(source['title']) in plain(record['title']))):
        return source
    from .presenter import only_workplaces, signers
    rest = {k: v for k, v in source.items() if k not in ('volume', 'issue', 'pages', 'article_number')}
    # A journal registered only the department of its five authors, and the index where EZ found the article had the five (2026-12-29).
    nobody = only_workplaces(record['authors']) and source.get('authors') and not only_workplaces(signers(source))
    return dict(rest, **{k: v for k, v in record.items() if v and not (nobody and k == 'authors')})


def cited_as(source, record):
    """The same, for what is not a reference: the work goes on under the title and the DOI it was found and checked with."""
    same = registered(source, record)
    return source if same is source else {**{k: v for k, v in same.items() if k != 'subtitle'}, 'title': source['title'], 'doi': source.get('doi')}


def cards(root):
    path = Path(root) / 'support' / 'referencias.json'
    return read_json(path) if path.exists() else {}


def completed(root, sources, lookup, retry=True):
    """The sources with the authors, year, volume and pages of their DOI. Kept, so that the answer, a later day and the paragraph
    cite a work the same way: one was «2014» in the answer and «2015» in its reference (2026-12-28)."""
    held = cards(root)
    # What `ez add` brought already comes from there; only its reference needs the volume and pages.
    missing = list(dict.fromkeys(s['doi'] for s in sources if s.get('doi') and (not held.get(s['doi'].casefold()) if retry else
                                 s['doi'].casefold() not in held and not (isinstance(s.get('authors'), list) and s.get('journal')))))
    if missing:
        with ThreadPoolExecutor(3) as pool:
            # One that is not registered ({}) is kept as such; one that could not be asked (None) is asked again.
            fresh = {doi.casefold(): record for doi, record in zip(missing, pool.map(lookup, missing)) if record is not None}
        held.update(fresh)
        path = Path(root) / 'support' / 'referencias.json'
        path.parent.mkdir(parents=True, exist_ok=True)
        atomic_json(path, held)
    return [registered(source, held.get(str(source.get('doi') or '').casefold())) for source in sources]


def project_sources(runs_root, project, exclude_run=None, runs=None):
    """Verified PDFs of the project's other runs, one per content hash, newest run first (runs: history already read)."""
    from .context import history
    found = {}
    for row in history(Path(runs_root), project, limit=500) if runs is None else runs:
        if row['run_id'] == exclude_run:
            continue
        path = Path(row['path']) / 'sources.json'
        try:
            sources = read_json(path) if path.exists() else []
        except (OSError, ValueError):
            continue
        for source in sources:
            if source.get('validation_status') == 'valid' and source.get('identity_status') == 'verified' \
                    and source.get('content_sha256') and (source['content_sha256'] not in found
                                                          # The same file with its author beats a newer copy without one.
                                                          or (source.get('authors') and not found[source['content_sha256']].get('authors'))):
                found[source['content_sha256']] = dict(source, _run_id=row['run_id'])
    held = cards(runs_root)
    return [cited_as(source, held.get(str(source.get('doi') or '').casefold())) for source in found.values()]


def key_not_read(runs_root, project, library=None):
    """The key works the project's investigations chose and never got: whoever reads an answer has to know it lacks them."""
    from .context import history
    from .words import normalize_doi
    library = project_sources(runs_root, project) if library is None else library
    found = {}
    for row in history(Path(runs_root), project, limit=500):
        path = Path(row['path']) / 'sources.json'
        try:
            sources = read_json(path) if path.exists() else []
        except (OSError, ValueError):
            continue
        for source in sources:
            if source.get('key') and source.get('screening', 'include') == 'include' and source.get('acquisition_status') == 'manual_needed' \
                    and source.get('validation_status') != 'valid' and matching(library, source) is None:
                found.setdefault(normalize_doi(source.get('doi')) or str(source.get('title')).casefold(), source)
    return list(found.values())


def matching(library, source):
    """The library entry for the same work, by DOI, PMID or PMCID."""
    from .words import normalize_doi
    for entry in library:
        if source.get('doi') and normalize_doi(entry.get('doi')) == normalize_doi(source['doi']):
            return entry
        for key in ('pmid', 'pmcid'):
            if source.get(key) and str(entry.get(key) or '').casefold() == str(source[key]).casefold():
                return entry
    return None


def adopt(run_folder, entry, keep=None):
    """Copy a library PDF into this run; the bytes are checked against their recorded hash."""
    source = deepcopy({k: v for k, v in entry.items() if k != '_run_id'})
    located = locate_pdf(source, Path(run_folder).parent)
    if located is None:
        raise ContractError('pdf_integrity_error: PDF ausente o cambiado; no se sirve evidencia ni caché.')
    blob = Path(run_folder) / 'reused' / (source['content_sha256'] + '.pdf')
    blob.parent.mkdir(exist_ok=True)
    if not blob.exists():
        link_or_copy(located, blob)
    if sha256(blob.read_bytes()).hexdigest() != source['content_sha256']:
        blob.unlink()
        raise ContractError('Un PDF de la biblioteca del proyecto cambió después de verificarse; no se reutiliza.')
    for key in ('notebook_source_id', 'upload_pending', 'duplicate_of'):
        source.pop(key, None)
    source.update(keep or {})
    source.update(pdf_path=str(blob), notebook_status='pending', acquisition_status='downloaded',
                  reused_from={'run_id': entry['_run_id'], 'project_library': True})
    return source
