"""Portable stdio configurations, no writes to host settings."""

import json
import subprocess
import sys
from contextlib import closing
from pathlib import Path

from .store import one, require, slug


def profile(store, pid, name):
    store.project(pid)
    folder = store.home / 'profiles' / pid
    path = folder / ('session-' + slug(name) + '.key')
    require(
        path.is_file()
        and not path.is_symlink()
        and path.resolve().is_relative_to(store.home)
        and path.stat().st_size <= 128,
        'SESSION_REQUIRED',
    )
    token = path.read_text(encoding='ascii').strip()
    require(len(token) >= 32, 'SESSION_REQUIRED')
    return token


def binding(store, pid, task=None, name=None, write=False):
    store.project(pid)
    require(not write or (name and task), 'BINDING_REQUIRED')
    require(name is None or task, 'BINDING_REQUIRED')
    token = profile(store, pid, name) if name is not None else None
    with closing(store.open(pid)) as db:
        if task is not None:
            require(isinstance(task, str), 'BAD_COMMAND')
            one(db, 'SELECT id FROM tasks WHERE id=?', (task,))
        actor = store.identify(db, token) if token else None
    return token, actor


def configuration(store, pid, task=None, name=None, write=False, check=False, with_map=False, with_handoff=False):
    require(not (with_handoff and task), 'PROJECT_MEMORY_ONLY')
    _, session = binding(store, pid, task, name, write)
    require(not (with_map and task and not name), 'SESSION_REQUIRED')
    args = [
        '-I',
        '-B',
        str(Path(__file__).resolve().with_name('bridge.py')),
        '--home',
        str(store.home),
        '-p',
        pid,
    ]
    if name is not None:
        args.extend(['-s', name])
    args.append('mcp')
    if with_handoff:
        args.append('--handoff')
    if with_map:
        args.append('--map')
    if task:
        args.extend(['--task', task])
    if write:
        args.append('--write')
    command = sys.executable

    def quote(obj):
        return json.dumps(obj, ensure_ascii=False)

    config = {'command': command, 'args': args}
    codex = '[mcp_servers.panorama]\ncommand = ' + quote(command) + '\nargs = ' + quote(args)
    # JSON arrays and quoted scalars are valid YAML. Keep the overlay independent from user settings.
    dsh = (
        '- insert:\n    - id: panorama-stdio\n      name: "@deepseek-ai/dsh-mcp-client"\n'
        '      config:\n        serverName: panorama\n        transport: stdio\n'
        '        command: ' + quote(command) + '\n        args: ' + quote(args)
    )
    result = {
        'project': pid,
        'task': task,
        'session': session,
        'write': write,
        'map': with_map,
        'handoff': with_handoff,
        'codex': codex,
        'claude': json.dumps({'mcpServers': {'panorama': {'type': 'stdio', **config}}}, indent=2, ensure_ascii=False),
        'dsh': dsh,
        'json': json.dumps({'mcpServers': {'panorama': config}}, indent=2, ensure_ascii=False),
    }
    if check:
        result['check'] = _self_check([command, *args], pid, task, name, write, with_map, with_handoff)
    return result


def _self_check(argv, pid, task, name, write, with_map, with_handoff):
    """Probe the generated bridge only. Never accept a command or config from the browser."""
    from .mcp import SUPPORTED, WRITES

    tool = 'panorama_task' if task else 'panorama_handoff' if with_handoff else 'panorama_queue'
    messages = [
        {
            'id': 1,
            'method': 'initialize',
            'params': {
                'protocolVersion': SUPPORTED[0],
                'capabilities': {},
                'clientInfo': {'name': 'panorama-self-check', 'version': 'D28'},
            },
        },
        {'method': 'notifications/initialized'},
        {'id': 2, 'method': 'tools/list'},
        {'id': 3, 'method': 'tools/call', 'params': {'name': tool, 'arguments': {}}},
    ]
    payload = ''.join(json.dumps(dict(jsonrpc='2.0', **m)) + '\n' for m in messages)
    try:
        proc = subprocess.run(
            argv,
            input=payload.encode(),
            capture_output=True,
            timeout=8,
            check=True,
            creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0),
        )
        replies = [json.loads(line) for line in proc.stdout.splitlines()]
        require([r['id'] for r in replies] == [1, 2, 3], 'CHECK_FAILED')
        hello, listing, call = [r['result'] for r in replies]
        require(hello['serverInfo']['name'] == 'dev-panorama' and not call['isError'], 'CHECK_FAILED')
        names = sorted(item['name'] for item in listing['tools'])
        expected = {'panorama_task', 'panorama_inspect'}
        if with_handoff:
            expected.add('panorama_handoff')
        if with_map:
            expected.add('panorama_locate')
        if not task:
            expected.add('panorama_queue')
        if name:
            expected.add('panorama_brief')
        if write:
            expected.update(WRITES)
        data = call['structuredContent']
        require(
            names == sorted(expected)
            and data['project'] == pid
            and (not task or data['task']['id'] == task),
            'CHECK_FAILED',
        )
        return {'tools': names, 'rev': data['rev'], 'read': tool, 'protocol': hello['protocolVersion']}
    except (OSError, subprocess.SubprocessError, KeyError, ValueError, TypeError) as exc:
        from .store import Problem

        raise Problem('CHECK_FAILED') from exc
