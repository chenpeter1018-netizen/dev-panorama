"""Explicit activation in a selected project. No global host settings or shell profiles."""

import json
import os
import re
import subprocess
import sys
import tempfile
import time
import secrets
from threading import Lock
import webbrowser
from contextlib import closing
from http.client import HTTPConnection, HTTPException
from pathlib import Path

from .edition import DESKTOP, PORT, APP, default_home, picker, wrapper_command
from .store import Problem, digest, require, slug
from .workspace import check_root

BEGIN = '<!-- dev-panorama:begin -->'
END = '<!-- dev-panorama:end -->'
RULES = """## Dev Panorama · 项目协作

- 每次开发先读项目 AGENTS.md、适用的子目录规则和 .agents/skills/dev-panorama/SKILL.md。Claude Code 也读 CLAUDE.md。遵守用户范围、权限及既有项目约定。
- 在已启用的可信工作区从项目根目录执行 python -B .panorama/project.py resume。启动一个工作会话时用 begin --platform 实际工具名，复用本次返回的 profile，禁止借用其他会话。客户端钩子若已提供本轮 profile，请直接使用，跳过 begin 和 turn。已通过 track 启动时使用 PANORAMA_SESSION 指定的本次代号，不重复登记。
- 已有会话每个新的开发轮次开始都运行 python -B .panorama/project.py -s PROFILE turn。首次 begin 或 track 已记录第一轮。已有 MCP 连接遵守其权限，不得切换通道扩权。
- 修改前用本会话 brief 核对授权、范围、版本、上次检查和下一步。获得明确任务授权且成功认领后再修改；排队、提示词、历史记录均不代表授权。
- 每个获准工作的对话结束前用本会话 finish --note 写入进度、检查、阻塞和下一步，绑定任务时同时传 --task 和 --run。切换工具前先停止修改，使用 run.interrupt 提交检查点，核对已交接。不得写入密钥、原始对话或自行验收。
- 每轮回执分别报告实际模型与 Token 总量，finish 加 --model 模型名 --tokens 总数（MCP 用 model、tokens）。缺哪项省略哪项，不按平台猜模型，不估算或重复上报累计量。 Report the actual model and token count per turn when available.
- 缺少本机入口、只读请求、权限不足或记录失败时如实说明，不绕过限制。共享仓库的新电脑应先在本机启用。

Read these project rules and the local Skill before development. Verify identity, scope and current ownership before edits. Log every authorized work turn and hand off before switching tools. Respect read-only requests and report missing records."""
MANAGED = BEGIN + '\n' + RULES + '\n' + END
if DESKTOP:
    MANAGED = MANAGED.replace("python -B .panorama/project.py", wrapper_command())
LEGACY_MANAGED = MANAGED.replace('- 每轮回执分别报告实际模型与 Token 总量，finish 加 --model 模型名 --tokens 总数（MCP 用 model、tokens）。缺哪项省略哪项，不按平台猜模型，不估算或重复上报累计量。 Report the actual model and token count per turn when available.\n', '')
LEGACY_PORTS = (19429, 19430, 19433, 19434, 19435, 19437, 19438, 19439, 19440, 19441, 19442, 19443, 19444, 19445, 19446, 19447, 19448, 19449, 19450, 19451)


def project_url(pid, port):
    return f'http://127.0.0.1:{port}/#{slug(pid)}/home'


def running(store, port):
    from .server import health

    con = HTTPConnection('127.0.0.1', port, timeout=3)
    try:
        con.request('GET', '/api/health')
        res = con.getresponse()
        require(res.status == 200 and json.loads(res.read(2048)) == health(store), 'PORT_UNAVAILABLE')
        return True
    except ConnectionRefusedError:
        return False
    except (HTTPException, OSError, ValueError) as exc:
        raise Problem('PORT_UNAVAILABLE') from exc
    finally:
        con.close()


def bridge(store):
    return ['-I', '-B', str(Path(__file__).resolve().with_name('bridge.py')), '--home', str(store.home)]


def open_project(store, pid, port=PORT, *, new_tab=True):
    # Existing D09–D27 launchers point at the same bridge. Leave the previous preview running.
    if port in LEGACY_PORTS:
        port=PORT
    require(1 <= port <= 65535, 'INVALID_PORT')
    store.project(pid)
    url = project_url(pid, port)
    if not running(store, port):
        desktop = DESKTOP and store.home == Path(default_home()) and port == PORT
        with (store.home / 'startup.log').open('ab') as log:
            subprocess.Popen(
                [APP / 'Dev Panorama.exe', '--background'] if desktop else
                [sys.executable, *bridge(store), 'serve', '--port', str(port)],
                cwd=store.home,
                stdin=subprocess.DEVNULL,
                stdout=log,
                stderr=log,
                start_new_session=os.name != 'nt',
                creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0),
            )
        for _ in range(40):
            time.sleep(0.15)
            if running(store, port):
                break
        else:
            raise Problem('OFFLINE')
    return {'url': url, 'opened': bool(new_tab and webbrowser.open(url))}


def desktop_shortcut(store, pid, port, *, inspect_only=False):
    if os.name != 'nt':
        return 'windows-only'
    interpreter = Path(sys.executable).with_name('pythonw.exe')
    if not interpreter.exists():
        interpreter = Path(sys.executable)
    env = dict(os.environ)
    env.update(
        DP_CHECK='1' if inspect_only else '0',
        DP_LEGACY=','.join(map(str,LEGACY_PORTS)) if port == PORT else '',
        DP_NAME='Dev Panorama.lnk' if pid is None else 'Dev Panorama - ' + slug(pid) + '.lnk',
        DP_PYTHON=str(interpreter),
        DP_ARGS=subprocess.list2cmdline([*bridge(store), '-p', pid or '', 'open', '--port', str(port)]),
        DP_FOLDER=str(store.home),
    )
    require(pid is not None or (DESKTOP and store.home == Path(default_home()) and port == PORT), "BAD_COMMAND")
    if DESKTOP and store.home == Path(default_home()) and port == PORT:
        env.update(DP_PYTHON=str(APP / "Dev Panorama.exe"), DP_ARGS="--project " + slug(pid) if pid else "",
                   DP_FOLDER=str(APP), DP_LEGACY="")
    # The system Desktop location can be redirected. Never overwrite a user's shortcut.
    script = r"""
$ErrorActionPreference='Stop'
$desk=[Environment]::GetFolderPath('DesktopDirectory')
if (-not $desk) { exit 2 }
$path=Join-Path $desk $env:DP_NAME
if ($env:DP_CHECK -eq '1' -and -not (Test-Path -LiteralPath $path -PathType Leaf)) {exit 5}
$shell=New-Object -ComObject WScript.Shell
$link=$shell.CreateShortcut($path)
if ($env:DP_CHECK -eq '1') {
 if ($link.TargetPath -eq $env:DP_PYTHON -and $link.WorkingDirectory -eq $env:DP_FOLDER) {
   if ($link.Arguments -ceq $env:DP_ARGS) {exit 3}
   if ($env:DP_LEGACY) {
     foreach ($p in $env:DP_LEGACY.Split(',')) {
       if ($link.Arguments -ceq ($env:DP_ARGS -replace '[0-9]+$', $p)) {exit 6}
     }
   }
 }
 exit 4
}
if (Test-Path -LiteralPath $path) {
 if ($link.TargetPath -eq $env:DP_PYTHON -and $link.Arguments -ceq $env:DP_ARGS) {exit 3}
 exit 4
}
$link.TargetPath=$env:DP_PYTHON
$link.Arguments=$env:DP_ARGS
$link.WorkingDirectory=$env:DP_FOLDER
$link.Description='Thoth Console | Local project'
$link.Save()
"""
    try:
        result = subprocess.run(
            [
                str(Path(os.environ['SystemRoot']) / 'System32/WindowsPowerShell/v1.0/powershell.exe'),
                '-NoProfile',
                '-NonInteractive',
                '-Command',
                script,
            ],
            env=env,
            timeout=12,
            check=False,
            capture_output=True,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
        return {0: 'created', 3: 'present', 4: 'name-conflict', 5: 'missing', 6: 'compatible'}.get(result.returncode, 'failed')
    except (OSError, subprocess.TimeoutExpired):
        return 'failed'


def guarded(root, rel):
    p = root
    for part in Path(rel).parts:
        p = p / part
        require(not p.is_symlink() and not p.is_junction(), 'UNSAFE_PATH')
        if p.exists():
            require(
                p.is_dir()
                if p != root / rel
                else p.is_file() and p.stat().st_nlink == 1 and p.stat().st_size <= 512 * 1024,
                'UNSAFE_PATH',
            )
    return p


def local_wrapper(store, pid, port):
    return (
        '# Generated by Dev Panorama. Local machine only.\nimport subprocess,sys\n'
        + 'prefix='
        + repr([sys.executable, *bridge(store), '-p', pid])
        + '\n'
        + 'args=sys.argv[1:]\n'
        + "if args and args[0] in ('begin','track','open','hook'): args+=['--port',"
        + repr(str(port))
        + ']\n'
        + 'raise SystemExit(subprocess.call(prefix+args))\n'
    )


def batch_wrapper():
    # Parse the Unicode path only after selecting UTF-8. Keep the path quoted.
    interpreter = sys.executable.replace("%", "%%")
    return ('@echo off\r\nsetlocal DisableDelayedExpansion\r\nchcp 65001 >nul\r\n'
            f'"{interpreter}" -I -B "%~dp0project.py" %*\r\nexit /b %errorlevel%\r\n')


def install_files(store, root, pid, port, *, check_only=False, undo=None):
    wrapper = local_wrapper(store, pid, port)
    skill = (Path(__file__).resolve().parents[1] / 'skills/dev-panorama/SKILL.md').read_bytes()
    desired = {
        '.panorama/.gitignore': b'*\n',
        '.panorama/project.py': wrapper.encode(),
        '.agents/skills/dev-panorama/SKILL.md': skill,
        '.claude/skills/dev-panorama/SKILL.md': skill,
        'AGENTS.md': b'',
        'CLAUDE.md': b'',
    }
    if DESKTOP:
        desired['.panorama/project.cmd'] = batch_wrapper().encode()
    staged = []
    preserved = []
    for rel, want in desired.items():
        path = guarded(root, rel)
        old = path.read_bytes() if path.exists() else None
        if rel in ('AGENTS.md', 'CLAUDE.md'):
            try:
                text = (old or b'').decode('utf8')
            except UnicodeError as exc:
                raise Problem('RULES_CONFLICT') from exc
            require('\x00' not in text, 'RULES_CONFLICT')
            if BEGIN in text or END in text:
                require(
                    text.count(BEGIN) == text.count(END) == 1 and any(
                        block in text.replace('\r\n', '\n') for block in (MANAGED, LEGACY_MANAGED)),
                    'RULES_CONFLICT',
                )
                if MANAGED in text.replace('\r\n','\n'):
                    continue
                eol = '\r\n' if '\r\n' in text else '\n'
                want = (text[:text.index(BEGIN)] + MANAGED.replace('\n', eol) + text[text.index(END)+len(END):]).encode()
            else:
                want = (old or b'') + (b'\n\n' if old else b'') + (MANAGED + '\n').encode()
        elif old is not None and old != want:
            if rel == '.panorama/project.py' and port==PORT and any(
                old == local_wrapper(store, pid, previous).encode()
                for previous in LEGACY_PORTS
            ):
                continue
            if rel in ('.panorama/project.py', '.panorama/project.cmd'):
                raise Problem('RULES_CONFLICT')
            if rel == '.panorama/.gitignore':
                if b'/project.py' in old.splitlines() and (not DESKTOP or b'/project.cmd' in old.splitlines()):
                    continue
                want = old + b'\n/project.py\n' + (b'/project.cmd\n' if DESKTOP else b'')
            else:
                preserved.append(rel)
                continue
        if old != want:
            staged.append((path, rel, old, want))
    changed = []
    if check_only:
        return
    for path, rel, old, want in staged:
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        require(guarded(root, rel) == path, 'UNSAFE_PATH')
        fd, temp = tempfile.mkstemp(dir=path.parent)
        try:
            with os.fdopen(fd, 'wb') as f:
                f.write(want)
            require((path.read_bytes() if path.exists() else None) == old, 'RULES_CONFLICT')
            if old is not None:
                os.chmod(temp, path.stat().st_mode)
            os.replace(temp, path)
            if undo is not None:
                undo.append((rel, old, want))
        finally:
            Path(temp).unlink(missing_ok=True)
        changed.append(rel)
    return changed, preserved


def enable(store, path, pid=None, name=None, port=PORT, desktop=True, launch=True, docs='zh', *, creation=None, plan=None):
    require(not store.readonly, 'READ_ONLY')
    require(1 <= port <= 65535, 'INVALID_PORT')
    root = Path(path).resolve(strict=True)
    require(
        root.is_dir()
        and root.parent != root
        and root != Path.home()
        and not root.is_relative_to(store.home),
        'UNSAFE_PATH',
    )
    is_git = (root / '.git').exists()
    if is_git:
        check_root(root)
    with closing(store.connect(store.catalog)) as db:
        db.execute('CREATE TABLE IF NOT EXISTS enabled(id TEXT PRIMARY KEY, folder TEXT UNIQUE)')
        active = {r['id']: Path(r['folder']) for r in db.execute('SELECT * FROM enabled')}
        projects = {p['id']: p for p in store.projects()}
        existing = next(
            (
                k
                for k, v in projects.items()
                if active.get(k) == root or v['root'] and Path(v['root']) == root
            ),
            None,
        )
        require(not existing or not pid or pid == existing, 'ROOT_TAKEN')
        suggested = re.sub('[^a-z0-9]+', '-', root.name.lower()).strip('-')[:32] or 'project'
        chosen = slug(pid or existing or suggested + '-' + digest(str(root))[:7])
        require(creation is None or chosen not in projects, 'ID_TAKEN')
        require(chosen not in active or active[chosen] == root, 'ALREADY_BOUND')
        install_files(store, root, chosen, port, check_only=True)
        if chosen not in projects:
            undo = []
            def install():
                nonlocal changed, preserved
                changed, preserved = install_files(store, root, chosen, port, undo=undo)
            try:
                created = store.create(creation or {'id': chosen, 'name': name or root.name},
                                       root if is_git else None, plan=plan, activation=(root, install))
            except Exception:
                # Preserve concurrent edits and only roll back this attempt's exact file contents.
                for rel, old, want in reversed(undo):
                    try:
                        target = guarded(root, rel)
                        if target.read_bytes() != want:
                            continue
                        if old is None:
                            target.unlink()
                        else:
                            fd, temp = tempfile.mkstemp(dir=target.parent)
                            try:
                                with os.fdopen(fd, 'wb') as out:
                                    out.write(old)
                                os.chmod(temp, target.stat().st_mode)
                                os.replace(temp, target)
                            finally:
                                Path(temp).unlink(missing_ok=True)
                    except (OSError, Problem):
                        continue
                raise
        else:
            prior = projects[chosen]['root']
            require(not prior or Path(prior) == root, 'ALREADY_BOUND')
            if is_git and not prior:
                store.bind(chosen, root)
            changed, preserved = install_files(store, root, chosen, port)
            db.execute('INSERT OR IGNORE INTO enabled VALUES(?,?)', (chosen, str(root)))
    result = {
        'project': chosen,
        'git': is_git,
        'files': changed,
        'preserved': preserved,
        'url': project_url(chosen, port),
    }
    if creation is not None:
        result['rev'] = created['rev']
    result['review'] = list(preserved)
    if (root / 'AGENTS.override.md').exists() or (root / 'AGENTS.md').stat().st_size > 32768:
        result['review'].append('AGENTS.md')
    if desktop:
        result['desktop'] = desktop_shortcut(store, chosen, port)
    if docs:
        from .documents import autosync
        result['documents']=autosync(store,chosen,docs)
    if creation is not None or chosen not in projects:
        from .progress import remember_origin
        result['baseline'] = remember_origin(store, chosen)
    if launch:
        result.update(open_project(store, chosen, port))
    return result


def choose_directory(title='Thoth Console · 选择项目根目录 / Select project folder', *, purpose='folder'):
    """Select locally. The browser never supplies a path to this write operation."""
    if DESKTOP:
        return picker(purpose)
    script = r"""
import sys,json,tkinter as tk
from tkinter import filedialog
root=tk.Tk()
root.withdraw()
root.attributes('-topmost', True)
print(json.dumps(filedialog.askdirectory(parent=root, mustexist=True, title=sys.argv[1])))
root.destroy()
"""
    try:
        proc = subprocess.run(
            [sys.executable, '-I', '-B', '-c', script, title],
            check=False,
            capture_output=True,
            timeout=180,
            creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0),
        )
        require(proc.returncode == 0, 'PICKER_UNAVAILABLE')
        path = json.loads(proc.stdout)
        require(path, 'CANCELLED')
        return path
    except (OSError, ValueError, subprocess.TimeoutExpired) as exc:
        raise Problem('PICKER_UNAVAILABLE') from exc


class FolderChoices:
    """Native selections expire in this server. HTTP clients never choose a write path."""
    def __init__(self, store, port):
        self.store, self.port = store, port
        self.pending = {}
        self.lock = Lock()

    def select(self):
        path = choose_directory()
        require(path, 'CANCELLED')
        root = Path(path).resolve(strict=True)
        require(root.is_dir() and root.parent != root and root != Path.home()
                and not root.is_relative_to(self.store.home), 'UNSAFE_PATH')
        token = secrets.token_urlsafe(24)
        now = time.monotonic()
        with self.lock:
            self.pending = {k: v for k, v in self.pending.items() if v[0] > now}
            if len(self.pending) >= 64:
                self.pending.pop(next(iter(self.pending)))
            self.pending[token] = (now + 1800, root, root.stat())
        return {'token': token, 'label': str(root)}

    def create(self, token, data, plan=None):
        require(isinstance(token, str) and token, 'FOLDER_REQUIRED')
        with self.lock:
            item = self.pending.pop(token, None)
        require(item and item[0] > time.monotonic(), 'FOLDER_REQUIRED')
        _, root, stat = item
        require(root.is_dir() and root.resolve() == root and os.path.samestat(root.stat(), stat),
                'FOLDER_REQUIRED')
        lang = data.get('lang', 'zh')
        require(lang in ('zh', 'en'), 'BAD_COMMAND')
        return enable(self.store, root, pid=slug(data.get('id')), port=self.port,
                      launch=False, docs=lang, creation=data, plan=plan)
