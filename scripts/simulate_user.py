#!/usr/bin/env python3
"""Simulated end-to-end test: an agent playing a thesis student talks to an agent operating EZ.

Both sides are Claude Code sessions in print mode (`claude -p --output-format json`), resumed
turn after turn. The operator runs in the EZ checkout and follows AGENTS.md as with a real
person; the student has no tools and only writes messages. The script relays every message,
and records per turn the text, wall time, tokens and cost reported by Claude Code.

Prerequisites on the machine that runs it: EZ installed (`~/.ezresearch/install.json`), the
NotebookLM login done, and Claude Code signed in. Both sessions spend the account's quota.

    python scripts/simulate_user.py --question "..." --out sim-runs/caso1 [--max-turns 30]

It writes `transcript.jsonl` (one line per turn) and `summary.json` in --out. It never reads
cookies or credentials, and it does not judge citations: `summary.json` only counts what the
transcripts show (turns, time, tokens, `[EZ:` markers, error lines). Citation checks remain
EZ's own (`ez continue <run> --verify`), which the student asks for before ending.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
END = '[FIN]'
MARKER = re.compile(r'\[EZ:[^\]]+\]')

STUDENT_PROMPT = """Sos {persona}. Estás probando EZ, un asistente que busca papers sobre tu pregunta,
los carga en tu NotebookLM y te entrega lo que dicen con cita, pasaje y página. Le escribís a EZ
como lo haría una persona real en un chat: mensajes cortos, en español, sin comandos ni JSON.

Tu pregunta de investigación es: {question}

Reglas:
1. No sabés programar ni conocés los comandos de EZ. Si EZ te pide correr algo o abrir una
   terminal, decí que no sabés y pedile que lo haga él.
2. Respondé lo que EZ te pregunte. Si te muestra un plan con estimación, aprobalo con un "sí"
   salvo que no tenga que ver con tu pregunta; en ese caso corregilo una vez.
3. Si EZ te pide un PDF que no se pudo descargar, decí que no lo tenés y que siga sin él.
4. Si EZ te pide iniciar sesión o hacer algo en el navegador, decí que ya lo hiciste antes y
   pedile que lo compruebe. Si insiste dos veces, escribí {end} y explicá el bloqueo.
5. Cuando recibas los hallazgos, hacé una o dos preguntas de seguimiento sobre ellos y pedí
   que se verifiquen las afirmaciones antes de que escribas.
6. Nunca inventes papers, autores ni datos. Si algo te parece raro, preguntalo.
7. Terminá escribiendo {end} al final de tu mensaje cuando: quedaste conforme con la entrega
   verificada, EZ quedó trabado dos turnos seguidos sin avanzar, o EZ te pide algo que una
   persona real no podría dar. Explicá en una línea por qué terminás.

Respondé solo con el texto de tu próximo mensaje a EZ."""

OPERATOR_NOTE = ("En esta sesión no hay herramienta de preguntas: cuando tengas que preguntarle algo "
                 "a la persona u ofrecerle opciones, escribilo en tu respuesta y terminá el turno. "
                 "La persona lee tu respuesta y contesta en el próximo turno.")


def claude_turn(binary, message, *, cwd, session, extra, timeout):
    command = [binary, '-p', '--output-format', 'json', *extra]
    if session:
        command += ['--resume', session]
    started = time.monotonic()
    try:
        done = subprocess.run(command, input=message, cwd=str(cwd), capture_output=True, encoding='utf-8',
                              errors='replace', timeout=timeout)
    except subprocess.TimeoutExpired:
        return {'error': 'timeout', 'seconds': round(time.monotonic() - started, 1)}
    seconds = round(time.monotonic() - started, 1)
    try:
        data = json.loads(done.stdout)
    except ValueError:
        return {'error': 'not_json', 'exit': done.returncode, 'stderr': done.stderr[-2000:], 'seconds': seconds}
    usage = data.get('usage') or {}
    return {'text': data.get('result') or '', 'session': data.get('session_id'), 'seconds': seconds,
            'is_error': bool(data.get('is_error')), 'cost_usd': data.get('total_cost_usd'),
            'tool_turns': data.get('num_turns'),
            'tokens': {key: usage.get(key, 0) for key in ('input_tokens', 'cache_creation_input_tokens',
                                                         'cache_read_input_tokens', 'output_tokens')}}


def summarize(rows, reason):
    summary = {'ended': reason, 'turns': len(rows), 'seconds': {}, 'cost_usd': {}, 'tokens': {},
               'ez_markers': 0, 'errors': []}
    for row in rows:
        side = row['side']
        summary['seconds'][side] = round(summary['seconds'].get(side, 0) + row.get('seconds', 0), 1)
        summary['cost_usd'][side] = round(summary['cost_usd'].get(side, 0) + (row.get('cost_usd') or 0), 4)
        tokens = summary['tokens'].setdefault(side, {})
        for key, value in (row.get('tokens') or {}).items():
            tokens[key] = tokens.get(key, 0) + (value or 0)
        if side == 'operator':
            summary['ez_markers'] += len(set(MARKER.findall(row.get('text', ''))))
        if row.get('error') or row.get('is_error'):
            summary['errors'].append({'turn': row['turn'], 'side': side, 'error': row.get('error') or 'is_error'})
    return summary


def simulate(args, turn=claude_turn):
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    binary = args.claude_bin or shutil.which('claude') or 'claude'
    student_extra = ['--tools', '', '--system-prompt',
                     STUDENT_PROMPT.format(persona=args.persona, question=args.question, end=END)]
    operator_extra = ['--permission-mode', args.permission_mode, '--append-system-prompt', OPERATOR_NOTE,
                      '--disallowedTools', 'AskUserQuestion']
    if args.allowed_tools:
        operator_extra += ['--allowedTools', args.allowed_tools]
    if args.model:
        student_extra += ['--model', args.model]
    if args.operator_model:
        operator_extra += ['--model', args.operator_model]
    sessions = {'student': None, 'operator': None}
    rows, reason = [], 'max_turns'
    message = 'Empezá la conversación con EZ: presentá tu pregunta como lo harías la primera vez.'
    side = 'student'
    with (out / 'transcript.jsonl').open('w', encoding='utf-8') as log:
        for number in range(1, 2 * args.max_turns + 1):
            cwd = out if side == 'student' else Path(args.ez_dir)
            extra = student_extra if side == 'student' else operator_extra
            timeout = 300 if side == 'student' else args.operator_timeout
            result = turn(binary, message, cwd=cwd, session=sessions[side], extra=extra, timeout=timeout)
            row = {'turn': number, 'side': side, 'at': datetime.now(timezone.utc).isoformat(), **result}
            rows.append(row)
            log.write(json.dumps(row, ensure_ascii=False) + '\n')
            log.flush()
            print(f"[{number}] {side}: {row.get('seconds')} s {row.get('error') or ''}".rstrip(), flush=True)
            if result.get('error') or result.get('is_error'):
                reason = f'{side}_{result.get("error") or "is_error"}'
                break
            sessions[side] = result.get('session') or sessions[side]
            if side == 'student' and END in result['text']:
                reason = 'student_finished'
                break
            message = result['text']
            side = 'operator' if side == 'student' else 'student'
    summary = summarize(rows, reason)
    summary.update(question=args.question, sessions=sessions)
    (out / 'summary.json').write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding='utf-8')
    return summary


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--question', required=True, help='The research question the student brings.')
    parser.add_argument('--out', required=True, help='Folder for transcript.jsonl and summary.json (outside the repo).')
    parser.add_argument('--persona', default='una doctoranda en biología que arma su primera base bibliográfica')
    parser.add_argument('--ez-dir', default=str(ROOT), help='Folder the operator runs in (holds AGENTS.md).')
    parser.add_argument('--max-turns', type=int, default=30, help='Messages per side.')
    parser.add_argument('--operator-timeout', type=int, default=5400, help='Seconds for one operator turn.')
    parser.add_argument('--permission-mode', default='dontAsk')
    parser.add_argument('--allowed-tools', default='Bash,Read,Grep,Glob',
                        help='Tools the operator may use without asking (with --permission-mode dontAsk).')
    parser.add_argument('--model', help='Model of the student.')
    parser.add_argument('--operator-model', help='Model of the operator.')
    parser.add_argument('--claude-bin', help='Claude Code executable (default: claude on PATH).')
    args = parser.parse_args(argv)
    summary = simulate(args)
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0 if summary['ended'] == 'student_finished' else 1


if __name__ == '__main__':
    sys.exit(main())
