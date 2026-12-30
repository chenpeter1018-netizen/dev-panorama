"""Activation, session boundaries, safe onboarding prompts and project-private documents."""

import base64
import io
import json
import subprocess
import sys
import threading
import zipfile
from pathlib import Path
from unittest.mock import patch

from test_core import A, B, Base, make_git

from panorama.__main__ import parser, profile, run
from panorama.enable import BEGIN, enable, open_project
from panorama.guide import launch, resume
from panorama.hooks import configure, receive
from panorama.knowledge import library
from panorama.server import Server
from panorama.source_map import build
from panorama.store import Problem


class Activation(Base):
    def setUp(self):
        super().setUp()
        self.root = self.home.parent / '空白 project'
        self.root.mkdir()

    def enable(self):
        return enable(self.store, self.root, 'test', desktop=False, launch=False)

    def cli(self, *args):
        result = subprocess.run(
            [sys.executable, '-I', '-B', '.panorama/project.py', *args],
            cwd=self.root,
            check=False,
            capture_output=True,
        )
        self.assertEqual(result.returncode, 0, result.stderr or result.stdout)
        return json.loads(result.stdout)

    def test_project_rules_and_wrapper(self):
        original = '私有规则\r\n'.encode()
        path = self.root / 'AGENTS.md'
        path.write_bytes(original)
        nested = self.root / '.claude/skills/dev-panorama/SKILL.md'
        nested.parent.mkdir(parents=True)
        nested.write_text('custom')
        result = self.enable()
        self.assertIn('.claude/skills/dev-panorama/SKILL.md', result['preserved'])
        self.assertEqual(nested.read_text(), 'custom')
        self.assertTrue(path.read_bytes().startswith(original))
        self.assertEqual(self.enable()['files'], [])
        self.assertEqual(path.read_text('utf8').count(BEGIN), 1)
        self.assertTrue(launch(self.store, 'test')['enabled'])
        self.assertEqual(self.cli('resume')['project'], 'test')
        first = self.cli('begin', '--platform', 'Codex', '--no-open')
        self.assertEqual(self.state()['reminders'][0]['session'], first['session'])
        prefix = ['-s', first['profile']]
        self.cli(*prefix, 'finish', '--note', 'first')
        self.assertFalse(self.state()['reminders'])
        self.cli(*prefix, 'turn')
        self.assertEqual(self.state()['reminders'][0]['reason'], 'work_pending')
        self.cli(*prefix, 'finish', '--note', 'second')
        self.assertFalse(self.state()['reminders'])

    def test_new_project_and_reuse(self):
        result = enable(self.store, self.root, desktop=False, launch=False)
        self.assertFalse(result['git'])
        self.assertEqual(
            result['project'], enable(self.store, self.root, desktop=False, launch=False)['project']
        )
        self.denied('ROOT_TAKEN', self.enable)
        subprocess.run(['git', 'init', '-q', str(self.root)], check=True)
        self.assertTrue(enable(self.store, self.root, desktop=False, launch=False)['git'])
        self.assertEqual(Path(self.store.project(result['project'])['root']), self.root)
        self.assertFalse(
            subprocess.run(
                ['git', 'check-ignore', '.panorama/project.py'],
                cwd=self.root,
                check=False,
                capture_output=True,
            ).returncode
        )

    def test_conflict_does_not_overwrite(self):
        path = self.root / 'CLAUDE.md'
        path.write_text(BEGIN)
        self.denied('RULES_CONFLICT', self.enable)
        self.assertFalse((self.root / 'AGENTS.md').exists())
        self.assertFalse((self.root / '.panorama').exists())
        self.assertEqual(path.read_text(), BEGIN)

    def test_wrong_folder_and_shortcut(self):
        with (
            patch('panorama.enable.desktop_shortcut', return_value='created') as shortcut,
            patch('panorama.enable.open_project', return_value={'opened': True}) as opened,
        ):
            result = enable(self.store, self.root, 'test')
            self.assertTrue(result['opened'])
            shortcut.assert_called_once()
            opened.assert_called_once()
        self.denied(
            'ALREADY_BOUND', enable, self.store, self.root.parent, 'test', desktop=False, launch=False
        )

    def test_bind_cannot_redirect_an_enabled_project(self):
        self.enable()
        other = self.home.parent / 'elsewhere'
        make_git(other)
        self.denied('ALREADY_BOUND', self.store.bind, 'test', other)

    def test_same_server_reuse(self):
        with (
            Server(self.store) as server,
            patch('panorama.enable.subprocess.Popen') as child,
            patch('panorama.enable.webbrowser.open', return_value=True) as browser,
        ):
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                result = open_project(self.store, 'test', server.server_port)
                browser.assert_called_once_with(server.url + '/#test/home')
                self.assertTrue(result['opened'])
                child.assert_not_called()
            finally:
                server.shutdown()
                thread.join()

    def test_client_hooks(self):
        self.enable()
        for client in ['codex', 'claude']:
            cfg = configure(self.store, 'test', client, True, self.root)
            self.assertEqual(cfg['status'], 'created')
            self.assertEqual(configure(self.store, 'test', client, True, self.root)['status'], 'present')
            target = self.root / cfg['path']
            target.write_text('{"hooks":{}}')
            self.assertEqual(
                configure(self.store, 'test', client, True, self.root)['status'], 'merge-required'
            )
            self.assertEqual(target.read_text(), '{"hooks":{}}')
            self.denied('WRONG_FOLDER', configure, self.store, 'test', client, True, self.home.parent)
            payload = {
                'session_id': 'private-host-id',
                'cwd': str(self.root),
                'prompt': 'private content',
                'last_assistant_message': 'private output',
            }

            def event(name, client=client, payload=payload):
                return receive(
                    self.store, 'test', client, dict(payload, hook_event_name=name), profile, 19429
                )

            with patch('panorama.hooks.open_project') as browser:
                context = event('UserPromptSubmit')['hookSpecificOutput']['additionalContext']
                alias = self.state()['sessions'][0]['ref']
                self.assertIn(alias, context)
                self.assertIn('systemMessage', event('Stop'))
                gap = self.state()['reminders'][0]
                self.assertEqual(gap['reason'], 'no_summary')
                self.apply('turn.resolve', anchor=gap['anchor'], note='verified')
                self.assertFalse(self.state()['reminders'])

                def invoke(name, client=client, payload=payload):
                    raw = json.dumps(dict(payload, hook_event_name=name)).encode()
                    return json.loads(
                        subprocess.run(
                            [
                                sys.executable,
                                '-I',
                                '-B',
                                '.panorama/project.py',
                                'hook',
                                '--client',
                                client,
                            ],
                            cwd=self.root,
                            input=raw,
                            capture_output=True,
                            check=True,
                        ).stdout
                    )

                self.assertIn(
                    alias, invoke('UserPromptSubmit')['hookSpecificOutput']['additionalContext']
                )
                self.cli('-s', alias, 'finish', '--note', 'tests passed')
                self.assertEqual(invoke('Stop'), {})
                self.assertEqual(resume(self.store, 'test')['project_summary']['note'], 'tests passed')
                browser.assert_called_once()
            self.assertNotIn('private', json.dumps(self.state()))
            self.assertFalse(self.state()['reminders'])
        self.assertEqual(len(self.state()['sessions']), 2)

    def test_track_exit_is_not_completion(self):
        self.enable()
        args = parser().parse_args(
            ['--home', str(self.home), '-p', 'test', 'track', '--platform', 'Codex', '--no-open']
        )
        from contextlib import chdir, redirect_stdout

        with (
            chdir(self.root),
            patch('panorama.session.executable', return_value='fixture'),
            patch('panorama.session.subprocess.call', return_value=17) as process,
            redirect_stdout(io.StringIO()),
        ):
            result = run(args)
        self.assertEqual(process.call_args.kwargs['env']['PANORAMA_SESSION'], result['profile'])
        self.assertEqual(result['exit'], 17)
        self.assertEqual(self.state()['events'][0]['op'], 'work.exit')
        self.assertEqual(self.state()['reminders'][0]['reason'], 'no_summary')

    def test_isolation_and_handoff(self):
        root = self.home.parent / 'repo'
        make_git(root)
        self.store.bind('test', root)
        a = self.register(A, 'Codex')
        b = self.register(B, 'Claude Code')
        task = self.queue()
        self.apply('task.grant', session=a, task=task, scope='src')
        claimed = self.apply('run.claim', A, task=task)['run']
        self.apply('work.begin', A, note='first')
        self.apply('turn.record', B, note='unrelated')
        self.assertEqual(self.state()['reminders'][0]['session'], a)
        self.denied('NOT_CLAIMABLE', self.apply, 'run.claim', B, task=task)
        self.apply('turn.record', A, task=task, run=claimed, note='first')
        self.apply('work.begin', A, note='second')
        point = self.apply(
            'run.interrupt', A, task=task, run=claimed, note='send', checks='test', next='review'
        )['checkpoint']
        result = resume(self.store, 'test', task)
        self.assertEqual(result['summary']['note'], 'send')
        self.assertEqual(result['last_worker']['platform'], 'Codex')
        self.assertEqual(result['checkpoint']['id'], point)
        self.assertFalse(self.state()['reminders'])
        transfer = {'task': task, 'checkpoint': point, 'previous': claimed}
        self.apply('task.grant', session=b, scope='src', **transfer)
        self.apply('run.claim', B, **transfer)
        self.assertTrue(resume(self.store, 'test', task)['checkpoint']['previous_run'])
        self.assertNotIn('unrelated', json.dumps(result))


class Documents(Base):
    def lib(self, action='list', **data):
        return library(self.store, dict(project='test', action=action, **data))

    def put(self, path, raw):
        return self.lib('import', path=path, content=base64.b64encode(raw).decode())

    def test_private_import_and_link(self):
        root = self.home.parent / 'repo'
        make_git(root)
        (root / 'src/entry.py').write_text('print(1)')
        self.store.bind('test', root)
        build(self.store, 'test')
        task = self.queue()
        before = self.state()
        key = self.put('guide/notes.md', b'hello <svg>')['id']
        self.assertTrue(self.put('guide/notes.md', b'hello <svg>')['replayed'])
        self.denied('DOCUMENT_EXISTS', self.put, 'guide/notes.md', b'changed')
        self.denied(
            'MAP_REQUIRED', self.lib, 'link', id=key, version=1, task=task, source='bad.py', resource=''
        )
        self.lib('link', id=key, version=1, task=task, source='src/entry.py', resource='')
        item = self.lib(query='HELLO')['items'][0]
        self.assertEqual(item['task'], task)
        self.assertNotIn('content', item)
        self.assertEqual(self.lib('read', id=key)['plain'], 'hello <svg>')
        self.assertEqual(before, self.state())
        self.store.create({'id': 'second', 'name': 'second'})
        self.assertEqual(library(self.store, {'project': 'second'})['items'], [])
        self.denied('STALE', self.lib, 'remove', id=key, version=1)
        self.lib('remove', id=key, version=2)
        self.assertFalse(self.lib()['items'])

    def test_file_boundaries(self):
        for name in ('.env', 'a/.private.txt', '../test.md', 'x.html', 'x.png', 'x.pdf', 'x.xlsx'):
            with self.assertRaises(Problem):
                self.put(name, b'x')
        self.denied('BAD_FILE', self.put, 'x.md', b'x' * (5 * 1024 * 1024 + 1))
        self.put('notes.csv', b'a,b')
        book = io.BytesIO()
        with zipfile.ZipFile(book, 'w') as z:
            z.writestr('xl/workbook.xml', '<workbook/>')
            z.writestr(
                'xl/worksheets/sheet1.xml',
                '<sheet><row><c t="inlineStr"><is><t>Sample</t></is></c></row></sheet>',
            )
        self.put('table.xlsx', book.getvalue())
        self.assertEqual(len(self.lib(query='sample')['items']), 1)
