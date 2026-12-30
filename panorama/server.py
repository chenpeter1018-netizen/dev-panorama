"""Loopback-only HTTP adapter. The browser cannot select a data or repository path."""
import json
import secrets
import sqlite3
import sys
import webbrowser
from http.client import HTTPConnection, HTTPException
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from .edition import BUILD, DESKTOP
from .store import Problem, digest, pack, require
from .connect import configuration

STATIC = Path(__file__).parent / 'web'
THEME = STATIC.parents[1] / 'design' / 'D04'
ASSETS = {
    '/keeper.js': (STATIC / 'keeper.js', 'text/javascript; charset=utf-8'),
    '/metrics.js': (STATIC / 'metrics.js', 'text/javascript; charset=utf-8'),
    '/records.js': (STATIC / 'records.js', 'text/javascript; charset=utf-8'),
    '/theme.css': (STATIC / 'theme.css', 'text/css; charset=utf-8'),
    '/models.js': (STATIC / 'models.js', 'text/javascript; charset=utf-8'),
    '/progress.js': (STATIC / 'progress.js', 'text/javascript; charset=utf-8'),
    '/data.js': (STATIC / 'data.js', 'text/javascript; charset=utf-8'),
    '/data.css': (STATIC / 'data.css', 'text/css; charset=utf-8'),
    '/tour.js': (STATIC / 'tour.js', 'text/javascript; charset=utf-8'),
    '/tour.css': (STATIC / 'tour.css', 'text/css; charset=utf-8'),
    '/task-report.js': (STATIC / 'task-report.js', 'text/javascript; charset=utf-8'),
    '/task-report.css': (STATIC / 'task-report.css', 'text/css; charset=utf-8'),
    '/relay-report.js': (STATIC / 'relay-report.js', 'text/javascript; charset=utf-8'),
    '/relay-report.css': (STATIC / 'relay-report.css', 'text/css; charset=utf-8'),
    '/relay.js': (STATIC / 'relay.js', 'text/javascript; charset=utf-8'),
    '/relay.css': (STATIC / 'relay.css', 'text/css; charset=utf-8'),
    '/readiness.js': (STATIC / 'readiness.js', 'text/javascript; charset=utf-8'),
    '/readiness.css': (STATIC / 'readiness.css', 'text/css; charset=utf-8'),
    '/workflow.js': (STATIC / 'workflow.js', 'text/javascript; charset=utf-8'),
    '/workflow.css': (STATIC / 'workflow.css', 'text/css; charset=utf-8'),
    '/recommend.js': (STATIC / 'recommend.js', 'text/javascript; charset=utf-8'),
    '/recommend.css': (STATIC / 'recommend.css', 'text/css; charset=utf-8'),
    '/capabilities.js': (STATIC / 'capabilities.js', 'text/javascript; charset=utf-8'),
    '/capabilities.css': (STATIC / 'capabilities.css', 'text/css; charset=utf-8'),
    '/studio.js': (STATIC / 'studio.js', 'text/javascript; charset=utf-8'),
    '/advisor.js': (STATIC / 'advisor.js', 'text/javascript; charset=utf-8'),
    '/advisor.css': (STATIC / 'advisor.css', 'text/css; charset=utf-8'),
    '/visuals.js': (STATIC / 'visuals.js', 'text/javascript; charset=utf-8'),
    '/planning.js': (STATIC / 'planning.js', 'text/javascript; charset=utf-8'),
    '/planning.css': (STATIC / 'planning.css', 'text/css'),
    '/receipts.js': (STATIC / 'receipts.js', 'text/javascript; charset=utf-8'),
    '/receipts.css': (STATIC / 'receipts.css', 'text/css'),
    '/handoff.js': (STATIC / 'handoff.js', 'text/javascript; charset=utf-8'),
    '/handoff.css': (STATIC / 'handoff.css', 'text/css'),
    '/versions.js': (STATIC / 'versions.js', 'text/javascript; charset=utf-8'),
    '/versions.css': (STATIC / 'versions.css', 'text/css'),
    '/project.js': (STATIC / 'project.js', 'text/javascript; charset=utf-8'),
    '/project.css': (STATIC / 'project.css', 'text/css'),
    '/guide.js': (STATIC / 'guide.js', 'text/javascript; charset=utf-8'),
    '/library.js': (STATIC / 'library.js', 'text/javascript; charset=utf-8'),
    '/relations.js': (STATIC / 'relations.js', 'text/javascript; charset=utf-8'),
    '/source.js': (STATIC / 'source.js', 'text/javascript; charset=utf-8'),
    '/source.css': (STATIC / 'source.css', 'text/css'),
    '/api/example': (STATIC / 'example.json', 'application/json; charset=utf-8'),
    '/': (STATIC / 'index.html', 'text/html; charset=utf-8'),
    '/brand.svg': (STATIC / 'brand.svg', 'image/svg+xml'),
    '/app.js': (STATIC / 'app.js', 'text/javascript; charset=utf-8'),
    '/local.css': (STATIC / 'local.css', 'text/css'),
    '/style.css': (THEME / 'style.css', 'text/css'),
    '/ridge.png': (THEME / 'ridge.png', 'image/png'),
    '/icons.js': (THEME / 'icons.js', 'text/javascript; charset=utf-8'),
    '/Lucide-LICENSE.txt': (THEME / 'Lucide-LICENSE.txt', 'text/plain'),
}


class Handler(BaseHTTPRequestHandler):
    server_version = 'DevPanorama/D28'
    sys_version = ''

    def log_message(self, *_):
        pass

    def send(self, value, status=200, mime='application/json; charset=utf-8'):
        raw = value if isinstance(value, bytes) else pack(value).encode('utf-8')
        self.send_response(status)
        self.send_header('Content-Type', mime)
        self.send_header('Content-Length', str(len(raw)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Referrer-Policy', 'no-referrer')
        self.send_header('Cross-Origin-Resource-Policy', 'same-origin')
        self.send_header('Content-Security-Policy', "default-src 'self'; img-src 'self' blob:; base-uri 'none'; "
                         "frame-ancestors 'none'; form-action 'none'; object-src 'none'")
        try:
            self.end_headers()
            self.wfile.write(raw)
        except ConnectionError:
            # A navigation may cancel an in-flight read. Never retry a response on a closed socket.
            self.close_connection = True

    def do_GET(self):
        try:
            self.dispatch()
        except Problem as exc:
            status = {'FORBIDDEN': 403, 'NOT_FOUND': 404, 'TOO_LARGE': 413}.get(exc.code, 409)
            self.send({'error': exc.code, 'detail': exc.detail}, status)
        except (ValueError, RecursionError, UnicodeError):
            self.send({'error': 'BAD_COMMAND'}, 400)
        except (OSError, sqlite3.Error):
            self.send({'error': 'UNAVAILABLE'}, 503)

    do_POST = do_GET

    def dispatch(self):
        store = self.server.store
        path = urlsplit(self.path).path
        if self.command == 'POST':
            # Closing a socket with unread request bytes can reset a 403 response on Windows.
            # Consume only the bounded frame. Parse and act on it after the origin and nonce checks.
            lengths = self.headers.get_all('Content-Length', [])
            require(len(lengths) == 1 and 'Transfer-Encoding' not in self.headers, 'TOO_LARGE')
            length = int(lengths[0])
            require(0 < length <= (7*1024*1024 if path=='/api/library' else 192*1024 if path=='/api/drafts' else 32768), 'TOO_LARGE')
            raw = self.rfile.read(length)
            require(len(raw) == length, 'BAD_COMMAND')
        require(self.headers.get('Host') == self.server.authority and
                self.headers.get('Origin', self.server.url) == self.server.url and
                self.headers.get('Sec-Fetch-Site', 'none') in ('same-origin', 'none'), 'FORBIDDEN')
        url = urlsplit(self.path)
        path = url.path
        if self.command == 'GET':
            if path in ASSETS:
                file, mime = ASSETS[path]
                return self.send(file.read_bytes(), mime=mime)
            if path == '/api/health':
                require(self.server.folders.store is store and self.server.storage.store is store,
                        'UNAVAILABLE')
                return self.send(health(store))
            if path == '/api/projects':
                return self.send({'projects': store.projects(), 'nonce': self.server.nonce, 'version': 'D28', 'build': BUILD, **({'desktop': True} if DESKTOP else {})})
            if path == '/api/state':
                query = parse_qs(url.query)
                since = int(query.get('since', [-1])[0])
                return self.send(store.state(query.get('project', [''])[0], since))
            raise Problem('NOT_FOUND')
        require(self.headers.get('Origin') == self.server.url and
                self.headers.get_content_type() == 'application/json' and
                self.headers.get('X-Panorama') == self.server.nonce, 'FORBIDDEN')
        body = json.loads(raw.decode('utf-8'))
        require(isinstance(body, dict), 'BAD_COMMAND')
        if path == '/api/update':
            return self.send(self.server.updates.handle(body))
        if path == '/api/data':
            return self.send(self.server.storage.handle(body))
        if path == '/api/readiness':
            from .readiness import readiness
            require(set(body)=={'project','task','client','session'}, 'BAD_COMMAND')
            return self.send(readiness(store, body['project'], body['task'], body['client'], session=body['session'], web=True))
        if path == '/api/workflow':
            from .workflow import read
            require(set(body)=={'project'}, 'BAD_COMMAND')
            return self.send(read(store,body['project']))
        if path == '/api/team':
            from .team import team
            require(set(body)=={'project','client','task','refresh'},'BAD_COMMAND')
            return self.send(team(store,body['project'],body['task'],body['client'],body['refresh']))
        if path == '/api/capabilities':
            from .capabilities import capabilities
            require(set(body)=={'project'},'BAD_COMMAND')
            return self.send(capabilities(store,body['project']))
        if path == '/api/drafts':
            from .drafts import drafts
            return self.send(drafts(store,body))
        if path == '/api/model-config':
            from .advisor import invoke, validate_model, claude
            if body.keys() == {'model', 'claude', 'test'} and body['claude'] is True and type(body['test']) is bool:
                validate_model(11434, body['model'])
                require(body['model'].startswith('claude-'), 'CLAUDE_CONFIG')
                if body['test']:
                    claude(body['model'], 'Reply OK.')
                return self.send({'ok': True})
            require(set(body) == {'model', 'port', 'test'} and type(body['test']) is bool, 'BAD_COMMAND')
            validate_model(body['port'], body['model'])
            if body['test']:
                answer = invoke(body['port'], body['model'], 'Reply OK.')
                require(isinstance(answer, str) and answer.strip(), 'ADVISOR_MODEL')
            return self.send({'ok': True})
        if path == '/api/metrics':
            from .metrics import overview
            require(body.keys() == {'project'}, 'BAD_COMMAND')
            return self.send(overview(store, body['project']))
        if path == '/api/records':
            from .records import handle
            return self.send(handle(store, body))
        if path == '/api/steward':
            from .steward import suggest
            return self.send(suggest(store,body))
        if path == '/api/progress':
            from .progress import handle
            return self.send(handle(store, body))
        if path == '/api/advisor':
            from .advisor import conversation
            return self.send(conversation(store,body))
        if path == '/api/plan':
            from .planning import confirmed_plan, proposal
            action = body.pop('action', None)
            if action == 'example' and set(body) == {'lang'}:
                from .revisions import example
                return self.send(example(body['lang']))
            if action == 'compare' and set(body) == {'project', 'spec', 'base', 'extra'}:
                from .revisions import compare
                return self.send(compare(store, body.pop('project'), body))
            if action == 'history' and set(body) in ({'project'}, {'project', 'version'}):
                from .revisions import inspect_plan
                return self.send(inspect_plan(store, body['project'], body.get('version')))
            if action == 'preview' and set(body) == {'spec'}:
                return self.send(proposal(body['spec']))
            require(action == 'confirm', 'BAD_COMMAND')
            ticket = body.pop("folder", None)
            from .planning import reference_links
            links = reference_links(body.pop('references', []))
            plan = confirmed_plan(body)
            creation = dict(plan['spec'], references=links)
            return self.send(self.server.folders.create(ticket, creation, plan), 201)
        if path == '/api/launch':
            from .guide import launch
            require(set(body)<={'project'},'BAD_COMMAND')
            return self.send(launch(store,body.get('project')))
        if path == '/api/enable':
            from .enable import choose_directory,enable
            require(set(body)<={'project','language'} and 'project' in body and body.get('language','zh') in ('zh','en','both'),'BAD_COMMAND')
            pid=body['project']
            if pid is not None:
                store.project(pid)
            return self.send(enable(store,choose_directory(),pid,port=self.server.server_port,launch=False,docs=body.get('language','zh')))
        if path == '/api/task-report':
            from .task_report import preview
            return self.send(preview(store,body))
        if path == '/api/relay-report':
            from .relay_report import preview
            return self.send(preview(store, body))
        if path == '/api/relay':
            from .relay import handle
            return self.send(handle(store,body))
        if path == '/api/rehearsal':
            from .rehearsal import rehearsal
            require(not body, 'BAD_COMMAND')
            return self.send(rehearsal())
        if path == '/api/receipts':
            from .receipts import receipts
            require(set(body) <= {'project','task'} and 'project' in body, 'BAD_COMMAND')
            return self.send(receipts(store, body['project'], body.get('task')))
        if path == '/api/handoff':
            from .handoff import handoff
            require(set(body) <= {'project','task','module'} and 'project' in body, 'BAD_COMMAND')
            return self.send(handoff(store,body['project'],body.get('task'),module=body.get('module')))
        if path == '/api/versions':
            from .versions import versions
            return self.send(versions(store, body, web=True))
        if path == '/api/doctor':
            from .doctor import doctor
            require(set(body)=={'project'},'BAD_COMMAND')
            return self.send(doctor(store,body['project']))
        if path == '/api/docs':
            from .documents import documents
            op=body.get('action','preview')
            require('project' in body and set(body)<={'project','action','language','expected','adopt'}
                    and op in ('preview','sync','pause') and type(body.get('adopt',False)) is bool
                    and (op!='sync' or isinstance(body.get('expected'),str)),'BAD_COMMAND')
            return self.send(documents(store,body['project'],op,body.get('language'),body.get('expected'),adopt=body.get('adopt',False)))
        if path == '/api/library':
            from .knowledge import library
            return self.send(library(store,body))
        if path == '/api/hooks':
            from .hooks import configure
            from .enable import choose_directory
            require(set(body)=={'project','client'} and body['client'] in ('codex','claude'),'BAD_COMMAND')
            store.project(body['project'])
            return self.send(configure(store,body['project'],body['client'],True,choose_directory()))
        if path == '/api/select-folder':
            require(not body, 'BAD_COMMAND')
            return self.send(self.server.folders.select())
        if path == '/api/projects':
            require(set(body) <= {'id', 'name', 'vision', 'folder', 'lang'}, 'BAD_COMMAND')
            return self.send(self.server.folders.create(body.pop('folder', None), body), 201)
        if path == '/api/command':
            pid, cmd = body.get('project'), body.get('command')
            result = store.apply(pid, cmd, web=True)
            if cmd['op'] == 'plan.revise' and not result['replayed']:
                from .documents import autosync
                result['documents'] = autosync(store, pid)
            return self.send(result)
        if path == '/api/connect':
            require(set(body) <= {'project','task','profile','write','check','map','handoff'} and
                    all(type(body.get(k,False)) is bool for k in ('write','check','map','handoff')), 'BAD_COMMAND')
            return self.send(configuration(store,body.get('project'),body.get('task'),
                                           body.get('profile'),body.get('write',False),body.get('check',False),
                                           body.get('map',False),body.get('handoff',False)))
        if path == '/api/map':
            from .source_map import build,read_map
            action=body.get('action','read')
            require(set(body)<={'project','action','task'} and action in ('read','check','refresh','full')
                    and (body.get('task') is None or isinstance(body['task'],str)), 'BAD_COMMAND')
            pid=body.get('project')
            if action in ('refresh','full'):
                build(store,pid,full=action=='full')
                from .documents import autosync
                autosync(store,pid)
            return self.send(read_map(store,pid,body.get('task'),check=action=='check'))
        if path == '/api/inspect':
            require(set(body) == {'project', 'task'} and isinstance(body['task'], str), 'BAD_COMMAND')
            return self.send(store.inspect(body['project'], body['task']))
        raise Problem('NOT_FOUND')


class Server(ThreadingHTTPServer):
    request_queue_size = 64
    allow_reuse_address = False

    def __init__(self, store, port=0):
        super().__init__(('127.0.0.1', port), Handler)
        self.nonce = secrets.token_urlsafe(32)
        self.authority = f'127.0.0.1:{self.server_port}'
        self.url = 'http://' + self.authority
        self.store = None
        if store is not None:
            self.attach_store(store)

    def attach_store(self, store):
        """Bind all workspace services once, after the desktop port is reserved."""
        from .storage import DataCenter
        from .enable import FolderChoices
        from .updates import Updates
        require(store is not None and self.store is None, 'BAD_COMMAND')
        self.storage = DataCenter(store, self.server_port)
        self.folders = FolderChoices(store, self.server_port)
        self.updates = Updates(store)
        self.store = store

    def serve_forever(self, poll_interval=0.5):
        require(self.store is not None, 'UNAVAILABLE')
        super().serve_forever(poll_interval)

    def get_request(self):
        sock, addr = super().get_request()
        sock.settimeout(15)
        return sock, addr


def health(store):
    return {'name': 'dev-panorama', 'version': 'D28', 'workspace': digest(str(store.home)),
            **({'build': BUILD} if DESKTOP else {})}


def open_existing(store, port):
    con = HTTPConnection('127.0.0.1', port, timeout=2)
    try:
        con.request('GET', '/api/health')
        response = con.getresponse()
        if response.status == 200 and json.loads(response.read(1024)) == health(store):
            return webbrowser.open(f'http://127.0.0.1:{port}/')
    except (ValueError, HTTPException, OSError):
        pass
    finally:
        con.close()
    return False


def serve(store, port, launch):
    require(0 <= port <= 65535, 'INVALID_PORT')
    try:
        server = Server(store, port)
    except OSError as exc:
        if launch and open_existing(store, port):
            return
        raise Problem('PORT_UNAVAILABLE', port) from exc
    with server:
        print(f'Thoth Console D28  {server.url}/  (Ctrl+C to stop)', file=sys.stderr, flush=True)
        if launch:
            webbrowser.open(server.url + '/')
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
