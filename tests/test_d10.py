"""Project lifecycle, Markdown integrity and client health evidence."""

import json
import os
import subprocess
import sys
from unittest.mock import patch

from test_core import A, Base, make_git

from panorama.__main__ import profile
from panorama.doctor import doctor
from panorama.documents import BEGIN, autosync, documents
from panorama.enable import enable
from panorama.hooks import configure, receive
from panorama.store import Store


class DocTests(Base):
    def setUp(self):
        super().setUp()
        self.root = self.home.parent / '网站 example'
        self.root.mkdir()

    def start(self, docs='zh'):
        return enable(self.store, self.root, 'test', desktop=False, launch=False, docs=docs)

    def text(self, name='ARCHITECTURE.md'):
        return (self.root / name).read_text('utf8')

    def preview(self):
        return documents(self.store, 'test')

    def cli(self, *args):
        result = subprocess.run(
            [sys.executable, '-B', '.panorama/project.py', *args],
            cwd=self.root,
            capture_output=True,
            check=True,
        )
        return json.loads(result.stdout)

    def test_evolution_without_git(self):
        self.start()
        self.assertIn('规划阶段', self.text())
        self.assertIn('ARCHITECTURE.md', self.text('README.md'))
        (self.root / 'index.html').write_text('<p>hello</p>')
        self.assertIn('网页界面', self.preview()['views']['zh']['summary'][0][1])
        profile_id = self.cli('begin', '--platform', 'Codex', '--no-open')['profile']

        def finish():
            return self.cli('-s', profile_id, 'finish', '--note', 'checked')

        self.assertEqual(len(finish()['documents']['updated']), 2)
        self.assertNotIn('SQLite', self.text())
        app = self.root / 'app.py'
        app.write_text(
            "from http.server import HTTPServer\nimport sqlite3\nconn=sqlite3.connect('never-export-this.db')\n"
        )
        finish()
        for name in ('README.md', 'ARCHITECTURE.md'):
            self.assertIn('SQLite', self.text(name))
            self.assertIn('Python HTTP', self.text(name))
            self.assertNotIn('never-export-this', self.text(name))
        self.assertIn('app.py:3', self.text())
        self.assertEqual(finish()['documents']['updated'], [])
        app.unlink()
        finish()
        self.assertNotIn('SQLite', self.text())
        self.assertNotIn('Python HTTP', self.text())
        self.assertFalse(self.state()['reminders'])

    def test_manual_content_and_protection(self):
        readme = self.root / 'README.md'
        prior = b'\xef\xbb\xbf# Existing\r\nhandwritten notes\r\n'
        readme.write_bytes(prior)
        self.start()
        self.assertEqual(prior, readme.read_bytes())
        data = self.preview()
        self.assertNotIn('handwritten', json.dumps(data))
        documents(self.store, 'test', 'sync', expected=data['token'], adopt=True)
        self.assertTrue(readme.read_bytes().startswith(prior))
        self.assertEqual(self.text('README.md').count(BEGIN), 1)
        readme.write_bytes(readme.read_bytes() + b'\r\nMy footer')
        (self.root / 'index.html').write_text('<p>hi</p>')
        autosync(self.store, 'test')
        self.assertTrue(readme.read_bytes().endswith(b'\r\nMy footer'))
        self.assertIn(b'HTML', readme.read_bytes())
        changed = readme.read_bytes().replace(b'HTML', b'my edit')
        readme.write_bytes(changed)
        self.denied('DOC_CONFLICT', documents, self.store, 'test', 'sync', adopt=True)
        self.assertIn('README.md', autosync(self.store, 'test')['preserved'])
        self.assertEqual(changed, readme.read_bytes())

    def test_old_preview_and_pause(self):
        self.start()
        stale = self.preview()['token']
        (self.root / 'app.py').write_text('import flask')
        self.denied('DOC_STALE', documents, self.store, 'test', 'sync', expected=stale)
        self.cli('docs', 'pause')
        self.assertIsNone(autosync(self.store, 'test'))
        self.assertNotIn('Flask', self.text())
        self.cli('docs', 'sync', '--language', 'both')
        self.assertIn('Flask', self.text('ARCHITECTURE.zh-CN.md'))
        self.assertIn('Technology stack', self.text('README.md'))
        self.assertIn('ARCHITECTURE.zh-CN.md', self.text('README.zh-CN.md'))
        self.assertEqual(len(self.preview()['views']), 2)

    def test_manifest_is_not_runtime_and_comments_do_not_count(self):
        (self.root / 'package.json').write_text(
            '{"dependencies":{"express":"1","pg":"1"},"devDependencies":{"mysql":"*"}}'
        )
        (self.root / 'main.py').write_text('from http.client import HTTPConnection\n# import sqlite3\n')
        (self.root / 'server.js').write_text("// require('mongodb')\n/* import mysql from 'mysql2' */\n")
        (self.root / 'test_code.py').write_text('import redis\n')
        self.start()
        view = self.preview()['views']['zh']
        self.assertEqual({e['name'] for e in view['references']}, {'Express', 'PostgreSQL'})
        self.assertEqual({e['kind'] for e in view['references']}, {'declared'})
        self.assertNotIn('PostgreSQL', str(view['summary']))
        (self.root / 'server.js').write_text("import express from 'express'\nconst db = require('pg')")
        autosync(self.store, 'test')
        self.assertIn('PostgreSQL', self.text('README.md'))
        self.assertIn('Express', self.text('README.md'))

    def test_sensitive_files_links_and_isolation(self):
        external = self.home.parent / 'outside.txt'
        external.write_text('import psycopg')
        os.link(external, self.root / 'other.py')
        os.link(external, self.root / 'README.md')
        for name in ('secrets.py', '.env.py', 'private.py'):
            (self.root / name).write_text('import pymysql')
        (self.root / 'node_modules').mkdir()
        (self.root / 'node_modules' / 'app.py').write_text('import redis')
        self.start()
        self.assertEqual(self.preview()['views']['zh']['references'], [])
        self.assertEqual(external.read_text(), 'import psycopg')
        self.denied('DOC_CONFLICT', documents, self.store, 'test', 'sync', adopt=True)
        self.store.create({'id': 'other', 'name': 'second'})
        self.denied('ENABLE_FIRST', documents, self.store, 'other')
        self.denied('READ_ONLY', documents, Store(self.home, readonly=True), 'test', 'sync')

    def test_git_ignore_and_index_trigger(self):
        root = self.home.parent / 'repo'
        make_git(root)
        (root / '.gitignore').write_text('ignore.py\n')
        (root / 'ignore.py').write_text('import flask')
        enable(self.store, root, 'test', desktop=False, launch=False)
        self.root = root
        (root / 'src/core.py').write_text('import sqlite3')
        before = self.state()['rev']
        first = self.cli('index')
        self.assertIn('SQLite', self.text())
        self.assertNotIn('Flask', self.text())
        self.assertTrue(first['documents']['updated'])
        self.assertFalse(self.cli('index')['documents']['updated'])
        self.assertEqual(before, self.state()['rev'])
        self.assertEqual(self.cli('map', '--query', 'core.py')['status'], 'ready')

    def test_unchanged_files_are_reused(self):
        (self.root / 'index.html').write_text('<p>works</p>')
        (self.root / 'app.py').write_text('import sqlite3')
        self.start()
        self.assertEqual(autosync(self.store, 'test')['parsed'], 0)
        (self.root / 'app.py').write_text('import redis')
        self.assertEqual(autosync(self.store, 'test')['parsed'], 1)
        self.assertNotIn('SQLite', self.text())
        self.assertIn('Redis', self.text())
        (self.root / 'app.py').unlink()
        self.assertEqual(autosync(self.store, 'test')['parsed'], 0)
        self.assertNotIn('Redis', self.text())

    def test_no_auto_activation_when_disabled(self):
        self.start(None)
        self.assertIsNone(autosync(self.store, 'test'))
        self.assertFalse((self.root / 'README.md').exists())
        document = self.cli('docs', 'preview')
        self.assertFalse(document['active'])
        self.assertFalse((self.root / 'README.md').exists())


class HealthTests(Base):
    def setUp(self):
        super().setUp()
        self.root = self.home.parent / 'project'
        self.root.mkdir()
        enable(self.store, self.root, 'test', desktop=False, launch=False)

    def host(self, name='Codex'):
        return next(h for h in doctor(self.store, 'test')['hosts'] if h['name'] == name)

    def send(self, sid, event):
        payload = {
            'session_id': sid,
            'cwd': str(self.root),
            'hook_event_name': event,
            'prompt': 'must not be retained',
        }
        with patch('panorama.hooks.open_project'):
            return receive(self.store, 'test', 'codex', payload, profile, 19430)

    def test_no_false_hook_detection(self):
        config = configure(self.store, 'test', 'codex', True, self.root)
        self.register(A, 'Codex')
        self.apply('work.begin', A, note='UserPromptSubmit')
        self.apply('work.stop', A, note='Stop')
        self.assertEqual(self.host()['hooks'], 'ready')
        self.assertIsNone(self.host()['start'])
        self.assertEqual(self.host()['gaps'], 1)
        self.assertEqual(self.host('DeepSeek Harness')['hooks'], 'unsupported')
        path = self.root / config['path']
        path.write_text('{"hooks":{}}')
        self.assertEqual(self.host()['hooks'], 'review')
        path.write_text('{')
        self.assertEqual(self.host()['hooks'], 'review')
        self.assertNotIn('must not be retained', json.dumps(doctor(self.store, 'test')))

    def test_delivered_events_stay_with_session(self):
        self.send('a', 'UserPromptSubmit')
        self.send('b', 'UserPromptSubmit')
        self.send('a', 'Stop')
        self.assertIsNone(self.host()['stop'])
        self.send('b', 'Stop')
        report = self.host()
        self.assertEqual(report['start']['actor'], report['stop']['actor'])
        self.assertEqual(report['gaps'], 2)
        self.assertEqual(doctor(self.store, 'test')['paired'], 1)
        self.assertNotIn('must not be retained', json.dumps(self.state()))

    def test_file_evidence_is_read_only(self):
        before = self.state()
        with patch('panorama.doctor.shutil.which', return_value=None):
            report = doctor(self.store, 'test')
            self.assertTrue(all(v == 'ready' for v in report['files'].values()))
            self.assertFalse(any(v['cli'] for v in report['hosts']))
        (self.root / 'AGENTS.override.md').write_text('override')
        self.assertEqual(doctor(self.store, 'test')['files']['AGENTS.md'], 'review')
        self.assertEqual(self.state(), before)
