"""Read-only discovery and a portable handoff, without credentials or raw history."""

import os
import shlex
import sys
from contextlib import closing
from pathlib import Path

from .edition import DESKTOP, wrapper_command
from .store import one, revision, rows


def launch(store, project=None):
    enabled = False
    if project is not None:
        store.project(project)
        with closing(store.connect(store.catalog)) as db:
            if db.execute("SELECT 1 FROM sqlite_master WHERE name='enabled'").fetchone():
                enabled = bool(db.execute('SELECT 1 FROM enabled WHERE id=?', (project,)).fetchone())
    bridge = Path(__file__).resolve().with_name('bridge.py')
    cmd = [sys.executable, '-I', '-B', str(bridge), '--home', str(store.home)]
    if project:
        cmd.extend(['-p', project])
    if os.name == 'nt':
        base = '& ' + ' '.join("'" + token.replace("'", "''") + "'" for token in cmd)
    else:
        base = shlex.join(cmd)
    return {
        'project': project,
        'base': base,
        **({'entry': wrapper_command()} if DESKTOP else {}),
        'enabled': enabled,
        'shell': 'PowerShell' if os.name == 'nt' else 'sh',
    }


def resume(store, pid, task=None, *, token=None):
    project = store.project(pid)
    with closing(store.open(pid)) as db:
        db.execute('BEGIN')
        from .planning import saved
        plan = saved(db)
        if plan:
            project['vision'] = plan['spec']['vision']
        result = {
            'project': pid,
            'name': project['name'],
            'vision': project['vision'],
            'rev': revision(db),
            'repository_bound': bool(project['root']),
            'read_only': True,
        }
        from .workflow import summary, task_step
        if not task:
            workflow=summary(db)
            if workflow:
                result["workflow"]=workflow
            from .capabilities import selection
            selected=selection(db)
            if selected:
                result['capabilities']=selected
            if token:
                from .receipts import offer
                offer(db, store.identify(db, token), result)
            notes = rows(
                db,
                """SELECT e.rev,e.note,e.created,e.actor,s.platform,s.agent
                FROM events e JOIN sessions s ON s.id=e.actor
                WHERE e.op='turn.record' AND e.task IS NULL ORDER BY e.rev DESC LIMIT 1""",
            )
            result['project_summary'] = notes[0] if notes else None
            result['tasks'] = rows(
                db,
                "SELECT id,title,status FROM tasks WHERE status!='accepted' ORDER BY position,id LIMIT 20",
            )
            return result
        item = one(
            db, 'SELECT id,title,status,scope,run,checkpoint,grant_to FROM tasks WHERE id=?', (task,)
        )
        from .store import request_changes
        result.update(request_changes(db, item))
        result['task'] = item
        step = task_step(db, task)
        if step:
            result['workflow_step'] = step

        def who(sid):
            if sid:
                return one(db, 'SELECT id,platform,agent FROM sessions WHERE id=?', (sid,))

        result['grantee'] = who(item['grant_to'])
        if item['run']:
            run = one(db, 'SELECT id,session,previous,ended FROM runs WHERE id=?', (item['run'],))
            result['last_worker'] = who(run['session'])
            result['active_run'] = (
                run['id'] if not run['ended'] and item['status'] == 'running' else None
            )
            reports = rows(
                db,
                """SELECT op,note,rev FROM events WHERE run=? AND op IN ('turn.record','turn.auto')
                    ORDER BY rev DESC LIMIT 1""",
                (run['id'],),
            )
            result['summary'] = reports[0] if reports else None
        points = rows(
            db,
            'SELECT id,run,note,checks,next,actor,created FROM checkpoints WHERE task=? ORDER BY rowid DESC LIMIT 1',
            (task,),
        )
        if points:
            result['checkpoint'] = {**points[0], 'previous_run': points[0]['run'] != item['run']}
        return result
