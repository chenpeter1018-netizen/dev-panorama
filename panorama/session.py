"""Explicit local work signals and optional supervised CLI sessions. No transcript capture."""

import os
import shutil
import subprocess
import uuid
from contextlib import closing
from pathlib import Path

from .enable import open_project, project_url
from .guide import resume
from .store import Problem, pack, require, revision

HOSTS = {'Codex': 'codex', 'Claude Code': 'claude', 'DeepSeek Harness': 'dsh', 'OpenCode': 'opencode'}


def executable(platform):
    require(platform in HOSTS, 'UNSUPPORTED_HOST')
    # Do not pick an executable from the selected project or a relative PATH entry.
    paths = os.pathsep.join(
        p for p in os.get_exec_path() if Path(p).is_absolute() and Path(p).resolve() != Path.cwd()
    )
    found = shutil.which(HOSTS[platform], path=paths)
    require(
        found and Path(found).is_absolute() and not Path(found).resolve().is_relative_to(Path.cwd()),
        'HOST_MISSING',
    )
    return found


def record(store, pid, token, op, **data):
    # These operations are append-only. Ownership is checked again by Store.apply.
    request = uuid.uuid4().hex
    for attempt in range(3):
        with closing(store.open(pid)) as db:
            rev = revision(db)
        try:
            return store.apply(
                pid, {'op': op, 'expected_rev': rev, 'request': request, 'data': data}, token=token
            )
        except Problem as exc:
            if exc.code != 'STALE' or attempt == 2:
                raise


def work(store, pid, args, profile):
    starting = args.action in ('begin', 'track')
    tracking = args.action == 'track'
    root = store.project(pid)['root']
    if tracking:
        with closing(store.connect(store.catalog)) as db:
            if db.execute("SELECT 1 FROM sqlite_master WHERE name='enabled'").fetchone():
                row = db.execute('SELECT folder FROM enabled WHERE id=?', (pid,)).fetchone()
                if row:
                    root = row[0]
        require(root and Path(root) == Path.cwd(), 'WRONG_FOLDER')
        command = executable(args.platform)
    if starting:
        require(not args.profile, 'PROFILE_TAKEN')
    name = 'work-' + uuid.uuid4().hex[:12] if starting else args.profile
    token = profile(store, pid, name, starting)

    if args.action == 'finish':
        require(bool(args.task) == bool(args.run), 'BAD_COMMAND')
        followup = {k: getattr(args, k) for k in ('checks','blockers','next') if getattr(args,k,None)}
        if getattr(args,'used',None) is not None:
            followup['used']=args.used
        if getattr(args,'model',None) is not None:
            followup['model']=args.model
        if getattr(args,'tokens',None) is not None:
            followup['tokens']=args.tokens
        result=record(store, pid, token, 'turn.record', note=args.note, task=args.task, run=args.run, **followup)
        from .documents import autosync
        receipt=autosync(store,pid)
        if receipt:result['documents']=receipt
        return result
    if args.action == 'turn':
        return record(store, pid, token, 'work.begin', note='turn')
    result = record(
        store, pid, token, 'session.register', platform=args.platform, agent=args.agent, ref=name
    )
    result.update(record(store, pid, token, 'work.begin', note=args.action))
    result.update(
        profile=name,
        platform=args.platform,
        url=project_url(pid, args.port),
        opened=False,
        context=resume(store, pid, token=token),
    )
    if not args.no_open:
        try:
            result.update(open_project(store, pid, args.port))
        except (OSError, Problem):
            result['warning'] = 'OPEN_FAILED'
    if tracking:
        print(pack(result), flush=True)
        code = None
        try:
            code = subprocess.call([command], env={**os.environ, 'PANORAMA_SESSION': name})
        finally:
            record(
                store,
                pid,
                token,
                'work.exit',
                note=f'exit {code}' if code is not None else 'launch failed or interrupted',
            )
        return {'profile': name, 'session': result['session'], 'exit': code}
    return result
