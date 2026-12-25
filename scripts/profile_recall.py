#!/usr/bin/env python3
"""¿En qué se van los segundos de `ez recall`?

    python scripts/profile_recall.py --project <proyecto> --question "<pregunta>" [--repeat 3] [--json]

Mide por etapa, dentro del mismo proceso: leer las afirmaciones del proyecto, comprobar la
integridad y leer el texto cacheado de cada PDF, trocear ese texto en pasajes, releer ese texto
(parte de lo que cuesta el troceado), y las dos pasadas de BM25. Imprime también el arranque del intérprete, que una llamada por CLI paga siempre.

Solo lee. No imprime texto de afirmaciones ni de pasajes: etapas, segundos y conteos.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
import importlib.util

if importlib.util.find_spec('ez') is None:
    sys.path[:0] = [str(ROOT / 'packages'), str(ROOT / 'packages' / 'paper_search')]

STARTED = time.perf_counter()


LIMIT = 8  # claims a recall serves, which are the only ones whose PDFs it checks


def delivery_split(counts, runs_root, project, runs):
    """Of what reading each delivery costs, how much is the run's state and how much its answer.json.

    `valid_answer` reads the state (the journal's snapshot, verified) and then answer.json. Only the second
    could be cached without touching the verification, so what a cache would save has to be measured before
    anyone writes one: the passage index was cached once on the same hunch and lost in the cold pass.

    MEASURED AND DISCARDED (2026-12-24, real corpus, 707 claims): of the 0,628 s that reading the deliveries
    costs, the state is 0,436 (69 %) and answer.json 0,174 (28 %, 7,01 MB). So an on-disk cache of what can be
    cached saves 0,17 s of a 2,5 s query, and what grows with every extracted source is the other part, the
    journal's own verification. Do not write that cache: the gain is not there.
    """
    from pathlib import Path
    from ez.state import Store, read_json
    state_seconds, answer_seconds, bytes_read, journals = 0.0, 0.0, 0, []
    for row in runs:
        folder = Path(row['path'])
        start = time.perf_counter()
        state = Store(folder).state()
        spent = time.perf_counter() - start
        state_seconds += spent
        # The snapshot is trusted after hashing the journal's bytes, so what the state costs should follow the
        # size of that journal and not the number of runs. Per run: its id, those bytes and those seconds.
        journal = folder / 'events.jsonl'
        journals.append((row['run_id'], journal.stat().st_size if journal.exists() else 0, round(spent, 3)))
        answer = folder / 'answer.json'
        if not answer.exists() or (state or {}).get('answer', {}).get('status') not in ('complete', 'partial'):
            continue
        start = time.perf_counter()
        read_json(answer)
        answer_seconds += time.perf_counter() - start
        bytes_read += answer.stat().st_size
    counts['journals'] = journals
    counts['megabytes_de_journal'] = round(sum(size for _, size, _ in journals) / 1e6, 2)
    counts['segundos_en_el_estado'] = round(state_seconds, 3)
    counts['segundos_en_answer_json'] = round(answer_seconds, 3)
    counts['megabytes_de_answer_json'] = round(bytes_read / 1e6, 2)


def records_counting(vault, counts, runs_root, project, runs):
    """`records`, with its three parts timed apart: reading each delivery, checking the cited PDFs, and
    building each claim's row. The counter's own stat and clock inflate the stage, so a clean total needs a
    pass without it; what it is for is saying which of the three is growing (2026-12-24)."""
    from pathlib import Path
    from unittest.mock import patch
    from ez import library, presenter
    seen, bytes_hashed, spent, read, built = [], 0, 0.0, 0.0, 0.0
    real = library.verify_pdf
    real_answer, real_citation = vault.valid_answer, presenter.claim_citation

    def timed_answer(folder):
        nonlocal read
        start = time.perf_counter()
        value = real_answer(folder)
        read += time.perf_counter() - start
        return value

    def timed_citation(claim):
        nonlocal built
        start = time.perf_counter()
        value = real_citation(claim)
        built += time.perf_counter() - start
        return value

    def counted(source, root=None):
        nonlocal bytes_hashed, spent
        start = time.perf_counter()
        value = real(source, root)
        spent += time.perf_counter() - start
        seen.append(source.get('content_sha256'))
        path = source.get('pdf_path')
        if path and Path(path).exists():
            bytes_hashed += Path(path).stat().st_size
        return value

    with patch.object(library, 'verify_pdf', counted), patch.object(vault, 'valid_answer', timed_answer), \
            patch.object(presenter, 'claim_citation', timed_citation):
        # As `recall` reads them: the PDFs are not checked here, only those of the claims it goes on to serve.
        rows = vault.records(runs_root, project, [], runs, verify=False)
        for row in rows[:LIMIT]:
            vault.verified(row, runs_root)
    delivery_split(counts, runs_root, project, runs)
    counts['segundos_leyendo_entregas'] = round(read, 3)
    counts['segundos_armando_citas'] = round(built, 3)
    counts['comprobaciones_de_pdf'] = len(seen)
    counts['archivos_comprobados'] = len(set(seen))
    counts['megabytes_hasheados'] = round(bytes_hashed / 1e6, 1)
    counts['segundos_en_comprobar'] = round(spent, 3)
    return rows


def stages(runs_root, project, question):
    """One pass of recall, stage by stage, with the same calls recall makes."""
    from ez import vault
    from ez.context import history
    from ez.contracts import ContractError
    from ez.library import project_sources
    from ez.workspace import topic_words
    timing, counts = {}, {}

    def clock(name, work):
        start = time.perf_counter()
        value = work()
        timing[name] = round(time.perf_counter() - start, 3)
        return value

    runs = clock('historial', lambda: history(Path(runs_root), project, limit=500))
    # Every reference of every claim has its PDF hashed again, on purpose: a file replaced after a delivery,
    # in this same process, has to be caught. What that costs grows with the citations, and extraction
    # multiplies them (1.131 for six sources), so it is counted apart before anyone proposes a cache.
    rows = clock('afirmaciones', lambda: records_counting(vault, counts, runs_root, project, runs))
    sources = clock('fuentes', lambda: project_sources(runs_root, project, runs=runs))
    pages = {}

    def read_pages():
        for source in sources:
            try:
                pages[source['source_id']] = vault.page_cache(runs_root, source)
            except ContractError:
                pages[source['source_id']] = []
    clock('integridad_y_texto', read_pages)

    def chunk():
        made = []
        for source in sources:
            if pages.get(source['source_id']):
                try:
                    made.extend(vault.pdf_chunks(runs_root, project, [source]))
                except ContractError:
                    pass
        return made
    chunks = clock('troceado', chunk)

    # `pdf_chunks` re-reads the cached page text it was just given, so `troceado` is that read plus the
    # arithmetic of cutting the passages. On a synthetic corpus of the same volume (445.000 words, 9.900
    # passages) the arithmetic alone took 0,27 s, so the rest is worth separating before trying to cache it.
    def reread():
        for source in sources:
            if pages.get(source['source_id']):
                try:
                    vault.page_cache(runs_root, source)
                except ContractError:
                    pass
    clock('relectura_del_texto', reread)
    query = set(vault.words(question))
    documents = [vault.words(' '.join([r['text'], r['context'] or '']
                                      + [p['text'] + ' ' + (p['source'].get('title') or '') for p in r['passages']]))
                 for r in rows]
    clock('bm25_afirmaciones', lambda: vault.bm25(query, documents))
    # As recall does it: a passage already carries its words, and tokenising its text again measured 0,8 s
    # of work that recall never does (2026-12-13).
    chunk_words = clock('tokenizado_pasajes',
                        lambda: [c['words'] if 'words' in c else vault.words(c['text']) for c in chunks])
    clock('bm25_pasajes', lambda: vault.bm25(query, chunk_words))
    counts.update(afirmaciones=len(rows), fuentes=len(sources), paginas=sum(len(p) for p in pages.values()),
                  pasajes=len(chunks), palabras_de_la_pregunta=len(topic_words(question)))
    return timing, counts


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--project', required=True)
    parser.add_argument('--question', required=True)
    parser.add_argument('--repeat', type=int, default=2, help='Pasadas; la primera paga los cachés en frío.')
    parser.add_argument('--runs-root', type=Path)
    parser.add_argument('--json', action='store_true')
    args = parser.parse_args(argv)
    from ez.paths import data_root
    startup = round(time.perf_counter() - STARTED, 3)
    root = (args.runs_root or data_root()).expanduser().resolve()
    passes = []
    for _ in range(max(1, args.repeat)):
        started = time.perf_counter()
        timing, counts = stages(root, args.project, args.question)
        passes.append({'etapas': timing, 'total': round(time.perf_counter() - started, 3)})
    report = {'arranque_e_imports': startup, 'pasadas': passes, 'conteos': counts}
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 0
    print(f'Arranque del intérprete e imports: {startup} s (se paga en cada llamada por CLI).')
    for number, run in enumerate(passes, 1):
        order = sorted(run['etapas'].items(), key=lambda item: -item[1])
        share = [f'{name} {seconds} s ({round(100 * seconds / run["total"])} %)' for name, seconds in order]
        print(f'Pasada {number}: {run["total"]} s — ' + ', '.join(share))
    print('Corpus: ' + ', '.join(f'{k} {v}' for k, v in counts.items()))
    return 0


if __name__ == '__main__':
    sys.exit(main())
