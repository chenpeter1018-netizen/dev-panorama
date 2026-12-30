"""Bounded project evidence for architecture documents. Never execute the selected project."""

import ast
import hashlib
import json
import os
import re
import stat
import tomllib
from collections import Counter
from contextlib import closing
from pathlib import Path, PurePosixPath

from . import source_map as sm
from .hooks import enabled_root
from .source_scan import EXTENSIONS, collect, dependencies
from .store import SENSITIVE, Problem, digest, pack, require
from .workspace import check_root, normalize_scope, safe_path

LANGUAGES = {
    '.py': 'Python',
    '.js': 'JavaScript',
    '.mjs': 'JavaScript',
    '.cjs': 'JavaScript',
    '.jsx': 'JavaScript',
    '.ts': 'TypeScript',
    '.tsx': 'TypeScript',
    '.mts': 'TypeScript',
    '.vue': 'Vue',
    '.svelte': 'Svelte',
    '.html': 'HTML',
    '.css': 'CSS',
    '.scss': 'SCSS',
    '.php': 'PHP',
    '.rs': 'Rust',
    '.java': 'Java',
    '.go': 'Go',
    '.cs': 'C#',
    '.c': 'C',
    '.h': 'C/C++',
    '.cpp': 'C++',
    '.swift': 'Swift',
    '.kt': 'Kotlin',
    '.dart': 'Dart',
    '.rb': 'Ruby',
    '.sql': 'SQL',
    '.sh': 'Shell',
    '.ps1': 'PowerShell',
    '.wxml': 'WXML',
    '.wxss': 'WXSS',
}
MANIFESTS = {
    'package.json',
    'requirements.txt',
    'pyproject.toml',
    'composer.json',
    'go.mod',
    'cargo.toml',
}
# Only recognizable package names are retained. No arbitrary source strings, URLs or credentials.
STACK = {
    'ui': {
        'react': 'React',
        'vue': 'Vue',
        'svelte': 'Svelte',
        '@angular/core': 'Angular',
        'next': 'Next.js',
        'nuxt': 'Nuxt',
    },
    'server': {
        'express': 'Express',
        'koa': 'Koa',
        'fastify': 'Fastify',
        '@nestjs/core': 'NestJS',
        'hono': 'Hono',
        'node:http': 'Node.js HTTP',
        'http': 'Node.js HTTP',
        'http.server': 'Python HTTP',
        'fastapi': 'FastAPI',
        'flask': 'Flask',
        'django': 'Django',
        'starlette': 'Starlette',
        'aiohttp': 'aiohttp',
        'net/http': 'Go HTTP',
        'laravel/framework': 'Laravel',
        'axum': 'Axum',
        'actix-web': 'Actix Web',
    },
    'database': {
        'sqlite3': 'SQLite',
        'sqlite': 'SQLite',
        'better-sqlite3': 'SQLite',
        'node:sqlite': 'SQLite',
        'aiosqlite': 'SQLite',
        'rusqlite': 'SQLite',
        'pg': 'PostgreSQL',
        'postgres': 'PostgreSQL',
        'psycopg': 'PostgreSQL',
        'psycopg2': 'PostgreSQL',
        'psycopg2-binary': 'PostgreSQL',
        'asyncpg': 'PostgreSQL',
        'mysql': 'MySQL',
        'mysql2': 'MySQL',
        'pymysql': 'MySQL',
        'mysql.connector': 'MySQL',
        'mysql-connector-python': 'MySQL',
        'pymongo': 'MongoDB',
        'mongodb': 'MongoDB',
        'mongoose': 'MongoDB',
        'redis': 'Redis',
        'ioredis': 'Redis',
    },
    'data': {
        'sqlalchemy': 'SQLAlchemy',
        '@prisma/client': 'Prisma',
        'typeorm': 'TypeORM',
        'sequelize': 'Sequelize',
        'gorm.io/gorm': 'GORM',
    },
}
PACKAGES = {name: (kind, product) for kind, items in STACK.items() for name, product in items.items()}


def root_for(store, pid):
    project = store.project(pid)
    try:
        root = enabled_root(store, pid)
    except Problem as exc:
        if exc.code != 'ENABLE_FIRST' or not project['root']:
            raise
        root = Path(project['root'])
    require(
        root.is_dir()
        and root.resolve(strict=True) == root
        and root.parent != root
        and root != Path.home()
        and not root.is_relative_to(store.home)
        and (not project['root'] or Path(project['root']) == root),
        'UNSAFE_PATH',
    )
    if project['root'] or (root / '.git').exists():
        require(check_root(root) == str(root), 'UNSAFE_PATH')
    return root


def extra(path):
    return path.name.lower() in MANIFESTS or path.suffix.lower() in ('.sql', '.prisma')


def files_for(root, home):
    if (root / '.git').exists():
        return sm.inventory(root, home, include=extra)
    # New folders can be documented before their first Git commit.
    listing = {}
    todo = [root]
    skipped = total = visited = 0
    while todo:
        folder = todo.pop()
        if folder != root:
            require(safe_path(root, folder.relative_to(root).as_posix()) == folder, 'WORKTREE_CHANGED')
        with os.scandir(folder) as entries:
            for entry in entries:
                visited += 1
                require(visited <= 24000, 'MAP_TOO_LARGE')
                path = Path(entry.path)
                rel = path.relative_to(root).as_posix()
                if (
                    entry.name.startswith('.')
                    or entry.name.casefold() in sm.SKIP
                    or sm.PRIVATE.search(entry.name)
                    or SENSITIVE.search(rel)
                ):
                    continue
                try:
                    if path.is_symlink() or path.is_junction() or path.is_relative_to(home):
                        continue
                    if entry.is_dir(follow_symlinks=False):
                        if not (path / '.git').exists() and normalize_scope(rel) == rel:
                            todo.append(path)
                        continue
                    if not (
                        extra(path)
                        or rel == sm.RULES
                        or path.suffix.lower() in EXTENSIONS
                        or path.name.lower() == 'skill.md'
                    ):
                        continue
                    if rel.endswith(('.min.js', '.min.css', '.d.ts')):
                        continue
                    require(safe_path(root, rel) == path, 'UNSAFE_PATH')
                    info = path.stat()
                    require(stat.S_ISREG(info.st_mode) and info.st_size <= sm.MAX_FILE, 'UNSAFE_PATH')
                except (Problem, OSError, ValueError):
                    skipped += 1
                    continue
                total += info.st_size
                require(len(listing) < sm.MAX_FILES and total <= sm.MAX_BYTES, 'MAP_TOO_LARGE')
                listing[rel] = sm._identity(info)
    return dict(sorted(listing.items())), skipped


def manifest(name, text):
    if name in ('package.json', 'composer.json'):
        data = json.loads(text)
        return list(data.get('dependencies', {})) + list(data.get('require', {}))
    if name in ('pyproject.toml', 'cargo.toml'):
        data = tomllib.loads(text)
        return [
            *data.get('project', {}).get('dependencies', []),
            *data.get('tool', {}).get('poetry', {}).get('dependencies', {}),
            *data.get('dependencies', {}),
        ]
    return [line.strip() for line in text.splitlines() if not line.strip().startswith(('#', '-', '//'))]


def imports(path, text):
    ext = path.suffix.lower()
    if path.name.lower() in MANIFESTS:
        for dep in manifest(path.name.lower(), text):
            name = re.split(r'[\s\[~=<>!;]', str(dep), 1)[0].lower()
            if name in PACKAGES:
                yield name, 'declared', 0
        return
    if ext == '.py':
        tree = ast.parse(text)
        aliases = {}
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    aliases[alias.asname or alias.name] = alias.name
                    yield alias.name, 'import', node.lineno
            if isinstance(node, ast.ImportFrom) and not node.level and node.module:
                yield node.module, 'import', node.lineno
                for alias in node.names:
                    aliases[alias.asname or alias.name] = node.module + '.' + alias.name
                    if node.module == 'http' and alias.name == 'server':
                        yield 'http.server', 'import', node.lineno
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and isinstance(node.func, (ast.Name, ast.Attribute)):
                name = ast.unparse(node.func)
                first, _, rest = name.partition('.')
                owner, _, method = (
                    aliases.get(first, first) + '.' + rest if rest else aliases.get(first, '')
                ).rpartition('.')
                if method in ('connect', 'MongoClient', 'Redis') and owner in STACK['database']:
                    yield owner, 'call', node.lineno
        return
    if ext in ('.js', '.mjs', '.cjs', '.jsx', '.ts', '.tsx', '.mts', '.vue', '.svelte'):
        # Restrict to module declaration forms. Avoid matching prose and commented imports.
        text = re.sub(r'/\*.*?\*/', lambda m: '\n' * m[0].count('\n'), text, flags=re.DOTALL)
        for number, line in enumerate(text.splitlines(), 1):
            hit = re.match(
                r"""^\s*(?:import\s+(?:[^;'"]*?\s+from\s*)?|(?:const|let|var)\s+[^=;]+=\s*(?:require|import)\s*\(\s*|require\s*\(\s*)['"]([^'"]+)['"]""",
                line,
            )
            if hit:
                yield hit[1], 'import', number
    elif ext == '.prisma':
        for number, line in enumerate(text.splitlines(), 1):
            hit = re.match(r'^\s*provider\s*=\s*"(sqlite|postgresql|mysql|mongodb)"', line)
            if hit:
                yield 'postgres' if hit[1] == 'postgresql' else hit[1], 'declared', number
    elif ext == '.go' and re.search(r'(?m)^\s*(?:import\s+)?"net/http"', text):
        yield 'net/http', 'import', 0


def describe(path, raw):
    item = collect(path.as_posix(), raw)
    item = {k: item[k] for k in ('test', 'entry', 'refs')}
    item['test'] |= any(
        p.lower() in ('test', 'tests', 'fixtures', '__tests__', 'spec') for p in path.parts[:-1]
    )
    item['matches'] = {}
    if item['test']:
        return item
    if path.name.lower() in (
        'server.py',
        'server.js',
        'server.ts',
        'app.ts',
        'app.tsx',
        'index.php',
        'wsgi.py',
        'asgi.py',
    ):
        item['entry'] = True
    try:
        for name, kind, line in imports(path, raw.decode('utf-8-sig')):
            if path.suffix.lower() == '.py':
                if name == 'http' or (name.startswith('http.') and name != 'http.server'):
                    continue
                if name not in PACKAGES:
                    name = name.partition('.')[0]
            if name in PACKAGES and (name not in item['matches'] or kind == 'call'):
                item['matches'][name] = (kind, line)
    except (UnicodeError, ValueError, TypeError, AttributeError, RecursionError, SyntaxError):
        item['partial'] = True
    return item


def cache_for(store, pid):
    with closing(store.open(pid)) as db:
        if db.execute("SELECT 1 FROM sqlite_master WHERE name='doc_cache'").fetchone():
            row = db.execute('SELECT summary FROM doc_cache WHERE version=1').fetchone()
            if row:
                try:
                    result = json.loads(row[0])
                    if isinstance(result, dict):
                        return result
                except (ValueError, RecursionError):
                    pass
    return {}


def scan(store, pid, *, remember=False, hashes=None, metrics=None):
    root = root_for(store, pid)
    listing, skipped = files_for(root, store.home)
    files = {}
    modules = []
    settings = {}
    evidence = {}
    languages = Counter()
    tests = partial = parsed = 0
    # Version comparisons need content and evidence from exactly the same read.
    cache = cache_for(store, pid) if hashes is None else {}
    for rel, mark in listing.items():
        path = PurePosixPath(rel)
        raw = None
        if hashes is not None:
            raw = sm.read_source(root, rel, mark)
            hashes[rel] = hashlib.sha256(raw).hexdigest()
        if rel == sm.RULES:
            if raw is None:
                raw = sm.read_source(root, rel, mark)
            modules = sm.rules(raw)
            settings = json.loads(raw).get('architecture', {})
            continue
        if metrics is not None and path.suffix.lower() in LANGUAGES:
            raw = raw if raw is not None else sm.read_source(root, rel, mark)
            try:
                source = raw.decode("utf-8-sig")
                if "\0" not in source:
                    metrics(LANGUAGES[path.suffix.lower()], source)
            except UnicodeError:
                metrics(None, "")
        item = cache.get(rel)
        fingerprint = digest(pack([str(root), rel, mark]))
        if not isinstance(item, dict) or item.get('stamp') != fingerprint:
            parsed += 1
            item = describe(path, raw if raw is not None else sm.read_source(root, rel, mark))
            item['stamp'] = fingerprint
        files[rel] = item
        if item['test']:
            tests += 1
            continue
        ext = path.suffix.lower()
        if ext in LANGUAGES:
            languages[LANGUAGES[ext]] += 1
        partial += bool(item.get('partial'))
        for name, (kind, line) in item['matches'].items():
            layer, product = PACKAGES[name]
            old = evidence.get((layer, product))
            weights = {'declared': 0, 'import': 1, 'call': 2}
            if not old or weights[kind] > weights[old['kind']]:
                evidence[layer, product] = {
                    'layer': layer,
                    'name': product,
                    'path': rel,
                    'line': line,
                    'kind': kind,
                }
    require((listing, skipped) == files_for(root, store.home), 'WORKTREE_CHANGED')
    if remember and (parsed or len(cache) != len(files)):
        require(not store.readonly, 'READ_ONLY')
        raw = pack(files)
        if len(raw.encode()) <= sm.MAX_CACHE:
            with closing(store.open(pid)) as db:
                db.execute(
                    'CREATE TABLE IF NOT EXISTS doc_cache(version INTEGER PRIMARY KEY,summary TEXT)'
                )
                db.execute('INSERT OR REPLACE INTO doc_cache VALUES(1,?)', (raw,))
    groups = sm._groups({'modules': modules}, files)
    entries = [k for k, v in files.items() if v['entry'] and not v['test']]
    edges = [
        (k, d)
        for k, v in files.items()
        if not v['test']
        for d in dependencies(k, v, files)
        if not files[d]['test']
    ]
    return {
        'languages': dict(languages.most_common()),
        'evidence': [evidence[k] for k in sorted(evidence)],
        'entries': entries,
        'groups': groups,
        'edges': edges,
        'files': len(files),
        'paths': set(files),
        'parsed': parsed,
        'tests': tests,
        'partial': partial,
        'skipped': skipped,
        'settings': settings,
        'git': (root / '.git').exists(),
    }
