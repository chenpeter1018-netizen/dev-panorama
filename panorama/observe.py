"""Consume a single headless JSONL turn. Persist only boundary metadata."""

import json
import re
from contextlib import closing

from .store import digest, now, one, pack, require, revision

SIGNALS = {
    'codex': ('turn.started', 'turn.completed', 'turn.failed'),
    'dsh': ('session', 'final', 'error'),
}
PLATFORMS = {'codex': {'codex', 'codex cli'}, 'dsh': {'deepseek harness', 'dsh'}}
MAX_LINE = 1024 * 1024


def signal(stream):
    while raw := stream.readline(MAX_LINE + 1):
        if len(raw) > MAX_LINE:
            while raw and not raw.endswith(b'\n'):
                raw = stream.readline(MAX_LINE + 1)
            continue
        try:
            item = json.loads(raw)
        except (ValueError, RecursionError):
            continue
        if isinstance(item, dict) and isinstance(item.get('type'), str):
            yield item


def boundary(store, project, token, task, run, source, key, op, identity=None):
    """A terminal observation can only annotate its matching start. It never resumes a run."""
    with closing(store.open(project)) as db:
        db.execute('BEGIN IMMEDIATE')
        actor = store.identify(db, token)
        session = one(db, 'SELECT platform FROM sessions WHERE id=?', (actor,))
        require(session['platform'].casefold() in PLATFORMS[source], 'PLATFORM_MISMATCH')
        prefix = '@observe:' + digest(pack([actor, task, run, source, key]))
        first = op == 'turn.started'
        request = prefix + (':start' if first else ':end')
        fingerprint = digest(pack([op, identity]))
        prior = db.execute(
            'SELECT op,result,fingerprint FROM events WHERE actor=? AND request=?', (actor, request)
        ).fetchone()
        if prior:
            require(prior['op'] == op and prior['fingerprint'] == fingerprint, 'ID_REUSED')
            return {**json.loads(prior['result']), 'replayed': True}
        rev = revision(db) + 1
        if first:
            holder = db.execute(
                """SELECT 1 FROM tasks t JOIN runs r ON r.id=t.run
                                   WHERE t.id=? AND t.status='running' AND r.id=?
                                   AND r.session=? AND r.ended IS NULL""",
                (task, run, actor),
            ).fetchone()
            require(holder, 'NOT_CURRENT')
            anchor = rev
        else:
            anchor = one(
                db,
                "SELECT rev FROM events WHERE actor=? AND request=? AND op='turn.started'",
                (actor, prefix + ':start'),
            )['rev']
        result = {'task': task, 'run': run, 'anchor': anchor, 'rev': rev, 'event': op, 'replayed': False}
        db.execute(
            'INSERT INTO events VALUES (?,?,?,?,?,?,?,?,?,?)',
            (rev, op, actor, task, run, session['platform'], now(), request, fingerprint, pack(result)),
        )
        db.commit()
        return result


def observe(store, project, token, task, run, source, key, stream):
    require(isinstance(key, str) and re.fullmatch('[a-zA-Z0-9_.-]{1,96}', key), 'INVALID_TURN')
    start, stop, failure = SIGNALS[source]
    opened, outcome, session, thread = False, None, None, None
    for event in signal(stream):
        kind = event['type']
        if source == 'codex' and kind == 'thread.started' and not opened:
            thread = event.get('thread_id')
        if not opened and kind == start:
            session = event.get('sessionId')
            if source == 'dsh':
                require(isinstance(session, str) and session, 'INVALID_SIGNAL')
            identity = session if source == 'dsh' else [thread, event.get('turn_id')]
            boundary(store, project, token, task, run, source, key, 'turn.started', identity)
            opened = True
        elif opened and kind == start:
            outcome = 'turn.incomplete'
        elif opened and not outcome:
            if kind == failure:
                outcome = 'turn.incomplete'
            elif kind == stop:
                valid = source != 'dsh' or (
                    session == event.get('sessionId')
                    and event.get('reason') not in ('error', 'cancelled', 'aborted', 'failed')
                )
                outcome = 'turn.observed' if valid else 'turn.incomplete'
    require(opened, 'NO_TURN_SIGNAL')
    return boundary(
        store, project, token, task, run, source, key, outcome or 'turn.incomplete', identity
    )
