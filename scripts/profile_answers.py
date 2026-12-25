"""Pesa cada respuesta JSON que EZ le entrega al agente, para ver dónde se va el contexto.

    python scripts/profile_answers.py --run <corrida> [--project <proyecto>] [--salida pesos.md]

El costo de una corrida no está en lo que EZ imprime una vez, sino en que cada comprobación
reenvía el contexto entero del agente: en la línea base del 2026-12-08 el operador leyó 21,8
millones de tokens de caché y el turno de entrega, solo él, 15,5 millones en 31 llamadas. Así
que lo que importa de cada respuesta es cuánto le suma al contexto que después se reenvía.

Mide la respuesta compacta (la que recibe el agente) y la completa (`--full`), y desglosa la
compacta por clave de primer nivel. No imprime textos de afirmaciones ni pasajes: solo tamaños.
"""
import argparse
from contextlib import redirect_stdout
import importlib.util
from io import StringIO
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if importlib.util.find_spec('ez') is None:
    sys.path[:0] = [str(ROOT / 'packages'), str(ROOT / 'packages' / 'paper_search')]


def answer(argv):
    """What the agent would receive for that command, as text and as data."""
    from ez import cli
    out = StringIO()
    with redirect_stdout(out):
        try:
            code = cli.main(argv)
        except SystemExit as exc:  # argparse and ContractError both leave by this door
            code = exc.code
    text = out.getvalue()
    try:
        return code, text, json.loads(text)
    except ValueError:
        return code, text, None


def weigh(label, argv):
    code, text, value = answer(argv)
    keys = {}
    if isinstance(value, dict):
        keys = {k: len(json.dumps(v, ensure_ascii=False, separators=(',', ':'))) for k, v in value.items()}
    return {'respuesta': label, 'comando': ' '.join(argv), 'codigo': code, 'bytes': len(text.encode('utf-8')),
            'claves': dict(sorted(keys.items(), key=lambda item: -item[1])[:8])}


def profile(run, project, question):
    run = str(run)
    rows = [weigh('status', ['--json', 'status', run]),
            weigh('status --answer', ['--json', 'status', run, '--answer']),
            weigh('status --answer --full', ['--json', '--full', 'status', run, '--answer']),
            weigh('draft', ['--json', 'draft', run])]
    if project:
        rows.append(weigh('recall', ['--json', 'recall', question, '--project', project]))
        rows.append(weigh('projects', ['--json', 'projects']))
    return rows


def markdown(rows):
    lines = ['# Peso de las respuestas de EZ', '',
             'Cada comprobación reenvía el contexto entero del agente, así que estos bytes se pagan '
             'una vez por llamada posterior, no una sola vez.', '',
             '| Respuesta | Bytes | Claves más pesadas |', '|---|---:|---|']
    for row in sorted(rows, key=lambda r: -r['bytes']):
        heavy = ', '.join(f'{k} {v}' for k, v in list(row['claves'].items())[:4]) or '—'
        lines.append(f'| `{row["respuesta"]}` | {row["bytes"]} | {heavy} |')
    return '\n'.join(lines + [''])


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--run', required=True, help='Identificador o ruta de una corrida ya entregada.')
    parser.add_argument('--project', help='Para pesar además recall y projects.')
    parser.add_argument('--pregunta', default='¿Qué concentraciones del fármaco se usaron?')
    parser.add_argument('--salida', type=Path)
    args = parser.parse_args(argv)
    rows = profile(args.run, args.project, args.pregunta)
    text = markdown(rows)
    if args.salida:
        args.salida.write_text(text, encoding='utf-8')
        args.salida.with_suffix(args.salida.suffix + '.json').write_text(
            json.dumps(rows, ensure_ascii=False, indent=2), encoding='utf-8')
    print(text)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
