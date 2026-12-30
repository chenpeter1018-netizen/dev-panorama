"""Bounded static metadata extraction. Never import or execute project code."""

import ast
import posixpath
import re
from pathlib import PurePosixPath

from .store import SENSITIVE

SCRIPT = ('.js', '.mjs', '.cjs', '.jsx', '.ts', '.tsx', '.mts', '.vue', '.svelte')
EXTENSIONS = {
    '.py',
    *SCRIPT,
    '.html',
    '.css',
    '.scss',
    '.go',
    '.java',
    '.rs',
    '.php',
    '.swift',
    '.kt',
    '.c',
    '.cpp',
    '.cs',
    '.h',
    '.rb',
    '.dart',
    '.sh',
    '.ps1',
    '.wxml',
    '.wxss',
}
ENTRY = {
    'index.html',
    'main.py',
    '__main__.py',
    'app.py',
    'manage.py',
    'main.go',
    'main.rs',
    'main.dart',
    'app.js',
    'index.js',
    'index.ts',
    'main.js',
    'main.ts',
    'main.tsx',
    'index.tsx',
    'main.jsx',
    'main.php',
    'skill.md',
}
MAX_SYMBOLS = 300
ROUTE = re.compile(r'/[\w./{}:<>\-]{1,150}')
WEB_DEF = re.compile(
    r'^\s*(?:export\s+)?(?:default\s+)?(?:declare\s+)?(?:abstract\s+)?(?:async\s+)?'
    r'(?:(class|function|interface|enum|type)\s*\*?\s+|(?:let|const|var)\s+)([\w$]+)'
)
WEB_IMPORT = re.compile(
    r"""(?:\bfrom\s*|\b(?:require|import)\s*\(?\s*)['"](\.{1,2}/[\w./ @+-]{1,220})['"]"""
)
WEB_API = re.compile(
    r"""\b(?:app|router|server|api)\.(?:use|get|post|put|delete|patch|all)\(\s*['"](/[^'"]{1,150})['"]"""
)
ASSET = re.compile(
    r"""<(?:script|link)\b[^>]*?\b(?:src|href)\s*=\s*['"]([\w./ @+-]{1,220})['"]""", re.IGNORECASE
)
PY_ROUTES = {'get', 'put', 'post', 'delete', 'patch', 'route', 'api_route', 'path', 'add_url_rule'}


def collect(path, content):
    """Retain only declaration names/line numbers and syntactic local module candidates."""
    name = PurePosixPath(path)
    ext, parent = name.suffix.lower(), posixpath.dirname(path)
    symbols, refs = [], set()
    item = {
        'symbols': symbols,
        'refs': [],
        'mode': 'file',
        'entry': name.name.lower() in ENTRY,
        'test': bool(re.fullmatch(r'test_[\w]+\.py', name.name))
        or bool(re.search(r'\.(?:test|spec)\.[jt]sx?$', name.name)),
    }
    if ext not in ('.py', '.html', *SCRIPT):
        return item

    def add(symbol, line, kind):
        if len(symbol) <= 160 and not SENSITIVE.search(symbol):
            if len(symbols) < MAX_SYMBOLS:
                symbols.append({'name': symbol, 'line': line, 'kind': kind})
            else:
                item['limited'] = True

    def ref(base, relative):
        value = posixpath.normpath(posixpath.join(base, relative))
        if len(refs) >= 400:
            item['limited'] = True
        elif len(value) <= 240 and not value.startswith(('../', '/')) and not SENSITIVE.search(value):
            refs.add(value)

    def route(value, line):
        if isinstance(value, str) and ROUTE.fullmatch(value):
            add(value, line, 'api')

    try:
        source = content.decode('utf-8-sig')
        if '\x00' in source:
            raise ValueError()
        if ext == '.py':
            tree = ast.parse(source)
            item['mode'] = 'ast'

            def definitions(nodes, prefix=''):
                for node in nodes:
                    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                        label = prefix + node.name
                        cls = isinstance(node, ast.ClassDef)
                        add(label, node.lineno, 'class' if cls else 'method' if prefix else 'function')
                        if cls:
                            definitions(node.body, label + '.')

            definitions(tree.body)
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        ref('', alias.name.replace('.', '/'))
                elif isinstance(node, ast.ImportFrom):
                    base = ''
                    if node.level:
                        base = parent
                        for _ in range(node.level - 1):
                            base = posixpath.join(base, '..')
                    mod = (node.module or '').replace('.', '/')
                    if mod:
                        ref(base, mod)
                    for alias in node.names:
                        if alias.name != '*':
                            ref(base, posixpath.join(mod, alias.name))
                elif (
                    isinstance(node, ast.Call)
                    and isinstance(node.func, ast.Attribute)
                    and isinstance(node.func.value, ast.Name)
                    and node.func.value.id in {'router', 'app', 'server', 'bp', 'blueprint', 'api'}
                    and node.func.attr in PY_ROUTES
                ):
                    if node.args and isinstance(node.args[0], ast.Constant):
                        route(node.args[0].value, node.lineno)
                elif (
                    isinstance(node, ast.Compare)
                    and isinstance(node.left, ast.Name)
                    and node.left.id == 'path'
                    and len(node.ops) == 1
                    and isinstance(node.ops[0], ast.Eq)
                    and isinstance(node.comparators[0], ast.Constant)
                    and isinstance(node.comparators[0].value, str)
                    and node.comparators[0].value.startswith('/api/')
                ):
                    route(node.comparators[0].value, node.lineno)
        elif ext == '.html':
            item['mode'] = 'html'
            for asset in ASSET.findall(source):
                if not asset.startswith('//'):
                    ref(parent, asset.lstrip('/'))
        else:
            item['mode'] = 'pattern'
            # Approximate declarations only. Do not retain argument strings or source lines.
            inside = False
            for n, line in enumerate(source.splitlines(), 1):
                line = line.strip()
                if inside:
                    inside = '*/' not in line
                    continue
                if line.startswith('/*'):
                    inside = '*/' not in line
                    continue
                if line.startswith('//') or len(line) > 4096:
                    continue
                match = WEB_DEF.match(line)
                if match:
                    kind, label = match.groups()
                    if not kind and ('=>' in line or re.match(r'.*?=\s*(?:async\s+)?function\b', line)):
                        kind = 'function'
                    if kind:
                        add(label, n, kind)
                for value in WEB_IMPORT.findall(line):
                    ref(parent, value)
                for value in WEB_API.findall(line):
                    route(value, n)
    except (ValueError, SyntaxError, RecursionError, UnicodeError):
        item.update(mode='unparsed', symbols=[], refs=[])
        return item
    item['refs'] = sorted(refs)
    symbols.sort(key=lambda x: x['line'])
    return item


def dependencies(path, parsed, files):
    resolved = set()
    for stem in parsed['refs']:
        if path.endswith('.py'):
            candidates = [
                base + tail for base in (stem, 'src/' + stem) for tail in ('.py', '/__init__.py')
            ]
            if '/' not in stem:
                candidates.append(posixpath.join(posixpath.dirname(path), stem + '.py'))
        else:
            candidates = [
                stem,
                *[stem + ext for ext in SCRIPT],
                *[stem + '/index' + ext for ext in SCRIPT],
            ]
            if stem.endswith('.js'):
                candidates.extend((stem[:-3] + '.ts', stem[:-3] + '.tsx'))
        match = next((p for p in candidates if p in files and p != path), None)
        if match:
            resolved.add(match)
    return sorted(resolved)
