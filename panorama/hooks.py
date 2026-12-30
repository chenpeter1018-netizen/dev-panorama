"""Project-only client callbacks. Do not read transcripts or persist host payloads."""

import json
from contextlib import closing
from pathlib import Path

from .edition import DESKTOP, wrapper_command
from .enable import guarded, open_project
from .store import Problem, digest, require

CLIENTS = {
    'codex': ('Codex', '.codex/hooks.json'),
    'claude': ('Claude Code', '.claude/settings.local.json'),
}


def enabled_root(store, pid):
    store.project(pid)
    with closing(store.connect(store.catalog)) as db:
        require(
            db.execute("SELECT 1 FROM sqlite_master WHERE name='enabled'").fetchone(), 'ENABLE_FIRST'
        )
        row = db.execute('SELECT folder FROM enabled WHERE id=?', (pid,)).fetchone()
        require(row, 'ENABLE_FIRST')
        return Path(row[0])


def settings(client):
    require(client in CLIENTS, 'UNSUPPORTED_HOST')
    # A portable, root-relative command. No personal user paths in shared client files.
    runner = 'cmd.exe /d /c .panorama/project.cmd' if DESKTOP else 'python -I -B .panorama/project.py'
    command = runner + ' hook --client ' + client
    return {
        'hooks': {
            name: [{'hooks': [{'type': 'command', 'command': command, 'timeout': 15}]}]
            for name in ('UserPromptSubmit', 'Stop')
        }
    }


def configure(store, pid, client, install=False, folder=None):
    config = settings(client)
    root = enabled_root(store, pid)
    rel = CLIENTS[client][1]
    target = guarded(root, rel)
    result = {'path': rel, 'config': config, 'status': 'preview'}
    if not install:
        return result
    require(not store.readonly and root == Path(folder or '.').resolve(), 'WRONG_FOLDER')
    require(guarded(root, '.panorama/project.py').is_file(), 'ENABLE_FIRST')
    target.parent.mkdir(parents=True, exist_ok=True)
    guarded(root, rel)
    try:
        with target.open('x', encoding='utf8') as out:
            out.write(json.dumps(config, indent=2) + '\n')
        result['status'] = 'created'
    except FileExistsError:
        try:
            existing = json.loads(target.read_text(encoding='utf-8-sig'))
        except (ValueError, UnicodeError):
            existing = None
        result['status'] = 'present' if existing == config else 'merge-required'
    return result


def receive(store, pid, client, payload, profile, port):
    require(client in CLIENTS and isinstance(payload, dict), 'BAD_COMMAND')
    platform = CLIENTS[client][0]
    root = enabled_root(store, pid)
    name = payload.get('hook_event_name')
    session = payload.get('session_id')
    require(
        name in ('UserPromptSubmit', 'Stop') and isinstance(session, str) and 0 < len(session) <= 512,
        'BAD_COMMAND',
    )
    require(
        isinstance(payload.get('cwd'), str) and Path(payload['cwd']).resolve() == root, 'WRONG_FOLDER'
    )
    alias = client + '-' + digest(session)[:20]
    start = name == 'UserPromptSubmit'
    token = profile(store, pid, alias, start)
    actor = 'S-' + digest(pid + token)[:12]
    from .session import record

    with closing(store.open(pid)) as db:
        exists = db.execute('SELECT 1 FROM sessions WHERE id=?', (actor,)).fetchone()
    first = False
    if not exists and start:
        try:
            record(store, pid, token, 'session.register', platform=platform, agent='hook', ref=alias)
            first = True
        except Problem as exc:
            if exc.code != 'PROFILE_TAKEN':
                raise
    if start:
        record(store, pid, token, 'work.begin', note='UserPromptSubmit')
        if first:
            try:
                open_project(store, pid, port)
            except (Problem, OSError):
                pass
        message = (
            f'Dev Panorama {pid} / {platform} {actor}. Work start recorded. Use profile {alias} for this session, '
            'do not repeat begin or turn. Read AGENTS.md and the dev-panorama Skill. Verify resume, task grant and scope. '
            f'For authorized work use {wrapper_command()} -s {alias} finish --note "summary" '
            'before replying, with --task and --run for a held run. Never include secrets. Respect read-only requests and MCP scope.'
        )
        return {'hookSpecificOutput': {'hookEventName': name, 'additionalContext': message}}
    record(store, pid, token, 'work.stop', note='Stop')
    if any(g['session'] == actor and not g['run'] for g in store.state(pid)['reminders']):
        return {
            'systemMessage': 'Dev Panorama · 本轮尚无工作摘要，请在全景台核对。Review the missing summary on your dashboard.'
        }
    return {}
