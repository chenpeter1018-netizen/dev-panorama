"""Local per-project navigation cache independent of task history and grants."""

import json
import os
import re
import stat
import tempfile
import threading
from collections import Counter
from contextlib import closing
from pathlib import Path, PurePosixPath

from .source_scan import EXTENSIONS, collect, dependencies
from .store import SENSITIVE, Problem, digest, now, one, pack, require
from .workspace import check_root, git, identity, normalize_scope, safe_path

VERSION = 2
MAX_FILE = 512 * 1024
MAX_BYTES = 64 * 1024 * 1024
MAX_FILES = 3000
MAX_CACHE = 32 * 1024 * 1024
RULES = 'panorama-map.json'
SKIP = {
    'node_modules',
    'vendor',
    'dist',
    'build',
    'target',
    'coverage',
    'out',
    'venv',
    '__pycache__',
    'generated',
    'third_party',
    'bower_components',
}
PRIVATE = re.compile(
    r'(?i)(?:^|[._ -])(?:secrets?|credentials?|passwords?|tokens?|private|keys?|api[_-]?keys?|authdata|id_rsa|keystore)(?:$|[._ -])'
)
BUILD_LOCK = threading.Lock()


def _paths(store, pid):
    project = store.project(pid)
    require(project['root'], 'NO_ROOT')
    root = Path(project['root'])
    require(check_root(root) == str(root), 'UNSAFE_PATH')
    target = store.home / ('source-' + pid + '.json')
    require(not target.is_symlink() and not target.is_junction(), 'UNSAFE_PATH')
    return root, target


def _identity(info):
    return [*identity(info), info.st_ctime_ns]


def inventory(root, home, *, include=None):
    """Collect file identities but never open sources when just checking freshness."""
    names = set(git(root, 'ls-files', '--cached', '--others', '--exclude-standard', '-z').split(b'\0'))
    names.difference_update(
        git(root, 'ls-files', '--cached', '--ignored', '--exclude-standard', '-z').split(b'\0')
    )
    listing = {}
    skipped = 0
    size = 0
    for raw in sorted(names):
        try:
            rel = raw.decode('utf-8')
            name = PurePosixPath(rel)
            if (
                rel != RULES
                and name.suffix.lower() not in EXTENSIONS
                and name.name.lower() != 'skill.md'
                and not (include and include(name))
            ):
                continue
            require(rel == normalize_scope(rel) and not SENSITIVE.search(rel), 'UNSAFE_PATH')
            require(
                not any(
                    p.startswith('.') or p.casefold() in SKIP or PRIVATE.search(p) for p in name.parts
                ),
                'UNSAFE_PATH',
            )
            require(not rel.endswith(('.min.js', '.min.css', '.d.ts')), 'UNSAFE_PATH')
            path = safe_path(root, rel)
            if path is None:
                continue
            require(not path.is_relative_to(home), 'UNSAFE_PATH')
            info = path.stat()
            require(stat.S_ISREG(info.st_mode) and info.st_size <= MAX_FILE, 'UNSAFE_PATH')
        except (OSError, ValueError, Problem, RuntimeError):
            skipped += 1
            continue
        size += info.st_size
        require(len(listing) < MAX_FILES and size <= MAX_BYTES, 'MAP_TOO_LARGE')
        listing[rel] = _identity(info)
    return listing, skipped


def read_source(root, rel, expected):
    try:
        path = safe_path(root, rel)
        require(path is not None, 'WORKTREE_CHANGED')
        with path.open('rb') as f:
            info = os.fstat(f.fileno())
            # Windows stat and fstat report different ctime values. Compare each against its own baseline.
            require(
                info.st_nlink == 1
                and list(identity(info)) == expected[:4]
                and _identity(path.stat()) == expected,
                'WORKTREE_CHANGED',
            )
            raw = f.read(MAX_FILE + 1)
            require(
                len(raw) == info.st_size
                and _identity(os.fstat(f.fileno())) == _identity(info)
                and _identity(path.stat()) == expected,
                'WORKTREE_CHANGED',
            )
            return raw
    except OSError as exc:
        raise Problem('WORKTREE_CHANGED') from exc


def rules(raw):
    try:
        value = json.loads(raw)
        require(type(value) is dict and value.get('version') == 1, 'BAD_MAP_RULES')
        modules = value.get('modules')
        require(isinstance(modules, list) and len(modules) <= 120, 'BAD_MAP_RULES')
        ids = set()
        for m in modules:
            require(
                isinstance(m, dict) and set(m) <= {'id', 'name', 'en', 'files', 'keywords', 'focus'},
                'BAD_MAP_RULES',
            )
            require(
                isinstance(m.get('id'), str)
                and re.fullmatch('[a-z][a-z0-9_-]{0,39}', m['id'])
                and m['id'] not in ids,
                'BAD_MAP_RULES',
            )
            ids.add(m['id'])
            for field in ('name', 'en', 'focus'):
                text = m.get(field, m['id'])
                require(
                    isinstance(text, str)
                    and re.fullmatch(r'[\w ./$+-]{1,80}', text)
                    and not SENSITIVE.search(text),
                    'BAD_MAP_RULES',
                )
            paths = m.get('files')
            require(
                isinstance(paths, list)
                and 0 < len(paths) <= 120
                and all(p == normalize_scope(p) and not SENSITIVE.search(p) for p in paths),
                'BAD_MAP_RULES',
            )
            words = m.get('keywords', [])
            require(
                isinstance(words, list)
                and len(words) <= 40
                and all(
                    isinstance(w, str)
                    and re.fullmatch(r'[\w ./+-]{2,60}', w)
                    and not SENSITIVE.search(w)
                    for w in words
                ),
                'BAD_MAP_RULES',
            )
        return modules
    except (ValueError, RecursionError, Problem) as exc:
        raise Problem('BAD_MAP_RULES') from exc


def _cache(path, root):
    try:
        if not path.is_file() or path.stat().st_size > MAX_CACHE or path.stat().st_nlink != 1:
            return None
        data = json.loads(path.read_bytes())
        if (
            isinstance(data, dict)
            and data.get('version') == VERSION
            and data.get('project_root') == digest(str(root))
            and isinstance(data.get('sources'), dict)
            and isinstance(data.get('listing'), dict)
            and data.get('checksum') == digest(pack({k: v for k, v in data.items() if k != 'checksum'}))
        ):
            return data
    except (OSError, ValueError, RecursionError):
        pass
    return None


def build(store, pid, full=False):
    require(not store.readonly, 'READ_ONLY')
    with BUILD_LOCK:
        root, target = _paths(store, pid)
        listing, skipped = inventory(root, store.home)
        old = None if full else _cache(target, root)
        parsed = {}
        modules = []
        reused = 0
        for rel, mark in listing.items():
            if rel == RULES:
                modules = rules(read_source(root, rel, mark))
            elif old and old['listing'].get(rel) == mark and rel in old['sources']:
                parsed[rel] = old['sources'][rel]
                reused += 1
            else:
                parsed[rel] = collect(rel, read_source(root, rel, mark))
        removed = len(old['sources'].keys() - parsed.keys()) if old else 0
        # Resolve against the new set even when a previously missing target was added.
        for path, item in parsed.items():
            item['deps'] = dependencies(path, item, parsed)
            item['usedBy'] = []
        for path, item in parsed.items():
            for dep in item['deps']:
                parsed[dep]['usedBy'].append(path)
        require((listing, skipped) == inventory(root, store.home), 'WORKTREE_CHANGED')
        stats = {
            'built': now(),
            'files': len(parsed),
            'reused': reused,
            'parsed': len(parsed) - reused,
            'removed': removed,
            'skipped': skipped,
            'symbols': sum(len(f['symbols']) for f in parsed.values()),
            'partial': sum(
                f['mode'] in ('file', 'unparsed') or f.get('limited', False) for f in parsed.values()
            ),
        }
        data = {
            'version': VERSION,
            'project_root': digest(str(root)),
            'listing': listing,
            'sources': parsed,
            'modules': modules,
            'stats': stats,
        }
        data['checksum'] = digest(pack(data))
        raw = pack(data).encode()
        require(len(raw) <= MAX_CACHE, 'MAP_TOO_LARGE')
        fd, temp = tempfile.mkstemp(dir=store.home, prefix='source-', suffix='.tmp')
        try:
            with os.fdopen(fd, 'wb') as handle:
                handle.write(raw)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temp, target)
        finally:
            Path(temp).unlink(missing_ok=True)
        return {'project': pid, 'status': 'ready', **stats}


def _inside(path, scope):
    return not scope or path == scope or path.startswith(scope + '/')


def checks(files):
    # Never execute arbitrary commands or read scripts from package manifests.
    commands = []
    for path in files:
        if re.fullmatch(r'(?:[\w][\w.-]*/)*test_[\w]+\.py', path):
            parent = path.rpartition('/')[0] or '.'
            commands.append(
                'python -B -m unittest discover -s ' + parent + ' -p ' + PurePosixPath(path).name
            )
    return commands[:8]


def _groups(data, files):
    """Prefer configured groups. Fallback to real directories without inferring their purpose."""
    groups = []
    assigned = set()
    for rule in data['modules']:
        paths = [p for p in rule['files'] if p in files]
        if paths:
            groups.append({'name': rule['id'], **rule, 'files': paths, 'custom': True})
            assigned.update(paths)
    by_dir = {}
    for path in files:
        if path not in assigned:
            directory = path.rpartition('/')[0] or '.'
            by_dir.setdefault(directory, []).append(path)
    for directory, paths in by_dir.items():
        paths.sort(key=lambda p: (not files[p]['entry'], p))
        groups.append({'id': 'dir:' + directory, 'name': directory, 'files': paths, 'custom': False})
    return groups


def _route(task, groups, files):
    if not task:
        return None
    title, scope = task['title'].casefold().replace(chr(92), '/'), task['scope']
    counts = Counter(PurePosixPath(p).name.casefold() for p in files)

    def mentioned(value):
        return (
            re.search(r'(?<![a-z0-9_./-])' + re.escape(value) + r'(?![a-z0-9_./-])', title) is not None
        )

    scored = []
    for group in groups:
        paths = group['files']
        words = group.get('keywords', [])
        explicit = next((p for p in paths if '/' in p and mentioned(p.casefold())), None)
        match = explicit or next(
            (
                p
                for p in paths
                if counts[PurePosixPath(p).name.casefold()] == 1
                and mentioned(PurePosixPath(p).name.casefold())
            ),
            None,
        )
        symbol = next(
            (
                p
                for p in paths
                if any(len(s['name']) > 3 and s['name'].casefold() in title for s in files[p]['symbols'])
            ),
            None,
        )
        exact = next((p for p in paths if scope and _inside(p, scope)), None)
        word = any(w.casefold() in title for w in words)
        if match or symbol or exact or word:
            reason = 'path' if match else 'symbol' if symbol else 'keyword' if word else 'scope'
            score = (
                32 * bool(explicit)
                + 16 * bool(match)
                + 8 * bool(symbol)
                + 4 * word
                + 2 * bool(exact)
                + int(scope in paths)
            )
            scored.append((score, group, reason, match or symbol or exact))
    if not scored:
        return {'task': task['id'], 'reason': 'none', 'paths': []}
    _, group, reason, target = max(scored, key=lambda row: row[0])
    paths = group['files']
    focused = next(
        (p for p in paths if any(s['name'] == group.get('focus') for s in files[p]['symbols'])), None
    )
    selected = target if target and reason != 'scope' else focused or target or paths[0]
    return {
        'task': task['id'],
        'reason': reason,
        'group': group['id'],
        'selected': selected,
        'paths': paths[:20],
    }


def _task(store, pid, task):
    require(isinstance(task, str), 'BAD_COMMAND')
    with closing(store.open(pid)) as db:
        return one(
            db,
            """SELECT t.id,t.title,t.scope,t.status,t.run,t.grant_to,r.session FROM tasks t
                   LEFT JOIN runs r ON r.id=t.run WHERE t.id=?""",
            (task,),
        )


def read_map(store, pid, task=None, *, check=False, restricted=False, actor=None):
    root, target = _paths(store, pid)
    record = _task(store, pid, task) if task is not None else None
    scope = None
    if restricted:
        require(
            actor
            and record
            and record['scope']
            and (
                record['grant_to'] == actor
                or (record['status'] == 'running' and record['session'] == actor)
            ),
            'GRANT_REQUIRED',
        )
        scope = record['scope']
    data = _cache(target, root)
    result = {'project': pid, 'status': 'missing'}
    if not data:
        return result
    listing, skipped = inventory(root, store.home)
    stats = data['stats']
    current = listing == data['listing'] and skipped == stats['skipped']
    result.update(status='ready' if current else 'stale', built=stats['built'])
    if not current or check:
        return result
    sources = {p: s for p, s in data['sources'].items() if _inside(p, scope)}
    files = {p: {k: v for k, v in source.items() if k != 'refs'} for p, source in sources.items()}
    if restricted:
        for item in files.values():
            for key in ('deps', 'usedBy'):
                item[key] = [d for d in item[key] if d in files]
        data = {**data, 'modules': []}
    groups = _groups(data, files)
    route = _route(record, groups, files)
    for group in groups:
        group.pop('keywords', None)
        paths = group['files']
        related = sorted({p for path in paths for p in files[path]['usedBy'] if files[p]['test']})
        group['checks'] = checks(paths) or checks(related)
    if not restricted:
        result.update(stats)
    else:
        # A concurrent handoff or revocation during the Git scan invalidates this answer.
        require(_task(store, pid, task) == record, 'GRANT_REQUIRED')
    return {**result, 'files': files, 'groups': groups, 'route': route}


def locate(store, pid, task=None, query='', *, restricted=False, actor=None):
    """Small response for an AI client, never the complete source index."""
    require(isinstance(query, str) and len(query) <= 160, 'BAD_COMMAND')
    data = read_map(store, pid, task, restricted=restricted, actor=actor)
    if data['status'] != 'ready':
        return data
    files, groups, route = data['files'], data['groups'], data['route']
    q = query.strip().casefold()
    items = []
    by_file = {}
    modules = {}
    exact_modules = {}
    for g in groups:
        matches = q and g.get('custom') and any(
            q in g.get(key, '').casefold() for key in ('name', 'en', 'id')
        )
        # Prefer a matching module as a whole. Its focus symbol can be in any member file.
        if matches and g['files'] and any(
            q == alias.strip().casefold()
            for key in ('name', 'en', 'id')
            for alias in g.get(key, '').split(' / ')
        ):
            for path in g['files']:
                exact_modules.setdefault(path, g)
        for path in g['files']:
            if matches:
                modules.setdefault(path, g)
            if path not in by_file or (not q and route and g['id'] == route.get('group')):
                by_file[path] = g
    modules.update(exact_modules)
    by_file.update(modules)
    for path, info in files.items():
        selected = route and path == route.get('selected')
        symbols = [s for s in info['symbols'] if q and q in s['name'].casefold()]
        group = by_file[path]
        if q:
            if q not in path.casefold() and not symbols and path not in modules:
                continue
            score = (
                10 * (q == path.casefold())
                + 8 * any(s['name'].casefold() == q for s in symbols)
                + 3 * bool(symbols)
                + 2 * (path in modules and any(s['name'] == group.get('focus') for s in info['symbols']))
                + (path in modules and path == group['files'][0])
                + 3 * (path in exact_modules)
            )
        elif route:
            if path not in route['paths'] and not selected:
                continue
            score = 30 if selected else 20 - route['paths'].index(path)
        else:
            if not info['entry']:
                continue
            score = 1
        if group and not symbols:
            symbols = sorted(info['symbols'], key=lambda s: s['name'] != group.get('focus'))
        row = {
            'path': path,
            'mode': info['mode'],
            'symbols': (symbols or info['symbols'])[:10],
            'dependencies': info['deps'][:10],
            'used_by': info['usedBy'][:10],
        }
        items.append((score, row))
    items.sort(key=lambda t: -t[0])
    chosen = [item for _, item in items[:10]]
    selected = by_file[chosen[0]['path']] if chosen else None
    return {
        'project': pid,
        'status': 'ready',
        'built': data['built'],
        'route': route,
        'matches': len(items),
        'results': chosen,
        'checks': selected['checks'] if selected else [],
    }
