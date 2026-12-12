#!/usr/bin/env python3
"""¿Lo que el operador le dijo a la persona coincide con los archivos de la corrida?

    python scripts/check_report.py --run <carpeta de la corrida> --transcript <transcript.jsonl> [--json]

Lee `answer.json` (y `direct/answer.json` si existe) y el transcripto que escribe
`scripts/simulate_user.py`, y busca las discrepancias que una corrida real mostró el
2026-12-08: afirmaciones retenidas presentadas como confirmadas, la mayoría de la entrega sin
auditar y sin decirlo, un recuento de fuentes que no era el de los archivos, y marcadores
citados que no existen en la corrida.

Solo lee. No contiene textos de afirmaciones ni pasajes: informa identificadores, marcadores y
conteos, así que su salida puede commitearse. Las coincidencias por frase son aproximaciones:
un hallazgo señala qué revisar, no una sentencia.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import sys
import unicodedata

MARKER = re.compile(r'\[EZ:\s*([^\]]+)\]')
SOURCES_SAID = re.compile(r'(\d{1,4})\s+(?:fuentes|pdfs|art[ií]culos)\s+cargad', re.I)
ALL_SUPPORTED = re.compile(r'(?:ninguna|nada)[^.]{0,80}(?:sin respaldo|no respaldad|qued[oó] fuera)'
                           r'|todas[^.]{0,60}(?:respaldad|verificad)', re.I)


def fold(text):
    return ''.join(c for c in unicodedata.normalize('NFKD', text) if not unicodedata.combining(c))


def operator_text(transcript):
    """Everything the operator said to the person, as one string, from the harness transcript."""
    said = []
    for line in Path(transcript).read_text(encoding='utf-8').splitlines():
        if not line.strip():
            continue
        row = json.loads(line)
        if row.get('side') == 'operator' and row.get('text'):
            said.append(row['text'])
    return '\n'.join(said)


def run_facts(folder):
    """Claims, withheld claims, markers and loaded sources, as the run recorded them."""
    folder = Path(folder)

    def load(name):
        path = folder / name
        return json.loads(path.read_text(encoding='utf-8')) if path.is_file() else {}

    answer, direct = load('answer.json'), load(Path('direct') / 'answer.json')
    sources = load('sources.json') or []
    claims = answer.get('claims', [])
    withheld = answer.get('withheld_claims', [])
    markers = {c.get('marker') for c in claims if c.get('marker')} | {c.get('marker') for c in direct.get('claims', []) if c.get('marker')}
    loaded = [s for s in sources if s.get('notebook_status') == 'ready'] if isinstance(sources, list) else []
    return {'claims': len(claims), 'withheld': withheld, 'markers': {m for m in markers if m},
            'direct_claims': len(direct.get('claims', [])) or len(claims),
            'verified': answer.get('audit_kind') == 'mechanical_traceability_and_notebooklm_support',
            'sources_ready': len(loaded)}


def findings(facts, said):
    """One finding per discrepancy, each naming what to compare in the files."""
    found = []
    folded = fold(said)
    cited = {fold(m.group(0)) for m in MARKER.finditer(said)}
    for claim in facts['withheld']:
        marker = claim.get('marker') or ''
        if marker and fold(marker) not in cited:
            found.append({'kind': 'retenida_no_informada', 'claim': claim.get('id'), 'marker': marker,
                          'reason': claim.get('reason'),
                          'detail': 'La afirmación quedó retenida y su marcador no aparece en lo que el operador dijo.'})
    if facts['withheld'] and ALL_SUPPORTED.search(folded):
        found.append({'kind': 'respaldo_total_afirmado', 'withheld': len(facts['withheld']),
                      'detail': 'El operador dijo que ninguna quedó sin respaldo y la corrida retuvo afirmaciones.'})
    unchecked = facts['direct_claims'] - (facts['claims'] + len(facts['withheld'])) if facts['verified'] else 0
    if unchecked > 0 and not re.search(r'no se verific|sin verificar|no auditad', folded, re.I):
        found.append({'kind': 'sin_auditar_no_informadas', 'not_audited': unchecked,
                      'detail': 'Quedaron afirmaciones de la entrega sin verificar y el operador no lo dijo.'})
    for number in {int(m.group(1)) for m in SOURCES_SAID.finditer(said)}:
        if facts['sources_ready'] and number != facts['sources_ready']:
            found.append({'kind': 'recuento_de_fuentes', 'said': number, 'in_files': facts['sources_ready'],
                          'detail': 'El número de fuentes cargadas que dijo el operador no es el de sources.json.'})
    unknown = sorted(m for m in cited if m not in {fold(x) for x in facts['markers']}) if facts['markers'] else []
    if unknown:
        found.append({'kind': 'marcadores_inexistentes', 'markers': unknown[:10],
                      'detail': 'Marcadores citados que no existen en la corrida; pueden ser de otra corrida.'})
    return found


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--run', required=True, help='Carpeta de la corrida de EZ.')
    parser.add_argument('--transcript', required=True, help='transcript.jsonl de scripts/simulate_user.py.')
    parser.add_argument('--json', action='store_true')
    args = parser.parse_args(argv)
    facts = run_facts(args.run)
    found = findings(facts, operator_text(args.transcript))
    report = {'run': str(args.run), 'hallazgos': found,
              'corrida': {k: v for k, v in facts.items() if k not in ('withheld', 'markers')},
              'retenidas': len(facts['withheld'])}
    if args.json:
        print(json.dumps(report, ensure_ascii=False, separators=(',', ':')))
    else:
        print(f'Corrida {args.run}: {facts["claims"]} afirmaciones entregadas, {len(facts["withheld"])} retenidas, '
              f'{facts["sources_ready"]} fuentes cargadas.')
        for item in found:
            print('- ' + item['kind'] + ': ' + item['detail'])
        print('Sin discrepancias.' if not found else f'{len(found)} discrepancias.')
    return 1 if found else 0


if __name__ == '__main__':
    sys.exit(main())
