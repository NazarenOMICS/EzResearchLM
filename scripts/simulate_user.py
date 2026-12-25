#!/usr/bin/env python3
"""Simulated end-to-end test: an agent playing a thesis student talks to an agent operating EZ.

Both sides are Claude Code sessions in print mode (`claude -p --output-format stream-json`), resumed
turn after turn. The operator runs in the EZ checkout and follows AGENTS.md as with a real
person; the student has no tools and only writes messages. The script relays every message,
and records per turn the text, wall time, tokens and cost reported by Claude Code.

Prerequisites on the machine that runs it: EZ installed (`~/.ezresearch/install.json`), the
NotebookLM login done, and Claude Code signed in. Both sessions spend the account's quota.

    python scripts/simulate_user.py --question "..." --out sim-runs/caso1 [--max-turns 30]

It writes `transcript.jsonl` (one line per turn) and `summary.json` in --out. Each operator turn
records the tools it called, with the shell command of each, and `summary.json` counts them per turn
and per `ez` command: a call resends the whole context, so the calls are where the cost goes. The
results of those calls are never recorded, because they carry the text of the claims. It never reads
cookies or credentials, and it does not judge citations: `summary.json` only counts what the
transcripts show (turns, time, tokens, calls, `[EZ:` markers, error lines). Citation checks remain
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
# A marker that names nothing is a false citation, and in the run of 2026-12-19 one went out elided as
# «[EZ:pdf-...]» and was caught by eye. These shapes are the ones EZ issues; anything else is malformed.
MARKER_KINDS = (('claim', re.compile(r'^[A-Za-z0-9_-]+/[A-Za-z0-9_-]+$')),
                ('pdf_page', re.compile(r'^pdf-[0-9a-f]{12}-p\d+$')),
                ('local_proposal', re.compile(r'^local-[0-9a-f]{24}$')),
                ('claim_same_run', re.compile(r'^[A-Za-z0-9_-]+$')))


def marker_kinds(text):
    """Every marker of a text by shape, and the malformed ones by their own id: counts, never passages."""
    kinds, malformed = {}, []
    for marker in sorted(set(MARKER.findall(text or ''))):
        for name in (m.strip() for m in marker[4:-1].split(',') if m.strip()):
            kind = next((label for label, shape in MARKER_KINDS if shape.match(name)), None)
            if name.startswith(('pdf-', 'local-')) and kind not in ('pdf_page', 'local_proposal'):
                kind = None  # a page or proposal marker that does not keep its shape names nothing
            kinds[kind or 'malformado'] = kinds.get(kind or 'malformado', 0) + 1
            if kind is None:
                malformed.append(name)
    return kinds, malformed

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


# PowerShell calls it as `& "C:\\...\\ez.exe" pdf`, and that is how the first measured run on Windows
# counted six `ez pdf` calls as unknown ones (2026-12-19): the launcher's path and suffix are part of the token.
EZ_CALL = re.compile(r'''(?:^|[\s"'(])(?:[^\s"']*[/\\])?ez(?:\.exe|\.cmd|\.bat)?["']?\s+([a-z][a-z-]*)''')
# Which `ez` the operator actually ran, with its path. A measured run of 2026-12-25 was lost because the
# operator read `~/.ezresearch/install.json`, as AGENTS.md tells it to, and ran the INSTALLED EZ instead of the
# clone under test: 6,75 USD and 11 turns that measure code from nine days earlier. Nothing in the summary said
# so, because the counter only kept the command's name. Now the launcher is kept, and a call to an `ez` outside
# the folder under test is reported apart, so a run that measures the wrong code says it on its own.
EZ_LAUNCHER = re.compile(r'''(?:^|[\s"'(])((?:[^\s"']*[/\\])?ez(?:\.exe|\.cmd|\.bat)?)["']?\s+[a-z]''')
COMMAND_KEPT = 300  # characters of a shell command; enough for an `ez` command with its flags


def read_stream(stdout):
    """The final result of a turn and the tools it called, from a `stream-json` transcript.

    Only the calls are kept, never their results: a result carries the text of claims, and this harness
    does not print that. The baseline could not say where the 31 calls of the delivery turn went, because
    only the final text of each turn was recorded (2026-12-08); a call resends the whole context, which is
    what the account pays for, so the calls are the measurement.
    """
    result, calls = None, []
    for line in stdout.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            event = json.loads(line)
        except ValueError:
            continue  # a line that is not an event (a warning, a progress line) is not the turn's result
        if not isinstance(event, dict):
            continue
        if event.get('type') == 'result':
            result = event
        elif event.get('type') == 'assistant':
            for block in (event.get('message') or {}).get('content') or []:
                if isinstance(block, dict) and block.get('type') == 'tool_use':
                    call = {'tool': block.get('name')}
                    command = (block.get('input') or {}).get('command') if isinstance(block.get('input'), dict) else None
                    if isinstance(command, str):
                        call['command'] = command[:COMMAND_KEPT]
                    calls.append(call)
    return result, calls


def claude_turn(binary, message, *, cwd, session, extra, timeout):
    command = [binary, '-p', '--output-format', 'stream-json', '--verbose', *extra]
    if session:
        command += ['--resume', session]
    started = time.monotonic()
    try:
        done = subprocess.run(command, input=message, cwd=str(cwd), capture_output=True, encoding='utf-8',
                              errors='replace', timeout=timeout)
    except subprocess.TimeoutExpired:
        return {'error': 'timeout', 'seconds': round(time.monotonic() - started, 1)}
    seconds = round(time.monotonic() - started, 1)
    data, calls = read_stream(done.stdout)
    if data is None:
        return {'error': 'not_json', 'exit': done.returncode, 'stderr': done.stderr[-2000:], 'seconds': seconds}
    usage = data.get('usage') or {}
    return {'text': data.get('result') or '', 'session': data.get('session_id'), 'seconds': seconds,
            'is_error': bool(data.get('is_error')), 'cost_usd': data.get('total_cost_usd'),
            'tool_turns': data.get('num_turns'), 'calls': calls,
            'tokens': {key: usage.get(key, 0) for key in ('input_tokens', 'cache_creation_input_tokens',
                                                         'cache_read_input_tokens', 'output_tokens')}}


def resolve_markers(runs_root, project, texts):
    """Whether each marker the operator wrote names something that exists, and whose evidence still checks out.

    A well formed marker can still name no claim, and that is a false citation with the look of a citation.
    The claims come from the same verified path recall uses, which drops a claim whose PDFs no longer check,
    and the page markers from the project's own PDFs. Counts and identifiers only, never a passage.
    """
    from ez.vault import pdf_chunks, records
    from ez.library import project_sources
    claims = {row['key'] for row in records(runs_root, project)}
    claims |= {row['claim_id'] for row in records(runs_root, project)}
    pages = {chunk['marker'][4:-1] for chunk in pdf_chunks(runs_root, project, project_sources(runs_root, project))}
    names, missing = set(), []
    for text in texts:
        for marker in sorted(set(MARKER.findall(text or ''))):
            names |= {m.strip() for m in marker[4:-1].split(',') if m.strip()}
    for name in sorted(names):
        if name not in claims and name not in pages and not name.startswith('local-'):
            missing.append(name)
    return {'comprobados': len(names), 'sin_respaldo': missing,
            'nota': 'local-… no se comprueba aquí: vive en el registro de propuestas del proyecto.'}


def summarize(rows, reason, under_test=None):
    summary = {'ended': reason, 'turns': len(rows), 'seconds': {}, 'cost_usd': {}, 'tokens': {},
               'ez_markers': 0, 'marcadores': {'por_forma': {}, 'malformados': []}, 'errors': [],
               'calls': {'total': 0, 'por_comando_ez': {}, 'por_turno': [], 'lanzadores': {}, 'ez_ajeno': []}}
    for row in rows:
        side = row['side']
        if side == 'operator':
            calls = row.get('calls') or []
            summary['calls']['total'] += len(calls)
            commands = {}
            for call in calls:
                match = EZ_CALL.search(call.get('command') or '')
                name = ('ez ' + match.group(1)) if match else (call.get('tool') or 'desconocida')
                commands[name] = commands.get(name, 0) + 1
                summary['calls']['por_comando_ez'][name] = summary['calls']['por_comando_ez'].get(name, 0) + 1
                launcher = EZ_LAUNCHER.search(call.get('command') or '')
                if launcher:
                    used = launcher.group(1)
                    summary['calls']['lanzadores'][used] = summary['calls']['lanzadores'].get(used, 0) + 1
                    if under_test and not str(Path(used)).lower().startswith(str(under_test).lower()):
                        summary['calls']['ez_ajeno'].append({'turno': row['turn'], 'lanzador': used,
                                                             'comando': name})
            summary['calls']['por_turno'].append({'turno': row['turn'], 'llamadas': len(calls),
                                                  'segundos': row.get('seconds'), 'cost_usd': row.get('cost_usd'),
                                                  'comandos': commands})
        summary['seconds'][side] = round(summary['seconds'].get(side, 0) + row.get('seconds', 0), 1)
        summary['cost_usd'][side] = round(summary['cost_usd'].get(side, 0) + (row.get('cost_usd') or 0), 4)
        tokens = summary['tokens'].setdefault(side, {})
        for key, value in (row.get('tokens') or {}).items():
            tokens[key] = tokens.get(key, 0) + (value or 0)
        if side == 'operator':
            summary['ez_markers'] += len(set(MARKER.findall(row.get('text', ''))))
            kinds, malformed = marker_kinds(row.get('text', ''))
            for kind, count in kinds.items():
                summary['marcadores']['por_forma'][kind] = summary['marcadores']['por_forma'].get(kind, 0) + count
            summary['marcadores']['malformados'] += [{'turno': row['turn'], 'marcador': name} for name in malformed]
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
    summary = summarize(rows, reason, under_test=Path(args.ez_dir).resolve())
    summary.update(question=args.question, sessions=sessions)
    if getattr(args, 'project', None):
        try:
            from ez.paths import data_root
            summary['marcadores']['respaldo'] = resolve_markers(
                getattr(args, 'runs_root', None) or data_root(), args.project, [row['text'] for row in rows if row['side'] == 'operator'])
        except Exception as exc:  # the measurement must never lose a transcript that already cost money
            summary['marcadores']['respaldo'] = {'error': f'{type(exc).__name__}: {exc}'}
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
    parser.add_argument('--project', help='Proyecto de EZ, para comprobar que cada marcador nombre algo que existe.')
    parser.add_argument('--runs-root', type=Path, help='Raíz de corridas, si no es la de la instalación.')
    parser.add_argument('--model', help='Model of the student.')
    parser.add_argument('--operator-model', help='Model of the operator.')
    parser.add_argument('--claude-bin', help='Claude Code executable (default: claude on PATH).')
    args = parser.parse_args(argv)
    summary = simulate(args)
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0 if summary['ended'] == 'student_finished' else 1


if __name__ == '__main__':
    sys.exit(main())
