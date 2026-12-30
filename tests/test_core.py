"""Integration tests use isolated SQLite databases, Git repositories and loopback ports."""
from http.client import HTTPConnection
import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import threading
import unittest
import uuid
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from panorama.server import Server
from panorama.store import Problem, Store
from panorama.workspace import normalize_scope, overlaps, snapshot

A, B = 'a' * 64, 'b' * 64


def make_git(root):
    root.mkdir()
    def git(*args):
        subprocess.run(['git', '-C', str(root), *args], check=True, capture_output=True)
    git('init', '-q')
    (root / 'src').mkdir()
    (root / 'src' / 'a.txt').write_text('hello')
    (root / '.gitignore').write_text('local.tmp\n')
    git('add', '.')
    git('-c', 'user.name=Fixture', '-c', 'user.email=fixture@example.invalid',
        '-c', 'commit.gpgsign=false', '-c', 'core.hooksPath=/dev/null', 'commit', '-qm', 'fixture')
    return git


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name) / 'local'
        self.store = Store(self.home)
        self.store.create({'id': 'test', 'name': '项目'})

    def state(self):
        return self.store.state('test')

    def cmd(self, op, **data):
        return dict(op=op, request=uuid.uuid4().hex, expected_rev=self.state()['rev'], data=data)

    def apply(self, op, token='', **data):
        return self.store.apply('test', self.cmd(op, **data), web=not token, token=token)

    def register(self, token, platform):
        return self.apply('session.register', token, platform=platform, agent='test')['session']

    def queue(self):
        return self.apply('task.queue', title='Test task')['task']

    def denied(self, code, fn, *args, **kwargs):
        rev = self.state()['rev']
        with self.assertRaisesRegex(Problem, '^'+code+'$'):
            fn(*args, **kwargs)
        self.assertEqual(rev, self.state()['rev'])


class Local(Base):
    def test_replay_and_isolation(self):
        cmd = self.cmd('idea.capture', title='灵感')
        idea = self.store.apply('test', cmd, web=True)['idea']
        self.apply('task.queue', idea=idea)
        self.denied('ALREADY_QUEUED', self.apply, 'task.queue', idea=idea)
        reopened = Store(self.home)
        result = reopened.apply('test', cmd, web=True)
        self.assertTrue(result['replayed'])
        self.assertEqual(result['idea'], idea)
        self.assertEqual(len(reopened.state('test')['events']), 3)
        cmd['data']['title'] = 'altered'
        self.denied('ID_REUSED', reopened.apply, 'test', cmd, web=True)
        reopened.create({'id': 'other', 'name': 'Other'})
        self.assertEqual(reopened.state('other')['tasks'], [])
        self.denied('INVALID_ID', reopened.state, '../test')
        self.denied('ID_TAKEN', reopened.create, {'id': 'test', 'name': 'Test'})

    def test_atomic_rollback(self):
        with closing(self.store.connect(self.store.path('test'))) as db:
            db.execute("CREATE TRIGGER fault BEFORE INSERT ON events BEGIN SELECT RAISE(ABORT,'fault'); END")
            with self.assertRaises(sqlite3.IntegrityError):
                self.queue()
            self.assertEqual(self.state()['tasks'], [])
            db.execute('DROP TRIGGER fault')
            self.queue()
            for sql in ('DELETE FROM events', "UPDATE events SET actor='other'"):
                with self.assertRaises(sqlite3.IntegrityError):
                    db.execute(sql)

    def test_crash_before_commit(self):
        script = ("import os,sqlite3,sys;db=sqlite3.connect(sys.argv[1]);db.execute('BEGIN IMMEDIATE');"
                  "db.execute(\"INSERT INTO ideas VALUES ('I-0','draft',NULL)\");os._exit(11)")
        result = subprocess.run([sys.executable, '-c', script, str(self.store.path('test'))])
        self.assertEqual(result.returncode, 11)
        self.assertEqual(self.state()['ideas'], [])
        self.assertEqual(self.queue(), 'T-001')

    def test_queue_order_and_manual(self):
        one, two = self.queue(), self.queue()
        self.denied('QUEUE_MISMATCH', self.apply, 'queue.reorder', order=[two, two])
        self.apply('queue.reorder', order=[two, one])
        self.assertEqual(self.state()['tasks'][0]['id'], two)
        self.apply('task.finish', task=two, note='done by user')
        self.assertEqual(self.state()['tasks'][0]['status'], 'accepted')
        self.assertFalse(self.state()['runs'])

    def test_actor_and_secret_boundaries(self):
        self.register(A, 'Fixture')
        self.denied('FORBIDDEN', self.apply, 'task.accept', A, task='T-001')
        self.denied('FORBIDDEN', self.apply, 'session.register', platform='fake')
        self.denied('SESSION_REQUIRED', self.apply, 'turn.record', B, note='no')
        self.denied('BAD_COMMAND', self.apply, 'turn.record', A, note='no', run='R-1')
        self.denied('BAD_COMMAND', self.apply, 'task.queue', A, title='x', actor='@web')
        self.denied('SECRET_DETECTED', self.apply, 'idea.capture', title='password=unsafe')
        self.assertNotIn('credential', str(self.state()))
        self.assertNotIn(A, str(self.state()))

    def test_resources(self):
        for kind, value in [('link','https://a:b@site.org'), ('link','https://site.org/?x=1'),
                            ('link','javascript:alert(1)'), ('variable','API_KEY=abc'),
                            ('path','../../system'), ('link','https://site.org:abc')]:
            with self.assertRaises(Problem):
                self.apply('resource.add', name='ref', kind=kind, env='prod', location=value)
        for kind, value in [('link','https://example.org'), ('variable','API_KEY'), ('path','.env.local')]:
            self.apply('resource.add', name='ref', kind=kind, env='local', location=value)
        self.assertEqual(len(self.state()['resources']), 3)
        self.assertNotIn('.env.local', str(self.state()['events']))

    def test_no_fake_git(self):
        session = self.register(A, 'Fixture')
        self.denied('NO_ROOT', self.apply, 'task.grant', task=self.queue(), session=session, scope='src')

    def test_backfill_keeps_source_and_actor(self):
        sid = self.register(A, 'Fixture')
        self.apply('turn.backfill', A, source='LOG.md #1', note='Original note')
        newest = self.state()['events'][0]
        self.assertEqual(newest['actor'], sid)
        self.assertEqual(newest['op'], 'turn.backfill')
        self.assertIn('LOG.md #1', newest['note'])


class Protocol(Base):
    def setUp(self):
        super().setUp()
        self.root = self.home.parent / 'repo'
        self.git = make_git(self.root)
        self.store.bind('test', self.root)
        self.a = self.register(A, 'Fixture A')
        self.b = self.register(B, 'Fixture B')
        self.tid = self.queue()

    def grant(self):
        return self.apply('task.grant', task=self.tid, session=self.a, scope='src')

    def start(self):
        self.grant()
        return self.apply('run.claim', A, task=self.tid)['run']

    def test_competing_processes(self):
        # Two separate CLI processes use the same session and revision, but different requests.
        self.grant()
        folder = self.home / 'profiles/test'
        folder.mkdir(parents=True)
        (folder / 'session-a.key').write_text(A)
        cmd = [sys.executable, '-B', '-m', 'panorama', '--home', str(self.home), '-p', 'test',
               '-s', 'a', 'call', 'run.claim', '--task', self.tid, '--rev', str(self.state()['rev'])]
        processes = [subprocess.Popen(cmd + ['--request', req], stdout=subprocess.PIPE) for req in ('1','2')]
        results = [json.loads(p.communicate(timeout=15)[0]) for p in processes]
        self.assertEqual(sum('run' in r for r in results), 1)
        self.assertEqual(sum(r.get('error') == 'STALE' for r in results), 1)
        self.assertEqual(len(self.state()['runs']), 1)

    def test_grant_and_preflight_are_not_claims(self):
        self.assertEqual(self.store.preflight('test', self.tid, A)['reason'], 'GRANT_REQUIRED')
        self.grant()
        rev = self.state()['rev']
        self.assertTrue(self.store.preflight('test', self.tid, A)['can_claim'])
        self.assertFalse(self.store.preflight('test', self.tid, B)['can_claim'])
        self.assertEqual(rev, self.state()['rev'])
        self.assertEqual(self.state()['runs'], [])
        self.denied('GRANT_REQUIRED', self.apply, 'run.claim', B, task=self.tid)
        self.apply('task.revoke', task=self.tid)
        self.denied('GRANT_REQUIRED', self.apply, 'run.claim', A, task=self.tid)

    def test_handoff_late_reports_and_accept(self):
        self.grant()
        claim = self.cmd('run.claim', task=self.tid)
        run = self.store.apply('test', claim, token=A)['run']
        (self.root/'src/a.txt').write_text('dirty')
        data = dict(task=self.tid, run=run, note='done', checks='ok', next='verify')
        point = self.apply('run.interrupt', A, **data)['checkpoint']
        transfer = dict(task=self.tid, previous=run, checkpoint=point)
        self.apply('task.grant', session=self.b, scope='src', **transfer)
        self.denied('BAD_HANDOFF', self.apply, 'run.claim', B, **{**transfer, 'checkpoint': 'wrong'})
        new = self.apply('run.claim', B, **transfer)['run']
        self.assertTrue(self.store.apply('test', claim, token=A)['replayed'])
        self.assertEqual(self.state()['tasks'][0]['run'], new)
        self.denied('NOT_CURRENT', self.apply, 'run.checkpoint', A, **data)
        data['run'] = new
        self.apply('run.checkpoint', B, **data)
        sub = self.apply('run.submit', B, **data)
        self.denied('BAD_STATE', self.apply, 'task.accept', task=self.tid, checkpoint=point)
        self.apply('task.accept', task=self.tid, checkpoint=sub['checkpoint'])
        self.assertEqual(self.state()['tasks'][0]['status'], 'accepted')
        self.assertEqual(self.state()['runs'][0]['previous'], run)

    def test_drift_and_new_baseline(self):
        run = self.start()
        data = dict(task=self.tid, note='paused', checks='checked', next='next')
        self.apply('task.hold', task=self.tid, note='tool stopped')
        self.denied('BAD_HANDOFF', self.apply, 'task.grant', task=self.tid, scope='src',session=self.b)
        point = self.apply('task.recheck', reviewed=self.store.inspect('test', self.tid)['reviewed'],
                           **data)['checkpoint']
        self.apply('task.grant', task=self.tid, session=self.b, previous=run, checkpoint=point, scope='src')
        (self.root/'src/new').write_text('untracked')
        self.denied('WORKTREE_CHANGED', self.apply, 'run.claim', B, task=self.tid, previous=run, checkpoint=point)
        self.apply('task.revoke', task=self.tid)
        self.denied('WORKTREE_CHANGED', self.apply, 'task.grant', task=self.tid, previous=run,
                    checkpoint=point, scope='src', session=self.b)
        new = self.apply('task.recheck', reviewed=self.store.inspect('test', self.tid)['reviewed'],
                         **data)['checkpoint']
        self.assertNotEqual(point, new)

    def test_reserved_scope(self):
        self.start()
        self.apply('task.hold', task=self.tid, note='stopped')
        other = self.queue()
        self.apply('task.grant', task=other, session=self.b, scope='src/a.txt')
        self.denied('OCCUPIED', self.apply, 'run.claim', B, task=other)
        self.assertFalse(overlaps('src2/file','src'))
        self.assertTrue(overlaps('src/file','SRC'))

    def test_d05_summary_without_manifest(self):
        self.grant()
        with closing(self.store.connect(self.store.path('test'))) as db:
            db.execute('DROP TABLE manifests')
        self.assertTrue(self.store.preflight('test', self.tid, A)['can_claim'])
        item = self.root/'src/a.txt'
        item.write_text('edit')
        detail = self.store.inspect('test', self.tid)
        self.assertFalse(detail['has_manifest'])
        self.assertFalse(detail['matches'])
        self.assertEqual(detail['changes'], [])
        item.write_text('hello')
        self.apply('run.claim', A, task=self.tid)

    def test_drift_paths_and_limit(self):
        self.grant()
        old = self.state()['rev']
        item = self.root/'src/a.txt'
        item.write_text('transient')
        self.git('add', 'src/a.txt')
        item.write_text('hello')
        report = self.store.inspect('test', self.tid)
        self.assertEqual(report['changes'], [{'path':'src/a.txt','kind':'index','index':True}])
        item.unlink()
        for i in range(45):
            (self.root/f'src/new{i}.txt').write_text('private-content')
        result = self.store.preflight('test', self.tid, A, brief=True)
        self.assertFalse(result['can_claim'])
        self.assertEqual(result['detail']['total'], 46)
        self.assertEqual(result['detail']['changes'][0]['kind'], 'deleted')
        self.assertEqual(result['detail']['changes'][1]['kind'], 'added')
        self.assertEqual(len(result['detail']['changes']), 40)
        self.assertNotIn('private-content', str(result))
        self.assertNotIn('manifests', str(self.state()))
        self.assertEqual(old, self.state()['rev'])

    def test_review_is_bound_to_the_observed_snapshot(self):
        self.start()
        self.apply('task.hold', task=self.tid, note='paused')
        report = self.store.inspect('test', self.tid)
        self.assertIsNone(report['matches'])
        data = dict(task=self.tid, note='checked', checks='reviewed', next='resume')
        self.denied('REVIEW_EXPIRED', self.apply, 'task.recheck', **data)
        (self.root/'src/a.txt').write_text('edited during review')
        self.denied('REVIEW_EXPIRED', self.apply, 'task.recheck', reviewed=report['reviewed'], **data)
        current = self.store.inspect('test', self.tid)
        self.apply('task.recheck', reviewed=current['reviewed'], **data)
        self.assertTrue(self.store.inspect('test', self.tid)['matches'])

    def test_brief_distinguishes_previous_from_live(self):
        run = self.start()
        cp = self.apply('run.interrupt', A, task=self.tid, run=run,
                        note='hand over', checks='ok', next='check layout')
        self.apply('task.grant', task=self.tid, session=self.b, scope='src',
                   previous=run, checkpoint=cp['checkpoint'])
        ready = self.store.preflight('test', self.tid, B, brief=True)
        self.assertEqual(ready['last_executor']['id'], self.a)
        self.assertTrue(ready['can_claim'])
        self.apply('run.claim', B, **ready['claim_data'])
        current = self.store.preflight('test', self.tid, B, brief=True)
        self.assertTrue(current['current_holder'])
        self.assertNotIn('claim_data', current)
        self.assertEqual(current['checkpoint']['next'], 'check layout')
        self.assertEqual(current['checkpoint']['source']['id'], self.a)
        self.assertEqual(current['recording'], 'manual')
        self.assertTrue(self.store.inspect('test', self.tid)['matches'])
        self.assertFalse(self.store.preflight('test', self.tid, A, brief=True)['current_holder'])

    def test_index_dirty_and_ignored(self):
        self.grant()
        (self.root/'src/local.tmp').write_text('ignored')
        self.assertTrue(self.store.preflight('test', self.tid, A)['can_claim'])
        file = self.root/'src/a.txt'
        file.write_text('dirty')
        self.denied('WORKTREE_CHANGED', self.apply, 'run.claim', A, task=self.tid)
        self.git('add', 'src')
        file.write_text('hello')
        self.denied('WORKTREE_CHANGED', self.apply, 'run.claim', A, task=self.tid)

    def test_reject_changed_candidate(self):
        run = self.start()
        result = self.apply('run.submit', A, task=self.tid, run=run, note='candidate', checks='passed')
        (self.root/'src/a.txt').write_text('new')
        self.denied('WORKTREE_CHANGED', self.apply, 'task.accept', task=self.tid, checkpoint=result['checkpoint'])
        self.apply('task.return', task=self.tid, note='review')

    def test_snapshot_changed_during_read(self):
        import hashlib
        original = hashlib.file_digest
        def change(file, name):
            digest = original(file, name)
            (self.root/'src/new.txt').write_text('changed during reading')
            return digest
        with patch('panorama.workspace.hashlib.file_digest', change):
            self.denied('WORKTREE_CHANGED', snapshot, str(self.root), 'src')

    def test_paths_and_aliases(self):
        for path in ('..', '../x', 'C:/Users', '.git/config', '.env', 'src/../etc', 'src//x', 'src:stream'):
            with self.assertRaises(Problem):
                normalize_scope(path)
        if os.name == 'nt':
            self.denied('INVALID_SCOPE', snapshot, str(self.root), 'SRC')
        os.link(self.root/'src/a.txt', self.root/'alias')
        self.denied('UNSAFE_PATH', snapshot, str(self.root), 'src')


class Http(Base):
    def test_http_boundaries(self):
        with Server(self.store) as server:
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                def http(path, data=None, **headers):
                    con = HTTPConnection(server.authority, timeout=5)
                    try:
                        con.request('POST' if data else 'GET', path, json.dumps(data) if data else None, headers)
                        resp = con.getresponse()
                        return resp.status, json.loads(resp.read())
                    finally:
                        con.close()
                self.assertEqual(http('/api/projects', Host='example.org')[0], 403)
                self.assertEqual(http('/api/projects', Origin='https://site.org')[0], 403)
                self.assertEqual(http('/../.panorama/local/catalog.sqlite3')[0], 404)
                nonce = http('/api/projects')[1]['nonce']
                body = dict(project='test', command=self.cmd('task.queue', title='Web'))
                headers = {'X-Panorama': nonce, 'Content-Type': 'application/json', 'Origin': server.url}
                target = dict(project='test', task='T-001')
                self.assertEqual(http('/api/inspect', target)[0], 403)
                self.assertEqual(http('/api/inspect', dict(target,scope='other'), **headers)[0], 409)
                self.assertEqual(http('/api/command', body)[0], 403)
                self.assertEqual(http('/api/command', body, **headers)[0], 200)
                self.assertTrue(http('/api/command', body, **headers)[1]['replayed'])
                self.assertEqual(http('/api/projects', {'id':'hack','name':'x','root':'/'}, **headers)[0], 409)
                body['command'] = self.cmd('run.claim', task='T-001')
                self.assertEqual(http('/api/command', body, **headers)[0], 403)
                self.assertEqual(self.state()['tasks'][0]['title'], 'Web')
            finally:
                server.shutdown()
                thread.join()
