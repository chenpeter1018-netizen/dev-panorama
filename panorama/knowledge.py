"""Local project attachments. The catalogue, prompts and MCP never include document bodies."""

import base64
import hashlib
import io
import re
import subprocess
import sys
import zipfile
from contextlib import closing
from pathlib import Path, PurePosixPath
from xml.etree import ElementTree

from .source_map import PRIVATE, read_map
from .store import SENSITIVE, Problem, now, one, require, uid
from .workspace import normalize_scope

MAX_FILE = 5 * 1024 * 1024
MAX_TEXT = 180000
FORMATS = {'md', 'txt', 'csv', 'tsv', 'xlsx', 'pdf', 'png', 'jpg', 'jpeg', 'webp'}
META = 'id,path,format,bytes,coverage,created,task,resource,source,version'
SCHEMA = """CREATE TABLE IF NOT EXISTS knowledge(
    id TEXT PRIMARY KEY, path TEXT NOT NULL UNIQUE, format TEXT NOT NULL, bytes INTEGER,
    fingerprint TEXT NOT NULL, coverage TEXT, created TEXT, task TEXT, resource TEXT, source TEXT,
    version INTEGER, body BLOB NOT NULL, plain TEXT NOT NULL)"""


def spreadsheet(raw):
    # Values only. Never open external relationships, evaluate formulas or extract files.
    try:
        with zipfile.ZipFile(io.BytesIO(raw)) as book:
            entries = book.infolist()
            require(
                len(entries) <= 500 and sum(e.file_size for e in entries) <= 16 * 1024 * 1024, 'BAD_FILE'
            )
            names = book.namelist()
            sheets = sorted(n for n in names if re.fullmatch(r'xl/worksheets/sheet\d+\.xml', n))
            require(sheets and 'xl/workbook.xml' in names, 'BAD_FILE')

            def xml(name):
                data = book.read(name)
                require(b'<!' not in data and b'\x00' not in data, 'BAD_FILE')
                return ElementTree.fromstring(data)

            def strings(e):
                return ''.join(t.text or '' for t in e.iterfind('.//{*}t'))

            table = (
                [strings(e) for e in xml('xl/sharedStrings.xml').findall('{*}si')]
                if 'xl/sharedStrings.xml' in names
                else []
            )
            total = 0
            text = []
            for sheet in sheets:
                text.append(PurePosixPath(sheet).stem)
                for row in xml(sheet).iterfind('.//{*}row'):
                    cells = []
                    for cell in row.findall('{*}c'):
                        value = cell.findtext('{*}v', '')
                        if cell.get('t') == 's':
                            value = table[int(value)]
                        elif cell.get('t') == 'inlineStr':
                            value = strings(cell)
                        total += len(value) + 1
                        require(total <= 2000000, 'BAD_FILE')
                        cells.append(value)
                    text.append('\t'.join(cells))
            return '\n'.join(text)
    except (
        KeyError,
        IndexError,
        ValueError,
        RuntimeError,
        zipfile.BadZipFile,
        ElementTree.ParseError,
        NotImplementedError,
        OSError,
    ) as exc:
        raise Problem('BAD_FILE') from exc


def pdf_text(raw):
    require(raw.startswith(b'%PDF-') and b'%%EOF' in raw[-4096:], 'BAD_FILE')
    try:
        proc = subprocess.run(
            [sys.executable, '-I', '-B', str(Path(__file__).with_name('pdf_text.py'))],
            input=raw,
            check=False,
            capture_output=True,
            timeout=8,
            creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0),
        )
        return proc.stdout.decode('utf8', 'replace') if proc.returncode == 0 else ''
    except (OSError, subprocess.TimeoutExpired):
        return ''


def extract(path, raw):
    path = normalize_scope(path)
    require(
        not any(n.startswith('.') or PRIVATE.search(n) for n in path.split('/'))
        and not SENSITIVE.search(path),
        'SECRET_DETECTED',
    )
    ext = PurePosixPath(path).suffix[1:].lower()
    require(ext in FORMATS, 'UNSUPPORTED_FILE')
    require(0 < len(raw) <= MAX_FILE, 'BAD_FILE')
    if ext in ('png', 'jpg', 'jpeg', 'webp'):
        valid = (
            ext == 'png'
            and raw.startswith(b'\x89PNG\r\n\x1a\n')
            or ext in ('jpg', 'jpeg')
            and raw.startswith(b'\xff\xd8\xff')
            or ext == 'webp'
            and raw.startswith(b'RIFF')
            and raw[8:12] == b'WEBP'
        )
        require(valid, 'BAD_FILE')
        return path, ext, 'image', ''
    if ext == 'xlsx':
        text = spreadsheet(raw)
    elif ext == 'pdf':
        text = pdf_text(raw)
    else:
        try:
            text = raw.decode('utf-8-sig')
            require('\x00' not in text, 'BAD_FILE')
        except UnicodeError as exc:
            raise Problem('BAD_FILE') from exc
    require(not SENSITIVE.search(text), 'SECRET_DETECTED')
    coverage = 'excerpt' if len(text) > MAX_TEXT or ext == 'pdf' else 'text'
    if not text.strip():
        coverage = 'name'
    return path, ext, coverage, text[:MAX_TEXT]


def list_docs(db, query):
    require(isinstance(query, str) and len(query) <= 160, 'BAD_COMMAND')
    query = query.strip().casefold()
    if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='knowledge'").fetchone():
        return []
    result = []
    for row in db.execute(
        'SELECT ' + META + (', plain' if query else '') + ' FROM knowledge ORDER BY rowid DESC'
    ):
        doc = dict(row)
        if query:
            text = doc.pop('plain')
            pos = text.casefold().find(query)
            if pos < 0 and query not in doc['path'].casefold():
                continue
            if pos >= 0:
                doc['excerpt'] = text[max(0, pos - 42) : pos + len(query) + 70]
        result.append(doc)
    return result


def library(store, req):
    pid = req.get('project')
    store.project(pid)
    action = req.get('action', 'list')
    fields = {
        'list': {'query'},
        'read': {'id'},
        'import': {'path', 'content'},
        'link': {'id', 'version', 'task', 'source', 'resource'},
        'remove': {'id', 'version'},
    }
    require(
        isinstance(action, str)
        and action in fields
        and req.keys() <= fields[action] | {'project', 'action'},
        'BAD_COMMAND',
    )
    if action in ('read', 'link', 'remove'):
        require(isinstance(req.get('id'), str), 'BAD_COMMAND')
    with closing(store.open(pid)) as db:
        if action == 'list':
            return {'project': pid, 'items': list_docs(db, req.get('query', ''))}
        if action != 'import':
            require(
                db.execute(
                    "SELECT 1 FROM sqlite_master WHERE type='table' AND name='knowledge'"
                ).fetchone(),
                'NOT_FOUND',
            )
        if action == 'read':
            doc = one(db, 'SELECT ' + META + ',plain,body FROM knowledge WHERE id=?', (req['id'],))
            doc['content'] = base64.b64encode(doc.pop('body')).decode()
            return doc
        require(not store.readonly, 'READ_ONLY')
        if action == 'import':
            require(
                isinstance(req.get('content'), str) and isinstance(req.get('path'), str), 'BAD_COMMAND'
            )
            try:
                raw = base64.b64decode(req['content'], validate=True)
            except ValueError as exc:
                raise Problem('BAD_FILE') from exc
            path, ext, coverage, text = extract(req['path'], raw)
            fingerprint = hashlib.sha256(raw).hexdigest()
            db.execute('BEGIN IMMEDIATE')
            db.execute(SCHEMA)
            existing = db.execute(
                'SELECT id,fingerprint FROM knowledge WHERE path=?', (path,)
            ).fetchone()
            if existing:
                require(existing['fingerprint'] == fingerprint, 'DOCUMENT_EXISTS')
                return {'id': existing['id'], 'replayed': True}
            count, total = db.execute('SELECT COUNT(*),COALESCE(SUM(bytes),0) FROM knowledge').fetchone()
            require(count < 1000 and total + len(raw) <= 256 * 1024 * 1024, 'LIBRARY_FULL')
            key = uid('K-')
            db.execute(
                """INSERT INTO knowledge(id,path,format,bytes,fingerprint,coverage,created,version,body,plain)
                       VALUES(?,?,?,?,?,?,?,1,?,?)""",
                (key, path, ext, len(raw), fingerprint, coverage, now(), raw, text),
            )
            db.commit()
            return {'id': key, 'replayed': False}
        require(type(req.get('version')) is int, 'BAD_COMMAND')
        db.execute('BEGIN IMMEDIATE')
        doc = one(db, 'SELECT ' + META + ' FROM knowledge WHERE id=?', (req['id'],))
        require(doc['version'] == req['version'], 'STALE')
        if action == 'remove':
            db.execute('DELETE FROM knowledge WHERE id=?', (doc['id'],))
        else:
            require({'task', 'resource', 'source'} <= req.keys(), 'BAD_COMMAND')
            task, resource, source = (req[k] for k in ('task', 'resource', 'source'))
            require(
                all(isinstance(v, str) and len(v) <= 240 for v in (task, resource, source)),
                'BAD_COMMAND',
            )
            if task:
                one(db, 'SELECT id FROM tasks WHERE id=?', (task,))
            if resource:
                one(db, 'SELECT id FROM resources WHERE id=?', (resource,))
            if source and source != doc['source']:
                indexed = read_map(store, pid)
                require(indexed['status'] == 'ready' and source in indexed['files'], 'MAP_REQUIRED')
            db.execute(
                'UPDATE knowledge SET task=?,resource=?,source=?,version=version+1 WHERE id=?',
                (task or None, resource or None, source or None, doc['id']),
            )
        db.commit()
        return {'id': doc['id']}
