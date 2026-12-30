"""Source map acceptance in isolated temporary repositories."""

import json
import os
import subprocess
import sys
import threading
from contextlib import closing
from http.client import HTTPConnection
from unittest.mock import patch

from test_core import A, Base, make_git

from panorama.connect import configuration
from panorama.mcp import Tools
from panorama.server import Server
from panorama.source_map import build, inventory, locate, read_map, read_source
from panorama.store import Problem, Store


class SourceMap(Base):
    def setUp(self):
        super().setUp()
        self.root = self.home.parent / '演示 app'
        self.git = make_git(self.root)
        self.store.bind('test', self.root)
        self.main = self.put(
            'src/main.py', 'from .work import Worker\n\ndef start():\n    return Worker()\n'
        )
        self.module = self.put(
            'src/work.py',
            "class Worker:\n    def process(self):\n        return 'never-copy-my-value'\n",
        )
        self.put('tests/test_work.py', 'from src.work import Worker\n\ndef test_ok(): pass\n')
        self.cache = self.home / 'source-test.json'

    def put(self, rel, text):
        p = self.root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding='utf8')
        return p

    def build(self):
        return build(self.store, 'test')

    def read(self, task=None):
        return read_map(self.store, 'test', task)

    def test_exact_module_alias_beats_partial_name(self):
        self.put('panorama-map.json', json.dumps({
            'version': 1, 'modules': [
                {'id':'advisor', 'name':'AI 项目策划师', 'files':['src/main.py'], 'focus':'start'},
                {'id':'planning', 'name':'立项与方案 / 项目策划', 'files':['src/work.py'], 'focus':'process'},
            ],
        }))
        self.build()
        for query, path in [('项目策划', 'src/work.py'), ('项目策划师', 'src/main.py')]:
            result = locate(self.store, 'test', query=query)
            self.assertEqual(result['results'][0]['path'], path)

    def test_static_navigation_and_commands(self):
        self.put(
            'src/ui.ts',
            "import {convert} from './util';\nexport async function ready() {}\nrouter.get('/api/data', ready)\n",
        )
        self.put('src/util.ts', 'export const convert = () => 1;\n')
        before = self.state()
        self.assertEqual(self.read()['status'], 'missing')
        self.assertFalse(self.cache.exists())
        result = self.build()
        self.assertEqual(self.state(), before)
        self.assertNotIn('never-copy-my-value', self.cache.read_text(encoding='utf8'))
        self.assertNotIn(str(self.root), self.cache.read_text(encoding='utf8'))
        view = self.read()
        files = view['files']
        self.assertEqual(files['src/main.py']['deps'], ['src/work.py'])
        self.assertEqual(files['src/work.py']['usedBy'], ['src/main.py', 'tests/test_work.py'])
        self.assertEqual(files['src/ui.ts']['deps'], ['src/util.ts'])
        self.assertEqual(result['files'], 5)
        found = locate(self.store, 'test', query='worker.process')
        self.assertEqual(found['results'][0]['symbols'][0]['line'], 2)
        self.assertIn('python -B -m unittest discover -s tests -p test_work.py', found['checks'])
        self.assertEqual(
            locate(self.store, 'test', query='/api/data')['results'][0]['symbols'][0]['line'], 3
        )

    def test_refresh_and_relink_without_reparsing(self):
        self.build()
        with patch('panorama.source_map.read_source', side_effect=AssertionError('reread')):
            self.assertEqual(self.build()['parsed'], 0)
            self.assertEqual(self.read()['status'], 'ready')
        self.module.unlink()
        stale = self.read()
        self.assertEqual(stale['status'], 'stale')
        self.assertNotIn('files', stale)
        self.assertNotIn('results', locate(self.store, 'test', query='Worker'))
        self.assertEqual(self.build()['removed'], 1)
        self.assertEqual(self.read()['files']['src/main.py']['deps'], [])
        self.put('src/work.py', 'def newName(): pass\n')
        self.assertEqual(self.build()['parsed'], 1)
        self.assertEqual(self.read()['files']['src/main.py']['deps'], ['src/work.py'])
        self.assertEqual(locate(self.store, 'test', query='Worker')['matches'], 0)
        self.assertEqual(build(self.store, 'test', True)['reused'], 0)

    def test_ignored_hidden_oversize_and_links(self):
        self.put('src/secret.py', 'def privateMark(): pass')
        self.put('src/credentials.js', 'export function privateMark() {}')
        self.put('.env.py', 'def privateMark(): pass')
        self.put('.panorama/a.py', 'def privateMark(): pass')
        self.put('node_modules/a.ts', 'function privateMark() {}')
        self.put('src/big.py', 'a' * (512 * 1024 + 1))
        os.link(self.main, self.root / 'hardlink.py')
        self.put('src/ignored.py', 'def privateMark(): pass')
        self.git('add', 'src/ignored.py')
        self.build()
        self.put('.gitignore', 'src/ignored.py\n')
        self.assertEqual(self.read()['status'], 'stale')
        self.build()
        self.assertEqual(set(self.read()['files']), {'src/work.py', 'tests/test_work.py'})
        self.assertNotIn('privateMark', self.cache.read_text(encoding='utf8'))

    def test_project_rules_and_task_match(self):
        task = self.apply('task.queue', title='补齐任务交接')['task']
        self.put(
            'panorama-map.json',
            json.dumps(
                {
                    'version': 1,
                    'modules': [
                        {
                            'id': 'work',
                            'name': '交接',
                            'keywords': ['交接'],
                            'files': ['src/main.py', 'src/work.py', 'tests/test_work.py'],
                            'focus': 'Worker.process',
                        }
                    ],
                }
            ),
        )
        self.build()
        found = locate(self.store, 'test', task)
        self.assertEqual(found['route']['selected'], 'src/work.py')
        self.assertEqual(found['route']['reason'], 'keyword')
        self.assertEqual(found['results'][0]['symbols'][0]['name'], 'Worker.process')
        self.assertEqual(self.state()['tasks'][0]['status'], 'queued')
        previous = self.cache.read_bytes()
        self.put('panorama-map.json', '{"version":1,"modules":[{"id":"bad","files":["../bad.py"]}]}')
        self.denied('BAD_MAP_RULES', self.build)
        self.assertEqual(self.cache.read_bytes(), previous)
        self.assertEqual(self.read()['status'], 'stale')

    def test_scope_and_revocation(self):
        self.put('outside.py', 'from src.work import Worker\n')
        self.put('src_old/unrelated.py', 'def process(): pass')
        self.put('src/other.py', 'import outside\n')
        self.build()
        tid = self.queue()
        actor = self.register(A, 'Codex')
        folder = self.home / 'profiles' / 'test'
        folder.mkdir(parents=True)
        (folder / 'session-test.key').write_text(A)
        self.denied('SESSION_REQUIRED', Tools, self.home, 'test', tid, None, False, True)
        plain = Tools(self.home, 'test')
        self.denied('TOOL_NOT_AVAILABLE', plain.call, 'panorama_locate', {})
        pinned = Tools(self.home, 'test', tid, 'test', False, True)
        self.denied('GRANT_REQUIRED', pinned.call, 'panorama_locate', {})
        self.apply('task.grant', session=actor, scope='src', task=tid)
        self.denied('INVALID_ARGUMENTS', pinned.call, 'panorama_locate', {'task': tid})
        data = pinned.call('panorama_locate', {})
        self.assertTrue(data['results'])
        for path in ['tests/test_work.py', 'src_old/', 'outside.py']:
            self.assertNotIn(path, str(data))
        self.apply('task.revoke', task=tid)
        self.denied('GRANT_REQUIRED', pinned.call, 'panorama_locate', {})
        self.apply('task.grant', session=actor, scope='src/work.py', task=tid)
        run = self.apply('run.claim', A, task=tid)['run']
        self.assertEqual(pinned.call('panorama_locate', {})['matches'], 1)
        self.apply('run.interrupt', A, task=tid, run=run, note='stop', checks='none', next='resume')
        self.denied('GRANT_REQUIRED', pinned.call, 'panorama_locate', {})

    def test_missing_project_and_cache_rollback(self):
        self.store.create({'id': 'other', 'name': 'Another'})
        self.denied('NO_ROOT', read_map, self.store, 'other')
        self.build()
        before = self.cache.read_bytes()
        self.put('src/work.py', 'def changed(): pass')

        def move(root, rel, expected):
            value = read_source(root, rel, expected)
            self.put('src/race.py', 'pass')
            return value

        with patch('panorama.source_map.read_source', move):
            self.denied('WORKTREE_CHANGED', self.build)
        self.assertEqual(before, self.cache.read_bytes())
        self.cache.write_text('incomplete')
        self.assertEqual(self.read()['status'], 'missing')
        self.denied('READ_ONLY', build, Store(self.home, readonly=True), 'test')
        self.assertGreater(self.build()['parsed'], 0)

    def test_no_execution_and_partial_paths(self):
        self.put('src/bad.py', 'def bad(')
        self.put('src/other.go', 'package main')
        self.put(
            'src/skip.py', f'from pathlib import Path\nPath({str(self.home / "marker")!r}).touch()\n'
        )
        self.build()
        self.assertFalse((self.home / 'marker').exists())
        self.assertEqual(self.read()['files']['src/bad.py']['mode'], 'unparsed')
        self.assertEqual(self.read()['files']['src/other.go']['mode'], 'file')

    def test_cli_and_real_stdio(self):
        cmd = [sys.executable, '-B', '-m', 'panorama', '--home', str(self.home), '-p', 'test']

        def cli(*args):
            return json.loads(
                subprocess.run(cmd + list(args), capture_output=True, check=True, timeout=20).stdout
            )

        self.assertEqual(cli('index')['status'], 'ready')
        self.assertEqual(cli('map', '--query', 'process')['matches'], 1)
        cfg = configuration(self.store, 'test', check=True, with_map=True)
        self.assertIn('panorama_locate', cfg['check']['tools'])
        server = json.loads(cfg['json'])['mcpServers']['panorama']
        stream = (
            b'{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-11-25"}}\n'
            b'{"jsonrpc":"2.0","method":"notifications/initialized"}\n'
            b'{"jsonrpc":"2.0","method":"tools/call","id":2,"params":{"name":"panorama_locate","arguments":{"query":"Worker.process"}}}\n'
        )
        result = subprocess.run(
            [server['command'], *server['args']],
            cwd=self.root,
            input=stream,
            capture_output=True,
            timeout=15,
            check=True,
        )
        self.assertNotIn(b'never-copy-my-value', result.stdout)
        self.assertEqual(
            json.loads(result.stdout.splitlines()[-1])['result']['structuredContent']['matches'], 1
        )

    def test_map_http(self):
        with Server(self.store) as server:
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:

                def post(data, auth=True):
                    with closing(HTTPConnection(server.authority, timeout=10)) as conn:
                        headers = {
                            'Origin': server.url,
                            'X-Panorama': server.nonce,
                            'Content-Type': 'application/json',
                        }
                        conn.request(
                            'POST',
                            '/api/map',
                            json.dumps({'project': 'test', **data}),
                            headers if auth else {},
                        )
                        res = conn.getresponse()
                        return res.status, json.loads(res.read())

                self.assertEqual(post({'action': 'refresh'}, False)[0], 403)
                self.assertEqual(post({'root': '/', 'action': 'refresh'})[0], 409)
                self.assertEqual(post({'action': 'read'})[1]['status'], 'missing')
                self.assertFalse(self.cache.exists())
                self.assertEqual(post({'action': 'refresh'})[1]['status'], 'ready')
                self.assertNotIn('files', post({'action': 'check'})[1])
                self.put('src/another.py', 'pass')
                self.assertEqual(post({})[1]['status'], 'stale')
            finally:
                server.shutdown()
                thread.join()

    def test_disambiguation_and_unrelated_checks(self):
        self.put('app/main.py', "def other(): pass\nsettings.get('/private/customer_name')\n")
        self.put('app/test_other.py', 'def test_other(): pass')
        explicit = self.apply('task.queue', title='定位 src/main.py')['task']
        ambiguous = self.apply('task.queue', title='定位 main.py')['task']
        self.build()
        with patch('panorama.source_map.dependencies', side_effect=AssertionError('recomputed')):
            self.assertEqual(self.read(explicit)['route']['selected'], 'src/main.py')
            self.assertEqual(self.read(ambiguous)['route']['reason'], 'none')
            self.assertEqual(locate(self.store, 'test', explicit, 'unknown_path')['checks'], [])
            found = locate(self.store, 'test', explicit, 'other')
            self.assertEqual(found['checks'], ['python -B -m unittest discover -s app -p test_other.py'])
        self.assertNotIn('customer_name', self.cache.read_text(encoding='utf8'))

    def test_revoke_while_checking_freshness(self):
        self.build()
        task = self.queue()
        actor = self.register(A, 'Codex')
        self.apply('task.grant', session=actor, scope='src', task=task)

        def revoke(root, home):
            self.apply('task.revoke', task=task)
            return inventory(root, home)

        with (
            patch('panorama.source_map.inventory', revoke),
            self.assertRaisesRegex(Problem, 'GRANT_REQUIRED'),
        ):
            locate(self.store, 'test', task, restricted=True, actor=actor)
