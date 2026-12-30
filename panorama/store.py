"""Project isolation, event receipts and the command boundary shared by Web and CLI."""
import hashlib
import json
import re
import sqlite3
import uuid
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

from .catalog import OPERATIONS as CAPABILITY_OPS
from .workspace import Problem, check_root, compare, normalize_scope, overlaps, require, snapshot

SCHEMA = """
CREATE TABLE sessions(id TEXT PRIMARY KEY, platform TEXT, agent TEXT, model TEXT,
                      ref TEXT, credential TEXT UNIQUE NOT NULL, registered TEXT);
CREATE TABLE ideas(id TEXT PRIMARY KEY, title TEXT NOT NULL, task TEXT UNIQUE);
CREATE TABLE tasks(id TEXT PRIMARY KEY, title TEXT, status TEXT, position INTEGER,
                   scope TEXT, grant_to TEXT, baseline TEXT, run TEXT, checkpoint TEXT);
CREATE TABLE runs(id TEXT PRIMARY KEY, task TEXT, session TEXT, previous TEXT,
                  started TEXT, ended TEXT);
CREATE TABLE checkpoints(id TEXT PRIMARY KEY, task TEXT, run TEXT, note TEXT,
                         checks TEXT, next TEXT, snapshot TEXT, created TEXT, actor TEXT);
CREATE TABLE resources(id TEXT PRIMARY KEY, name TEXT, kind TEXT, env TEXT, location TEXT);
CREATE TABLE events(rev INTEGER PRIMARY KEY, op TEXT, actor TEXT, task TEXT, run TEXT,
                    note TEXT, created TEXT, request TEXT, fingerprint TEXT, result TEXT,
                    UNIQUE(actor, request));
CREATE TRIGGER immutable_updates BEFORE UPDATE ON events
BEGIN SELECT RAISE(ABORT, 'immutable'); END;
CREATE TRIGGER immutable_deletes BEFORE DELETE ON events
BEGIN SELECT RAISE(ABORT, 'immutable'); END;
"""
OWNER = '@web'
LOCAL = '@local'
FLOW_OPS = {'flow.save', 'flow.bind', 'flow.detach', 'flow.pause', 'flow.resume'}
OWNER_OPS = FLOW_OPS | set(CAPABILITY_OPS) | {'plan.revise', 'queue.reorder', 'task.grant', 'task.revoke', 'task.recheck',
             'task.hold', 'task.accept', 'task.return', 'task.finish', 'turn.resolve'}
AGENT_OPS = {'context.ack', 'run.claim', 'run.checkpoint', 'run.interrupt', 'run.submit', 'turn.record', 'turn.backfill',
             'work.begin', 'work.exit', 'work.stop'}
BOTH = {'idea.capture', 'task.queue', 'resource.add'}
SENSITIVE = re.compile(r'(?i)-----BEGIN .{0,40}PRIVATE KEY|(?:sk-|ghp_|github_pat_|AKIA|LTAI)[\w-]{12,}|'
                       r'(?:bearer\s+|(?:token|password|api[ _-]?key|secret|密码|密钥)\s*[:=：＝]\s*)\S+')
KEY = re.compile(r'[a-z0-9][a-z0-9_-]{0,47}')


def now():
    return datetime.now(timezone.utc).isoformat(timespec='seconds')


def pack(obj):
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(',', ':'), allow_nan=False)


def digest(value):
    return hashlib.sha256(value.encode('utf-8')).hexdigest()


def uid(prefix):
    return prefix + uuid.uuid4().hex[:12]


def slug(value):
    require(isinstance(value, str) and KEY.fullmatch(value), 'INVALID_ID')
    return value


def field(data, key, limit=160, required=True):
    value = data.get(key, '')
    require(isinstance(value, str) and len(value) <= limit and (not required or value.strip())
            and not re.search(r'[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff]', value), 'INVALID_FIELD', key)
    require(not SENSITIVE.search(value), 'SECRET_DETECTED')
    return value.strip()


def resource(data):
    name, kind, env = field(data, 'name'), field(data, 'kind'), field(data, 'env')
    value = field(data, 'location', 512)
    require(env in ('local', 'test', 'prod', 'shared'), 'INVALID_FIELD', 'env')
    if kind == 'variable':
        require(re.fullmatch('[A-Z_][A-Z_0-9]{0,95}', value), 'REFERENCE_ONLY')
    elif kind == 'path':
        require(re.fullmatch(r'[\w./@ -]+', value) and not value.startswith('/')
                and '..' not in value.split('/'), 'REFERENCE_ONLY')
    elif kind == 'link':
        try:
            url = urlsplit(value)
            require(url.scheme in ('http', 'https') and url.hostname and url.username is None
                    and not url.query and not url.fragment and not re.search(r'[\s\\=?#]', value)
                    and (url.port is None or 0 < url.port <= 65535), 'REFERENCE_ONLY')
        except ValueError as exc:
            raise Problem('REFERENCE_ONLY') from exc
    else:
        raise Problem('REFERENCE_ONLY')
    return name, kind, env, value


def rows(db, sql, args=()):
    return [dict(row) for row in db.execute(sql, args)]


def one(db, sql, args=()):
    row = db.execute(sql, args).fetchone()
    require(row, 'NOT_FOUND')
    return dict(row)


def revision(db):
    return db.execute('SELECT COALESCE(MAX(rev),0) FROM events').fetchone()[0]


def checkpoint(db, task):
    return one(db, 'SELECT * FROM checkpoints WHERE id=?', (task['checkpoint'],))


def last_handoff(db, task):
    if task['status'] != 'running':
        return None
    return db.execute('''SELECT c.* FROM runs r JOIN checkpoints c ON c.run=r.previous
                         WHERE r.id=? AND c.task=? ORDER BY c.rowid DESC LIMIT 1''',
                      (task['run'], task['id'])).fetchone()


def capture(db, project, scope):
    """Store path metadata alongside, never inside, a D05-compatible snapshot."""
    files = {}
    summary = pack(snapshot(project['root'], scope, manifest=files))
    db.execute('''CREATE TABLE IF NOT EXISTS manifests(
                  scope TEXT, summary TEXT, files TEXT NOT NULL, PRIMARY KEY(scope, summary))''')
    db.execute('INSERT OR IGNORE INTO manifests VALUES (?,?,?)', (scope, summary, pack(files)))
    return summary


def inspect_scope(db, project, task):
    scope = task['scope']
    require(scope, 'NO_SCOPE')
    base = task['baseline']
    point = checkpoint(db, task) if task['checkpoint'] else last_handoff(db, task)
    if not base and point:
        base = point['snapshot']
    prior = None
    if base and db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='manifests'").fetchone():
        row = db.execute('SELECT files FROM manifests WHERE scope=? AND summary=?', (scope, base)).fetchone()
        if row:
            prior = json.loads(row[0])
    files = {}
    current = snapshot(project['root'], scope, manifest=files)
    return {**compare(json.loads(base) if base else None, current, prior, files),
            'scope': scope, 'task': task['id'], 'rev': revision(db),
            'checkpoint': point['id'] if point else None, 'reviewed': digest(pack(current))}


def verify_scope(db, project, task):
    report = inspect_scope(db, project, task)
    require(report['matches'] is True, 'WORKTREE_CHANGED', report)


def check_claim(db, project, task, actor):
    from .workflow import ensure_open
    ensure_open(db, task['id'])
    require(task['status'] in ('queued', 'interrupted'), 'NOT_CLAIMABLE')
    require(task['grant_to'] and actor == task['grant_to'], 'GRANT_REQUIRED')
    for other in db.execute("SELECT * FROM tasks WHERE status IN ('running','interrupted','review')"):
        if other['id'] != task['id'] and overlaps(other['scope'], task['scope']):
            raise Problem('OCCUPIED', other['id'])
    if task['status'] == 'interrupted':
        require(task['checkpoint'], 'CHECKPOINT_REQUIRED')
        point = checkpoint(db, task)
        require(point['run'] == task['run'] and point['snapshot'] == task['baseline'], 'BAD_HANDOFF')
    verify_scope(db, project, task)


class Store:
    def __init__(self, home, *, readonly=False):
        self.home = Path(home).resolve()
        self.catalog = self.home / 'catalog.sqlite3'
        self.readonly = readonly
        if readonly:
            require(self.catalog.is_file() and not self.catalog.is_symlink(), 'HOME_NOT_FOUND')
            return
        self.home.mkdir(mode=0o700, parents=True, exist_ok=True)
        with closing(self.connect(self.catalog)) as db:
            db.execute('''CREATE TABLE IF NOT EXISTS projects(
                id TEXT PRIMARY KEY, name TEXT, vision TEXT, root TEXT UNIQUE, created TEXT)''')

    def connect(self, path):
        target = path.as_uri() + '?mode=ro' if self.readonly else path
        db = sqlite3.connect(target, uri=self.readonly, timeout=15, isolation_level=None)
        if self.readonly:
            db.execute('PRAGMA query_only=ON')
        db.row_factory = sqlite3.Row
        db.execute('PRAGMA foreign_keys=ON')
        return db

    def projects(self):
        with closing(self.connect(self.catalog)) as db:
            return rows(db, 'SELECT * FROM projects ORDER BY created,id')

    def path(self, project):
        return self.home / ('project-' + slug(project) + '.sqlite3')

    def create(self, data, root=None, source=OWNER, *, plan=None, activation=None):
        require(not self.readonly, 'READ_ONLY')
        pid = slug(data.get('id'))
        name = field(data, 'name', 80)
        vision = field(data, 'vision', 300, False)
        root = check_root(root) if root else None
        with closing(self.connect(self.catalog)) as db:
            db.execute('BEGIN IMMEDIATE')
            projects = rows(db, 'SELECT * FROM projects')
            require(not any(p['id'] == pid for p in projects), 'ID_TAKEN')
            if root and db.execute("SELECT 1 FROM sqlite_master WHERE name='enabled'").fetchone():
                require(not any(Path(row['folder']) == Path(root) for row in db.execute(
                    'SELECT folder FROM enabled')), 'ROOT_TAKEN')
            require(not root or not any(p['root'] and Path(p['root']) == Path(root)
                                        for p in projects), 'ROOT_TAKEN')
            path = self.path(pid)
            require(not path.is_symlink() and not path.is_junction(), 'INVALID_ID')
            db.execute('ATTACH DATABASE ? AS work', (str(path),))
            # Keep schema, project registration and the first event atomic across both DBs.
            for statement in schema_statements():
                db.execute(statement.replace('CREATE TABLE ', 'CREATE TABLE work.')
                           .replace('CREATE TRIGGER ', 'CREATE TRIGGER work.'))
            created = now()
            db.execute('INSERT INTO projects VALUES (?,?,?,?,?)', (pid, name, vision, root, created))
            db.execute('INSERT INTO work.events(rev,op,actor,note,created) VALUES (1,?,?,?,?)',
                       ('project.create', source, name, created))
            rev = 1
            if activation:
                folder, install = activation
                def nested(path):
                    return Path(path).is_relative_to(folder) or folder.is_relative_to(Path(path))
                require(not any(p['root'] and nested(p['root']) for p in projects), 'ROOT_TAKEN')
                db.execute('CREATE TABLE IF NOT EXISTS enabled(id TEXT PRIMARY KEY, folder TEXT UNIQUE)')
                require(not any(nested(row['folder']) for row in db.execute(
                    'SELECT folder FROM enabled')), 'ROOT_TAKEN')
                db.execute('INSERT INTO enabled VALUES(?,?)', (pid, str(folder)))
            if plan is not None:
                from .planning import seed
                rev = seed(db, plan, source)
                for ref in data.get('references', ()):
                    item = resource(ref)
                    db.execute('INSERT INTO work.resources VALUES (?,?,?,?,?)', (uid('L-'), *item))
                    rev += 1
                    db.execute('INSERT INTO work.events(rev,op,actor,note,created) VALUES (?,?,?,?,?)',
                               (rev, 'resource.add', source, item[0], created))
            if activation:
                # No visible project, plan or queued work unless folder activation succeeds.
                install()
            db.commit()
        return {'project': pid, 'rev': rev}

    def project(self, pid):
        with closing(self.connect(self.catalog)) as db:
            return one(db, 'SELECT * FROM projects WHERE id=?', (slug(pid),))

    def bind(self, pid, path):
        require(not self.readonly, 'READ_ONLY')
        root = check_root(path)
        with closing(self.connect(self.catalog)) as db:
            db.execute('BEGIN IMMEDIATE')
            project = one(db, 'SELECT * FROM projects WHERE id=?', (slug(pid),))
            require(not project['root'], 'ALREADY_BOUND')
            if db.execute("SELECT 1 FROM sqlite_master WHERE name='enabled'").fetchone():
                for row in db.execute('SELECT id,folder FROM enabled'):
                    if row['id'] == pid:
                        require(Path(root) == Path(row['folder']), 'ALREADY_BOUND')
                    else:
                        require(Path(root) != Path(row['folder']), 'ROOT_TAKEN')
            for other in db.execute('SELECT root FROM projects WHERE root IS NOT NULL'):
                require(Path(root) != Path(other[0]), 'ROOT_TAKEN')
            db.execute('ATTACH DATABASE ? AS work', (str(self.path(pid)),))
            db.execute('UPDATE projects SET root=? WHERE id=?', (root, pid))
            db.execute("INSERT INTO work.events(op,actor,note,created) VALUES ('project.bind',?,?,?)",
                       (LOCAL, pid, now()))
            db.commit()
        return {'project': pid, 'root': root}

    def open(self, pid):
        path = self.path(pid)
        require(path.is_file() and not path.is_symlink(), 'UNAVAILABLE')
        return self.connect(path)

    def state(self, pid, since=None):
        project = self.project(pid)
        with closing(self.open(pid)) as db:
            db.execute('BEGIN')
            rev = revision(db)
            if rev == since:
                return {'rev': rev, 'unchanged': True}
            tasks = rows(db, 'SELECT * FROM tasks ORDER BY position,id')
            points = rows(db, 'SELECT * FROM checkpoints ORDER BY rowid DESC')
            for task in tasks:
                task['baseline'] = json.loads(task['baseline'] or 'null')
            for point in points:
                point['snapshot'] = json.loads(point['snapshot'])
            events = event_list(db)
            from .capabilities import selection
            from .workflow import current, annotate
            annotate(db,tasks)
            from .planning import saved, criteria
            plan = saved(db)
            if plan:
                project["vision"] = plan["spec"]["vision"]
            return {
                'workflow': current(db),
                'capabilities': selection(db),
                **({'plan': plan, 'planCriteria': criteria(db)} if plan else {}),
                'project': project, 'rev': rev, 'tasks': tasks, 'checkpoints': points,
                'ideas': rows(db, 'SELECT * FROM ideas ORDER BY rowid DESC'),
                'runs': rows(db, 'SELECT * FROM runs ORDER BY rowid DESC'),
                'sessions': rows(db, """SELECT id,platform,agent,model,ref,registered,
                    credential LIKE 'archived:%' AS archived FROM sessions ORDER BY rowid DESC"""),
                'resources': rows(db, 'SELECT * FROM resources ORDER BY rowid DESC'),
                'events': events, 'reminders': reminders(events),
            }

    def inspect(self, pid, tid):
        project = self.project(pid)
        with closing(self.open(pid)) as db:
            db.execute('BEGIN')
            task = one(db, 'SELECT * FROM tasks WHERE id=?', (tid,))
            return inspect_scope(db, project, task)

    def preflight(self, pid, tid, token, *, brief=False):
        project = self.project(pid)
        with closing(self.open(pid)) as db:
            db.execute('BEGIN')
            actor = self.identify(db, token)
            task = one(db, 'SELECT * FROM tasks WHERE id=?', (tid,))
            result = {'rev': revision(db), 'task': task, 'can_claim': False,
                      'checkpoint': checkpoint(db, task) if task['checkpoint'] else None}
            try:
                check_claim(db, project, task, actor)
                result['can_claim'] = True
            except Problem as exc:
                result.update(reason=exc.code, detail=exc.detail)
            if brief:
                return handoff_brief(db, actor, result)
            return result

    @staticmethod
    def identify(db, token):
        row = db.execute('SELECT id FROM sessions WHERE credential=?', (digest(token),)).fetchone()
        require(row, 'SESSION_REQUIRED')
        return row[0]

    def apply(self, pid, cmd, *, web=False, token=''):
        require(not self.readonly, 'READ_ONLY')
        project = self.project(pid)
        require(isinstance(cmd, dict) and set(cmd) == {'op', 'expected_rev', 'request', 'data'}
                and isinstance(cmd['data'], dict) and type(cmd['expected_rev']) is int, 'BAD_COMMAND')
        op, data, request = field(cmd, 'op'), cmd['data'], field(cmd, 'request', 100)
        require(re.fullmatch(r'[\w.-]+', request), 'BAD_COMMAND')
        require(not {'actor', 'project', 'root', 'role', 'credential'}.intersection(data), 'BAD_COMMAND')
        fingerprint = digest(pack(cmd))
        with closing(self.open(pid)) as db:
            if op == 'plan.revise' and web:
                db.execute('ATTACH DATABASE ? AS catalog', (str(self.catalog),))
            db.execute('BEGIN IMMEDIATE')
            if web:
                require(op in OWNER_OPS | BOTH, 'FORBIDDEN')
                actor = OWNER
            elif op == 'session.register':
                require(len(token) >= 32, 'SESSION_REQUIRED')
                actor = 'S-' + digest(pid + token)[:12]
            else:
                require(op in AGENT_OPS | BOTH, 'FORBIDDEN')
                actor = self.identify(db, token)
            old = db.execute('SELECT fingerprint,result FROM events WHERE actor=? AND request=?',
                             (actor, request)).fetchone()
            if old:
                require(old['fingerprint'] == fingerprint, 'ID_REUSED')
                return {**json.loads(old['result']), 'replayed': True}
            rev = revision(db)
            require(cmd['expected_rev'] == rev, 'STALE', rev)
            result, note = mutate(db, project, actor, op, data, token)
            if op in ('plan.revise','flow.bind'):
                rev = revision(db)  # Each newly queued task has its own receipt.
            if op in ('run.checkpoint', 'run.interrupt', 'run.submit'):
                # A run summary is derived from the supplied work note, never a transcript.
                last = db.execute("""SELECT op FROM events WHERE
                    (run=? AND op IN ('turn.record','turn.started','run.checkpoint')) OR
                    (actor=? AND op='work.begin') ORDER BY rev DESC LIMIT 1""",
                    (result['run'],actor)).fetchone()
                if not last or last[0] != 'turn.record':
                    rev += 1
                    db.execute('INSERT INTO events(rev,op,actor,task,run,note,created) VALUES (?,?,?,?,?,?,?)',
                               (rev,'turn.auto',actor,result['task'],result['run'],note,now()))
                    result['summary_rev'] = rev
            result.update(rev=rev + 1, replayed=False)
            db.execute('INSERT INTO events VALUES (?,?,?,?,?,?,?,?,?,?)',
                       (rev+1, op, actor, result.get('task'), result.get('run'), note,
                        now(), request, fingerprint, pack(result)))
            db.commit()
            return result


def request_changes(db, task):
    """Carry an owner's requested changes through the handoff, apart from work notes."""
    from .handoff import clean
    event = db.execute("""SELECT e.rev,e.run,e.note FROM events e
        JOIN runs r ON r.id=? AND r.task=e.task
        WHERE e.task=? AND e.op='task.return' AND e.run IN (r.id,r.previous)
        ORDER BY e.rev DESC LIMIT 1""", (task['run'], task['id'])).fetchone()
    return {'requested_changes': clean(dict(event))} if event else {}


def handoff_brief(db, actor, result):
    """One task and one checkpoint only. Never infer ownership from a prior receipt."""
    task = result['task']
    def identity(sid):
        return one(db, 'SELECT id,platform,agent FROM sessions WHERE id=?', (sid,))
    current = None
    if task['run']:
        current = one(db, 'SELECT * FROM runs WHERE id=?', (task['run'],))
    mine = bool(current and task['status'] == 'running' and current['session'] == actor)
    point = result['checkpoint'] or last_handoff(db, task)
    brief = {'rev': result['rev'], 'session': identity(actor), 'task': task['id'],
             'title': task['title'], 'status': task['status'], 'scope': task['scope'],
             'can_claim': result['can_claim'], 'current_holder': mine, 'run': task['run'],
             'last_executor': identity(current['session']) if current else None,
             'recording': 'manual', 'auto_checkpoint_summary': True, 'checkpoint': None}
    brief.update(request_changes(db, task))
    if point:
        brief['checkpoint'] = {key: point[key] for key in ('id','run','note','checks','next','created')}
        brief['checkpoint']['source'] = identity(point['actor']) if point['actor'] != OWNER else {'id': OWNER}
    from .planning import acceptance
    from .workflow import task_step
    step = task_step(db, task['id'])
    if step:
        brief['workflow_step'] = step
    target = acceptance(db, task['id'])
    if target:
        brief['acceptance'] = target
    if mine:
        from .receipts import offer
        offer(db, actor, brief, task['id'], task['run'])
    if result['can_claim']:
        brief['claim_data'] = {'task': task['id']}
        if current:
            brief['claim_data'].update(previous=task['run'], checkpoint=task['checkpoint'])
    elif not mine:
        brief.update(reason=result['reason'], detail=result.get('detail'))
    return brief


def schema_statements():
    sql = ''
    for line in SCHEMA.splitlines():
        sql += line + '\n'
        if sqlite3.complete_statement(sql):
            yield sql
            sql = ''


def mutate(db, project, actor, op, data, token):
    if op in FLOW_OPS:
        from .workflow import change
        return change(db, project, actor, op, data)
    if op in CAPABILITY_OPS:
        from .capabilities import change
        return change(db,op,data)
    if op == 'plan.revise':
        from .revisions import save
        return save(db, project, actor, data)
    if op == 'context.ack':
        from .receipts import acknowledge
        return acknowledge(db, actor, data)
    if op in ('work.begin', 'work.exit', 'work.stop'):
        return {}, field(data, 'note')
    if op == 'turn.resolve':
        anchor = data.get('anchor')
        require(type(anchor) is int, 'BAD_COMMAND')
        gap = next((item for item in reminders(event_list(db)) if item['anchor'] == anchor), None)
        require(gap and data.get('task') == gap['task'] and data.get('run') == gap['run'],
                'REMINDER_CLOSED')
        return {'task': gap['task'], 'run': gap['run'], 'anchor': anchor}, field(data,'note',1200)
    if op == 'session.register':
        platform, agent = field(data, 'platform', 48), field(data, 'agent', 80)
        require(not db.execute('SELECT 1 FROM sessions WHERE id=?', (actor,)).fetchone(), 'PROFILE_TAKEN')
        db.execute('INSERT INTO sessions VALUES (?,?,?,?,?,?,?)',
                   (actor, platform, agent, field(data, 'model', 80, False),
                    field(data, 'ref', 120, False), digest(token), now()))
        return {'session': actor}, f'{platform} · {agent}'

    if op == 'idea.capture':
        title, idea = field(data, 'title', 500), uid('I-')
        db.execute('INSERT INTO ideas VALUES (?,?,NULL)', (idea, title))
        return {'idea': idea}, title

    if op == 'task.queue':
        idea = field(data, 'idea', 32, False)
        tid = 'T-' + str(db.execute('SELECT COUNT(*)+1 FROM tasks').fetchone()[0]).zfill(3)
        if idea:
            source = one(db, 'SELECT * FROM ideas WHERE id=?', (idea,))
            require(not source['task'], 'ALREADY_QUEUED')
            title = source['title']
            db.execute('UPDATE ideas SET task=? WHERE id=?', (tid, idea))
        else:
            title = field(data, 'title', 500)
        db.execute("INSERT INTO tasks(id,title,status,position) VALUES (?,?,'queued',"
                   "(SELECT COALESCE(MAX(position),0)+1 FROM tasks))", (tid, title))
        return {'task': tid}, title

    if op == 'queue.reorder':
        order = data.get('order')
        current = [r[0] for r in db.execute("SELECT id FROM tasks WHERE status='queued'")]
        require(isinstance(order, list) and all(isinstance(i, str) for i in order)
                and sorted(current) == sorted(order), 'QUEUE_MISMATCH')
        db.executemany('UPDATE tasks SET position=? WHERE id=?', enumerate(order, 1))
        return {'order': order}, ' → '.join(order)

    if op == 'resource.add':
        item, rid = resource(data), uid('L-')
        db.execute('INSERT INTO resources VALUES (?,?,?,?,?)', (rid, *item))
        return {'resource': rid}, item[0]

    if op == 'turn.backfill':
        source = field(data, 'source', 100)
        return {}, source + ' · ' + field(data, 'note', 1600)
    if op == 'turn.record':
        result = {}
        if 'model' in data:
            model = field(data, 'model', 100)
            require(re.fullmatch(r'[\w][\w .:/+@()-]{0,99}',model) and '://' not in model, 'INVALID_FIELD')
            result['model'] = model
        if 'tokens' in data:
            value = data['tokens']
            require(type(value) in (int, str) and re.fullmatch('[0-9]{1,12}', str(value)), 'INVALID_FIELD')
            result['tokens'] = int(value)
        followup = {k: field(data, k, 800) for k in ('checks','blockers','next') if k in data}
        if followup:
            result['followup'] = followup
        require(not data.get('run') or data.get('task'), 'BAD_COMMAND')
        if data.get('task'):
            tid = field(data, 'task')
            task = one(db, 'SELECT * FROM tasks WHERE id=?', (tid,))
            result['task'] = tid
            if data.get('run'):
                run = field(data, 'run')
                require(task['run'] == run and task['status'] == 'running' and
                        one(db, 'SELECT session FROM runs WHERE id=?', (run,))['session'] == actor,
                        'NOT_CURRENT')
                result['run'] = run
        if 'used' in data:
            from .capabilities import reported
            result.update(reported(db, actor, data))
        return result, field(data, 'note', 1600)

    tid = field(data, 'task', 32)
    task = one(db, 'SELECT * FROM tasks WHERE id=?', (tid,))
    status, run, scope = task['status'], task['run'], task['scope']
    result = {'task': tid}
    if run:
        result['run'] = run
    note = task['title']

    if op in ('task.grant','task.finish','task.accept','task.return','task.recheck'):
        from .workflow import ensure_open
        ensure_open(db, tid, grant=op=='task.grant')
    if op == 'task.grant':
        require(status in ('queued', 'interrupted') and not task['grant_to'], 'BAD_STATE')
        target = field(data, 'session')
        one(db, "SELECT id FROM sessions WHERE id=? AND credential NOT LIKE 'archived:%'", (target,))
        scope = normalize_scope(field(data, 'scope', 240))
        if status == 'interrupted':
            require(scope == task['scope'] and task['checkpoint'] and
                    field(data, 'previous') == run and field(data, 'checkpoint') == task['checkpoint'],
                    'BAD_HANDOFF')
            verify_scope(db, project, task)
            baseline = checkpoint(db, task)['snapshot']
        else:
            baseline = capture(db, project, scope)
        db.execute('UPDATE tasks SET scope=?,grant_to=?,baseline=? WHERE id=?',
                   (scope, target, baseline, tid))
        result.update(session=target, scope=scope, checkpoint=task['checkpoint'])
        note = f'{target} · {scope}'

    elif op == 'task.revoke':
        require(task['grant_to'] and status in ('queued', 'interrupted'), 'BAD_STATE')
        db.execute('UPDATE tasks SET grant_to=NULL,baseline=NULL WHERE id=?', (tid,))
        note = task['grant_to']

    elif op == 'task.finish':
        require(status == 'queued' and not task['grant_to'], 'BAD_STATE')
        note = field(data, 'note', 800)
        db.execute("UPDATE tasks SET status='accepted' WHERE id=?", (tid,))

    elif op == 'run.claim':
        check_claim(db, project, task, actor)
        if status == 'interrupted':
            require(field(data, 'previous') == run and
                    field(data, 'checkpoint') == task['checkpoint'], 'BAD_HANDOFF')
        new_run = uid('R-')
        db.execute('INSERT INTO runs VALUES (?,?,?,?,?,NULL)', (new_run, tid, actor, run, now()))
        db.execute("UPDATE tasks SET status='running',run=?,grant_to=NULL,baseline=NULL,"
                   "checkpoint=NULL WHERE id=?", (new_run, tid))
        result['run'] = new_run
        note = scope

    elif op == 'task.hold':
        require(status == 'running', 'BAD_STATE')
        note = field(data, 'note', 800)
        db.execute("UPDATE tasks SET status='interrupted' WHERE id=?", (tid,))
        db.execute('UPDATE runs SET ended=? WHERE id=?', (now(), run))

    elif op == 'task.accept':
        require(status == 'review' and field(data, 'checkpoint') == task['checkpoint'], 'BAD_STATE')
        verify_scope(db, project, task)
        db.execute("UPDATE tasks SET status='accepted' WHERE id=?", (tid,))
        note = task['checkpoint']

    elif op == 'task.return':
        require(status == 'review', 'BAD_STATE')
        note = field(data, 'note', 800)
        db.execute("UPDATE tasks SET status='interrupted' WHERE id=?", (tid,))

    elif op in ('run.checkpoint', 'run.interrupt', 'run.submit', 'task.recheck'):
        if op == 'task.recheck':
            require(status == 'interrupted' and not task['grant_to'], 'BAD_STATE')
        else:
            require(status == 'running' and field(data, 'run') == run and
                    one(db, 'SELECT session FROM runs WHERE id=?', (run,))['session'] == actor,
                    'NOT_CURRENT')
        note = field(data, 'note', 1200)
        checks = field(data, 'checks', 800)
        next_step = field(data, 'next', 800, op != 'run.submit')
        point = uid('C-')
        baseline = capture(db, project, scope)
        if op == 'task.recheck':
            require(data.get('reviewed') == digest(baseline), 'REVIEW_EXPIRED')
        db.execute('INSERT INTO checkpoints VALUES (?,?,?,?,?,?,?,?,?)',
                   (point, tid, run, note, checks, next_step, baseline, now(), actor))
        status = {'run.submit': 'review', 'run.interrupt': 'interrupted'}.get(op, status)
        db.execute('UPDATE tasks SET checkpoint=?,status=? WHERE id=?', (point, status, tid))
        if op in ('run.interrupt', 'run.submit'):
            db.execute('UPDATE runs SET ended=? WHERE id=?', (now(), run))
        result['checkpoint'] = point
    else:
        raise Problem('BAD_COMMAND')
    return result, note


def followup_for(db, rev):
    row = db.execute("SELECT result FROM events WHERE rev=? AND op='turn.record'", (rev,)).fetchone()
    return json.loads(row[0] or '{}').get('followup', {}) if row else {}


def event_list(db, task=None):
    query = '''SELECT rev,op,actor,task,run,note,created,
        CASE WHEN op IN ('turn.started','turn.observed','turn.incomplete','turn.resolve','context.ack')
            THEN json_extract(result,'$.anchor') END AS anchor
        FROM events'''
    if task is not None:
        return rows(db, query+' WHERE task=? ORDER BY rev DESC', (task,))
    return rows(db, query+' ORDER BY rev DESC')


def reminders(events):
    """Project gaps from explicit signals only. Never count unobserved conversations."""
    pending, starts, reports, closed, claims, held = {}, {}, set(), set(), {}, set()
    summarized = set()
    working = {}
    for event in reversed(events):
        run, op = event['run'], event['op']
        actor = event['actor']
        if op == 'work.begin':
            if actor in working:
                previous = working[actor]
                pending[previous] = (pending[previous][0], 'no_summary')
            working[actor] = event['rev']
            pending[event['rev']] = (event, 'work_pending')
        elif op in ('work.stop','work.exit') and actor in working:
            key = working[actor]
            pending[key] = (pending[key][0], 'no_summary')
        elif op in ('turn.record','turn.auto') and actor in working:
            pending.pop(working.pop(actor))
        elif op == 'turn.resolve':
            closed.add(event['anchor'])
        if not run:
            continue
        if op == 'run.claim':
            claims[run] = event
        elif op == 'task.hold':
            held.add(run)
        elif op == 'turn.started':
            anchor = event['rev']
            starts[run] = anchor
            pending[anchor] = (event, 'waiting')
        elif op in ('turn.observed', 'turn.incomplete'):
            anchor = event['anchor']
            if anchor in pending:
                pending[anchor] = (pending[anchor][0],
                    'incomplete' if op == 'turn.incomplete' else 'no_summary')
        elif op in ('turn.record','turn.auto'):
            reports.add(run)
            anchor = starts.get(run)
            if anchor:
                summarized.add(anchor)
    for run in held - reports - starts.keys():
        if run in claims:
            event = claims[run]
            pending[event['rev']] = (event, 'no_summary')
    return [dict(anchor=key, reason=why, task=e['task'], run=e['run'], session=e['actor'],
                 created=e['created']) for key,(e,why) in sorted(pending.items(), reverse=True)
            if key not in closed and not (why == 'no_summary' and key in summarized)]

