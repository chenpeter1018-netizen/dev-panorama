"""Read-only, bounded project and task context for the next tool."""

import re
from contextlib import closing

from . import versions as milestones
from .architecture import root_for
from .enable import guarded
from .guide import resume
from .source_map import checks, read_map
from .store import (
    SENSITIVE,
    Problem,
    digest,
    event_list,
    followup_for,
    pack,
    reminders,
    require,
    revision,
    rows,
)

# A brief is meant to travel between tools. Keep local credentials, links, and
# machine-specific locations out even when they occurred in a worker's note.
PRIVATE = re.compile(r"""(?ix)
    (?:[a-z][a-z\d+.-]{1,16}://|www\.)[^\s]+ |
    (?:[a-z]:[\\/]|\\\\|(?<!\w)/(?:home|users|private|var|tmp|mnt|opt|root)/)[^\r\n]* |
    [\w.+-]+@[\w.-]+\.\w+ |
    [a-z0-9_-]{32,} |
    [\u202a-\u202e\u2066-\u2069]
""")
RULES = (
    'AGENTS.md',
    'CLAUDE.md',
    '.agents/skills/dev-panorama/SKILL.md',
    '.claude/skills/dev-panorama/SKILL.md',
)
DOCS = ('README.md', 'README.zh-CN.md', 'ARCHITECTURE.md', 'ARCHITECTURE.zh-CN.md')


def clean(value):
    if isinstance(value, str):
        text = PRIVATE.sub('[…]', SENSITIVE.sub('[…]', value))
        return text if len(text) <= 700 else text[:697] + '...'
    if isinstance(value, dict):
        return {k: v if k in ('id', 'module', 'project') else clean(v) for k, v in value.items()}
    if isinstance(value, list):
        return [clean(v) for v in value]
    return value


def counts(diff):
    if not diff or diff['baseline']:
        return None
    return {k: v['count'] for k, v in diff['files'].items()}


def changed(diff):
    if not diff:
        return []
    return [p for key in ('added', 'changed') for p in diff['files'][key]['paths']]


def project_facts(store, pid, base, prior, with_map):
    """Separate the last completed interval from the live, as-yet unsaved one."""
    previous = milestones.compare(prior, base) if base and prior else None
    result = {
        'status': 'unavailable',
        'last_delta': counts(previous),
        'delta': None,
        'rules': [],
        'docs': [],
    }
    try:
        root = root_for(store, pid)
        for rel in (*RULES, *DOCS):
            try:
                if guarded(root, rel).is_file():
                    result['rules' if rel in RULES else 'docs'].append(rel)
            except (OSError, Problem):
                continue
        snap = milestones.capture(store, pid, root)
        diff = milestones.compare(base, snap)
        info = snap['git']
        result.update(
            status='ready',
            languages=list(snap['languages']),
            tech=[{'name': v['name'], 'kind': v['kind']} for v in snap['tech']],
            git={'head': info['head'][:10], 'dirty': info['dirty']} if info else None,
            delta=counts(diff),
            skipped=snap['skipped'],
            partial=snap['partial'],
        )
        if with_map:
            result['paths'] = changed(diff)[:6]
        return result, changed(diff) or changed(previous), digest(pack(snap))
    except (OSError, Problem) as exc:
        result['status'] = getattr(exc, 'code', 'unavailable')
        return result, [], None


def route(store, pid, item, module, recent):
    if item and not item['scope']:
        return {'status': 'unscoped'}
    try:
        data = read_map(store, pid, item['id'] if item else None)
    except (OSError, Problem) as exc:
        return {'status': getattr(exc, 'code', 'unavailable')}
    if data['status'] != 'ready':
        return {'status': data['status']}
    files = data['files']
    if item:
        scope = item['scope']
        files = {p: v for p, v in files.items() if p == scope or p.startswith(scope + '/')}
    groups = [g for g in data['groups'] if g.get('custom') and any(p in files for p in g['files'])]
    choices = [] if item else [{k: g.get(k) for k in ('id', 'name', 'en')} for g in groups]
    if module:
        group = next((g for g in groups if g['id'] == module), None)
        require(group, 'INVALID_MODULE')
    elif item:
        group = next((g for g in groups if g['id'] == data['route'].get('group')), None)
    else:
        # Prefer the module with the most changed files. Never infer work from queue order.
        hits = set(recent)
        group = max(groups, key=lambda g: len(hits.intersection(g['files'])), default=None)
        if group and not hits.intersection(group['files']):
            group = None
    focus = group.get('focus') if group else None
    paths = [p for p in group['files'] if p in files] if group else []
    selected = (data['route'] or {}).get('selected')
    if selected in files:
        paths = [selected] + [p for p in paths if p != selected]
    if not paths:
        paths = list(
            dict.fromkeys(
                [p for p in recent if p in files]
                + [p for p, f in files.items() if f['entry'] and not f['test']]
                + list(files)
            )
        )[:6]
    if not selected:
        paths.sort(key=lambda p: not any(s['name'] == focus for s in files[p]['symbols']))
    related = [ref for p in paths for ref in files[p]['usedBy'] if ref in files and files[ref]['test']]
    tests = checks(paths) or checks(related)
    hints = []
    for p in paths[:5]:
        f = files[p]
        symbols = f['symbols']
        symbol = next((s for s in symbols if s['name'] == focus), symbols[0] if symbols else None)
        hints.append(
            {
                'path': p,
                'symbol': symbol['name'] if symbol else None,
                'line': symbol['line'] if symbol else None,
                'test': f['test'],
            }
        )
    return {
        'status': 'ready' if hints else 'empty',
        'entries': hints,
        'suggested_checks': tests[:3],
        'modules': choices,
        'module': group['id'] if group and not item else None,
    }


def gate(item, point, scope):
    if item['status'] == 'running':
        return 'active'
    if item['status'] in ('accepted', 'review'):
        return item['status']
    if item['status'] == 'interrupted' and not point:
        return 'no_checkpoint'
    if scope.get('status') in ('drift', 'unknown'):
        return scope['status']
    return 'assigned' if item['grant_to'] else 'needs_grant'


def recent_task(db, events, after):
    """A project can have only task-bound work. Don't attribute it to the whole team."""
    for event in events:
        if event['rev'] <= after:
            break
        if not event['task'] or event['op'] not in (
            'turn.record',
            'run.interrupt',
            'run.submit',
            'run.checkpoint',
        ):
            continue
        report = {k: event[k] for k in ('task', 'run', 'note', 'rev', 'created', 'op')}
        report['source'] = milestones.person(db, event['actor'])
        report.update(followup_for(db, event['rev']))
        if event['op'] != 'turn.record':
            row = db.execute(
                """SELECT c.id,c.checks,c.next FROM events e JOIN checkpoints c
                ON c.id=json_extract(e.result,'$.checkpoint') AND c.task=e.task AND c.actor=e.actor
                AND c.run=e.run WHERE e.rev=?""",
                (event['rev'],),
            ).fetchone()
            if row:
                report.update(checkpoint=row[0], checks=row[1], next=row[2])
        return report
    return None


def task_facts(store, pid, info, db, events):
    item = info['task']
    point = info.get('checkpoint')
    if point:
        point['source'] = milestones.person(db, point['actor'])
    if point and (point['previous_run'] or item['checkpoint'] != point['id']):
        info['prior_checkpoint'] = info.pop('checkpoint')
        point = None
    if not item['run']:
        report = next((e for e in events if e['op'] == 'turn.record' and not e['run']), None)
        if report:
            info['summary'] = {'rev': report['rev'], 'note': report['note'], 'op': report['op']}
    info['owner_note'] = next(
        (
            {'op': e['op'], 'note': e['note'], 'rev': e['rev']}
            for e in events
            if e['op'] in ('turn.resolve', 'task.hold', 'task.return', 'task.recheck')
            and e['run'] == item['run']
        ),
        None,
    )
    scope = {'status': 'none'}
    fingerprint = None
    if item['scope'] and item['status'] != 'accepted' and (item['status'] != 'queued' or item['grant_to']):
        try:
            report = store.inspect(pid, item['id'])
            fingerprint = report['reviewed']
            status = {True: 'matched', False: 'drift', None: 'unknown'}[report['matches']]
            scope = {'status': status, 'total': report['total'], 'head_changed': report['head_changed']}
        except (OSError, Problem):
            scope = {'status': 'unknown'}
    info['workspace'] = scope
    step = info.get('workflow_step') or {}
    if step.get('paused'):
        info['gate'] = 'paused'
    elif step.get('role_id') == '@owner' and item['status'] != 'accepted':
        info['gate'] = 'owner_only'
    else:
        info['gate'] = gate(item, point, scope)
    return fingerprint


def handoff(store, pid, task=None, *, module=None, with_map=True):
    """Owner CLI/Web or an explicitly enabled, project-only MCP reading."""
    require(task is None or (isinstance(task, str) and re.fullmatch(r'T-\d{3,}', task)), 'BAD_COMMAND')
    require(
        module is None
        or (
            with_map
            and not task
            and isinstance(module, str)
            and re.fullmatch(r'[a-z][a-z0-9_-]{0,39}', module)
        ),
        'INVALID_MODULE',
    )
    info = resume(store, pid, task)
    recent = []
    fingerprint = None
    with closing(store.open(pid)) as db:
        db.execute('BEGIN')
        require(revision(db) == info['rev'], 'HANDOFF_STALE')
        events = event_list(db, task)
        info['gaps'] = len(reminders(events))
        timeline = milestones.timeline(db)
        last = timeline[0] if timeline else None
        info['version'] = (
            {'name': last['name'], 'rev': last['rev'], 'seq': last['seq']} if last else None
        )
        from .planning import CUSTOM, acceptance, saved
        if task:
            target = acceptance(db, task)
            if target:
                info['acceptance'] = target
            fingerprint = task_facts(store, pid, info, db, events)
        else:
            info['gate'] = 'project'
            plan = saved(db)
            if plan:
                info['kickoff'] = dict(flow=plan['spec']['flow'], architecture=plan['architecture'],
                                       phases=plan['phases'],rules=plan['rules'],
                                       version=plan.get('version', 1), change=plan.get('change'),
                                       launch=plan['spec']['launch'], options=plan['spec']['options'],
                                       **{k: v for k, v in plan['spec'].items() if k in CUSTOM})
            info['recent_task'] = recent_task(db, events, (info['project_summary'] or {}).get('rev', 0))
            info['tasks'] = rows(
                db,
                """SELECT id,title,status FROM tasks WHERE status!='accepted'
                ORDER BY CASE status WHEN 'running' THEN 1 WHEN 'interrupted' THEN 2
                WHEN 'review' THEN 3 ELSE 4 END,position,id LIMIT 12""",
            )
            info['counts'] = {
                r[0]: r[1] for r in db.execute('SELECT status,count(*) FROM tasks GROUP BY status')
            }
            base = prior = None
            if last:
                meta, base = milestones.saved(db, last['name'])
                info['version'].update(title=meta['title'], checks=meta['checks'])
            if len(timeline) > 1:
                _, prior = milestones.saved(db, timeline[1]['name'])
                info['version']['previous'] = timeline[1]['name']
            owner = next((e for e in events if e['op'] == 'turn.resolve' and not e['task']), None)
            if owner:
                info['owner_note'] = {'rev': owner['rev'], 'note': owner['note'], 'op': owner['op']}
        summary = info.get('summary') if task else info.get('project_summary')
        if summary:
            evt = next(e for e in events if e['rev'] == summary['rev'])
            summary.update(
                followup_for(db, summary['rev']),
                source=milestones.person(db, evt['actor']),
                created=evt['created'],
            )
    if not task:
        info['architecture'], recent, fingerprint = project_facts(store, pid, base, prior, with_map)
    info['source'] = (
        route(store, pid, info.get('task'), module, recent) if with_map else {'status': 'disabled'}
    )
    with closing(store.open(pid)) as db:
        db.execute('BEGIN')
        require(
            revision(db) == info['rev'] and milestones.timeline(db)[:1] == timeline[:1], 'HANDOFF_STALE'
        )
    safe = clean(info)
    safe['stamp'] = digest(pack([safe, fingerprint]))
    return safe
