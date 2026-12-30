"""Local owner-managed expenses and module notes. Never shared with model or Agent APIs."""
from contextlib import closing
from datetime import date
import json
import re
from pathlib import Path

from .architecture import root_for
from .source_map import PRIVATE, read_source, _identity
from .store import Problem, Store, digest, field, now, pack, require, resource, uid, SENSITIVE
from .workspace import safe_path

SCHEMA = """CREATE TABLE local_records (
    id TEXT, version INTEGER, kind TEXT, created TEXT, body TEXT NOT NULL,
    PRIMARY KEY(id, version))"""
FIELDS = {
    'costs': dict(title=160, category=48, amount=14, currency=3, date=10, invoiced=8,
                  vendor=120, url=1024, note=1200),
    'modules': dict(title=160, module=80, type=20, content=7500, source=300),
}
OPTIONAL = ('vendor', 'url', 'note', 'source')


def validate(kind, data):
    require(type(data) is dict and data.keys() == FIELDS[kind].keys(), 'BAD_COMMAND')
    item = {k: field(data, k, limit, k not in OPTIONAL) for k, limit in FIELDS[kind].items()}
    if kind == 'costs':
        require(re.fullmatch(r'[0-9]{1,10}(?:\.[0-9]{1,2})?', item['amount']) and
                re.fullmatch('[A-Z]{3}', item['currency']) and
                item['invoiced'] in ('yes', 'no', 'partial', 'unknown'), 'INVALID_FIELD')
        try:
            require(date.fromisoformat(item['date']).isoformat() == item['date'], 'INVALID_FIELD')
        except ValueError as exc:
            raise Problem('INVALID_FIELD') from exc
        if item['url']:
            resource(dict(name='channel', env='local', kind='link', location=item['url']))
    else:
        require(item['type'] in ('manual', 'logic', 'tips', 'topic'), 'INVALID_FIELD')
        if item['source']:
            require(valid_path(item['source']), 'INVALID_FIELD')
    return item


def check_record(row):
    require(row['kind'] in FIELDS and isinstance(row['id'], str)
            and re.fullmatch(r'[cm]-[a-f0-9]{12}', row['id'])
            and row['id'][0] == row['kind'][0] and type(row['version']) is int and row['version'] > 0
            and isinstance(row['created'], str) and isinstance(row['body'], str), 'BACKUP_INVALID')
    validate(row['kind'], json.loads(row['body']))


def valid_path(rel):
    return (isinstance(rel, str) and len(rel) <= 300 and rel.startswith('docs/')
            and rel.lower().endswith(('.md','.txt','.markdown'))
            and not re.search(r'[:\\\x00-\x1f]', rel) and not SENSITIVE.search(rel)
            and not any(not p or p.startswith('.') or PRIVATE.search(p) for p in rel.split('/')))


def library(store, pid, path=None):
    """Bounded local document index. Only open file contents on an explicit request."""
    root = root_for(store, pid)
    folder = safe_path(root, 'docs')
    if not folder or not folder.is_dir():
        return []
    todo, found = [folder], []
    visited = 0
    while todo:
        for entry in todo.pop().iterdir():
            visited += 1
            require(visited < 12000, 'MAP_TOO_LARGE')
            if (entry.is_symlink() or entry.is_junction() or entry.is_relative_to(store.home)
                    or entry.name.startswith('.') or PRIVATE.search(entry.name)):
                continue
            rel = entry.relative_to(root).as_posix()
            if entry.is_dir():
                if (entry / '.git').exists() or entry.name in ('node_modules','dist','build'):
                    continue
                if safe_path(root,rel) == entry:
                    todo.append(entry)
            elif valid_path(rel) and entry.is_file() and entry.stat().st_size <= 256 * 1024:
                if path == rel:
                    raw = read_source(root, rel, _identity(entry.stat()))
                    try:
                        content = raw.decode('utf-8-sig')
                    except UnicodeError as exc:
                        raise Problem('INVALID_FIELD') from exc
                    require(not SENSITIVE.search(content), 'SECRET_DETECTED')
                    return {'content':content}
                found.append(rel)
    require(path is None, 'NOT_FOUND')
    return sorted(found)


def handle(store, req):
    kind, action, pid = req.get('kind'), req.get('action'), req.get('project')
    keys = {'list':set(), 'save':{'data','id','expected'}, 'delete':{'id','expected'}, 'file':{'path'}}
    require(isinstance(kind,str) and kind in FIELDS and isinstance(action,str) and action in keys
            and req.keys() == {'kind','action','project'} | keys[action], 'BAD_COMMAND')
    writing = action in ('save','delete')
    require(not writing or not store.readonly, 'READ_ONLY')
    source = store if writing else Store(store.home, readonly=True)
    source.project(pid)
    if action == 'file':
        require(kind == 'modules' and valid_path(req['path']), 'BAD_COMMAND')
        result = library(source, pid, req['path'])
        require(isinstance(result,dict), 'NOT_FOUND')
        return result
    with closing(source.open(pid)) as db:
        db.execute('BEGIN IMMEDIATE' if writing else 'BEGIN')
        if writing:
            db.execute(SCHEMA.replace('CREATE TABLE ', 'CREATE TABLE IF NOT EXISTS '))
        exists = db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='local_records'").fetchone()
        def load():
            rows = db.execute('SELECT * FROM local_records WHERE kind=? ORDER BY rowid DESC', (kind,)) if exists else []
            results = []
            for row in rows:
                check_record(row)
                results.append(dict(id=row['id'], version=row['version'], created=row['created'],
                                    **validate(kind,json.loads(row['body']))))
            return results
        entries = load()
        def marker():
            return digest(pack([pid, kind, entries]))
        if writing:
            require(req['expected'] == marker(), 'STALE')
            key = req['id']
            require(isinstance(key,str), 'BAD_COMMAND')
            prior = next((r for r in entries if r['id'] == key),None)
            require(prior or (not key and action=='save'), 'NOT_FOUND')
            if action == 'delete' or kind == 'costs':
                db.execute('DELETE FROM local_records WHERE id=? AND kind=?',(key,kind))
            if action == 'save':
                data = validate(kind,req['data'])
                db.execute('INSERT INTO local_records VALUES (?,?,?,?,?)',
                           (key or uid(kind[0]+'-'), prior['version']+1 if prior else 1, kind, now(), pack(data)))
            entries = load()
            db.commit()
    result = {'items':entries, 'expected':marker()}
    if kind == 'modules':
        try:
            result['paths'] = library(source, pid)
        except (OSError, Problem, ValueError):
            result.update(paths=[], unavailable=True)
    return result
