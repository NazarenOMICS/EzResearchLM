#!/usr/bin/env python3
"""Puntúa `ez recall` contra la versión 3 del banco, y la lectura local contra la página que el banco anotó.

    python gold_set_benchmark/puntuar_recall_v3.py --runs-root <ruta a ezdata/runs> --project <proyecto> [--pages] [--json]

El banco v3 (`preguntas_recall_v3.csv`) trae el veredicto nuevo por id, sin la columna `pregunta`: el texto de
cada pregunta se cruza por id contra `preguntas_recall.csv`, que es el banco viejo y no se toca. Las preguntas
marcadas `dudosa` se informan aparte y no entran en el acierto, como pide la entrada de la versión 3 de
`CAMBIOS.md`.

Con `--pages` mide además la lectura local: `ez pdf` sin `--pages` devuelve tres páginas por ranking léxico, y
cuenta si entre ellas está la página que el banco anotó, con los términos de `terminos_recall_v3.csv` y sin
ellos. Es un piso: solo cuenta la página anotada, y puede haber otras que respondan.

Solo lee. No imprime texto de pasajes ni de páginas: identificadores, veredictos y conteos.
"""
from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
import importlib.util

if importlib.util.find_spec('ez') is None:
    sys.path[:0] = [str(ROOT / 'packages'), str(ROOT / 'packages' / 'paper_search')]
sys.path.insert(0, str(HERE))

LABELS = ('covered', 'thin', 'absent')


def bank(folder=HERE):
    """Each question of the bank's version 3 with its text, crossed by id against the old bank."""
    def read(name):
        with (folder / name).open(encoding='utf-8-sig') as handle:
            return list(csv.DictReader(handle))
    asked = {row['id']: row for row in read('preguntas_recall.csv')}
    terms = {row['id']: [t.strip() for t in row['terminos'].split(',') if t.strip()]
             for row in read('terminos_recall_v3.csv')}
    rows = []
    for row in read('preguntas_recall_v3.csv'):
        if row['id'] not in asked:
            raise SystemExit(f'La pregunta {row["id"]} del banco v3 no está en preguntas_recall.csv: no se puede cruzar.')
        rows.append(dict(row, pregunta=asked[row['id']]['pregunta'], terminos=terms.get(row['id'], [])))
    return rows


def score(observations):
    """Accuracy and the two errors that matter, with the doubtful questions apart."""
    scored = [row for row in observations if row['esperado'] in LABELS]
    doubtful = {row['id']: row['observado'] for row in observations if row['esperado'] not in LABELS}
    return {'n': len(scored), 'dudosas': doubtful,
            'acierto': round(sum(row['esperado'] == row['observado'] for row in scored) / len(scored), 3) if scored else 0.0,
            # The error that costs the person a search is a question the corpus does not answer, read as covered.
            'absent_o_thin_como_covered': [row['id'] for row in scored
                                           if row['esperado'] in ('absent', 'thin') and row['observado'] == 'covered'],
            'absent_como_covered': [row['id'] for row in scored
                                    if row['esperado'] == 'absent' and row['observado'] == 'covered'],
            'covered_como_absent': [row['id'] for row in scored
                                    if row['esperado'] == 'covered' and row['observado'] == 'absent'],
            'matriz': {expected: {seen: sum(row['esperado'] == expected and row['observado'] == seen for row in scored)
                                 for seen in LABELS} for expected in LABELS}}


def observe(runs_root, project, rows, without_extraction=False):
    """Score each question of the bank, optionally without the claims an extraction left.

    The same base scored both ways is what says whether extraction hurts the verdict: with the extracted
    claims dropped beforehand the bank cannot get worse, so dropping them is not a result (2026-12-24).
    """
    from contextlib import nullcontext
    from unittest.mock import patch
    from ez import vault
    from ez.vault import recall, records
    from puntuar_recall import observed
    only_asked = lambda *args, **kwargs: [row for row in records(*args, **kwargs) if not row.get('from_extraction')]
    seen = []
    for row in rows:
        with patch.object(vault, 'records', only_asked) if without_extraction else nullcontext():
            answer = recall(runs_root, project, row['pregunta'])
        verdict, origin = observed(answer)
        seen.append({'id': row['id'], 'esperado': row['veredicto_nuevo'], 'observado': verdict, 'de': origin,
                     'coverage': answer.get('coverage'), 'focus': answer.get('focus'),
                     'low_lexical_overlap': answer.get('low_lexical_overlap')})
    return seen


def pages_found(runs_root, project, rows):
    """Whether the page the bank wrote down comes back among the pages `ez pdf` ranks, with terms and without."""
    from ez import local_pdf
    from ez.contracts import ContractError
    found = {'con_terminos': [], 'sin_terminos': [], 'sin_pagina_anotada': [], 'no_leidas': []}
    for row in rows:
        if not row['fuente'] or not row['pagina']:
            found['sin_pagina_anotada'].append(row['id'])
            continue
        for label, terms in (('sin_terminos', None), ('con_terminos', row['terminos'])):
            try:
                read = local_pdf.read(runs_root, project, row['pregunta'], row['fuente'], terms=terms)
            except ContractError:
                if row['id'] not in found['no_leidas']:
                    found['no_leidas'].append(row['id'])
                continue
            if int(row['pagina']) in [page['page'] for page in read['pages']]:
                found[label].append(row['id'])
    found['solo_con_terminos'] = [i for i in found['con_terminos'] if i not in found['sin_terminos']]
    found['solo_sin_terminos'] = [i for i in found['sin_terminos'] if i not in found['con_terminos']]
    return found


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--runs-root', type=Path, required=True, help='Carpeta runs de la copia de datos, nunca la instalación.')
    parser.add_argument('--project', required=True)
    parser.add_argument('--pages', action='store_true', help='Medir también la lectura local página por página.')
    parser.add_argument('--sin-extraidas', action='store_true',
                        help='Puntuar sin las afirmaciones que dejó una extracción, para comparar con y sin ellas.')
    parser.add_argument('--json', action='store_true')
    args = parser.parse_args(argv)
    rows = bank()
    report = {'banco': 'preguntas_recall_v3.csv', 'preguntas': len(rows),
              'recall': score(observe(args.runs_root, args.project, rows))}
    if args.sin_extraidas:
        report['recall_sin_extraidas'] = score(observe(args.runs_root, args.project, rows, without_extraction=True))
    if args.pages:
        report['lectura_local'] = pages_found(args.runs_root, args.project, rows)
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 0
    summary = report['recall']
    print(f'Acierto {summary["acierto"]} sobre {summary["n"]} preguntas, con {len(summary["dudosas"])} dudosas aparte.')
    print('  Dadas por covered sin estarlo: ' + (', '.join(summary['absent_o_thin_como_covered']) or 'ninguna'))
    print('  Dadas por absent estando cubiertas: ' + (', '.join(summary['covered_como_absent']) or 'ninguna'))
    if 'recall_sin_extraidas' in report:
        apart = report['recall_sin_extraidas']
        print(f'Sin las afirmaciones de la extracción: acierto {apart["acierto"]}, '
              + (', '.join(apart['absent_o_thin_como_covered']) or 'ninguna') + ' dadas por covered sin estarlo.')
    if 'lectura_local' in report:
        local = report['lectura_local']
        print(f'Lectura local: la página anotada aparece en {len(local["con_terminos"])} preguntas con términos y '
              f'{len(local["sin_terminos"])} sin ellos; solo con términos: '
              + (', '.join(local['solo_con_terminos']) or 'ninguna'))
    return 0


if __name__ == '__main__':
    sys.exit(main())
