"""Read-only project counts. Missing usage is not a zero-cost execution."""
from collections import Counter
from contextlib import closing
from datetime import date
import json

from .architecture import scan
from .store import Store, now, revision
from .workspace import Problem
from .versions import timeline


def code_counts(store, pid):
    languages = {}
    skipped = 0

    def count(lang, text):
        nonlocal skipped
        if lang is None:
            skipped += 1
            return
        item = languages.setdefault(lang,Counter())
        lines = text.splitlines()
        item.update(files=1, lines=len(lines), characters=len(text), nonblank=sum(bool(line.strip()) for line in lines))

    source = scan(store,pid,metrics=count)
    return dict(languages=languages, totals=sum(languages.values(),Counter()), tests=source['tests'],
                modules=sum(g['custom'] for g in source['groups']),
                directories=sum(not g['custom'] for g in source['groups']),
                skipped=skipped+source['skipped'], partial=source['partial'],
                entries=len(source['entries']), dependencies=len(source['edges']))


def overview(store, pid):
    ro = Store(store.home, readonly=True)
    meta = ro.project(pid)
    days, usage = Counter(), {}
    with closing(ro.open(pid)) as db:
        db.execute('BEGIN')
        rev = revision(db)
        statuses = Counter(row[0] for row in db.execute('SELECT status FROM tasks'))
        releases = len(timeline(db))
        for row in db.execute("""SELECT e.op,e.created,e.result,s.platform FROM events e
                LEFT JOIN sessions s ON e.actor=s.id WHERE e.op IN (
                'turn.record','turn.auto','run.claim','run.interrupt','run.checkpoint','run.submit')"""):
            days[row['created'][:10]] += 1
            if row['op'] not in ('turn.record','turn.auto'):
                continue
            data = json.loads(row['result'] or '{}')
            model = data.get('model') if type(data.get('model')) is str else ''
            platform = row['platform'] or ''
            group = usage.setdefault((platform,model), dict(platform=platform,model=model,turns=0,reported=0,tokens=0))
            group['turns'] += 1
            if type(data.get('tokens')) is int and 0 <= data['tokens'] < 10**12:
                group['reported'] += 1
                group['tokens'] += data['tokens']
    try:
        source = code_counts(ro,pid)
    except (Problem, OSError, ValueError):
        source = None
    created = meta['created'][:10]
    return dict(created=created, rev=rev, span=(date.fromisoformat(now()[:10])-date.fromisoformat(created)).days+1,
                active=len(days), first=min(days,default=None), last=max(days,default=None), versions=releases,
                tasks=dict(statuses), usage=list(usage.values()), source=source, recent=sorted(days.items())[-14:])
