"""CLI for local setup, session registration, handoff and event recording."""
import argparse
import json
import os
import secrets
import sqlite3
import sys
import uuid
from pathlib import Path

from .edition import PORT, default_home
from .store import LOCAL, Problem, Store, pack, require, slug


FIELDS = ('title', 'idea', 'task', 'run', 'note', 'checks', 'blockers', 'next', 'previous', 'checkpoint',
          'proof', 'rules', 'source', 'name', 'kind', 'env', 'location', 'used', 'tokens', 'model')


def parser():
    p = argparse.ArgumentParser(prog='python -m panorama')
    p.add_argument('--home', default=default_home())
    p.add_argument('--project', '-p')
    p.add_argument('--profile', '-s', help='local profile for this agent session')
    sub = p.add_subparsers(dest='action', required=True)
    from .storage import add_commands
    add_commands(sub)
    serve = sub.add_parser('serve')
    serve.add_argument('--port', type=int, default=PORT)
    serve.add_argument('--open', action='store_true')
    for action in ('enable', 'open', 'begin', 'track'):
        command = sub.add_parser(action)
        command.add_argument('--port', type=int, default=PORT)
        if action != 'open':
            command.add_argument('--no-open',action='store_true')
        if action == 'enable':
            command.add_argument('--docs',choices=('zh','en','both','off'),default='zh')
            command.add_argument('--root', default='.')
            command.add_argument('--name')
            command.add_argument('--no-desktop', action='store_true')
        if action in ('begin','track'):
            command.add_argument('--platform',required=True)
            command.add_argument('--agent',default='developer')
    sub.add_parser('turn', help='mark another work turn on the same profile')
    finish=sub.add_parser('finish', help='record an authorized work summary')
    finish.add_argument('--note',required=True)
    for key in ('checks','blockers','next'):
        finish.add_argument('--'+key)
    finish.add_argument('--task')
    finish.add_argument('--run')
    finish.add_argument('--model', help='Actual model used on this turn, independent of platform')
    finish.add_argument('--tokens', help='Actual token count for this turn only, omit if unavailable')
    finish.add_argument('--used', help='Comma-separated enabled capability IDs actually used, with checks')
    for name in ('hook','hooks'):
        cmd=sub.add_parser(name)
        cmd.add_argument('--client',choices=('codex','claude'),required=True)
        if name=='hooks':
            cmd.add_argument('--install',action='store_true')
        else:
            cmd.add_argument('--port',type=int,default=PORT)
    init = sub.add_parser('init')
    init.add_argument('--name', required=True)
    init.add_argument('--vision', default='')
    init.add_argument('--root')
    sub.add_parser('bind').add_argument('--root', required=True)
    sub.add_parser('projects')
    version = sub.add_parser('versions', help='compare or save local project milestones')
    version.add_argument('operation',nargs='?',default='preview',choices=('preview','save'))
    for key in ('target','base','name','title','checks','expected'):
        version.add_argument('--'+key)
    plan = sub.add_parser('plan', help='read a saved proposal or preview a local idea without writing')
    selection = plan.add_mutually_exclusive_group()
    selection.add_argument('--history', action='store_true', help='list plan revisions')
    selection.add_argument('--version', type=int, help='inspect one saved plan revision')
    selection.add_argument('--idea', help='preview only')
    plan.add_argument('--lang', choices=('zh','en'), default='zh')
    sub.add_parser('rehearsal', help='test an isolated MCP handoff with no AI client')
    sub.add_parser('relay',help='Read isolated handoff case evidence').add_argument('--case', help='Case ID (default: latest)')
    report = sub.add_parser('relay-report',help='Print a redacted relay report without opening a client')
    selection = report.add_mutually_exclusive_group()
    selection.add_argument('--case',help='Case ID (default: latest)')
    selection.add_argument('--example',choices=('complete','gap'),help='Fixed example without any local data')
    report.add_argument('--lang',choices=('zh','en'),default='zh')
    report.add_argument('--format',choices=('md','json'),default='md')
    task_report = sub.add_parser('task-report',help='Export a redacted report for one task')
    task_report.add_argument('task')
    task_report.add_argument('--lang',choices=('zh','en'),default='zh')
    task_report.add_argument('--format',choices=('md','json'),default='md')
    readiness = sub.add_parser('readiness', help='Check handoff evidence without registering, granting or claiming')
    readiness.add_argument('task', nargs='?')
    readiness.add_argument('--client', required=True, help='Target platform, for example Codex or Claude Code')
    sub.add_parser('workflow',help='Read the confirmed workflow and its current task status')
    suggest=sub.add_parser('team',help='Read project or task team suggestions without changing preferences')
    suggest.add_argument('task',nargs='?')
    suggest.add_argument('--client', default='Codex')
    suggest.add_argument('--refresh',action='store_true',help='Inspect current source instead of saved evidence')
    sub.add_parser('capabilities', help='Read the project capability directory and reported usage')
    sub.add_parser('receipts', help='read execution and handoff receipts').add_argument('task', nargs='?')
    sub.add_parser('doctor',help='check project onboarding and local client evidence')
    docs=sub.add_parser('docs',help='preview, synchronize or pause architecture and README files')
    docs.add_argument('operation',nargs='?',default='preview',choices=('preview','sync','pause'))
    docs.add_argument('--language',choices=('zh','en','both'))
    docs.add_argument('--adopt',action='store_true',help='append a managed block to existing plain documents')
    sub.add_parser('state')
    sub.add_parser('context').add_argument('task')
    handoff = sub.add_parser('handoff', help='read a live project or task handoff')
    handoff.add_argument('task', nargs='?')
    handoff.add_argument('--module', help='project module ID for source hints')
    sub.add_parser('resume', help='minimal read-only project or task handoff').add_argument('task',nargs='?')
    sub.add_parser('preflight').add_argument('task')
    sub.add_parser('brief', help='session-specific, read-only handoff summary').add_argument('task')
    sub.add_parser('inspect', help='compare the workspace with its saved checkpoint').add_argument('task')
    index = sub.add_parser('index', help='refresh the private source map')
    index.add_argument('--full',action='store_true',help='parse all eligible files again')
    lookup = sub.add_parser('map', help='locate task, file, symbol or API in the existing index')
    lookup.add_argument('--task')
    lookup.add_argument('--query',default='')
    for action, help_text in [('mcp','serve MCP over stdio'),('connect','print local client configuration')]:
        target = sub.add_parser(action, help=help_text)
        target.add_argument('--task', help='restrict access to one existing task')
        target.add_argument('--write', action='store_true', help='allow scoped actions with a profile and task')
        target.add_argument('--handoff',action='store_true',help='allow project memory on a project-only MCP connection')
        target.add_argument('--map',action='store_true',help='expose the read-only source locator')
        if action == 'connect':
            target.add_argument('--check', action='store_true', help='verify local stdio without an AI client')
    observe = sub.add_parser('observe', help='read one Codex or DSH JSONL turn from stdin')
    observe.add_argument('--source',required=True,choices=('codex','dsh'))
    for name in ('task','run','turn'):
        observe.add_argument('--'+name,required=True)
    register = sub.add_parser('register')
    register.add_argument('--platform', required=True)
    register.add_argument('--agent', required=True)
    register.add_argument('--model', default='')
    register.add_argument('--ref', default='')
    call = sub.add_parser('call')
    call.add_argument('op')
    call.add_argument('--rev', required=True, type=int)
    call.add_argument('--request', required=True, help='unique idempotency key, reuse only on retry')
    call.add_argument('--stdin', action='store_true', help='read data as a UTF-8 JSON object')
    for name in FIELDS:
        call.add_argument('--' + name)
    return p


def profile(store, pid, name, create):
    store.project(pid)
    folder = store.home / 'profiles' / pid
    path = folder / ('session-' + slug(name) + '.key')
    if create:
        folder.mkdir(mode=0o700, parents=True, exist_ok=True)
        try:
            fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        except FileExistsError:
            pass
        else:
            with os.fdopen(fd, 'w', encoding='ascii') as f:
                f.write(secrets.token_hex(32))
    from .connect import profile as load_profile
    return load_profile(store, pid, name)


def run(args):
    action = args.action
    if action == 'storage':
        from .storage import command
        return command(args)
    if action == 'plan':
        from .planning import proposal, read
        if args.idea is not None:
            return proposal({'idea': args.idea, 'lang': args.lang})
        pid = slug(args.project)
        if args.history or args.version is not None:
            from .revisions import inspect_plan
            return inspect_plan(Store(args.home, readonly=True), pid, args.version)
        return {'project': pid, 'plan': read(Store(args.home, readonly=True), pid)}
    if action == 'relay-report':
        from .relay_report import generate, markdown
        require(not args.project and not args.profile, 'BAD_COMMAND')
        source = None if args.example else Store(args.home,readonly=True)
        result = generate(source, args.lang, key=args.case, example=args.example)
        if args.format == 'json':
            return result
        print(markdown(result))
        return None
    if action == 'rehearsal':
        from .rehearsal import rehearsal
        return rehearsal()
    if action == 'mcp':
        from .mcp import Tools, serve_stdio
        return serve_stdio(Tools(args.home,slug(args.project),args.task,args.profile,args.write,args.map,args.handoff))
    store = Store(args.home, readonly=action in ('context','brief','inspect','preflight','connect','map','resume','doctor','handoff','receipts','capabilities','team','workflow','readiness','relay','task-report') or (action in ('docs','versions') and args.operation=='preview'))
    if action == 'task-report':
        from .task_report import generate, markdown
        doc=generate(store,slug(args.project),args.task,args.lang)
        if args.format=='json':
            return doc
        print(markdown(doc))
        return None
    if action == 'relay':
        from .relay import report
        require(not args.project and not args.profile, 'BAD_COMMAND')
        return report(store,args.case)
    if action == 'connect':
        from .connect import configuration
        return configuration(store,slug(args.project),args.task,args.profile,args.write,args.check,args.map,args.handoff)
    if action == 'serve':
        from .server import serve
        return serve(store, args.port, args.open)
    if action == 'projects':
        return store.projects()
    if action == 'enable':
        from .enable import enable
        return enable(store,args.root,args.project,args.name,args.port,not args.no_desktop,not args.no_open,None if args.docs=='off' else args.docs)
    pid = slug(args.project)
    if action=='versions':
        from .versions import versions
        data = {k:getattr(args,k) for k in ('target','base','name','title','checks','expected') if getattr(args,k) is not None}
        token = profile(store,pid,args.profile,False) if args.profile and args.operation=='save' else ''
        return versions(store,dict(project=pid, action=args.operation, **data), token=token)
    if action=='readiness':
        from .readiness import readiness
        token=profile(store,pid,args.profile,False) if args.profile else None
        return readiness(store,pid,args.task,args.client,token=token)
    if action=='workflow':
        from .workflow import read
        return read(store,pid)
    if action=='team':
        from .team import team
        return team(store,pid,args.task,args.client,args.refresh)
    if action=='capabilities':
        from .capabilities import capabilities
        return capabilities(store,pid)
    if action=='receipts':
        from .receipts import receipts
        return receipts(store, pid, args.task)
    if action=='doctor':
        from .doctor import doctor
        return doctor(store,pid)
    if action=='docs':
        from .documents import documents
        return documents(store,pid,args.operation,args.language,adopt=args.adopt)
    if action=='hooks':
        from .hooks import configure
        return configure(store,pid,args.client,args.install)
    if action=='hook':
        from .hooks import receive
        raw=sys.stdin.buffer.read(4*1024*1024+1)
        require(len(raw)<=4*1024*1024,'TOO_LARGE')
        return receive(store,pid,args.client,json.loads(raw),profile,args.port)
    if action == 'open':
        from .enable import open_project
        return open_project(store,pid,args.port)
    if action in ('begin','track','turn','finish'):
        from .session import work
        return work(store,pid,args,profile)
    if action == 'handoff':
        from .handoff import handoff
        return handoff(store,pid,args.task,module=args.module)
    if action == 'resume':
        from .guide import resume
        token = profile(store,pid,args.profile,False) if args.profile and not args.task else None
        return resume(store,pid,args.task,token=token)
    if action == 'index':
        from .source_map import build
        from .documents import autosync
        result=build(store,pid,args.full)
        receipt=autosync(store,pid)
        if receipt:result['documents']=receipt
        return result
    if action == 'map':
        from .source_map import locate
        return locate(store,pid,args.task,args.query)
    if action == 'init':
        return store.create({'id': pid, 'name': args.name, 'vision': args.vision}, args.root, LOCAL)
    if action == 'bind':
        return store.bind(pid, args.root)
    if action == 'state':
        return store.state(pid)
    if action == 'inspect':
        return store.inspect(pid, args.task)
    if action == 'context':
        state = store.state(pid)
        task = next((t for t in state['tasks'] if t['id'] == args.task), None)
        require(task, 'NOT_FOUND')
        runs = [r for r in state['runs'] if r['task'] == args.task]
        sessions = {r['session'] for r in runs} | {task['grant_to']}
        return {'rev': state['rev'], 'project': state['project'], 'task': task,
                'sessions': [s for s in state['sessions'] if s['id'] in sessions],
                'runs': runs[:5], 'events': [e for e in state['events'] if e['task'] == args.task][:12],
                'checkpoints': [c for c in state['checkpoints'] if c['task'] == args.task][:3]}
    token = profile(store, pid, args.profile, action == 'register')
    if action == 'observe':
        from .observe import observe
        return observe(store,pid,token,args.task,args.run,args.source,args.turn,sys.stdin.buffer)
    if action == 'register':
        data = {key: vars(args)[key] for key in ('platform', 'agent', 'model', 'ref')}
        session = store.state(pid)
        return store.apply(pid, dict(op='session.register', expected_rev=session['rev'],
                                     request=str(uuid.uuid4()), data=data), token=token)
    if action in ('preflight', 'brief'):
        return store.preflight(pid, args.task, token, brief=action == 'brief')
    data = {key: vars(args)[key] for key in FIELDS if vars(args)[key] is not None}
    if args.stdin:
        require(not data, 'BAD_COMMAND')
        data = json.loads(sys.stdin.buffer.read().decode('utf-8-sig'))
    return store.apply(pid, dict(op=args.op, expected_rev=args.rev,
                                 request=args.request, data=data), token=token)


def main():
    if sys.stdout is None:
        sys.stdout=open(os.devnull, 'w')
    if sys.stderr is None:
        sys.stderr=sys.stdout
    sys.stdout.reconfigure(encoding='utf-8')
    if sys.version_info < (3, 12):
        sys.exit('Python 3.12+ required')
    args = parser().parse_args()
    errors = sys.stderr if args.action in ('mcp','hook') else sys.stdout
    try:
        result = run(args)
        if result is not None:
            print(pack(result))
            if args.action == 'track' and result['exit']:
                sys.exit(result['exit'])
            if args.action == 'observe' and result['event']=='turn.incomplete':
                sys.exit(3)
    except Problem as exc:
        print(pack({'error': exc.code, 'detail': exc.detail}), file=errors)
        sys.exit(1 if args.action=='hook' else 2)
    except (ValueError, sqlite3.Error, OSError) as exc:
        print(pack({'error': type(exc).__name__, 'code': getattr(exc, 'errno', None)}), file=errors)
        sys.exit(1)


if __name__ == '__main__':
    main()
