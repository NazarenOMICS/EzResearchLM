"""Where a run's wall time goes around NotebookLM, read from the journal of a finished run.

Naza's complaint, in his words (2026-12-24): the query's speed is fine, what hurts is «la velocidad y los
tokens que se gasta al trabajar con NotebookLM». This splits a run's wall time into the part spent waiting for
NotebookLM, the part spent in EZ's other external calls, and the part left over, which is EZ's own work plus
the host agent's turns between one `ez continue` and the next.

Each `external_result` carries `seconds` since 2026-12-24, and `started_at` since 2026-12-25. An older journal
has neither, and then the time of a call is taken as the gap since the previous event, which also holds whatever
EZ did in between: the answer says so, per run, instead of pretending the two are the same measurement.

Two calls can run at the same time (questions and uploads go in groups of two), and then adding their durations
counts the same seconds twice: an 836 s run read as more time inside the calls than it had, and the time outside
them came out negative (2026-12-25). So what is reported is the time the run spent WITH some call in flight, the
union of their intervals, and `by_operation` keeps the plain sum per operation, which answers another question:
how long that operation cost in all. `overlapped_seconds` says how much the group saved by overlapping.

Tokens are not here. They are not EZ's to count: what the account pays for is the context the host agent
resends on every call, which only the harness's own log (`scripts/simulate_user.py`) records. This answers
with the number of calls, by operation, so the two can be read side by side.

    python3 scripts/profile_notebook.py <run folder> [...] [--json]
"""
from __future__ import annotations

from datetime import timedelta
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'packages'))

from ez.state import Store  # noqa: E402


def moment(text):
    from datetime import datetime
    return datetime.fromisoformat(text.replace('Z', '+00:00'))


def union(spans):
    """Seconds with at least one call in flight: overlapping calls are not counted twice."""
    total, end = 0.0, None
    for start, finish in sorted(spans):
        if end is None or start > end:
            total += (finish - start).total_seconds()
            end = finish
        elif finish > end:
            total += (finish - end).total_seconds()
            end = finish
    return max(total, 0.0)


def profile(folder):
    """One run: its wall time, what NotebookLM took of it, and the calls that took it."""
    store = Store(Path(folder))
    events = store.events()
    if not events:
        return {'run': str(folder), 'problem': 'journal vacío'}
    first, last = moment(events[0]['at']), moment(events[-1]['at'])
    operations, measured, estimated = {}, 0.0, 0.0
    spans, notebook_spans = [], []
    previous = first
    for event in events:
        at = moment(event['at'])
        if event['kind'] == 'external_result':
            payload = event['payload']
            # `action` tells `source add` from `source list`; an older journal only wrote «source».
            what = payload.get('action') or payload.get('command') or ''
            name = f"{Path(payload.get('operation') or '?').stem} {what}".strip()
            held = payload.get('seconds')
            if held is None:
                held, which = max((at - previous).total_seconds(), 0.0), 'estimated'
            else:
                which = 'measured'
            row = operations.setdefault(name, {'calls': 0, 'seconds': 0.0, 'failed': 0, 'timing': which})
            row['calls'] += 1
            row['seconds'] = round(row['seconds'] + held, 3)
            row['failed'] += 1 if payload.get('exit_code') else 0
            if row['timing'] != which:
                row['timing'] = 'mixed'
            if which == 'measured':
                measured += held
            else:
                estimated += held
            # When the call said when it started, its interval is known. An older journal with `seconds` but no
            # start is taken as ending with its event, which for a parallel group puts them all at the end; one
            # with neither spans the gap since the previous event.
            if payload.get('started_at'):
                start = moment(payload['started_at'])
                span = (start, start + timedelta(seconds=held))
            elif which == 'measured':
                span = (at - timedelta(seconds=held), at)
            else:
                span = (previous, at)
            spans.append(span)
            if name.startswith('notebooklm'):
                notebook_spans.append(span)
        previous = at
    notebook = {name: row for name, row in operations.items() if name.startswith('notebooklm')}
    wall = round((last - first).total_seconds(), 1)
    added = round(measured + estimated, 1)
    in_calls = round(union(spans), 1)
    waiting = round(union(notebook_spans), 1)
    return {'run': str(folder), 'run_id': (store.state() or {}).get('run_id'), 'events': len(events),
            'wall_seconds': wall,
            'notebooklm': {'calls': sum(row['calls'] for row in notebook.values()),
                           'seconds': waiting, 'added_seconds': round(sum(row['seconds'] for row in notebook.values()), 1),
                           'failed': sum(row['failed'] for row in notebook.values())},
            'other_calls_seconds': round(in_calls - waiting, 1),
            'outside_calls_seconds': round(max(wall - in_calls, 0.0), 1),
            'overlapped_seconds': round(added - in_calls, 1),
            'timing': 'measured' if not estimated else ('estimated' if not measured else 'mixed'),
            'by_operation': dict(sorted(operations.items(), key=lambda item: -item[1]['seconds']))}


def main(argv):
    folders = [a for a in argv if not a.startswith('--')]
    if not folders:
        print(__doc__)
        return 2
    rows = [profile(folder) for folder in folders]
    if '--json' in argv:
        print(json.dumps({'runs': rows}, ensure_ascii=False, indent=2))
        return 0
    for row in rows:
        if row.get('problem'):
            print(f"{row['run']}: {row['problem']}")
            continue
        print(f"{row['run_id'] or row['run']}  reloj {row['wall_seconds']} s  "
              f"NotebookLM {row['notebooklm']['seconds']} s en {row['notebooklm']['calls']} llamadas  "
              f"otras llamadas {row['other_calls_seconds']} s  fuera de las llamadas "
              f"{row['outside_calls_seconds']} s  ahorrado por simultaneidad {row['overlapped_seconds']} s  "
              f"({row['timing']})")
        for name, op in row['by_operation'].items():
            print(f"    {name}: {op['calls']} llamadas, {op['seconds']} s, {op['failed']} fallidas ({op['timing']})")
    return 0


if __name__ == '__main__':
    raise SystemExit(main(sys.argv[1:]))
