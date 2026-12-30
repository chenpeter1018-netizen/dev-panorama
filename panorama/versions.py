"""Local milestones. Never create tags, commit, or change project task history."""

import json
import re
from contextlib import closing

from .architecture import root_for, scan
from .store import LOCAL, OWNER, SENSITIVE, digest, field, now, pack, revision, rows
from .workspace import git, require

SCHEMA = """CREATE TABLE IF NOT EXISTS milestones(
    seq INTEGER PRIMARY KEY, name TEXT UNIQUE COLLATE NOCASE, title TEXT,
    checks TEXT, created TEXT, recorder TEXT, rev INTEGER, snapshot TEXT)"""
LABEL = re.compile(r'(?:D[0-9]+|v?[0-9]+(?:\.[0-9]+){1,2}(?:-[A-Za-z0-9]+(?:[.-][A-Za-z0-9]+)*)?)')
OPS = (
    'turn.record',
    'turn.backfill',
    'turn.resolve',
    'task.hold',
    'run.claim',
    'run.checkpoint',
    'run.interrupt',
    'run.submit',
    'task.accept',
    'task.finish',
    'task.return',
)
LIMIT = 40


def ref(value):
    if re.fullmatch(r'[\w+./-]{1,100}', value) and not SENSITIVE.search(value):
        return value
    return ''


def git_state(root):
    if not (root / '.git').exists():
        return None
    head = git(root, 'rev-parse', '--quiet', '--verify', 'HEAD', allowed=(0, 1)).decode().strip()
    branch = ref(git(root, 'branch', '--show-current').decode(errors='replace').strip())
    tags = git(root, 'tag', '--points-at', head).decode(errors='replace').splitlines() if head else []
    return {
        'branch': branch,
        'head': head,
        'dirty': bool(git(root, 'status', '--porcelain=v1', '-z', '--untracked-files=normal')),
        'tags': [tag for tag in tags if ref(tag)][:12],
    }


def commits(root, info):
    if not info or not info['head']:
        return []
    result = []
    log = git(
        root,
        'log',
        '--no-show-signature',
        '--decorate=short',
        '--decorate-refs=refs/tags/*',
        '-24',
        '--format=%H%x00%cI%x00%D',
        info['head'],
    )
    for line in log.decode(errors='replace').split('\n'):
        if not line:
            continue
        oid, date, decoration = line.split('\0')
        tags = [ref(x[5:]) for x in decoration.split(', ') if x.startswith('tag: ')]
        result.append({'head': oid, 'created': date, 'tags': list(filter(None, tags))[:12]})
    return result


def capture(store, pid, root):
    info = git_state(root)
    hashes = {}
    a = scan(store, pid, hashes=hashes)
    require(root_for(store, pid) == root and git_state(root) == info, 'WORKTREE_CHANGED')
    return {
        'root': digest(str(root)),
        'schema': 1,
        'files': hashes,
        'languages': a['languages'],
        'tech': a['evidence'],
        'modules': {
            m['id']: [m['name'], m.get('en') or m['name']] for m in a['groups'] if m.get('custom')
        },
        'git': info,
        'skipped': a['skipped'],
        'partial': a['partial'],
    }


def compare(base, target):
    if base is not None:
        require((base['root'], base['schema']) == (target['root'], target['schema']), 'VERSION_SCOPE')
    old = base or target
    before, after = old['files'], target['files']
    delta = {}
    for kind, paths in [
        ('added', after.keys() - before.keys()),
        ('removed', before.keys() - after.keys()),
        ('changed', {k for k in before.keys() & after.keys() if before[k] != after[k]}),
    ]:
        delta[kind] = {'count': len(paths), 'paths': sorted(paths)[:LIMIT]}

    def tech(d):
        return {(x['layer'], x['name']): x for x in d['tech']}

    left, right = tech(old), tech(target)

    def changes(a, b):
        return [
            dict(b[k], previous=a.get(k, {}).get('kind'))
            for k in sorted(b)
            if k not in a or a[k]['kind'] != b[k]['kind']
        ]

    return {
        'files': delta,
        'previous_git': old['git'],
        'baseline': base is None,
        'total': len(after),
        'languages': [
            {'name': k, 'before': old['languages'].get(k, 0), 'after': target['languages'].get(k, 0)}
            for k in sorted(old['languages'].keys() | target['languages'].keys())
        ],
        'tech': target['tech'],
        'detected': changes(left, right),
        'missing': [left[k] for k in sorted(left.keys() - right.keys())],
        'modules': {
            key: [a['modules'][k] for k in sorted(a['modules'].keys() - b['modules'].keys())]
            for key, a, b in [('added', target, old), ('removed', old, target)]
        },
        'skipped': target['skipped'],
        'partial': target['partial'],
    }


def person(db, sid):
    row = db.execute('SELECT platform,agent FROM sessions WHERE id=?', (sid,)).fetchone()
    return {'id': sid, 'platform': row[0] if row else '', 'agent': row[1] if row else ''}


def activity(db, start, end):
    # Checkpoints belong to a single event, even after that task has been handed off.
    where = 'e.rev>? AND e.rev<=? AND e.op IN (' + ','.join('?' for _ in OPS) + ')'
    args = (start, end, *OPS)
    records = rows(
        db,
        f"""SELECT e.rev,e.created,e.actor,e.op,e.task,e.run,e.note,
        s.platform,s.agent,t.title,c.checks,c.id AS checkpoint,c.next,r.id AS execution
        FROM events e LEFT JOIN sessions s ON e.actor=s.id LEFT JOIN tasks t ON t.id=e.task
        LEFT JOIN runs r ON r.id=e.run AND r.session=e.actor AND r.task=e.task
        LEFT JOIN checkpoints c ON c.id=json_extract(e.result,'$.checkpoint')
          AND c.actor=e.actor AND c.task=e.task AND c.run=r.id
          AND e.op IN ('run.checkpoint','run.interrupt','run.submit')
        WHERE {where} ORDER BY e.rev DESC LIMIT {LIMIT}""",
        args,
    )
    count = db.execute('SELECT count(*) FROM events e WHERE ' + where, args).fetchone()[0]
    return {'start': start, 'end': end, 'count': count, 'records': records}


def timeline(db):
    if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='milestones'").fetchone():
        return []
    return rows(db, 'SELECT seq,name,title,created,rev FROM milestones ORDER BY seq DESC')


def saved(db, name):
    row = db.execute('SELECT * FROM milestones WHERE name=?', (name,)).fetchone()
    require(row, 'NOT_FOUND')
    item = dict(row)
    item['recorder'] = person(db, item['recorder'])
    snapshot = json.loads(item.pop('snapshot'))
    return item, snapshot


def stamp(pid, seq, rev, snap):
    return digest(pack([pid, seq, rev, snap]))


def insert(db, meta, snap):
    db.execute(SCHEMA)
    require(
        not db.execute('SELECT 1 FROM milestones WHERE name=?', (meta['name'],)).fetchone(),
        'VERSION_EXISTS',
    )
    db.execute(
        'INSERT INTO milestones(name,title,checks,created,recorder,rev,snapshot) VALUES(:name,:title,:checks,:created,:recorder,:rev,:snapshot)',
        {**meta, 'snapshot': pack(snap)},
    )


def versions(store, body, *, web=False, token=''):
    action = body.get('action', 'preview')
    saving = action == 'save'
    allowed = {'name', 'title', 'checks', 'expected'} if saving else {'target', 'base'}
    require(
        'project' in body
        and set(body) <= {'project', 'action'} | allowed
        and action in ('preview', 'save'),
        'BAD_COMMAND',
    )
    pid = body['project']
    target = field(body, 'target', 64, False)
    base = field(body, 'base', 64, False)
    if saving:
        require(not store.readonly, 'READ_ONLY')
        name = field(body, 'name', 64)
        require(LABEL.fullmatch(name), 'VERSION_NAME')
        title = field(body, 'title', 120)
        checks = field(body, 'checks', 800, False)
        require('\n' not in title and '\r' not in title, 'INVALID_FIELD')
        require(not web or isinstance(body.get('expected'), str), 'BAD_COMMAND')
    store.project(pid)
    live = target in ('', 'auto')
    root = root_for(store, pid) if live else None
    with closing(store.open(pid)) as db:
        # Scan outside the write lock. Recheck both revision and previous milestone under it.
        if live:
            previous = timeline(db)
            seq = previous[0]['seq'] if previous else 0
            rev = revision(db)
            current = capture(store, pid, root)
            marker = stamp(pid, seq, rev, current)
        db.execute('BEGIN IMMEDIATE' if saving else 'BEGIN')
        history = timeline(db)
        latest = history[0] if history else None
        require(latest or (live and not base), 'NOT_FOUND')
        if live:
            require(rev == revision(db) and seq == (latest['seq'] if latest else 0), 'VERSION_STALE')
        if saving:
            require(body.get('expected', marker) == marker, 'VERSION_STALE')
            recorder = OWNER if web else (store.identify(db, token) if token else LOCAL)
            meta = {
                'name': name,
                'title': title,
                'checks': checks,
                'created': now(),
                'recorder': recorder,
                'rev': rev,
            }
            insert(db, meta, current)
            db.commit()
            return {'name': name, 'rev': rev, 'created': meta['created']}
        if live:
            item = {
                'name': '',
                'seq': seq + 1,
                'rev': rev,
                'checks': '',
                'title': '',
                'created': '',
                'recorder': None,
            }
            snap = current
            if target == 'auto' and latest and rev == latest['rev']:
                last, old = saved(db, latest['name'])
                if current == old:
                    item, snap = last, old
        else:
            item, snap = saved(db, target)
        earlier = next((h for h in history if h['seq'] < item['seq']), None)
        before = None
        if base or earlier:
            earlier, before = saved(db, base or earlier['name'])
            require(earlier['seq'] < item['seq'], 'VERSION_ORDER')
        # A migrated copy can be bound to a new folder. Preserve earlier snapshots,
        # but do not compare two unrelated trees by default.
        if before and not base and before["root"] != snap["root"] and db.execute(
            "SELECT 1 FROM events WHERE op='project.restore' AND rev>? AND rev<=?",
            (earlier["rev"], item["rev"]),
        ).fetchone():
            earlier, before = None, None
        diff = compare(before, snap)
        log = activity(db, earlier['rev'] if earlier else 0, item['rev'])
        return {
            'history': history,
            'item': item,
            'base': earlier['name'] if earlier else '',
            'expected': marker if live and not item['name'] else None,
            'git': snap['git'],
            'commits': commits(root, current['git']) if live else None,
            'diff': diff,
            'activity': log,
        }
