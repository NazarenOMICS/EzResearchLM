#!/usr/bin/env python3
"""¿Cómo crece `ez recall` cuando la base del proyecto crece?

    python scripts/profile_growth.py [--sizes 1,2,4] [--pages 20] [--claims 10] [--repeat 2] [--json]

Arma proyectos sintéticos de tamaño creciente y mide, etapa por etapa, cuánto tarda la consulta.
Cada «tamaño» multiplica a la vez las corridas, las fuentes y las afirmaciones, que es como crece
una base real: se investiga otra pregunta, entran más PDFs y quedan más afirmaciones entregadas.

Lo que contesta es una sola cosa: qué etapas son proporcionales al tamaño de la base y cuáles no,
para saber qué tendría que volverse incremental antes de llenar la base. Los segundos absolutos no
valen fuera de esta máquina, y está medido que un corpus sintético del mismo volumen se equivocó por
4× contra el real (ver docs/roadmap.md): sirve para comparar tamaños entre sí, no para prometer una
latencia. Las afirmaciones y las páginas son texto de relleno declaradamente sintético.

Solo lee lo que él mismo acaba de escribir en una carpeta temporal. No imprime texto de
afirmaciones ni de pasajes: etapas, segundos y conteos.
"""
from __future__ import annotations

import argparse
from hashlib import sha256
import json
from pathlib import Path
from statistics import median
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
import importlib.util

if importlib.util.find_spec('ez') is None:
    sys.path[:0] = [str(ROOT / 'packages'), str(ROOT / 'packages' / 'paper_search')]
sys.path.insert(0, str(ROOT / 'tests'))  # the fixture generator is shared with the extraction tests

FILLER = ('Synthetic line %d: this fictional blue counter example provides layout text only, '
          'without scientific evidence, so that the page holds words to index.')


def page_text(number, lines=12, mark=''):
    """Each source needs its own bytes: `project_sources` keeps one source per content hash."""
    head = 'Synthetic page %d of fixture %s\n' % (number, mark)
    return head + '\n'.join((FILLER % line) + ' ' + mark for line in range(lines))


def build(root, runs, sources_per_run, pages, claims_per_run):
    """A synthetic project: `runs` researches, each with its sources, pages and delivered claims."""
    from ez.state import Store, atomic_json, lock
    from ez.contracts import digest
    from local_pdf_fixture import fixture
    made = {'runs': 0, 'sources': 0, 'pages': 0, 'claims': 0}
    for run in range(runs):
        folder, first = fixture(root, source_id=f'r{run}s0', doi=f'10.0000/synthetic-{run}-0',
                                pages=[page_text(n, mark=f'r{run}s0') for n in range(1, pages + 1)])
        sources = [first]
        for extra in range(1, sources_per_run):
            other, source = fixture(root, source_id=f'r{run}s{extra}', doi=f'10.0000/synthetic-{run}-{extra}',
                                    pages=[page_text(n, mark=f'r{run}s{extra}') for n in range(1, pages + 1)])
            sources.append(source)
            made['runs'] += 1  # the fixture opens a run of its own for each extra source
            made['sources'] += 1
            made['pages'] += pages
        claims = []
        for number in range(claims_per_run):
            cited = sources[number % len(sources)]
            claims.append({'id': f'c{number}', 'context': 'Synthetic context with no scientific content.',
                           'text': f'Synthetic claim {number} about the blue counter of this fixture.',
                           'references': [{'source_id': cited['source_id'], 'page': 1, 'source': cited,
                                           'cited_text': page_text(1, mark=cited['source_id']).splitlines()[1]}]})
        store = Store(folder)
        state = store.state()
        # `valid_answer` only reads a delivery that still matches its run's contract and corpus.
        report = {'claims': claims, 'delivery': 'verified', 'support_protocol': 'ez-direct-v1',
                  'contract_hash': state.get('contract_hash'), 'corpus_hash': state.get('corpus_hash')}
        state['answer_hash'] = digest(report)
        state['answer'] = dict(state.get('answer') or {}, status='complete')
        with lock(folder):
            store.commit(state, {'answer.json': report})
        made['runs'] += 1
        made['sources'] += 1
        made['pages'] += pages
        made['claims'] += len(claims)
    return made


def pass_of(root, question):
    from ez import vault
    from ez.context import history
    from ez.contracts import ContractError
    from ez.library import project_sources
    timing = {}

    def clock(name, work):
        start = time.perf_counter()
        value = work()
        timing[name] = round(time.perf_counter() - start, 4)
        return value

    runs = clock('historial', lambda: history(Path(root), 'synthetic', limit=500))
    rows = clock('afirmaciones', lambda: vault.records(root, 'synthetic', [], runs))
    sources = clock('fuentes', lambda: project_sources(root, 'synthetic', runs=runs))

    def read_pages():
        held = {}
        for source in sources:
            try:
                held[source['source_id']] = vault.page_cache(root, source)
            except ContractError:
                held[source['source_id']] = []
        return held
    pages = clock('integridad_y_texto', read_pages)

    def chunk():
        made = []
        for source in sources:
            if pages.get(source['source_id']):
                try:
                    made.extend(vault.pdf_chunks(root, 'synthetic', [source]))
                except ContractError:
                    pass
        return made
    chunks = clock('troceado', chunk)
    query = set(vault.words(question))
    documents = [vault.words(' '.join([r['text'], r['context'] or '']
                                      + [p['text'] + ' ' + (p['source'].get('title') or '') for p in r['passages']]))
                 for r in rows]
    clock('bm25_afirmaciones', lambda: vault.bm25(query, documents))
    chunk_words = [c['words'] if 'words' in c else vault.words(c['text']) for c in chunks]
    clock('bm25_pasajes', lambda: vault.bm25(query, chunk_words))
    return timing, {'afirmaciones': len(rows), 'fuentes': len(sources),
                    'paginas': sum(len(p) for p in pages.values()), 'pasajes': len(chunks)}


def growth(sizes, pages, claims, repeat, question):
    measured = []
    for size in sizes:
        with tempfile.TemporaryDirectory(prefix='ez-growth-') as temporary:
            root = Path(temporary)
            built = build(root, runs=size, sources_per_run=size, pages=pages, claims_per_run=claims * size)
            passes = [pass_of(root, question) for _ in range(max(1, repeat))]
            timing = {name: round(median(run[0][name] for run in passes), 4) for name in passes[0][0]}
            measured.append({'tamaño': size, 'construido': built, 'conteos': passes[-1][1], 'etapas': timing,
                             'total': round(sum(timing.values()), 4)})
    report = {'medido': measured, 'pregunta': question}
    if len(measured) > 1:
        first, last = measured[0], measured[-1]
        factor = last['conteos']['pasajes'] / max(1, first['conteos']['pasajes'])
        report['crecimiento'] = {
            'pasajes_por': round(factor, 2),
            'etapas_por': {name: round(last['etapas'][name] / first['etapas'][name], 2)
                           for name in first['etapas'] if first['etapas'][name] > 0},
            'lectura': 'Una etapa con factor cercano al de los pasajes es proporcional a la base y es la que '
                       'habría que volver incremental; una cercana a 1 no crece con ella.'}
    report['limitaciones'] = ('Páginas y afirmaciones sintéticas en una carpeta temporal de esta máquina. '
                              'Compara tamaños entre sí; no establece la latencia del corpus real, ni calidad '
                              'de respuesta, ni costo en tokens.')
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--sizes', default='1,2,4', help='Multiplicadores de corridas, fuentes y afirmaciones.')
    parser.add_argument('--pages', type=int, default=20, help='Páginas por PDF sintético.')
    parser.add_argument('--claims', type=int, default=10, help='Afirmaciones por corrida en el tamaño 1.')
    parser.add_argument('--repeat', type=int, default=2)
    parser.add_argument('--question', default='blue counter synthetic')
    parser.add_argument('--json', action='store_true')
    args = parser.parse_args(argv)
    sizes = [int(part) for part in args.sizes.split(',') if part.strip()]
    report = growth(sizes, args.pages, args.claims, args.repeat, args.question)
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 0
    for row in report['medido']:
        order = sorted(row['etapas'].items(), key=lambda item: -item[1])
        share = ', '.join(f'{name} {seconds} s' for name, seconds in order)
        print(f'Tamaño {row["tamaño"]}: {row["total"]} s — ' + share)
        print('  Base: ' + ', '.join(f'{k} {v}' for k, v in row['conteos'].items()))
    if 'crecimiento' in report:
        grown = report['crecimiento']
        print(f'Los pasajes crecieron {grown["pasajes_por"]}×. Por etapa: '
              + ', '.join(f'{name} {factor}×' for name, factor in sorted(grown['etapas_por'].items(),
                                                                        key=lambda item: -item[1])))
        print('  ' + grown['lectura'])
    print('  ' + report['limitaciones'])
    return 0


if __name__ == '__main__':
    sys.exit(main())
