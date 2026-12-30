"""Preview and synchronize Markdown without ingesting the user's handwritten text."""

import os
import re
import sqlite3
import tempfile
import threading
from contextlib import closing
from pathlib import Path

from .architecture import root_for, scan
from .enable import guarded
from .store import SENSITIVE, Problem, digest, now, pack, require
from .workspace import overlaps

LOCK = threading.RLock()
BEGIN = '<!-- dev-panorama:docs '
END = '<!-- /dev-panorama:docs -->'
MODES = ('zh', 'en', 'both')
SCHEMA = """CREATE TABLE IF NOT EXISTS doc_policy (
 id INTEGER PRIMARY KEY CHECK(id=1), language TEXT, active INTEGER, updated TEXT)"""


def plain(s):
    if not isinstance(s, str) or SENSITIVE.search(s):
        return ''
    return re.sub(
        r'\s+',
        ' ',
        s.replace('<', '‹')
        .replace('>', '›')
        .replace('`', '’')
        .replace('|', '/')
        .replace('[', '［')
        .replace(']', '］'),
    ).strip()[:480]


def view(facts, project, lang, mode):
    zh = lang == 'zh'

    def t(c, e):
        return c if zh else e

    cfg = facts['settings']
    cfg = cfg.get(lang, {}) if isinstance(cfg, dict) else {}
    if not isinstance(cfg, dict):
        cfg = {}

    def local(key):
        return plain(cfg.get(key, ''))

    def lines(key):
        values = cfg.get(key, [])
        if not isinstance(values, list):
            return []
        return [plain(v) for v in values[:12] if plain(v)]

    def names(layer):
        return [x['name'] for x in facts['evidence'] if x['layer'] == layer and x['kind'] != 'declared']

    language = facts['languages']
    server = names('server')
    db = names('database')
    ui = names('ui')
    front = bool(ui or any(l in language for l in ('HTML', 'Vue', 'Svelte', 'WXML')))
    stage = t('规划阶段', 'Planning')
    if language or facts['entries']:
        stage = t('应用或工具', 'Application or tool')
    if front:
        stage = t('网页界面', 'Web interface')
    if 'WXML' in language:
        stage = t('小程序界面', 'Mini program')
    if server:
        stage = t('网页与服务端', 'Web app with server') if front else t('服务端', 'Server')
    if db:
        stage += t(' · 数据访问', ' · Data access')
    unknown = t('尚未识别', 'Not detected')
    name = local('displayName') or plain(project['name'])
    about = local('about') or plain(project['vision'])
    entry_info = cfg.get('entry', {})
    if not isinstance(entry_info, dict):
        entry_info = {}
    entries = [
        {'path': p, 'role': plain(entry_info.get(p, ''))}
        for p in dict.fromkeys([*entry_info, *facts['entries']])
        if p in facts['paths']
    ][:20]
    groups = []
    for g in facts['groups'][:24]:
        groups.append(
            {
                'name': plain(g['name'] if zh else g.get('en') or g['name']),
                'paths': g['files'][:3],
                'count': len(g['files']),
            }
        )
    chips = [
        [t('项目形态', 'Project type'), stage],
        [t('语言与标记', 'Languages and markup'), ' · '.join(language) or unknown],
        [
            t('界面', 'Interface'),
            ', '.join(ui)
            or (
                ' / '.join(
                    x
                    for x in ('HTML', 'CSS', 'JavaScript', 'TypeScript', 'Vue', 'Svelte', 'WXML')
                    if x in language
                )
                if front
                else unknown
            ),
        ],
        [t('服务端', 'Server'), ', '.join(server) or unknown],
        [t('数据库与缓存', 'Database and cache'), ', '.join(db) or unknown],
    ]
    refs = []
    for f in facts['evidence']:
        reason = {
            'import': t('源码导入', 'Import'),
            'call': t('连接调用', 'Connection call'),
            'declared': t('仅声明', 'Declared only'),
        }[f['kind']]
        refs.append({**f, 'reason': reason})
    note = t(
        '依据当前目录中的源码和依赖清单判断。未检测到的组件也可能由外部服务提供。部署状态和实际连接情况需要单独验证。',
        'Based on local source and manifests. External services may be missing. Deployment and live connections require separate verification.',
    )
    flow = lines('flow')
    edges = sorted(
        facts['edges'], key=lambda e: (e[0] not in entry_info, e[0] not in facts['entries'], e)
    )[:12]
    run = lines('run')
    if not run and 'index.html' in facts['paths'] and not server:
        run = [
            t('从浏览器打开 index.html 检查页面。', 'Open index.html in a browser to inspect the page.')
        ]
    validation = lines('verify')
    suffix = '.zh-CN.md' if zh and mode == 'both' else '.md'
    filename = 'README' + suffix
    archname = 'ARCHITECTURE' + suffix

    def table(cols, rows):
        return [
            '| ' + ' | '.join(cols) + ' |',
            '| ' + ' | '.join(['---'] * len(cols)) + ' |',
            *['| ' + ' | '.join(row) + ' |' for row in rows],
            '',
        ]

    def section(title, values):
        if not values:
            return []
        return ['## ' + title, '', *['- ' + v for v in values], '']

    def alt(base):
        if mode != 'both':
            return []
        return [('[English](' + base + '.md)' if zh else '[简体中文](' + base + '.zh-CN.md)'), '']

    summary = table([t('项目', 'Area'), t('当前识别结果', 'Current evidence')], chips)
    score = t(
        f'已分析 {facts["files"]} 份文件，其中包含 {facts["tests"]} 份测试相关文件。跳过 {facts["skipped"]} 份，解析不完整 {facts["partial"]} 份。',
        f'Reviewed {facts["files"]} files including {facts["tests"]} related to tests. Skipped {facts["skipped"]}, incomplete parsing for {facts["partial"]}.',
    )
    code = lambda p: '`' + p + '`'
    routes = [code(e['path']) + (' — ' + e['role'] if e['role'] else '') for e in entries]
    target = t('架构文档', 'Architecture')
    title = name + ' · ' + target
    intro = [about, ''] if about else []
    planned = section(t('立项时的建议架构（尚需验证）', 'Proposed architecture at kickoff (unverified)'),
                      [plain(k)+' · '+plain(v) for k, v in project.get('proposal', [])])

    revision_note = []
    if 'plan_change' in project:
        version, change, vision, flow = project['plan_change']
        label = t('当前方案', 'Current plan') + ' · v' + str(version)
        updates = [*([plain(vision)] if plain(vision) != about else []), ' → '.join(plain(v) for v in flow),
                   t('本次调整', 'Changed') + ' · ' + plain(' / '.join(change['labels']))]
        if change['queued']:
            updates.append(t('新增排队任务', 'New queued tasks') + ' · ' + ', '.join(change['queued']))
        revision_note = section(label, updates)
        planned = section(t('当前建议架构（尚需验证）', 'Current proposed architecture (unverified)'),
                          [plain(k)+' · '+plain(v) for k, v in project['proposal']])
    readme = [
        '# ' + name,
        '',
        *alt('README'),
        *intro,
        *revision_note,
        f'[{target}]({archname})',
        '',
        *section(t('本地运行', 'Run locally'), run),
        '## ' + t('技术栈', 'Technology stack'),
        '',
        *summary,
        *section(t('从哪里开始', 'Where to start'), routes[:5]),
        *section(t('验证方法', 'Verification'), validation),
        note,
    ]
    architecture = [
        '# ' + title,
        '',
        *alt('ARCHITECTURE'),
        *intro,
        *revision_note,
        *planned,
        f'[README]({filename})',
        '',
        '## ' + t('系统概况', 'System overview'),
        '',
        *summary,
        score,
        '',
        note,
        '',
        *section(t('运行流程与数据边界', 'Runtime and data boundaries'), flow),
        *section(t('入口与职责', 'Entry points and responsibilities'), routes),
    ]
    if refs:
        architecture += [
            '## ' + t('技术依据', 'Technology evidence'),
            '',
            *table(
                [t('组件', 'Component'), t('证据类型', 'Evidence'), t('源码位置', 'Location')],
                [
                    [x['name'], x['reason'], code(x['path'] + (f':{x["line"]}' if x['line'] else ''))]
                    for x in refs
                ],
            ),
        ]
    if groups:
        architecture += [
            '## ' + t('模块与目录', 'Modules and directories'),
            '',
            *table(
                [t('模块', 'Module'), t('文件数', 'Files'), t('代表文件', 'Representative files')],
                [[g['name'], str(g['count']), ', '.join(map(code, g['paths']))] for g in groups],
            ),
        ]
    if edges:
        architecture += section(
            t('主要静态依赖', 'Selected static dependencies'),
            [code(a) + ' → ' + code(b) for a, b in edges],
        )
    if not facts['files']:
        architecture += section(
            t('接下来', 'Next'),
            [
                t(
                    '添加第一份源码后刷新本页，确认入口、语言和数据存储。',
                    'Refresh after adding source files to check entry points, languages and persistence.',
                )
            ],
        )
    architecture += section(t('如何验证', 'How to verify'), validation)
    return {
        'title': title,
        'name': name,
        'about': about,
        'summary': chips,
        'flow': flow,
        'entries': entries,
        'references': refs,
        'groups': groups,
        'edges': edges,
        'note': note,
        'run': run,
        'checks': validation,
        'score': score,
        'documents': [
            {'name': archname, 'content': '\n'.join(architecture).strip() + '\n'},
            {'name': filename, 'content': '\n'.join(readme).strip() + '\n'},
        ],
    }


def policy(store, pid):
    with closing(store.open(pid)) as db:
        if db.execute("SELECT 1 FROM sqlite_master WHERE name='doc_policy'").fetchone():
            row = db.execute('SELECT language,active,updated FROM doc_policy').fetchone()
            if row:
                return dict(row)
    return {'language': None, 'active': 0, 'updated': None}


def read_file(root, name):
    path = guarded(root, name)
    if not path.exists():
        return None
    data = path.read_bytes()
    require(len(data) <= 512 * 1024 and b'\x00' not in data, 'DOC_CONFLICT')
    return data.decode('utf8')


def merge(old, body):
    # Match the existing newline convention and preserve bytes outside our signed section.
    nl = '\r\n' if old and '\r\n' in old else '\n'
    block = (BEGIN + digest(body) + ' -->\n' + body + END).replace('\n', nl)
    if old is None:
        return 'missing', block + nl
    if 'dev-panorama:docs' not in old:
        return 'manual', old + (nl + nl if old else '') + block + nl
    if old.count('dev-panorama:docs') != 2 or old.count(BEGIN) != 1 or old.count(END) != 1:
        return 'conflict', old
    start = old.index(BEGIN)
    stop = old.index(END)
    match = re.fullmatch(
        r'<!-- dev-panorama:docs ([a-f0-9]{64}) -->\n(.*)',
        old[start:stop].replace('\r\n', '\n'),
        re.DOTALL,
    )
    if not match or digest(match[2]) != match[1]:
        return 'conflict', old
    if digest(body) == match[1]:
        return 'current', old
    return 'changed', old[:start] + block + old[stop + len(END) :]


def save(root, name, old, new):
    path = guarded(root, name)
    fd, temp = tempfile.mkstemp(dir=root, prefix='.panorama-doc-')
    try:
        with os.fdopen(fd, 'wb') as f:
            f.write(new.encode())
            f.flush()
            os.fsync(f.fileno())
        require(read_file(root, name) == old, 'DOC_STALE')
        if old is not None:
            os.chmod(temp, path.stat().st_mode)
            os.replace(temp, path)
        else:
            os.link(temp, path)
    finally:
        Path(temp).unlink(missing_ok=True)


def documents(store, pid, action='preview', language=None, expected=None, *, adopt=False):
    require(action in ('preview', 'sync', 'auto', 'pause', 'enable'), 'BAD_COMMAND')
    require(language is None or language in MODES, 'BAD_COMMAND')
    require(action == 'preview' or not store.readonly, 'READ_ONLY')
    with LOCK:
        pref = policy(store, pid)
        if action == 'pause':
            with closing(store.open(pid)) as db:
                if pref['language']:
                    db.execute('UPDATE doc_policy SET active=0 WHERE id=1')
            return {'active': False}
        if action == 'auto' and not pref['active']:
            return None
        if action == 'enable' and pref['language']:
            return None
        mode = language or pref['language'] or 'zh'
        root = root_for(store, pid)
        facts = scan(store, pid, remember=action != 'preview')
        project = store.project(pid)
        from .planning import read
        plan = read(store,pid)
        if plan:
            project['proposal'] = plan['architecture']
            if 'change' in plan:
                project['plan_change'] = (plan['version'], plan['change'], plan['spec']['vision'], plan['spec']['flow'])
        views = {
            lang: view(facts, project, lang, mode)
            for lang in (('en', 'zh') if mode == 'both' else (mode,))
        }
        with closing(store.open(pid)) as db:
            tasks = db.execute('SELECT scope,status,grant_to FROM tasks WHERE scope IS NOT NULL').fetchall()
        planned = {}
        versions = []
        for item in views.values():
            for doc in item['documents']:
                name = doc['name']
                try:
                    old = read_file(root, name)
                    status, new = merge(old, doc['content'])
                    if any(
                        q['scope']
                        and (q['status'] in ('running', 'interrupted', 'review') or (q['status']=='queued' and q['grant_to']))
                        and overlaps(q['scope'], name)
                        for q in tasks
                    ):
                        status = 'reserved'
                except (OSError, UnicodeError, Problem):
                    old = new = None
                    status = 'unsafe'
                doc['status'] = status
                versions.append([name, status, digest(old or ''), digest(doc['content'])])
                if status in ('missing', 'changed') or (
                    status == 'manual' and adopt and action == 'sync'
                ):
                    planned[name] = (old, new)
        token = digest(pack([pid, mode, pref, versions]))
        if expected is not None:
            require(token == expected, 'DOC_STALE')
        result = {
            'project': pid,
            'token': token,
            'mode': mode,
            'active': bool(pref['active']),
            'updated': pref['updated'],
            'views': views,
            'files': facts['files'],
            'git': facts['git'],
            'languages': facts['languages'],
        }
        if action == 'preview':
            return result
        missing = [
            n
            for n, status, *_ in versions
            if status in ('unsafe', 'conflict', 'reserved', 'manual') and n not in planned
        ]
        if action == 'sync' and any(
            status in ('unsafe', 'conflict', 'reserved') for _, status, *_ in versions
        ):
            raise Problem('DOC_CONFLICT')
        for name, (old, new) in planned.items():
            require(root_for(store, pid) == root, 'UNSAFE_PATH')
            save(root, name, old, new)
        if planned or action != 'auto':
            with closing(store.open(pid)) as db:
                db.execute(SCHEMA)
                db.execute('INSERT OR REPLACE INTO doc_policy VALUES(1,?,1,?)', (mode, now()))
        return {
            'parsed': facts['parsed'],
            'updated': list(planned),
            'preserved': missing,
            'mode': mode,
            'active': True,
        }


def autosync(store, pid, initial=None):
    # A document issue must not suppress a successful work receipt, grant or index result.
    try:
        return documents(store, pid, 'enable' if initial else 'auto', initial)
    except (OSError, ValueError, Problem, sqlite3.Error, RuntimeError) as exc:
        return {'warning': exc.code if isinstance(exc, Problem) else 'DOC_UNAVAILABLE'}
