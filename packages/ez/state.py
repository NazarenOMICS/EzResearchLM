"""Atomic projections, OS locks and a hash-chained authoritative event journal."""
from collections import OrderedDict
from contextlib import contextmanager
from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path
import tempfile

from .contracts import digest, now, ContractError


def read_json(path):
    return json.loads(Path(path).read_text(encoding='utf-8-sig'))


def link_or_copy(source, destination):
    """Put a PDF that already sits in another run into this one without a second copy on disk.

    A hard link shares the bytes; readers must check them against the recorded hash before
    serving evidence or accepting a text cache. Historical size measurements live in docs/evaluation. Files the person
    keeps elsewhere are copied, never linked: editing them must not change the evidence of a run.
    """
    import shutil
    try:
        os.link(source, destination)
    except OSError:
        shutil.copyfile(source, destination)


def atomic_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix='.' + path.name, dir=path.parent)
    try:
        with os.fdopen(fd, 'w', encoding='utf-8', newline='\n') as stream:
            json.dump(value, stream, ensure_ascii=False, indent=2, allow_nan=False)
            stream.write('\n')
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


BUSY_MESSAGE = ('Otra ejecución de EZ está trabajando en esta corrida ahora mismo; no es un bloqueo roto, se libera sola '
                'cuando termina. Espera con ez wait <corrida> --seconds 570 y no la relances.')


@contextmanager
def lock(directory):
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    with (directory / '.ez.lock').open('a+b') as handle:
        handle.seek(0, 2)
        if not handle.tell():
            handle.write(b'0')
            handle.flush()
        handle.seek(0)
        try:
            if os.name == 'nt':
                import msvcrt
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            # «ya tiene un escritor activo» read as a broken lock to an agent, which then worked around EZ (2026-10-12).
            # The lock belongs to a live process: the system releases it the moment that process ends.
            raise ContractError(BUSY_MESSAGE) from exc
        try:
            yield
        finally:
            handle.seek(0)
            if os.name == 'nt':
                msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(handle, fcntl.LOCK_UN)


SNAPSHOT = 'state-snapshot.json'  # The state beside the journal, with the bytes it was verified from.

# Verified journals of this process: path -> (bytes verified, their sha256, events). A few, as one can weigh 95 MB.
# Documents stored as the entries that changed, by the key that names an entry. Everything else goes whole.
DELTA_KEYS = {'sources.json': 'source_id'}

_JOURNALS = OrderedDict()
JOURNALS_KEPT = 4

# States verified in this process: journal path -> (its size and mtime, the state). Every `recall` verified each
# journal twice, once to list the runs and once to read the delivery, and with 223 MB of journals that was about
# 0,4 s of a 4,0 s query (Naza-PC, 2026-12-24). The key is the one the history cache already trusts, and a
# journal that changes changes its size or its time: the hash is still computed whenever either does, so a
# replaced or altered journal is caught as before. The snapshot's own size and time are part of the key, so a
# snapshot that was replaced, or one still to be stamped with its first event, is read again.
_STATES = OrderedDict()
# One state is a few kilobytes, and a query reads every run of the project twice: with 32 kept and 35 runs read
# in the same order each time, the oldest was dropped just before it was needed again and all 35 were verified
# twice anyway (probed on 35 runs, 2026-12-24). The bound is for memory, not for correctness, so it is set well
# past the runs a project can hold.
STATES_KEPT = 512


def file_stamp(path):
    try:
        info = path.stat()
        return info.st_size, info.st_mtime_ns
    except OSError:
        return None


class Store:
    def __init__(self, root):
        self.root = Path(root)
        self.journal = self.root / 'events.jsonl'
        self.stamped = False  # whether the snapshot read last carries the hash of the journal's first event

    def events(self):
        """Every committed event, its hash chain verified.

        Each commit read and re-verified the whole journal, which grew to 95 MB in one live run (2026-10-12): the cost of a
        run grew with the square of its length. Verified events are kept per process together with the hash of the bytes
        they came from; when the journal only grew, just the new lines are parsed and verified.
        """
        if not self.journal.exists():
            return []
        raw = self.journal.read_bytes()
        key = str(self.journal.resolve())
        cached = _JOURNALS.get(key)
        result, start = [], 0
        if cached and len(raw) >= cached[0] and sha256(raw[:cached[0]]).digest() == cached[1]:
            result, start = list(cached[2]), cached[0]
        end = start
        lines = raw[start:].splitlines(keepends=True)
        for i, line in enumerate(lines):
            if not line.endswith(b'\n'):
                if i == len(lines) - 1:
                    break  # interrupted append; never treat it as a committed event
                raise ContractError('Journal incompleto.')
            event = json.loads(line)
            if not isinstance(event, dict) or event.get('schema_version') != '2.0':
                raise ContractError('La versión del journal no es compatible; no se modifica.')
            event_hash = event.get('event_hash')
            body = {k: v for k, v in event.items() if k != 'event_hash'}
            if event_hash != digest(body) or event.get('seq') != len(result) + 1 or event.get('previous_hash') != (result[-1]['event_hash'] if result else None):
                raise ContractError('La integridad del journal no se puede verificar.')
            result.append(event)
            end += len(line)
        _JOURNALS[key] = (end, sha256(raw[:end]).digest(), result)
        _JOURNALS.move_to_end(key)
        while len(_JOURNALS) > JOURNALS_KEPT:
            _JOURNALS.popitem(last=False)
        return list(result)

    def append(self, kind, payload):
        """Caller must hold lock(root) for the entire operation."""
        events = self.events()
        event = {'schema_version': '2.0', 'seq': len(events) + 1, 'at': now(), 'kind': kind,
                 'payload': payload, 'previous_hash': events[-1]['event_hash'] if events else None}
        event['event_hash'] = digest(event)
        self.root.mkdir(parents=True, exist_ok=True)
        if self.journal.exists():
            data = self.journal.read_bytes()
            if data and not data.endswith(b'\n'):
                offset = data.rfind(b'\n') + 1
                # Preserve the incomplete tail for diagnosis before repairing it.
                tail = data[offset:]
                tail_path = self.root / ('interrupted-' + sha256(tail).hexdigest() + '.bin')
                if not tail_path.exists():
                    tail_path.write_bytes(tail)
                with self.journal.open('r+b') as stream:
                    stream.truncate(offset)
        with self.journal.open('ab') as stream:
            stream.write((json.dumps(event, ensure_ascii=False, sort_keys=True) + '\n').encode())
            stream.flush()
            os.fsync(stream.fileno())
        return event

    def state(self):
        """The run's state, verified against the journal.

        Listing a project's delivered claims rebuilt the state of every run event by event, and that was
        11,5 s of a 15,5 s `recall`: 1.001 events decoded from JSON and serialised again to check each
        digest, 2,28 s per run, and it grows with the log even when the corpus does not (2026-12-13). The
        snapshot beside the journal carries the state together with the length and hash of the bytes it was
        verified from: unchanged bytes are trusted after one hash of them, new lines are verified as the
        tail, and anything else falls back to the whole chain. A changed byte invalidates the hash, so a
        tampered journal still fails.
        """
        key = str(self.journal.resolve())
        held = _STATES.get(key)
        mark = (file_stamp(self.journal), file_stamp(self.root / SNAPSHOT))
        if held and mark[0] is not None and held[0] == mark:
            _STATES.move_to_end(key)
            return deepcopy(held[1])
        snapshot = self.snapshot()
        if snapshot is not None:
            # Only a snapshot that already carries its first event is remembered: one written before that was
            # recorded is stamped on the next read, and skipping the read would leave the cut-short hole open.
            if self.stamped:
                self.remember(key, mark, snapshot)
            return snapshot
        state = None
        for event in reversed(self.events()):
            if event['kind'] == 'transaction':
                state = deepcopy(event['payload']['state'])
                break
            if event['kind'] == 'state':
                state = deepcopy(event['payload'])
                break
        self.save_snapshot(state)
        self.remember(key, (file_stamp(self.journal), file_stamp(self.root / SNAPSHOT)), state)
        return state

    @staticmethod
    def remember(key, mark, state):
        if mark[0] is None or state is None:
            return
        _STATES[key] = (mark, deepcopy(state))
        _STATES.move_to_end(key)
        while len(_STATES) > STATES_KEPT:
            _STATES.popitem(last=False)

    def snapshot(self):
        """The saved state, if the journal's bytes are still the ones it was verified from.

        A journal *cut short* reads clean: the chain of the events that remain is still valid, so the state of an
        older moment is served as if it were current, and that was so before the snapshot existed (checked against
        9f9ef82, 2026-12-13). The snapshot is the only thing that remembers how long the journal was, so a cut is
        caught here: when the journal is shorter than the bytes already verified and its first event is still the
        one the snapshot counted from, committed events are missing and nothing is served. It takes a snapshot
        written before the cut; without one the hole remains.
        """
        try:
            saved = json.loads((self.root / SNAPSHOT).read_text(encoding='utf-8'))
            raw = self.journal.read_bytes() if self.journal.exists() else b''
        except (OSError, ValueError):
            return None
        size, chain = saved.get('bytes'), saved.get('last_event_hash')
        if saved.get('schema_version') == '2.0' and isinstance(size, int) and size > len(raw):
            self.refuse_if_cut_short(raw, saved)
        if saved.get('schema_version') != '2.0' or not isinstance(size, int) or not 0 <= size <= len(raw):
            return None
        if sha256(raw[:size]).hexdigest() != saved.get('sha256'):
            return None
        state, seq = saved.get('state'), saved.get('seq') or 0
        if size < len(raw):
            # The journal only grew: the new lines are verified, chained to the event the snapshot ends at.
            for line in raw[size:].splitlines(keepends=True):
                if not line.endswith(b'\n'):
                    break  # interrupted append; never treat it as a committed event
                event = json.loads(line)
                body = {k: v for k, v in event.items() if k != 'event_hash'}
                if not isinstance(event, dict) or event.get('schema_version') != '2.0' \
                        or event.get('event_hash') != digest(body) or event.get('seq') != seq + 1 \
                        or event.get('previous_hash') != chain:
                    return None  # anything unexpected goes back through the whole chain
                seq, chain = event['seq'], event['event_hash']
                if event['kind'] == 'transaction':
                    state = event['payload']['state']
                elif event['kind'] == 'state':
                    state = event['payload']
        self.stamped = 'first_event_hash' in saved
        if not self.stamped:
            self.stamp_first_event(saved, raw)
        return deepcopy(state) if state is not None else None

    def stamp_first_event(self, saved, raw):
        """Add the first event's hash to a snapshot written before it was recorded.

        A snapshot is only rewritten when the run writes again, so finished runs would have kept the
        cut-short hole for good: their snapshots carry no first event to compare against. Stamping one
        from the journal as it stands costs reading its first line, and claims nothing about the past: a
        journal already cut before this is no worse off than it was.
        """
        try:
            first = json.loads(raw.splitlines()[0]) if raw else {}
            if not isinstance(first, dict) or not first.get('event_hash'):
                return
            atomic_json(self.root / SNAPSHOT, dict(saved, first_event_hash=first['event_hash']))
        except (OSError, ValueError, IndexError):
            return

    def refuse_if_cut_short(self, raw, saved):
        """Fail when the shorter journal is this same journal, with committed events gone.

        The first event's hash says which journal it is: another journal, or a journal restored from elsewhere,
        is not this one, and goes back through the whole chain as before.
        """
        if not raw or not saved.get('first_event_hash'):
            return
        try:
            first = json.loads(raw.splitlines()[0])
        except ValueError:
            return
        if isinstance(first, dict) and first.get('event_hash') == saved['first_event_hash']:
            raise ContractError('La integridad del journal no se puede verificar: faltan eventos ya registrados.')

    def save_snapshot(self, state):
        """Record the state with the journal bytes it was verified from. Best effort: a read may not write."""
        try:
            raw = self.journal.read_bytes() if self.journal.exists() else b''
            events = self.events()
            end = len(raw)
            if events:
                # Only the bytes of committed events, never an interrupted append.
                end = raw.rfind(b'\n') + 1
            atomic_json(self.root / SNAPSHOT, {'schema_version': '2.0', 'bytes': end,
                                               'sha256': sha256(raw[:end]).hexdigest(),
                                               'seq': events[-1]['seq'] if events else 0,
                                               'first_event_hash': events[0]['event_hash'] if events else None,
                                               'last_event_hash': events[-1]['event_hash'] if events else None,
                                               'state': state})
        except (OSError, ValueError, ContractError):
            return

    def projected(self):
        """The last committed value of every document, rebuilt from the journal alone.

        A transaction may hold a document whole (`value`) or as the entries that changed since the previous
        one (`delta`). Both are verified the same way, because what the chain hashes is the event's own body;
        a delta whose base does not match what the journal rebuilt is an integrity failure.
        """
        documents = {}
        for event in self.events():
            if event['kind'] != 'transaction':
                continue
            for name, document in event['payload']['documents'].items():
                if 'delta' in document:
                    documents[name] = self.rebuilt(name, document['delta'], documents.get(name))
                else:
                    documents[name] = document['value']
        return documents

    def rebuilt(self, name, delta, before):
        """The value a delta describes, over the value the journal rebuilt before it."""
        key = delta['keyed_by']
        held = {entry[key]: entry for entry in (before or [])}
        if digest(before) != delta['base_hash']:
            raise ContractError(f'El artefacto {name} no se puede reconstruir: su base no coincide.')
        held.update({entry[key]: entry for entry in delta['changed']})
        return [held[value] for value in delta['order']]

    def delta_of(self, name, value, before):
        """What changed in `value` against `before`, or None when this document is not stored that way.

        Over 90 % of a journal's bytes were the same source entry copied into every transaction: 6,30 MB of
        7,16 in an extraction run, 50,64 of 59,26 in a research one (measured 2026-12-24). Only documents
        listed in DELTA_KEYS are stored this way, and only when every entry carries that key once.
        """
        key = DELTA_KEYS.get(name)
        if key is None or not isinstance(value, list) or not isinstance(before, list) or not value:
            return None
        if not all(isinstance(entry, dict) and isinstance(entry.get(key), str) for entry in value + before):
            return None
        order = [entry[key] for entry in value]
        if len(set(order)) != len(order):
            return None
        held = {entry[key]: entry for entry in before}
        changed = [entry for entry in value if held.get(entry[key]) != entry]
        if not changed and len(before) == len(value):
            return None  # nothing changed: the document is written whole, as cheaply as a delta would be
        return {'keyed_by': key, 'base_hash': digest(before), 'order': order, 'changed': changed}

    def recover(self, repair=False):
        """Replay committed projections only if their bytes still match the before-image.

        Call with repair=True only while holding the run lock. An unrelated edit is
        an integrity failure, never permission to overwrite the user's file.
        """
        before = {}
        for event in self.events():
            if event['kind'] == 'transaction':
                for name, document in event['payload']['documents'].items():
                    before[name] = document['before_hash']
        documents = self.projected()
        pending = []
        for name, value in documents.items():
            from .paths import contained
            path = contained(self.root, name)
            try:
                actual = digest(read_json(path)) if path.exists() else None
            except (ValueError, UnicodeError) as exc:
                raise ContractError(f'El artefacto {name} no es verificable.') from exc
            if actual == digest(value):
                continue
            if actual != before[name]:
                raise ContractError(f'El artefacto {name} cambió fuera de la transacción.')
            pending.append(name)
            if repair:
                atomic_json(path, value)
        return pending

    def commit(self, state, documents):
        """Commit documents and state in one journal record before projecting files.

        Caller holds the run lock. A crash while projecting can be replayed; a
        crash before the journal newline leaves all previous files authoritative.
        """
        self.recover(repair=True)
        from .paths import contained
        entries = {}
        held = self.projected()
        for name, value in documents.items():
            path = contained(self.root, name)
            before_hash = digest(read_json(path)) if path.exists() else None
            entry = {'before_hash': before_hash}
            delta = self.delta_of(name, value, held.get(name)) if digest(held.get(name)) == before_hash else None
            entries[name] = dict(entry, delta=delta) if delta else dict(entry, value=value)
        state = dict(state, schema_version='2.0', updated_at=now())
        self.append('transaction', {'state': state, 'documents': entries})
        for name, value in documents.items():
            atomic_json(self.root / name, value)
        atomic_json(self.root / 'run-state.json', state)
        self.save_snapshot(state)
        return state

    def update(self, state):
        state = dict(state, schema_version='2.0', updated_at=now())
        self.append('state', state)
        atomic_json(self.root / 'run-state.json', state)
        self.save_snapshot(state)
        return state
