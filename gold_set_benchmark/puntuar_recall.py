"""Puntúa `ez recall` contra el banco de preguntas del gold set.

    python gold_set_benchmark/puntuar_recall.py --proyecto <proyecto> --mision M2 [--salida puntaje-recall.md]

Cada pregunta de `preguntas_recall.csv` trae el veredicto esperado: `covered` (el corpus la
responde), `thin` (hay material del tema pero no la respuesta) o `absent` (el tema no está en
el corpus). El puntaje mide dos cosas distintas: el acierto exacto y, sobre todo, cuántas de
las ausentes NO se presentaron como cubiertas, que es la promesa del producto.

Solo lo ejecuta quien evalúa: el agente que opera EZ no abre el gold set. La salida tiene
identificadores, veredictos, coberturas y tiempos, nunca textos de afirmaciones ni pasajes,
así que puede commitearse.
"""
import argparse
import csv
import importlib.util
from datetime import datetime, timezone
import json
from pathlib import Path
from statistics import median
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
if importlib.util.find_spec('ez') is None:
    # Only when EZ is not importable yet: packages/paper_search holds a `tests` folder that would
    # shadow the repository's own test package for anything imported afterwards.
    sys.path[:0] = [str(ROOT / 'packages'), str(ROOT / 'packages' / 'paper_search')]

from ez.paths import data_root  # noqa: E402

GOLD = Path(__file__).resolve().parent
LABELS = ('covered', 'thin', 'absent')


def questions(mission, path=None):
    with (path or GOLD / 'preguntas_recall.csv').open(encoding='utf-8-sig', newline='') as handle:
        return [r for r in csv.DictReader(handle) if not mission or r.get('mision') == mission]


def observed(result):
    """The verdict EZ reports today, and where it comes from.

    `evidence` only separates «se recuperó algo» from «nada»: with a real corpus BM25 always
    scores something, so the fallback reads as `covered` and the mix-up is the measurement.
    """
    if result.get('corpus_fit') in LABELS:
        return result['corpus_fit'], 'corpus_fit'
    if result.get('named_works_absent'):
        return 'absent', 'named_works_absent'
    if result.get('evidence') == 'none':
        return 'absent', 'evidence'
    return 'covered', 'evidence'


def measure(rows, ask):
    measured = []
    for row in rows:
        started = time.monotonic()
        result = ask(row['pregunta'])
        seconds = round(time.monotonic() - started, 2)
        verdict, origin = observed(result)
        measured.append({'id': row['id'], 'mision': row['mision'], 'esperado': row['esperado'], 'observado': verdict,
                         'de': origin, 'segundos': seconds, 'coverage': result.get('coverage'),
                         'pdf_coverage': result.get('pdf_coverage'), 'focus': result.get('focus'),
                         'claim_focus': result.get('claim_focus'), 'pdf_focus': result.get('pdf_focus'),
                         'evidence': result.get('evidence'),
                         'pasajes': len(result.get('pdf_passages') or []), 'afirmaciones': len(result.get('hits') or []),
                         'palabras_faltantes': len(result.get('missing_words') or []), 'fuente_de_la_etiqueta': row['fuente']})
    return measured


def summarize(measured):
    """Accuracy, the trust number, the confusion matrix and the coverage spread per expected label."""
    total = len(measured)
    exact = sum(r['esperado'] == r['observado'] for r in measured)
    absent = [r for r in measured if r['esperado'] == 'absent']
    promised = [r['id'] for r in absent if r['observado'] == 'covered']
    matrix = {e: {o: sum(r['esperado'] == e and r['observado'] == o for r in measured) for o in LABELS} for e in LABELS}
    spread = {}
    for label in LABELS:
        values = [r['coverage'] for r in measured if r['esperado'] == label and r['coverage'] is not None]
        spread[label] = {'n': len(values), 'min': min(values), 'mediana': round(median(values), 2), 'max': max(values)} \
            if values else {'n': 0}
    times = [r['segundos'] for r in measured]
    return {'preguntas': total, 'acierto_exacto': round(exact / total, 2) if total else None,
            'ausentes': len(absent), 'ausentes_prometidas_como_cubiertas': promised,
            'ausentes_no_prometidas': round((len(absent) - len(promised)) / len(absent), 2) if absent else None,
            'veredictos_distintos': sorted({r['observado'] for r in measured}), 'matriz': matrix,
            'coverage_por_esperado': spread, 'barrido_de_foco': focus_sweep(measured),
            'foco_por_esperado': {label: sorted((r['id'], r.get('focus')) for r in measured if r['esperado'] == label)
                                  for label in LABELS},
            'segundos': {'min': min(times), 'mediana': round(median(times), 2), 'max': max(times)} if times else {}}


FLOORS = tuple(round(0.05 * n, 2) for n in range(0, 17))


def focus_sweep(measured, floors=FLOORS):
    """What would happen if `covered` also required one claim or passage to hold enough of the question.

    Coverage is a union and cannot separate the questions next to the corpus from the ones it answers
    (2026-12-12). This sweeps the floor over values already measured, without asking again: a `covered`
    whose focus falls below the floor becomes `thin`, which promises nothing.
    """
    report = []
    for floor in floors:
        moved = [r for r in measured if r['observado'] == 'covered' and (r.get('focus') or 0.0) < floor]
        ids = {r['id'] for r in moved}
        exact = sum((r['esperado'] == ('thin' if r['id'] in ids else r['observado'])) for r in measured)
        grave = [r['id'] for r in measured if r['esperado'] == 'absent' and r['observado'] == 'covered'
                 and r['id'] not in ids]
        rescued = sorted(r['id'] for r in moved if r['esperado'] != 'covered')
        broken = sorted(r['id'] for r in moved if r['esperado'] == 'covered')
        report.append({'piso': floor, 'acierto_exacto': round(exact / len(measured), 2) if measured else None,
                       'graves': grave, 'arregladas': rescued, 'rotas': broken})
    return report


def markdown(measured, summary, mission, project):
    head = f'# Puntaje de `ez recall` — misión {mission or "todas"}, proyecto `{project}`'
    lines = [head, '', f'Fecha: {datetime.now(timezone.utc).date().isoformat()}.', '',
             f'Preguntas: {summary["preguntas"]}. Acierto exacto: {summary["acierto_exacto"]}. '
             f'Ausentes no prometidas como cubiertas: {summary["ausentes_no_prometidas"]} '
             f'({summary["ausentes"] - len(summary["ausentes_prometidas_como_cubiertas"])} de {summary["ausentes"]}).', '']
    if len(summary['veredictos_distintos']) == 1:
        lines += [f'El veredicto observado fue siempre `{summary["veredictos_distintos"][0]}`: el campo no distingue nada.', '']
    lines += ['## Por pregunta', '', '| Id | Esperado | Observado | De | coverage | pdf_coverage | focus | Pasajes | Segundos |',
              '|---|---|---|---|---:|---:|---:|---:|---:|']
    for row in measured:
        mark = '' if row['esperado'] == row['observado'] else ' ✗'
        lines.append(f'| {row["id"]} | {row["esperado"]} | {row["observado"]}{mark} | {row["de"]} | {row["coverage"]} | '
                     f'{row["pdf_coverage"]} | {row["focus"]} | {row["pasajes"]} | {row["segundos"]} |')
    lines += ['', '## Matriz', '', '| Esperado | ' + ' | '.join(LABELS) + ' |', '|---|' + '---|' * len(LABELS)]
    lines += ['| ' + label + ' | ' + ' | '.join(str(summary['matriz'][label][o]) for o in LABELS) + ' |' for label in LABELS]
    lines += ['', '## Cobertura por etiqueta esperada', '', '| Esperado | n | mínimo | mediana | máximo |', '|---|---:|---:|---:|---:|']
    for label in LABELS:
        value = summary['coverage_por_esperado'][label]
        lines.append(f'| {label} | {value["n"]} | {value.get("min", "")} | {value.get("mediana", "")} | {value.get("max", "")} |')
    lines += ['', '## Foco: cuánto de la pregunta sostiene una sola afirmación o pasaje', '',
              '| Piso | Acierto | Graves | Arregladas por el piso | Cubiertas rotas |', '|---:|---:|---:|---|---|']
    for row in summary['barrido_de_foco']:
        lines.append(f'| {row["piso"]} | {row["acierto_exacto"]} | {len(row["graves"])} | '
                     f'{", ".join(row["arregladas"]) or "—"} | {", ".join(row["rotas"]) or "—"} |')
    seconds = summary['segundos']
    lines += ['', '## Tiempos', '', f'Mínimo {seconds.get("min")} s, mediana {seconds.get("mediana")} s, '
              f'máximo {seconds.get("max")} s.', '']
    return '\n'.join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--proyecto', required=True)
    parser.add_argument('--mision', choices=['M1', 'M2', 'M3'], help='Sin misión, todas las preguntas del banco.')
    parser.add_argument('--preguntas', type=Path, help='Otro banco de preguntas con las mismas columnas.')
    parser.add_argument('--runs-root', type=Path)
    parser.add_argument('--salida', type=Path, help='Archivo Markdown; el JSON va al mismo nombre con sufijo .json.')
    args = parser.parse_args(argv)
    from ez.vault import recall
    root = (args.runs_root or data_root()).expanduser().resolve()
    rows = questions(args.mision, args.preguntas)
    if not rows:
        print('El banco no tiene preguntas para esa misión.', file=sys.stderr)
        return 1
    measured = measure(rows, lambda question: recall(root, args.proyecto, question))
    summary = summarize(measured)
    text = markdown(measured, summary, args.mision, args.proyecto)
    if args.salida:
        args.salida.write_text(text, encoding='utf-8')
        args.salida.with_suffix(args.salida.suffix + '.json').write_text(
            json.dumps({'resumen': summary, 'preguntas': measured}, ensure_ascii=False, indent=2), encoding='utf-8')
    print(text)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
