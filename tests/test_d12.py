"""A handoff reads live evidence without granting, claiming, or crossing project boundaries."""

import json
import subprocess
import sys
from unittest.mock import patch

from test_core import A, B, Base, make_git

from panorama.connect import configuration
from panorama.enable import enable
from panorama.handoff import handoff
from panorama.mcp import Tools
from panorama.source_map import build
from panorama.store import Problem, pack
from panorama.versions import versions


class Handoff(Base):
    def preview(self, task=None, **options):
        return handoff(self.store, 'test', task, **options)

    def test_planning_only_and_isolation(self):
        self.store.create({'id': 'other', 'name': 'Separate'})
        self.queue()
        self.register(A, 'Codex')
        self.apply('idea.capture', title='not approved')
        self.apply('resource.add', name='private', kind='path', env='local', location='config.json')
        self.apply(
            'turn.record',
            A,
            note='review https://example.org/link and C:\\private\\details',
            checks='tests run',
            blockers='needs input',
            next='inspect',
        )
        before = self.state()
        data = self.preview()
        self.assertEqual(data['architecture']['status'], 'ENABLE_FIRST')
        self.assertEqual(data['tasks'][0]['status'], 'queued')
        self.assertEqual(data['gate'], 'project')
        self.assertEqual(data['project_summary']['source']['platform'], 'Codex')
        self.assertEqual(data['project_summary']['blockers'], 'needs input')
        for text in ('not approved', 'private', 'example.org', 'config.json', str(self.home), A):
            self.assertNotIn(text, pack(data))
        self.assertEqual(before, self.state())
        self.assertNotIn('needs input', pack(handoff(self.store, 'other')))
        self.denied('NOT_FOUND', self.preview, 'T-999')
        self.denied('BAD_COMMAND', self.preview, '../test')
        self.denied('INVALID_MODULE', self.preview, module='; run')
        self.denied(
            'SECRET_DETECTED', self.apply, 'turn.record', A, note='note', blockers='api_key=hidden'
        )

    def test_finish_and_live_cli_without_git(self):
        root = self.home.parent / '项目'
        root.mkdir()
        (root / 'index.html').write_text('<p>hello</p>')
        enable(self.store, root, 'test', desktop=False, launch=False)

        def cli(*args):
            return json.loads(
                subprocess.check_output([sys.executable, '-B', '.panorama/project.py', *args], cwd=root)
            )

        profile = cli('begin', '--platform', 'DeepSeek Harness', '--no-open')['profile']
        cli(
            '-s',
            profile,
            'finish',
            '--note',
            'work done',
            '--checks',
            '3 tests',
            '--blockers',
            'UI pending',
            '--next',
            'review',
        )
        info = cli('handoff')
        self.assertTrue(info['read_only'])
        self.assertEqual(info['gaps'], 0)
        self.assertIn('AGENTS.md', info['architecture']['rules'])
        self.assertIn('README.md', info['architecture']['docs'])
        self.assertEqual(info['architecture']['languages'], ['HTML'])
        self.assertEqual(info['project_summary']['next'], 'review')
        self.assertEqual(info['project_summary']['checks'], '3 tests')
        self.assertEqual(info['project_summary']['source']['platform'], 'DeepSeek Harness')
        self.assertEqual(info['stamp'], cli('handoff')['stamp'])
        self.assertNotIn(profile, pack(info))

    def test_mcp_is_explicit_and_pinned_memory_rejected(self):
        tid = self.queue()
        self.register(A, 'Codex')
        self.apply('turn.record', A, note='project only')
        plain = Tools(self.home, 'test')
        pinned = Tools(self.home, 'test', tid)
        self.denied('TOOL_NOT_AVAILABLE', plain.call, 'panorama_handoff', {})
        self.denied('TOOL_NOT_AVAILABLE', pinned.call, 'panorama_handoff', {})
        self.assertNotIn('project only', pack(pinned.call('panorama_task', {})))
        self.denied('PROJECT_MEMORY_ONLY', Tools, self.home, 'test', tid, with_handoff=True)
        self.denied('PROJECT_MEMORY_ONLY', configuration, self.store, 'test', tid, with_handoff=True)
        memory = Tools(self.home, 'test', with_handoff=True)
        self.denied('INVALID_ARGUMENTS', memory.call, 'panorama_handoff', {'module': 'demo'})
        self.denied('INVALID_ARGUMENTS', memory.call, 'panorama_handoff', {'project': 'other'})
        self.assertEqual(memory.call('panorama_handoff', {})['source']['status'], 'disabled')
        config = configuration(self.store, 'test', with_handoff=True, check=True)
        self.assertIn('--handoff', config['codex'])
        self.assertIn('panorama_handoff', config['check']['tools'])
        self.assertNotIn('panorama_claim', config['check']['tools'])


class GitHandoff(Base):
    def setUp(self):
        super().setUp()
        self.root = self.home.parent / 'repo'
        make_git(self.root)
        self.store.bind('test', self.root)
        self.a = self.register(A, 'Codex')
        self.b = self.register(B, 'Claude Code')
        self.tid = self.queue()
        self.other = self.apply('task.queue', title='separate task')['task']
        self.file = self.root / 'src/app.py'
        self.file.write_text('def run(): return 1\n')
        (self.root / 'src_old').mkdir()
        (self.root / 'src_old/outside.py').write_text('def outside(): return 2\n')
        (self.root / 'tests').mkdir()
        (self.root / 'tests/test_app.py').write_text('from src.app import run\n')
        (self.root / 'panorama-map.json').write_text(
            pack(
                {
                    'version': 1,
                    'modules': [
                        {
                            'id': 'app',
                            'name': '站点',
                            'files': ['src_old/outside.py', 'src/app.py', 'tests/test_app.py'],
                            'focus': 'run',
                        }
                    ],
                }
            ),
            encoding='utf8',
        )

    def save(self, label):
        return versions(
            self.store, {'project': 'test', 'action': 'save', 'name': label, 'title': 'Checkpoint'}
        )

    def view(self):
        return handoff(self.store, 'test', self.tid)

    def start(self):
        self.apply('task.grant', task=self.tid, scope='src', session=self.a)
        return self.apply('run.claim', A, task=self.tid)['run']

    def test_two_intervals_and_mcp_consent(self):
        self.save('D01')
        self.file.write_text('import sqlite3\ndef run(): return sqlite3.connect(":memory:")\n')
        self.save('D02')
        build(self.store, 'test')
        memory = Tools(self.home, 'test', with_handoff=True)
        data = memory.call('panorama_handoff', {})
        self.assertNotIn('src/app.py', pack(data))
        self.assertEqual(data['source']['status'], 'disabled')
        self.assertEqual(data['architecture']['delta']['changed'], 0)
        self.assertEqual(data['architecture']['last_delta']['changed'], 1)
        self.assertEqual(data['architecture']['tech'][0]['name'], 'SQLite')
        expanded = Tools(self.home, 'test', with_handoff=True, with_map=True)
        old = expanded.call('panorama_handoff', {'module': 'app'})
        self.assertEqual(old['source']['entries'][0]['line'], 2)
        self.assertEqual(old['source']['entries'][0]['symbol'], 'run')
        self.assertIn('test_app.py', old['source']['suggested_checks'][0])
        self.denied('INVALID_MODULE', expanded.call, 'panorama_handoff', {'module': 'unknown'})
        self.file.write_text('def run(): pass\n')
        fresh = expanded.call('panorama_handoff', {})
        self.assertEqual(fresh['architecture']['delta']['changed'], 1)
        self.assertNotEqual(fresh['stamp'], old['stamp'])
        self.assertEqual(fresh['source'], {'status': 'stale'})

    def test_grant_scope_is_not_a_claim(self):
        self.apply('turn.record', A, note='Project private note')
        build(self.store, 'test')
        self.assertEqual(self.view()['source']['status'], 'unscoped')
        self.apply('task.grant', task=self.tid, scope='src', session=self.a)
        info = self.view()
        self.assertEqual(info['gate'], 'assigned')
        self.assertFalse(info.get('active_run'))
        for text in (
            'Project private note',
            'separate task',
            'outside.py',
            'test_app.py',
            'src_old',
            'claim_data',
        ):
            self.assertNotIn(text, pack(info))
        self.assertEqual(info['source']['entries'][0]['path'], 'src/app.py')
        self.file.write_text('def run(): return 2\n')
        self.assertEqual(self.view()['gate'], 'drift')
        self.assertEqual(self.state()['tasks'][0]['status'], 'queued')
        self.denied('INVALID_MODULE', handoff, self.store, 'test', self.tid, module='app')

    def test_prior_worker_checkpoint_cannot_unlock_held_run(self):
        run = self.start()
        cp = self.apply(
            'run.interrupt', A, task=self.tid, run=run, note='old', checks='A tests', next='continue'
        )['checkpoint']
        self.assertEqual(self.view()['checkpoint']['source']['platform'], 'Codex')
        link = {'task': self.tid, 'previous': run, 'checkpoint': cp}
        self.apply('task.grant', session=self.b, scope='src', **link)
        new = self.apply('run.claim', B, **link)['run']
        self.assertEqual(self.view()['gate'], 'active')
        self.apply(
            'turn.record',
            B,
            task=self.tid,
            run=new,
            note='new',
            checks='B checks',
            blockers='pending review',
        )
        self.apply('task.hold', task=self.tid, note='verify first')
        view = self.view()
        self.assertEqual(view['gate'], 'no_checkpoint')
        self.assertNotIn('checkpoint', view)
        self.assertEqual(view['prior_checkpoint']['id'], cp)
        self.assertEqual(view['last_worker']['platform'], 'Claude Code')
        self.assertEqual(view['summary']['checks'], 'B checks')
        self.assertEqual(view['owner_note']['note'], 'verify first')
        task = Tools(self.home, 'test', self.tid).call('panorama_task', {})
        self.assertEqual(task['summary']['blockers'], 'pending review')

    def test_submission_never_implies_acceptance(self):
        run = self.start()
        cp = self.apply('run.submit', A, task=self.tid, run=run, note='candidate', checks='reported')[
            'checkpoint'
        ]
        self.assertEqual(self.view()['gate'], 'review')
        recent = handoff(self.store, 'test')['recent_task']
        self.assertEqual(
            (recent['task'], recent['op'], recent['checks']), (self.tid, 'run.submit', 'reported')
        )
        self.apply('task.accept', task=self.tid, checkpoint=cp)
        self.assertEqual(self.view()['gate'], 'accepted')

    def test_reject_concurrent_changes_and_milestones(self):
        from panorama.handoff import project_facts

        def race(*args):
            data = project_facts(*args)
            self.save('D01')
            return data

        with patch('panorama.handoff.project_facts', side_effect=race):
            self.denied('HANDOFF_STALE', handoff, self.store, 'test')
        with (
            patch('panorama.handoff.route', side_effect=lambda *args: self.queue()),
            self.assertRaisesRegex(Problem, 'HANDOFF_STALE'),
        ):
            handoff(self.store, 'test')
