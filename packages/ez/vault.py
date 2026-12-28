"""The project's evidence memory: every delivered claim with its literal passages, searchable without NotebookLM.

Two views of the same records, both rebuilt from the runs' answer.json files (the
source of truth, bound to their corpus by hash):

    projects/<project>/notes/     Obsidian-compatible notes, one per source and one
                                  per research, for the person to browse
    ez recall "<question>"        keyword search over claims and passages

A recalled claim keeps its run: its marker is [EZ:<run_id>/<claim_id>], and
ez draft --check resolves it against that run. Recall never produces new text; it
returns what NotebookLM already said and the passages it cited.

Recall also searches the full text of the project's verified PDFs, page by page, and
returns literal passages marked [EZ:pdf-<sha12>-p<page>]. They answer what the PDFs
say word for word (methods, conditions, reference lists) without a NotebookLM query;
they are not syntheses, so each is used only for what it says literally.
"""
from collections import Counter
from functools import lru_cache
import math
from pathlib import Path
import re

from .state import Store, read_json
from .words import PLAIN_WORD

# Historical lexical threshold, retained for evaluation; never a sufficiency decision.
MIN_COVERAGE = 0.6
COVERAGE_HITS = 3


def marker(run_id, claim_id):
    return f'[EZ:{run_id}/{claim_id}]'


def valid_answer(folder):
    """answer.json of a delivered run, only when it still matches the run's contract and corpus."""
    from .audit import CURRENT_PROTOCOLS
    state = Store(folder).state()
    if not state or state.get('answer', {}).get('status') not in ('complete', 'partial') or not (folder / 'answer.json').exists():
        return None, state
    answer = read_json(folder / 'answer.json')
    if answer.get('contract_hash') != state.get('contract_hash') or answer.get('corpus_hash') != state.get('corpus_hash') \
            or answer.get('support_protocol') not in CURRENT_PROTOCOLS:
        return None, state
    return answer, state


# What `ez curate --run` writes as the question of an extraction run. A run made before plan.extraction
# existed carries no flag, and in the real corpus that left 530 extracted claims unmarked (2026-12-24), so the
# question is read as well: it is written by the code, never by a person.
EXTRACTION_PREFIX = 'Extracción por fuente: '


def check_claim_pdfs(claim, runs_root=None):
    """Every PDF a claim cites is still the PDF it cites.

    Reading the 177 delivered claims of a project asks for 646 checks over 29 files, the same one up to 86
    times, and that is 76 % of a `recall` (2026-12-13). The repetition is not cached away: a PDF replaced
    after a delivery, in this same process, has to be caught, and a saved delivery must not become a way
    around the gate. What was cached instead is finding the file (`library.stored_pdfs`), not checking it.
    """
    from .library import verify_pdf
    for ref in claim.get('references', []):
        source = ref.get('source') or {}
        if source.get('content_sha256'):
            verify_pdf(source, runs_root)


def cited_pdfs(claim):
    """What a claim cites, reduced to what it takes to check that each PDF is still that PDF."""
    return [{'content_sha256': (ref.get('source') or {}).get('content_sha256'),
             'pdf_path': (ref.get('source') or {}).get('pdf_path')}
            for ref in claim.get('references', []) if (ref.get('source') or {}).get('content_sha256')]


def verified(row, runs_root):
    """True when every PDF the claim cites is still the PDF it cites; False when one is not.

    Reading the whole base checked 1.777 PDFs for 707 claims, and almost all of those claims are never
    served: what is checked now is what the answer carries, in score order, and a claim whose PDF fails is
    dropped and the next one takes its place (2026-12-24). So `integrity_issues` of a recall says what was
    wrong with what it served, not with the whole base; `ez knowledge`, which maps the project, still checks
    every claim of it.
    """
    from .contracts import ContractError
    from .library import verify_pdf
    for source in row.get('cited_pdfs') or []:
        try:
            verify_pdf(source, runs_root)
        except ContractError:
            return False
    return True


def records(runs_root, project, integrity_issues=None, runs=None, verify=True):
    """Every delivered claim of the project, newest research first.

    With `verify` false the PDFs are not checked here and each row carries `cited_pdfs`, so the caller checks
    the claims it is going to serve with `verified` and no others.
    """
    from .context import history
    from .presenter import claim_citation
    from .contracts import ContractError
    found = []
    for row in history(Path(runs_root), project, limit=500, issues=integrity_issues) if runs is None else runs:
        folder = Path(row['path'])
        answer, state = valid_answer(folder)
        if not answer:
            continue
        # A claim that NotebookLM left when the source was extracted is knowledge of the base, but nobody asked
        # for it: it is marked so a measurement can score the base with it and without it (2026-12-24).
        contract = folder / 'research-contract.json'
        from_extraction = (bool(read_json(contract).get('plan', {}).get('extraction')) if contract.exists()
                           else False) or str(row.get('question') or '').startswith(EXTRACTION_PREFIX)
        for claim in answer.get('claims', []):
            if verify:
                try:
                    check_claim_pdfs(claim, runs_root)
                except ContractError as exc:
                    if integrity_issues is not None:
                        integrity_issues.append({'run_id': state['run_id'], 'claim_id': claim['id'], 'problem': str(exc)})
                    continue
            found.append({
                          **({} if verify else {'cited_pdfs': cited_pdfs(claim)}),'key': f'{state["run_id"]}/{claim["id"]}', 'run_id': state['run_id'], 'claim_id': claim['id'],
                          'from_extraction': from_extraction,
                          'marker': marker(state['run_id'], claim['id']), 'citation': claim_citation(claim),
                          'text': claim['text'], 'context': claim.get('context'), 'question': row['question'],
                          'delivery': answer.get('delivery', 'verified'), 'date': row['updated_at'][:10], 'path': str(folder),
                          'verification': {'delivery': answer.get('delivery', 'verified'),
                                           'protocol': answer.get('support_protocol'), 'human_check': claim.get('human_check')},
                          'passages': [{'text': ref.get('cited_text') or '', 'page': ref.get('page'),
                                        'source': ref.get('source') or {'source_id': ref.get('source_id')}}
                                       for ref in claim.get('references', []) if ref.get('cited_text')]})
    return found


def locate_pages(runs_root, hits, sources, integrity_issues=None):
    """Where each served passage really sits, beside the page its source cited.

    The page a claim carries is the one NotebookLM gave, and the cotejo of 2026-12-25 showed what that costs the
    person: of 13 citations read by hand on the real articles, 5 were one page off, so a thesis would cite the
    wrong page. The cotejo knew it and the claim did not, because it is a report of its own run and nothing of it
    reached what `recall` serves.

    So each passage of what is actually served, at most a handful, is looked for in its own PDF, and the answer
    carries `page_found` and `page_level` beside `page`. Nothing is rewritten: the page the source cited stays,
    and the found one sits next to it, because what the source said is part of the record.
    """
    from . import local_pdf
    from .contracts import ContractError
    cached = {}
    for hit in hits:
        for passage in hit.get('passages', []):
            source_id = (passage.get('source') or {}).get('source_id')
            page, text = passage.get('page'), passage.get('text') or ''
            if not source_id or not page or len(text.split()) < 6 or source_id not in sources:
                continue
            if source_id not in cached:
                try:
                    cached[source_id] = dict(enumerate(page_cache(runs_root, sources[source_id]), 1))
                except (ContractError, OSError) as exc:
                    cached[source_id] = None
                    if integrity_issues is not None:
                        integrity_issues.append({'source_id': source_id, 'problem': str(exc)})
            pages = cached[source_id]
            if not pages:
                continue
            where = local_pdf.locate(text, pages, page)
            passage['page_level'] = where['level']
            passage['page_found'] = where.get('page')
            if where.get('continues_on'):
                passage['continues_on'] = where['continues_on']


def words(text):
    from .words import plain_words
    return [w for w in plain_words(text) if len(w) > 2]


PDF_WINDOW, PDF_STEP = 70, 45  # words per passage and step between passages (they overlap)
REFERENCES_HEADING = re.compile(r'^\s*(?:\d+[.)]?\s+)?(?:references|literature cited|bibliography|referencias|referências|bibliografía|bibliographie)\s*[:.]?\s*$', re.I | re.M)
# What an article prints after its references is its own again: an appendix by its name or its letter («A.3 Survey questions»), and in
# manuscripts the tables and figures, each opening its page. Only at the top of a page: a caption can also fall inside the list.
APPENDIX_HEADING = re.compile(
    r'^\s*(?:\d+[.)]?\s+)?(?:appendix|appendices|apéndice|apêndice|anexo|supplementary material)\b[^\n]*$'
    r'|^[A-H]\.\d+(?:\.\d+)*\s+[^\W\d_][^\n]{3,90}$'
    r'|\A\s*(?:\d+\s+)?(?:(?:list of|lista de) (?:tables?|figures?|captions|tablas|figuras)|(?:tables?|figures?)(?: captions| legends)?\s*$'
    r'|(?:table|tabla|fig(?:ure|ura|\.))\s*\d+\s*[a-z]?\s*[:.])[^\n]*$', re.I | re.M)


def normalized_tokens(text):
    """The raw words of a text and, beside each, its `plain_words` form.

    A corpus of 30 PDFs made 9.815 passages and `recall` took 15 s, against 1,2 s with 18 PDFs: the
    normalisation (NFKC, NFKD, ASCII, casefold) ran once per passage, and the passages overlap, so every
    word paid for it about one and a half times (2026-12-13). Whitespace survives normalisation, so it can
    run once for the whole page and be sliced per passage; when the two tokenisations do not line up, the
    caller falls back to normalising each passage.
    """
    import unicodedata
    raw = text.split()
    if not raw:
        return raw, []
    # Joined by newlines, which no normalisation touches, each word keeps its place even when it normalises
    # to nothing («—» does): splitting on them gives one entry per raw word.
    joined = unicodedata.normalize('NFKD', unicodedata.normalize('NFKC', '\n'.join(raw)))
    normal = joined.encode('ascii', 'ignore').decode().casefold()
    beside = [PLAIN_WORD.findall(token) for token in normal.split('\n')]  # compiled once: one call per word
    return raw, (beside if len(beside) == len(raw) else None)


def pdf_marker(sha256, page):
    return f'[EZ:pdf-{sha256[:12]}-p{page}]'


def page_cache(runs_root, source):
    """Text of each page of a verified PDF, extracted once and kept next to the runs (keyed by its hash)."""
    import json
    from .pdftext import page_texts
    from .state import atomic_json
    from .library import check_pdf_integrity, verify_pdf
    verify_pdf(source, runs_root)
    path = Path(runs_root).parent / 'cache' / 'pages' / (source['content_sha256'] + '.json')
    if path.is_file():
        try:
            cached = json.loads(path.read_text(encoding='utf-8'))
            if isinstance(cached, dict) and cached.get('sha256') == source['content_sha256'] \
                    and isinstance(cached.get('pages'), list) and all(isinstance(p, str) for p in cached['pages']):
                return cached['pages']
        except (OSError, ValueError, KeyError):
            pass
    # The text comes from bytes hashed in memory, so a file replaced meanwhile cannot leave its text under the old hash.
    data = check_pdf_integrity(source, runs_root)
    try:
        pages = page_texts(data)
    except Exception:
        return []
    path.parent.mkdir(parents=True, exist_ok=True)
    atomic_json(path, {'sha256': source['content_sha256'], 'pages': pages})
    return pages


def pdf_chunks(runs_root, project, sources=None):
    """Overlapping passages of every verified PDF of the project, with page and whether they sit in the references.

    Leaving unchunked the pages a question does not touch was tried and measured: a whole recall over 1.111
    synthetic pages took 0,699 s against 0,646 without it, because deciding costs what cutting costs. It also
    changes which passages exist, and BM25 scores a passage against the corpus it is scored with, so it would
    move the thresholds of `corpus_fit` (2026-12-24).
    """
    from .library import project_sources
    from .presenter import short_citation
    chunks = []
    for source in project_sources(runs_root, project) if sources is None else sources:
        pages = page_cache(runs_root, source)
        in_references = False
        about = {'title': source.get('title'), 'citation': short_citation(source), 'doi': source.get('doi'),
                 'source_id': source['source_id']}
        for number, text in enumerate(pages, 1):
            text = text or ''
            boundaries = sorted([(m.start(), True) for m in REFERENCES_HEADING.finditer(text)]
                                + [(m.start(), False) for m in APPENDIX_HEADING.finditer(text)])
            parts, offset = [], 0
            for position, references in boundaries:
                parts.append((text[offset:position], in_references))
                offset, in_references = position, references
            parts.append((text[offset:], in_references))
            for part, references in parts:
                tokens, beside = normalized_tokens(part)
                for start in range(0, max(1, len(tokens) - PDF_WINDOW // 3), PDF_STEP):
                    piece = ' '.join(tokens[start:start + PDF_WINDOW])
                    if piece:
                        chunk = {'marker': pdf_marker(source['content_sha256'], number), 'page': number, 'text': piece,
                                 'in_references': references, 'source': about}
                        if beside is not None:
                            chunk['words'] = [w for token in beside[start:start + PDF_WINDOW] for w in token if len(w) > 2]
                        chunks.append(chunk)
    return chunks


def bm25(query, documents):
    """Okapi BM25 score of each document (a list of words) for the query words.

    Scoring only the documents that hold a query word, counted in the same pass that counts the corpus, was
    tried and measured on 9.800 synthetic passages of the shape of the real corpus: 0,077 s against 0,082 for a
    question of 6 words and 0,123 against 0,097 for one of 60, same scores. It does not pay (2026-12-24).
    """
    frequency = Counter(w for d in documents for w in set(d))
    average = sum(map(len, documents)) / len(documents) if documents else 0
    scores = []
    for document in documents:
        counts = Counter(document)
        score = 0.0
        for word in query & counts.keys():
            idf = math.log(1 + (len(documents) - frequency[word] + 0.5) / (frequency[word] + 0.5))
            score += idf * counts[word] * 2.2 / (counts[word] + 1.2 * (0.25 + 0.75 * len(document) / (average or 1)))
        scores.append(score)
    return scores


NAMED_WORK = re.compile(r"\b((?:(?:de|del|van|von|la|da)\s+)*[\w'’-]{2,})(?:\s+(?:et\s+al\.?|y\s+col(?:aboradores|\.)?|and\s+colleagues))?,?"
                        r"\s+\(?((?:19|20)\d{2})\b", re.I)
DOI_IN_TEXT = re.compile(r'\b10\.\d{4,9}/[^\s"\'<>,;]+')
# Words that put a year in time, not after an author: «tratados en 2019» named a work «en 2019» (2026-10-12).
TIME_WORDS = set('''en de del desde hasta durante tras antes despues entre hacia año años ano anos fin inicio mediados
    enero febrero marzo abril mayo junio julio agosto septiembre setiembre octubre noviembre diciembre
    in of on at by to from since until till during after before between around through circa ca year years
    january february march april may june july august september october november december
    published publicado publicados publicada publicadas posteriores anteriores previos'''.split())


def named_works(question):
    """Works the question names by author and year («Smith 2019», «García et al., 2021») or by DOI, each with a test
    that tells whether a source is that work."""
    from .words import normalize_doi, plain_words
    from .workspace import STOPWORDS

    def author_words(source):
        from .presenter import author_list
        return set(plain_words(' '.join(author_list(source))))

    works = []
    for doi in DOI_IN_TEXT.findall(question):
        # Closing punctuation of the sentence, not of the DOI: «¿qué dice el DOI 10.1128/mbio.02213-16?» took the
        # question mark as part of it and EZ declared absent a paper the person had loaded (2026-12-12).
        doi = doi.rstrip('.,;:!?¡¿»”\'"')
        while doi.endswith(')') and doi.count(')') > doi.count('('):
            doi = doi[:-1]
        works.append((doi, lambda s, d=normalize_doi(doi): bool(s.get('doi')) and normalize_doi(s['doi']) == d))
    for name, year in NAMED_WORK.findall(question):
        surname = plain_words(name)
        if ' '.join(surname) in STOPWORDS or surname[-1] in TIME_WORDS:
            continue
        works.append((f'{name} {year}', lambda s, n=set(surname), y=year:
                      str(s.get('year') or '')[:4] == y and n <= author_words(s)))
    return works


TRANSLITERATIONS = (('ph', 'f'), ('th', 't'), ('y', 'i'), ('k', 'c'))


@lru_cache(maxsize=100000)
def latinize(word):
    """Spell a scientific term the way Spanish spells it.

    The same genus is «mycobacteria» in the PDFs and «micobacterias» in the question, and the
    prefix rule below could not join them: the difference falls on the second letter
    (2026-12-12). Greek digraphs and the Latin k are where the two languages part.
    """
    for foreign, local in TRANSLITERATIONS:
        word = word.replace(foreign, local)
    return word


# Lo que `kin` necesita para poder comparar dos palabras: por debajo de esto solo sabe responder por pertenencia
# exacta, porque ni el prefijo ni la cola se miran (ver la guarda de `kin`).
KIN_SHORTEST = 6


def kin(word, vocabulary):
    """Does the corpus hold this word, or a near form of it?

    Asking in Spanish about PDFs in English, and the domain's own compounds, hid words the corpus
    does have: «arabinosiltransferasas» missed «arabinofuranosiltransferasas», whose inventory the
    corpus held (2026-12-08). A shared prefix catches the language pairs (proteoma/proteome), a
    shared tail catches the compounds of a family (…transferasas), and comparing the two spellings
    catches the Greek and Latin ones (mycobacteria/micobacterias).

    The tail has to be long, and this is why: with 8 characters it joined «germinación» to «eliminación»,
    because Spanish derivation gives both the same «minación», and that one match made a question about seed
    germination read as covered by a corpus that never mentions it (bank version 3 with the base full,
    2026-12-25). A family's name is longer than a suffix: «siltransferasas» is 15 characters, so the tail that
    catches a family still catches it, and «minación» no longer catches anything.
    """
    if word in vocabulary:
        return True
    asked = latinize(word)
    for other in vocabulary:
        if len(word) < KIN_SHORTEST or len(other) < KIN_SHORTEST:
            continue
        near = latinize(other)
        if word[:6] == other[:6] or asked[:6] == near[:6]:
            return True
        if len(word) >= FAMILY_TAIL and len(other) >= FAMILY_TAIL and (
                word[-FAMILY_TAIL:] == other[-FAMILY_TAIL:] or asked[-FAMILY_TAIL:] == near[-FAMILY_TAIL:]):
            return True
    return False


def kin_word(word, vocabulary):
    """The corpus's own spelling of a word of the question, when it holds one.

    `kin` answers whether the corpus holds a near form; this answers which, because a suggested search has to be
    written the way the articles write it («ethambutol», not «etambutol»). The shortest match wins, so a family's
    compound does not displace the plain term.
    """
    if word in vocabulary:
        return word
    asked = latinize(word)
    matches = []
    for other in vocabulary:
        if len(word) < KIN_SHORTEST or len(other) < KIN_SHORTEST:
            continue
        near = latinize(other)
        if word[:6] == other[:6] or asked[:6] == near[:6] or (
                len(word) >= FAMILY_TAIL and len(other) >= FAMILY_TAIL
                and (word[-FAMILY_TAIL:] == other[-FAMILY_TAIL:] or asked[-FAMILY_TAIL:] == near[-FAMILY_TAIL:])):
            matches.append(other)
    return sorted(matches, key=lambda other: (len(other), other))[0] if matches else None


def search_suggestion(asked, vocabulary, fit):
    """What to search for when the person's own articles do not answer.

    Telling someone that their corpus does not answer leaves them where they started; the next step is a search,
    and the words it needs are not the ones they asked with: 35 of the 37 questions of the bank held words the
    corpus never contains, almost all of it the question being in Spanish and the articles in English
    (2026-12-24). So the suggestion carries both spellings, the question's and the corpus's own, taken from the
    project's own text. It is a proposal of what to look for, never evidence: EZ does not know whether such
    articles exist, and new papers still come only through `ez research`.
    """
    if fit not in ('absent', 'thin'):
        return None
    subject = sorted(distinctive(asked))
    if not subject:
        return None
    corpus_words = {word: kin_word(word, vocabulary) for word in subject}
    in_corpus = [corpus_words[word] or word for word in subject]
    queries = [' AND '.join(subject)]
    if in_corpus != subject:
        queries.append(' AND '.join(in_corpus))
    return {'why': fit, 'queries': queries,
            'terms_in_corpus_language': {word: found for word, found in corpus_words.items() if found and found != word},
            'note': 'Búsqueda sugerida a partir de las palabras de la pregunta y de cómo las escribe el corpus del '
                    'proyecto. No es evidencia y no dice que esos artículos existan; los artículos nuevos entran '
                    'solo con ez research.'}


# Thresholds of corpus_fit, a first cut over the measurements of 2026-12-08, to calibrate with
# gold_set_benchmark/puntuar_recall.py over a real corpus before anyone leans on the exact numbers.
COVERED_COVERAGE, ABSENT_COVERAGE, VOCABULARY_FLOOR = 0.5, 0.35, 0.5
# How much of a word's tail two words have to share to count as the same family. A derivation suffix of Spanish
# is shorter than this; a family's own name («siltransferasas», 15) is longer.
FAMILY_TAIL = 12
DISTINCTIVE_WORDS, ABSENT_HITS = 2, 3


def distinctive(asked):
    """The words that make the question this question, taken as the longest ones.

    Coverage counts every word alike, so the generic half of a question («qué efecto tiene … en
    células tratadas») hid that its subject was missing: the corpus matched everything except
    «bedaquilina» and still read as covered (2026-12-08).
    """
    return set(sorted(asked, key=lambda word: (-len(word), word))[:DISTINCTIVE_WORDS])


def corpus_fit(asked, vocabulary, coverage, pdf_coverage, absent_works, claims=True):
    """Whether the corpus holds the question's subject: `covered`, `thin` or `absent`.

    It reports reach, never truth: EZ does not judge whether what it found answers. Before this,
    `evidence` was the only signal and stayed at `needs_judgment` for every question, because BM25
    always scores something in a real corpus, so a question about a subject the corpus never
    mentions read exactly like one it covers (2026-12-08).

    `absent` is the claim that costs the person a search, so it is only made when the corpus could
    have matched. A question in another language than the PDFs looks like one about another subject:
    almost every word is foreign to the corpus. What tells them apart is the delivered claims, which
    are written in the person's own language, so the guard against that confusion only applies while
    the project has none; with claims, holding the guard cost two plainly off-topic questions their
    `absent` (36 questions of the bank over a real corpus, 2026-12-12).
    """
    if absent_works:  # a work the question names by DOI is not among the sources: nothing else can answer for it
        return 'absent', []
    if not asked:
        return 'thin', []
    # Una palabra de menos de KIN_SHORTEST caracteres no cuenta como ausente del corpus, y el motivo es de
    # mecánica y no de vocabulario: `kin` ni siquiera compara palabras tan cortas, así que para ellas solo puede
    # responder por pertenencia exacta, y en una base chica eso es ruido. Medido sobre los dos bancos y las dos
    # bases: no rompe ninguna pregunta, arregla R14 de la v3 y N05, N11 y N14 de la v4, y R32 y R33 siguen sin
    # salir cubiertas (2026-12-25). Lo que se pierde está dicho: si el tema de una pregunta es una palabra corta
    # («sars»), deja de pesar; en R33 la sostiene «escapan», y ningún banco tiene todavía un caso que lo pruebe
    # solo.
    foreign = sorted(w for w in asked if not kin(w, vocabulary))
    off = [w for w in foreign if len(w) >= KIN_SHORTEST]
    # La guarda del idioma cuenta TODAS las palabras que el corpus no tiene, cortas incluidas: lo que mide no es
    # el tema sino si la pregunta está escrita en otra lengua que los PDF, y ahí las palabras cortas son la
    # señal más clara («qué», «dice», «el»).
    held = (len(asked) - len(foreign)) / len(asked)
    # Delivered claims speak the person's language and the PDFs their own: whichever reached further decides.
    reach = max(coverage, pdf_coverage)
    if not claims and held < VOCABULARY_FLOOR:
        return 'thin', off
    if distinctive(asked) <= set(off):  # the corpus holds the question's context and not its subject
        return 'absent', off
    if off and reach < ABSENT_COVERAGE:
        return 'absent', off
    if reach < COVERED_COVERAGE or (off and not pdf_coverage):
        return 'thin', off
    # A word the corpus does not hold, not even as a near form, is the question's own subject often enough that
    # «covered» cannot be said over it: with the base full, «germinación de semillas» and «spike del SARS-CoV-2»
    # both read as covered because the words that were present were the longest ones, and `distinctive` only
    # refuses when ALL of them are missing (bank version 3, 2026-12-25). Capping at `thin` and not at `absent` is
    # deliberate: a false `absent` costs the person a search.
    #
    # Only AT the floor of covered, and that is the whole lesson of measuring it twice. Over the full base no
    # covered question of the bank has a word outside the corpus, so capping always looked free; scored again
    # over the same bank with 177 claims instead of 3.079 it cost three right answers, because in a small base
    # the words that fall outside are ordinary ones and not the subject («activo», «enlaces», «editar»), which
    # is exactly what happens to someone starting their base. What tells the two apart is how far the corpus
    # reached: the three it broke are at 0,60 and 0,67, and the two it fixes sit at the floor itself.
    if off and reach <= COVERED_COVERAGE:
        return 'thin', off
    return 'covered', off


def recall(runs_root, project, question, limit=8, pdf_limit=6):
    """BM25 over each claim with its passages and source titles; coverage says how much of the question they touch.

    Giving this the question's words in the corpus's own language was built, measured twice against the bank's
    version 3 and removed: 0,750 of accuracy against the 0,812 of the Spanish question, scoring the terms over
    the question alone, and 0,750 again scoring them as a question of their own. Over the 32 scored questions
    it fixed one and broke three, and the three errors that cost the person a search (an absent question read
    as covered) were the same with and without them. Where the terms did pay is the local reader, which found
    the bank's own page in 11 of 22 questions with them and 5 without, so `ez pdf --terms` keeps them
    (2026-12-24).
    """
    from .library import project_sources
    from .workspace import topic_words
    from .context import history
    integrity_issues = []
    # A run left out because its journal does not verify is reported here, not dropped in silence: without it
    # a recall over an altered journal looked exactly like a project that never had that run (2026-12-24).
    runs = history(Path(runs_root), project, limit=500, issues=integrity_issues)
    rows = records(runs_root, project, integrity_issues, runs, verify=False)
    documents = [words(' '.join([r['text'], r['context'] or ''] + [p['text'] + ' ' + (p['source'].get('title') or '') for p in r['passages']]))
                 for r in rows]
    query = set(words(question))
    scored = [(score, row) for score, row in zip(bm25(query, documents), rows) if score > 0]
    scored.sort(key=lambda item: -item[0])
    hits, seen = [], set()
    for score, row in scored:
        identity = row.get('key') or (row['text'], row.get('context'), row.get('run_id'), row.get('claim_id'))
        if identity in seen:
            continue
        seen.add(identity)
        if not verified(row, runs_root):
            integrity_issues.append({'run_id': row.get('run_id'), 'claim_id': row.get('claim_id'),
                                     'problem': 'pdf_integrity_error: PDF ausente o cambiado; no se sirve evidencia ni caché.'})
            continue
        served = dict(row, score=round(score, 2))
        served.pop('cited_pdfs', None)
        hits.append(served)
        if len(hits) == limit:
            break
    asked = topic_words(question)
    touched = set()
    for hit in hits[:COVERAGE_HITS]:
        touched |= topic_words(' '.join([hit['text'], hit['context'] or ''] + [p['text'] for p in hit['passages']]))
    coverage = round(len(asked & touched) / len(asked), 2) if asked else 0.0
    sources = project_sources(runs_root, project, runs=runs)
    # The run tree is swept once, so the sources found here are the ones the located pages use too.
    locate_pages(runs_root, hits, {s['source_id']: s for s in sources}, integrity_issues)
    # A named work counts as the other words did, so «Smith 2019» looked answered by claims from other works (2026-10-11).
    known = sources + [p['source'] for r in rows for p in r['passages']]
    absent_works = [label for label, is_work in named_works(question) if label.startswith('10.') and not any(is_work(s) for s in known)]
    unresolved_works = [label for label, is_work in named_works(question) if not label.startswith('10.') and not any(is_work(s) for s in known)]
    from .contracts import ContractError
    chunks = []
    for source in sources:
        try:
            chunks.extend(pdf_chunks(runs_root, project, [source]))
        except ContractError as exc:
            integrity_issues.append({'source_id': source.get('source_id'), 'problem': str(exc)})
    chunk_words = [c['words'] if 'words' in c else words(c['text']) for c in chunks]
    ranked = sorted(((s, c) for s, c in zip(bm25(query, chunk_words), chunks) if s > 0), key=lambda item: -item[0])
    passages, pages_seen = [], set()
    for score, chunk in ranked:
        if chunk['marker'] in pages_seen:  # one passage per page: the best one
            continue
        pages_seen.add(chunk['marker'])
        passages.append(dict(chunk, score=round(score, 2)))
        if len(passages) == pdf_limit:
            break
    # A reference list only shows that a work is cited, so it does not count towards answering, and it
    # goes last: in a live check 5 of 6 passages of a well covered question were bibliography (2026-12-08).
    passages.sort(key=lambda p: (p['in_references'], -p['score']))
    body = [p for p in passages if not p['in_references']][:COVERAGE_HITS]
    pdf_touched = set().union(*(topic_words(p['text']) for p in body)) if body else set()
    pdf_coverage = round(len(asked & pdf_touched) / len(asked), 2) if asked else 0.0
    # Coverage unions what the best hits touch, so a question whose words are scattered over the corpus looks
    # answered: «proteómica a escala de proteoma» reached 1.00 with no answer anywhere (2026-12-12). Focus asks
    # the other question, how much of what was asked a *single* claim or passage holds at once.
    focus_of = lambda text: len(asked & topic_words(text)) / len(asked) if asked else 0.0
    claim_focus = round(max((focus_of(' '.join([h['text'], h['context'] or ''])) for h in hits[:COVERAGE_HITS]),
                            default=0.0), 2)
    pdf_focus = round(max((focus_of(p['text']) for p in body), default=0.0), 2)
    # Questions in one language over PDFs in another match little more than the organism's name (9 of 9 follow-ups of a
    # live run, 2026-10-11); a word that is not a proper name and appears in the PDFs is what tells them apart.
    vocabulary = set().union(*map(set, chunk_words)) if chunks else set()
    vocabulary |= set().union(*map(set, documents)) if documents else set()
    common = {w for w in topic_words(' '.join(t for t in re.findall(r"[\w'’-]+", question) if not t[:1].isupper()))
              if kin(w, vocabulary)}
    mismatch = bool(chunks) and len(common) < 3 and len([w for w in asked if not kin(w, vocabulary)]) >= max(1, len(common))
    # Retrieval cannot tell whether the matches answer; the agent reads them («partial» claimed a judgment it never made).
    evidence = 'needs_judgment' if hits or passages else 'none'
    fit, off_corpus = corpus_fit(asked, vocabulary, coverage, pdf_coverage, absent_works, claims=bool(rows))
    if fit == 'absent':
        # Filling the limit with the best of what there is reads as an answer by abundance: 8 claims came back
        # for a subject the corpus never mentions (2026-12-08).
        hits = hits[:ABSENT_HITS]
    suggestion = search_suggestion(asked, vocabulary, fit)
    # Cuántas obras tiene la base lo dice EZ y no el recuento de lo servido: en la corrida del arnés del
    # 2026-12-25 el operador contó los artículos a partir de las afirmaciones que le llegaron y le dio a la
    # persona un número incompleto como si fuera el total (`hits` son los mejores, no todos).
    return {'claims_in_project': len(rows), 'sources_in_project': len(sources),
            **({'suggested_search': suggestion} if suggestion else {}),
            'claims_from_extraction': sum(bool(r.get('from_extraction')) for r in rows),
            'hits': hits, 'coverage': coverage, 'evidence': evidence,
            'corpus_fit': fit, 'off_corpus_words': off_corpus,
            'missing_words': sorted(asked - touched - pdf_touched), 'pdf_passages': passages, 'pdf_coverage': pdf_coverage,
            'reference_passages': sum(p['in_references'] for p in passages),
            'focus': max(claim_focus, pdf_focus), 'claim_focus': claim_focus, 'pdf_focus': pdf_focus,
            'pdfs_searched': len({c['source']['source_id'] for c in chunks}), 'named_works_absent': absent_works,
            'named_works_unresolved': unresolved_works, 'integrity_issues': integrity_issues,
            'retrieval_coverage': coverage, 'answer_assessed': False,
            'low_lexical_overlap': mismatch, 'query_language_mismatch': None,
            'coverage_over': 'question'}


def note_name(source):
    from .workspace import slug
    from .deliver import citation_key
    key = citation_key(source, set()) if source.get('authors') or source.get('year') else ''
    return (key + ' ' if key else '') + slug(source.get('title') or source.get('source_id') or 'fuente', 50)


def note_header(source):
    """Properties and title of a source note: what the person looks a work up by in Obsidian."""
    from .presenter import author_list, short_citation
    authors, citation = author_list(source), short_citation(source)
    lines = ['---', 'title: "' + str(source.get('title') or '').replace('"', "'") + '"']
    # Obsidian finds a note by its properties: the person looks a work up by «Radmacher et al., 2005», not by its title.
    lines += ['citation: "' + citation.replace('"', "'") + '"'] if citation else []
    lines += ['authors:'] + ['  - "' + a.replace('"', "'") + '"' for a in authors] if authors else []
    lines += [f'{field}: {source[field]}' for field in ('year', 'doi', 'pmid', 'pmcid', 'content_sha256') if source.get(field)]
    lines += ['---', '', f'# {source.get("title") or source.get("source_id")}', '']
    lines += [f'{citation}. ' + ', '.join(authors[:20]) + (' y otros.' if len(authors) > 20 else '.'), ''] if citation else []
    return lines


def write(runs_root, project):
    """Rebuild the project's notes/ from its delivered researches; existing notes are regenerated, never merged."""
    from .presenter import stated
    from .workspace import project_dir, report_name
    folder = project_dir(runs_root, project) / 'notes'
    rows = records(runs_root, project)
    sources, researches = {}, {}
    for row in rows:
        researches.setdefault(row['run_id'], []).append(row)
        for passage in row['passages']:
            source = passage['source']
            entry = sources.setdefault(source.get('content_sha256') or source.get('source_id'), {'source': source, 'passages': {}})
            entry['passages'].setdefault(passage['text'], {'page': passage['page'], 'claims': []})['claims'].append(row)
    (folder / 'sources').mkdir(parents=True, exist_ok=True)
    (folder / 'researches').mkdir(parents=True, exist_ok=True)
    names, used = {}, set()
    for key, entry in sources.items():
        name, suffix = note_name(entry['source']), 1
        while name.casefold() in used:
            suffix += 1
            name = f'{note_name(entry["source"])} {suffix}'
        used.add(name.casefold())
        names[key] = name
    research_names = {}
    for run_id, claims in researches.items():
        contract = read_json(Path(claims[0]['path']) / 'research-contract.json')
        research_names[run_id] = report_name(contract, Store(Path(claims[0]['path'])).state())
    written = set()
    for key, entry in sources.items():
        source = entry['source']
        lines = note_header(source)
        if source.get('doi'):
            lines += [f'DOI: [{source["doi"]}](https://doi.org/{source["doi"]})', '']
        lines += ['## Pasajes citados por NotebookLM', '']
        for text, passage in entry['passages'].items():
            page = f' (p. {passage["page"]})' if passage['page'] else ''
            lines += ['> ' + re.sub(r'\s+', ' ', text).strip() + page, '']
            for row in passage['claims']:
                lines.append(f'- {stated(row)} {row["marker"]} en [[{research_names[row["run_id"]]}]]')
            lines.append('')
        target = folder / 'sources' / (names[key] + '.md')
        target.write_text('\n'.join(lines), encoding='utf-8')
        written.add(target)
    for run_id, claims in researches.items():
        lines = [f'# {claims[0]["question"]}', '', f'Fecha: {claims[0]["date"]} · Corrida: `{run_id}` · '
                 + ('entrega verificada' if claims[0]['delivery'] == 'verified' else 'entrega directa'), '']
        for row in claims:
            linked = sorted({names[p['source'].get('content_sha256') or p['source'].get('source_id')] for p in row['passages']})
            lines.append(f'- {stated(row)} {row["marker"]} ' + ' '.join(f'[[{n}]]' for n in linked))
        target = folder / 'researches' / (research_names[run_id] + '.md')
        target.write_text('\n'.join(lines) + '\n', encoding='utf-8')
        written.add(target)
    for stale in list((folder / 'sources').glob('*.md')) + list((folder / 'researches').glob('*.md')):
        if stale not in written:
            stale.unlink()
    (folder / 'README.md').write_text(
        '# Notas del proyecto\n\nEZ reescribe esta carpeta en cada entrega a partir de las investigaciones verificables '
        '(`runs/ez-…`). Cada nota de `sources/` reúne los pasajes que NotebookLM citó de esa fuente; cada nota de '
        '`researches/` lista las afirmaciones de una investigación. Se puede abrir como vault de Obsidian. No la edites: '
        'los cambios se pierden en la próxima entrega.\n', encoding='utf-8')
    return {'notes': str(folder), 'sources': len(sources), 'researches': len(researches)}
