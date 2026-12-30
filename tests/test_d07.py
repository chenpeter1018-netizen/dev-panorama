"""MCP, observer and cross-platform acceptance in temporary projects only."""

import json
import sqlite3
import subprocess
import threading
import tomllib
from contextlib import closing
from http.client import HTTPConnection
from io import BytesIO
from unittest.mock import patch

from test_core import A, B, Base, make_git

from panorama.connect import configuration
from panorama.mcp import Tools
from panorama.observe import boundary, observe
from panorama.server import Server
from panorama.store import Store

START = b'{"type":"turn.started"}\n'
STOP = b'{"type":"turn.completed"}\n'
DSH = b'{"type":"session","sessionId":"private-id"}\n{"type":"final","sessionId":"private-id"}\n'


class Transport(Base):
    def test_local_config_http_boundaries(self):
        before = self.state()
        with Server(self.store) as server:
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:

                def post(payload, headers):
                    with closing(HTTPConnection(server.authority, timeout=5)) as conn:
                        conn.request('POST', '/api/connect', payload, headers)
                        reply = conn.getresponse()
                        return reply.status, json.loads(reply.read())

                headers = {
                    'Origin': server.url,
                    'Content-Type': 'application/json',
                    'X-Panorama': server.nonce,
                }
                with patch('panorama.connect.subprocess.run') as process:
                    for _ in range(30):
                        self.assertEqual(post(b'not json', {})[0], 403)
                    self.assertEqual(
                        post(
                            b'{"project":"test","check":true}',
                            dict(headers, Origin='https://example.org'),
                        )[0],
                        403,
                    )
                    self.assertEqual(
                        post(b'{"project":"test","check":true,"command":"override"}', headers)[0], 409
                    )
                    self.assertEqual(post(b'{"project":"test","write":"yes"}', headers)[0], 409)
                    process.assert_not_called()
                self.assertEqual(post(b'{"project":"test"}', headers)[0], 200)
                self.assertEqual(self.state(), before)
            finally:
                server.shutdown()
                thread.join()

    def test_real_stdio_and_client_templates(self):
        tid = self.apply('task.queue', title='中文任务')['task']
        cfg = configuration(self.store, 'test', tid)
        server = json.loads(cfg['json'])['mcpServers']['panorama']
        self.assertEqual(tomllib.loads(cfg['codex'])['mcp_servers']['panorama'], server)
        self.assertIn('@deepseek-ai/dsh-mcp-client', cfg['dsh'])
        self.assertNotIn('--write', cfg['dsh'])

        def frame(method, i=None, **params):
            v = {'jsonrpc': '2.0', 'method': method, 'params': params}
            if i is not None:
                v['id'] = i
            return (json.dumps(v) + '\n').encode()

        data = (
            b'xxx\n'
            + frame('tools/list', 0)
            + frame('initialize', 1, protocolVersion='2025-11-25')
            + frame('notifications/initialized')
            + frame('tools/list', 2)
            + frame('tools/call', 3, name='panorama_task')
            + frame('tools/call', 4, name='panorama_claim', arguments={})
            + frame('tools/call', 5, name='panorama_task', arguments={'task': 'T-002'})
            + frame('ping', 6)
        )
        before = self.state()
        result = subprocess.run(
            [server['command'], *server['args']],
            input=data,
            capture_output=True,
            cwd=self.home.parent,
            timeout=15,
            check=True,
        )
        self.assertEqual(result.stderr, b'')
        replies = [json.loads(raw) for raw in result.stdout.splitlines()]
        self.assertEqual([r['id'] for r in replies], [None, 0, 1, 2, 3, 4, 5, 6])
        self.assertEqual(replies[0]['error']['code'], -32700)
        self.assertIn('error', replies[1])
        self.assertEqual(replies[2]['result']['protocolVersion'], '2025-11-25')
        self.assertEqual(
            {t['name'] for t in replies[3]['result']['tools']}, {'panorama_task', 'panorama_inspect'}
        )
        self.assertEqual(replies[4]['result']['structuredContent']['task']['title'], '中文任务')
        self.assertTrue(replies[5]['result']['isError'])
        self.assertTrue(replies[6]['result']['isError'])
        self.assertEqual(self.state(), before)

    def test_readonly_scope_and_minimal_queries(self):
        empty = self.home / 'nonexistent'
        self.denied('HOME_NOT_FOUND', Tools, empty, 'test')
        self.assertFalse(empty.exists())
        self.store.create({'id': 'other', 'name': 'Other'})
        self.store.apply('other', self.cmd('task.queue', title='another project'), web=True)
        tid = self.queue()
        for i in range(21):
            self.apply('task.queue', title='another task')
        tool = Tools(self.home, 'test')
        with patch.object(Store, 'state', side_effect=AssertionError('full project read')):
            result = tool.call('panorama_queue', {})
            self.assertEqual((result['open_count'], len(result['tasks'])), (22, 20))
            self.assertNotIn('another project', str(result))
            result = tool.call('panorama_task', {'task': tid})
            self.assertNotIn('another task', str(result))
        self.denied('INVALID_ARGUMENTS', tool.call, 'panorama_task', {'task': tid, 'project': 'other'})
        self.denied('BINDING_REQUIRED', Tools, self.home, 'test', tid, None, True)
        self.denied('SESSION_REQUIRED', Tools, self.home, 'test', tid, 'missing', True)
        self.denied('NOT_FOUND', Tools, self.home, 'test', 'T-999')
        with closing(tool.store.open('test')) as db, self.assertRaises(sqlite3.OperationalError):
            db.execute("UPDATE tasks SET title='write'")

    def test_local_check_without_ai(self):
        tid = self.queue()
        before = self.state()
        checked = configuration(self.store, 'test', tid, check=True)
        self.assertEqual(checked['check']['tools'], ['panorama_inspect', 'panorama_task'])
        self.assertEqual(self.state(), before)
        with patch('panorama.connect.subprocess.run', side_effect=OSError):
            self.denied('CHECK_FAILED', configuration, self.store, 'test', check=True)


class Flow(Base):
    def setUp(self):
        super().setUp()
        repo = self.home.parent / 'git'
        make_git(repo)
        self.store.bind('test', str(repo))
        self.task = self.queue()
        self.a = self.register(A, 'Codex')
        self.b = self.register(B, 'DeepSeek Harness')
        folder = self.home / 'profiles' / 'test'
        folder.mkdir(parents=True)
        for name, token in [('first', A), ('second', B)]:
            (folder / ('session-' + name + '.key')).write_text(token)
        self.codex = Tools(self.home, 'test', self.task, 'first', True)
        self.dsh = Tools(self.home, 'test', self.task, 'second', True)

    def claim(self):
        self.apply('task.grant', task=self.task, session=self.a, scope='src')
        brief = self.codex.call('panorama_brief', {})
        self.runid = self.codex.call('panorama_claim', dict(brief['claim_data'], request='claim'))['run']

    def watch(self, raw, key='unique', token=A, source='codex'):
        return observe(self.store, 'test', token, self.task, self.runid, source, key, BytesIO(raw))

    def progress(self, **changes):
        data = {
            'run': self.runid,
            'rev': self.state()['rev'],
            'request': 'save',
            'note': 'tested a',
            'checks': '1 passed',
            'next': 'review',
        }
        data.update(changes)
        return data

    def test_binding_and_allowlist(self):
        cfg = configuration(self.store, 'test', self.task, 'first', True)
        self.assertNotIn(A, str(cfg))
        self.assertEqual(cfg['session'], self.a)
        self.denied('TOOL_NOT_AVAILABLE', self.codex.call, 'task.grant', {})
        self.denied(
            'GRANT_REQUIRED',
            self.codex.call,
            'panorama_claim',
            {'request': 'claim', 'rev': self.state()['rev']},
        )
        self.claim()
        for extra in ('project', 'actor', 'session', 'task', 'scope', 'token'):
            self.denied(
                'INVALID_ARGUMENTS',
                self.codex.call,
                'panorama_checkpoint',
                self.progress(**{extra: 'x'}),
            )
        self.denied('INVALID_REVISION', self.codex.call, 'panorama_checkpoint', self.progress(rev=True))
        self.denied('NOT_CURRENT', self.dsh.call, 'panorama_checkpoint', self.progress())
        self.denied('STALE', self.codex.call, 'panorama_checkpoint', self.progress(rev=1))

    def test_actual_model_separate_from_client_on_mcp_record(self):
        from panorama.metrics import overview

        self.claim()
        schema = self.codex.tools['panorama_record']['inputSchema']
        self.assertEqual(schema['properties']['tokens']['minimum'], 0)
        for invalid in [-1, True, 0.1, 10**12]:
            self.denied('INVALID_ARGUMENTS', self.codex.call, 'panorama_record',
                        self.progress(tokens=invalid))
        data = self.progress(model='deepseek-chat', tokens=725)
        self.codex.call('panorama_record', data)
        self.assertTrue(self.codex.call('panorama_record', data)['replayed'])
        usage = overview(self.store, 'test')['usage']
        self.assertEqual(usage, [dict(platform='Codex', model='deepseek-chat',
                                     turns=1, reported=1, tokens=725)])

    def test_summary_transaction_and_retry(self):
        self.claim()
        data = self.progress()
        with closing(self.store.open('test')) as db:
            db.execute("""CREATE TRIGGER fault BEFORE INSERT ON events WHEN NEW.op='run.checkpoint'
                BEGIN SELECT RAISE(ABORT,'fault'); END""")
            with self.assertRaises(sqlite3.IntegrityError):
                self.codex.call('panorama_checkpoint', data)
            db.execute('DROP TRIGGER fault')
        self.assertEqual(self.state()['rev'], data['rev'])
        self.assertEqual(self.state()['checkpoints'], [])
        cp = self.codex.call('panorama_checkpoint', data)
        self.assertEqual(cp['rev'], data['rev'] + 2)
        self.assertEqual(cp['summary_rev'], cp['rev'] - 1)
        self.assertTrue(self.codex.call('panorama_checkpoint', data)['replayed'])
        self.denied('ID_REUSED', self.codex.call, 'panorama_checkpoint', dict(data, note='edited'))
        self.codex.call(
            'panorama_record',
            {'run': self.runid, 'request': 'explicit', 'rev': cp['rev'], 'note': 'summary'},
        )
        end = self.codex.call('panorama_submit', self.progress(request='end'))
        self.assertEqual(end['rev'], cp['rev'] + 2)
        self.assertNotIn('summary_rev', end)
        self.assertEqual(self.state()['tasks'][0]['status'], 'review')
        self.assertEqual(sum(e['op'] == 'turn.auto' for e in self.state()['events']), 1)
        self.denied('NOT_CURRENT', self.codex.call, 'panorama_checkpoint', self.progress(request='late'))

    def test_observation_and_handoff(self):
        self.claim()
        self.watch(START + b'{"type":"chat","message":"do-not-store"}\n' + STOP)
        self.assertNotIn(b'do-not-store', self.store.path('test').read_bytes())
        self.assertEqual(self.state()['reminders'][0]['reason'], 'no_summary')
        self.assertTrue(self.watch(START + STOP)['replayed'])
        self.codex.call('panorama_checkpoint', self.progress())
        self.assertFalse(self.state()['reminders'])
        gap = self.watch(START + b'{"type":"turn.failed"}\n', 'failed')
        cp = self.codex.call('panorama_interrupt', self.progress(request='end'))
        self.assertEqual(self.state()['reminders'][0]['reason'], 'incomplete')
        self.apply(
            'task.grant',
            task=self.task,
            scope='src',
            session=self.b,
            previous=self.runid,
            checkpoint=cp['checkpoint'],
        )
        params = self.dsh.call('panorama_brief', {})['claim_data']
        run = self.dsh.call('panorama_claim', dict(params, request='next'))['run']
        self.assertTrue(self.dsh.call('panorama_task', {})['checkpoint']['previous_run'])
        note = {'task': self.task, 'run': self.runid, 'note': 'Late note', 'anchor': gap['anchor']}
        self.denied('REMINDER_CLOSED', self.apply, 'turn.resolve', **dict(note, run=run))
        self.dsh.call(
            'panorama_record',
            {'request': 'b', 'run': run, 'note': 'new work', 'rev': self.state()['rev']},
        )
        self.apply('turn.resolve', **note)
        self.apply('turn.record', A, task=self.task, note='task level only')
        self.denied('REMINDER_CLOSED', self.apply, 'turn.resolve', **note)
        result = self.dsh.call('panorama_task', {})
        self.assertEqual(result['summary']['note'], 'new work')
        self.assertEqual(result['owner_followup']['note'], 'Late note')
        self.assertEqual(result['last_worker']['platform'], 'DeepSeek Harness')
        self.assertEqual(result['run'], run)
        self.assertEqual(result['reminders'], [])
        self.denied('NOT_CURRENT', self.watch, START + STOP, 'stale')
        self.assertTrue(self.watch(START + STOP)['replayed'])

    def test_single_turn_and_failures(self):
        self.claim()
        self.denied('NO_TURN_SIGNAL', self.watch, b'plain\n' + STOP)
        self.denied('PLATFORM_MISMATCH', self.watch, DSH, 'wrong', A, 'dsh')
        self.denied('NOT_CURRENT', self.watch, DSH, 'wrong', B, 'dsh')
        self.denied('INVALID_TURN', self.watch, START + STOP, 'x y')
        self.assertEqual(self.watch(START + STOP + START + STOP)['event'], 'turn.incomplete')
        self.assertEqual(self.watch(START, 'eof')['event'], 'turn.incomplete')
        self.denied('ID_REUSED', self.watch, START + STOP, 'eof')
        self.assertEqual(len(self.state()['reminders']), 2)

    def test_dsh_identity(self):
        self.apply('task.grant', task=self.task, session=self.b, scope='src')
        self.runid = self.apply('run.claim', B, task=self.task)['run']

        def dsh(raw, k='dsh'):
            return self.watch(raw, k, B, 'dsh')

        self.assertEqual(dsh(DSH)['event'], 'turn.observed')
        self.assertTrue(dsh(DSH)['replayed'])
        self.denied('ID_REUSED', dsh, DSH.replace(b'private-id', b'other-id'))
        self.denied('INVALID_SIGNAL', dsh, b'{"type":"session"}\n', 'empty')
        self.assertEqual(dsh(DSH.replace(b'private-id', b'x', 1), 'mixed')['event'], 'turn.incomplete')
        self.assertNotIn(b'private-id', self.store.path('test').read_bytes())

    def test_summary_does_not_fake_success(self):
        self.claim()
        args = self.store, 'test', A, self.task, self.runid, 'codex', 'once'
        boundary(*args, 'turn.started')
        self.codex.call('panorama_checkpoint', self.progress())
        self.assertEqual(self.state()['reminders'][0]['reason'], 'waiting')
        boundary(*args, 'turn.incomplete')
        self.assertEqual(self.state()['reminders'][0]['reason'], 'incomplete')
        self.assertEqual(self.state()['tasks'][0]['status'], 'running')

    def test_owner_hold_without_notes(self):
        self.claim()
        self.apply('task.hold', task=self.task, note='worker unavailable')
        gap = self.state()['reminders'][0]
        self.assertEqual(gap['reason'], 'no_summary')
        self.apply('turn.resolve', task=self.task, run=self.runid, anchor=gap['anchor'], note='checked')
        self.assertFalse(self.state()['reminders'])
        self.assertEqual(self.state()['tasks'][0]['status'], 'interrupted')
