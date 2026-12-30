"""Real project history, local milestones, evidence boundaries and content comparison."""

import json
import os
import subprocess
import sys
from contextlib import closing
from unittest.mock import patch

from test_core import A, B, Base, make_git

from panorama.enable import enable
from panorama.source_map import build, locate
from panorama.store import Store, pack
from panorama.versions import versions
from panorama.workspace import git


class Milestones(Base):
    def setUp(self):
        super().setUp()
        self.root = self.home.parent / '站点'
        self.root.mkdir()
        enable(self.store, self.root, 'test', desktop=False, launch=False, docs=None)
        self.file = self.root / 'index.html'
        self.file.write_text('<p>Hi</p>')

    def view(self, **data):
        return versions(self.store, dict(project='test', **data))

    def save(self, name='D01', **data):
        return self.view(action='save', name=name, title='milestone', **data)

    def test_no_git_to_sqlite_to_removal(self):
        first = self.view()
        self.assertIsNone(first['git'])
        self.assertTrue(first['diff']['baseline'])
        self.save()
        self.assertEqual(self.view(target='auto')['item']['name'], 'D01')
        source = self.root / 'server.py'
        source.write_text('import sqlite3\nfrom http.server import HTTPServer\nsqlite3.connect("file")')
        self.save('v1.0.0-preview.1')
        source.unlink()
        self.file.write_text('<p>OK</p>')
        self.save('D03')
        second = self.view(target='v1.0.0-preview.1')
        self.assertEqual(second['base'], 'D01')
        self.assertIn('SQLite', [r['name'] for r in second['diff']['detected']])
        self.assertEqual(second['diff']['files']['added']['paths'], ['server.py'])
        third = self.view(target='D03')
        self.assertIn('SQLite', [r['name'] for r in third['diff']['missing']])
        self.assertEqual(third['diff']['files']['removed']['paths'], ['server.py'])
        custom = self.view(target='D03', base='D01')
        self.assertEqual(custom['diff']['files']['changed']['paths'], ['index.html'])
        self.assertFalse(custom['diff']['missing'])
        self.denied('VERSION_ORDER', self.view, target='D01', base='D03')
        self.denied('NOT_FOUND', self.view, target='D04')

    def test_reject_stale_source_revision_and_previous_snapshot(self):
        preview = self.view()['expected']
        before = self.file.stat()
        self.file.write_text('<p>Yo</p>')
        os.utime(self.file, ns=(before.st_atime_ns, before.st_mtime_ns))
        self.denied('VERSION_STALE', self.save, expected=preview)
        preview = self.view()['expected']
        self.queue()
        self.denied('VERSION_STALE', self.save, expected=preview)
        preview = self.view()['expected']
        self.save(expected=preview)
        self.denied('VERSION_STALE', self.save, 'D02', expected=preview)
        self.assertEqual(len(self.view()['history']), 1)

    def test_guarded_web_and_read_only(self):
        body = {'project': 'test', 'action': 'save', 'name': 'v1.0.0', 'title': 'Web'}
        self.denied('BAD_COMMAND', versions, self.store, body, web=True)
        self.denied('BAD_COMMAND', versions, self.store, {**body, 'actor': 'fake'})
        self.denied('SESSION_REQUIRED', versions, self.store, body, token=A)
        ro = Store(self.home, readonly=True)
        self.denied('READ_ONLY', versions, ro, body)
        expected = versions(ro, {'project': 'test'})['expected']
        state = self.state()
        versions(self.store, {**body, 'expected': expected}, web=True)
        self.assertEqual(self.state(), state)
        snap = self.view(target='v1.0.0')
        self.assertEqual(snap['item']['recorder']['id'], '@web')
        self.denied('VERSION_EXISTS', self.save, 'v1.0.0')
        self.denied('VERSION_NAME', self.save, '../foo')
        self.denied('SECRET_DETECTED', self.save, 'D02', checks='token=shouldnotappear')

    def test_filtered_files_and_bounded_diff(self):
        self.save()
        for rel in ['secrets.py', '.env', 'token.js', 'private.py', 'cert.pem']:
            (self.root / rel).write_text('never-export')
        for i in range(44):
            (self.root / f'page{i}.py').write_text('# source-is-private')
        os.link(self.file, self.root / 'alias.html')
        self.save('D02')
        result = self.view(target='D02')['diff']['files']
        self.assertEqual(result['added']['count'], 44)
        self.assertEqual(len(result['added']['paths']), 40)
        self.assertEqual(result['removed']['paths'], ['index.html'])
        with closing(self.store.open('test')) as db:
            raw = db.execute("SELECT snapshot FROM milestones WHERE name='D02'").fetchone()[0]
        for hidden in [
            'source-is-private',
            'never-export',
            str(self.root),
            'secrets.py',
            'token.js',
            'alias.html',
        ]:
            self.assertNotIn(hidden, raw)

    def test_cli_profile_and_project_isolation(self):
        def run(*args):
            return json.loads(
                subprocess.check_output(
                    [sys.executable, '-B', '.panorama/project.py', *args], cwd=self.root
                )
            )

        profile = run('begin', '--platform', 'Codex', '--no-open')['profile']
        run('-s', profile, 'finish', '--note', 'UI checked')
        run('-s', profile, 'versions', 'save', '--name', 'D10', '--title', 'CLI', '--checks', 'local')
        record = run('versions', '--target', 'D10')
        self.assertEqual(record['item']['recorder']['platform'], 'Codex')
        self.assertEqual(record['activity']['records'][0]['note'], 'UI checked')
        self.store.create({'id': 'other', 'name': 'Other'})
        self.denied('NOT_FOUND', versions, self.store, {'project': 'other', 'target': 'D10'})
        self.denied('ENABLE_FIRST', versions, self.store, {'project': 'other'})

    def test_git_init_without_commit(self):
        subprocess.run(['git', 'init', '-q'], cwd=self.root, check=True)
        result = self.view()
        self.assertFalse(result['git']['head'])
        self.assertTrue(result['git']['dirty'])
        self.assertFalse(result['commits'])
        self.save()
        self.assertEqual(self.view(target='D01')['git'], result['git'])


class BoundVersions(Base):
    def setUp(self):
        super().setUp()
        self.root = self.home.parent / 'repo'
        self.git = make_git(self.root)
        self.store.bind('test', self.root)

    def preview(self, **extra):
        return versions(self.store, dict(project='test', **extra))

    def save(self, name):
        return self.preview(action='save', name=name, title='snapshot')

    def test_bilingual_module_to_source(self):
        (self.root / 'src/a.py').write_text('def first(): pass')
        (self.root / 'src/b.py').write_text('def overview(): pass\ndef highlight(): pass')
        self.save('D01')
        rules = {
            'version': 1,
            'modules': [
                {'id': 'misc', 'files': ['src/a.py']},
                {
                    'id': 'timeline',
                    'name': '版本演进与对比',
                    'en': 'Version history',
                    'files': ['src/a.py', 'src/b.py'],
                    'focus': 'highlight',
                },
            ],
        }
        (self.root / 'panorama-map.json').write_text(pack(rules), encoding='utf8')
        build(self.store, 'test')
        for word in ('版本演进', 'Version history', 'timeline'):
            result = locate(self.store, 'test', query=word)
            self.assertEqual(result['matches'], 2)
            self.assertEqual(result['results'][0]['path'], 'src/b.py')
            self.assertEqual(result['results'][0]['symbols'][0]['name'], 'highlight')
        self.assertEqual(len(self.preview()['diff']['modules']['added']), 2)

    def test_git_is_read_only_and_not_a_release(self):
        self.git('tag', 'v1.0.0')
        self.assertFalse(self.preview()['git']['dirty'])
        self.save('D01')
        self.git('tag', 'sk-1234567890123456789')
        (self.root / '.gitignore').write_text('hidden.py\n')
        (self.root / 'hidden.py').write_text('hidden')
        (self.root / 'src/work.py').write_text('import sqlite3')
        before = git(self.root, 'status', '--porcelain')
        tags = git(self.root, 'tag', '--list')
        current = self.preview()
        self.assertEqual(current['git']['tags'], ['v1.0.0'])
        self.assertEqual(current['commits'][0]['tags'], ['v1.0.0'])
        self.assertEqual(current['diff']['files']['added']['paths'], ['src/work.py'])
        self.assertTrue(current['git']['dirty'])
        self.assertNotIn('fixture@example.invalid', pack(current))
        self.save('D02')
        self.assertEqual(git(self.root, 'status', '--porcelain'), before)
        self.assertEqual(git(self.root, 'tag', '--list'), tags)
        self.assertFalse(self.preview(target='D01')['git']['dirty'])
        self.assertNotIn('sk-123', pack(current))
        self.assertFalse(self.preview(target='D01')['commits'])

    def test_checkpoint_ownership_and_user_review(self):
        a = self.register(A, 'Codex')
        b = self.register(B, 'Claude Code')
        task = self.queue()
        self.queue()
        self.save('D01')
        self.apply('task.grant', task=task, session=a, scope='src')
        run = self.apply('run.claim', A, task=task)['run']
        cp = self.apply(
            'run.interrupt', A, run=run, task=task, note='part one', checks='check A', next='test'
        )['checkpoint']
        self.save('D02')
        link = {'task': task, 'previous': run, 'checkpoint': cp}
        self.apply('task.grant', session=b, scope='src', **link)
        new = self.apply('run.claim', B, **link)['run']
        point = self.apply('run.submit', B, task=task, run=new, note='ready', checks='check B')[
            'checkpoint'
        ]
        self.save('D03')
        self.apply('task.accept', task=task, checkpoint=point)
        old = self.preview(target='D02')['activity']['records']
        new_log = self.preview(target='D03')['activity']['records']
        self.assertEqual([r['task'] for r in old], [task, task])
        self.assertEqual(
            (old[0]['execution'], old[0]['checks'], old[0]['platform']), (run, 'check A', 'Codex')
        )
        self.assertEqual(
            (new_log[0]['op'], new_log[0]['checks'], new_log[0]['platform']),
            ('run.submit', 'check B', 'Claude Code'),
        )
        self.assertEqual([r['op'] for r in self.preview()['activity']['records']], ['task.accept'])
        self.assertEqual(self.preview(target='D03', base='D01')['activity']['count'], 4)
        self.assertNotIn('turn.auto', pack(new_log))

    def test_git_changes_mid_scan(self):
        with patch('panorama.versions.git_state', side_effect=[{'head': 'a'}, {'head': 'b'}]):
            self.denied('WORKTREE_CHANGED', self.save, 'D01')
        self.assertFalse(self.preview()['history'])
