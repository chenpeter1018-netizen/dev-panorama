"""User-initiated checks and staging for the official Windows desktop bundle."""
import atexit
import base64
from hashlib import file_digest, sha256
from http.client import HTTPException
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import stat
import subprocess
import tempfile
from threading import Lock, Thread
import time
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener
from zipfile import BadZipFile, ZipFile

from .edition import APP, BUILD, DESKTOP
from .workspace import Problem, require

REPO = 'chenpeter1018-netizen/dev-panorama'
RELEASES = f'https://api.github.com/repos/{REPO}/releases?per_page=100'
WEB = f'https://github.com/{REPO}/releases'
TAG = re.compile(r'D([1-9]\d{0,4})(?:\.(0|[1-9]\d{0,4}))?(?:\.(0|[1-9]\d{0,4}))?', re.ASCII)
MAX_ZIP = 128 * 1024 * 1024
MAX_FILES = 512 * 1024 * 1024
MAX_JSON = 4 * 1024 * 1024
NEEDED = {'Dev Panorama.exe', 'runtime/python.exe', 'panorama/desktop.py', 'panorama/server.py',
          'panorama/bridge.py', 'panorama/web/app.js', 'desktop-build.txt', 'panorama.cmd'}


class GitHubRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        dest = urlsplit(newurl)
        require(dest.scheme == 'https' and dest.netloc in {
            'release-assets.githubusercontent.com', 'objects.githubusercontent.com',
            'github-releases.githubusercontent.com'
        } and req.full_url != RELEASES, 'UPDATE_SOURCE')
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def fetch(url, size, output, progress=None):
    """URLs are constructed locally. Never add credentials, local paths or project data."""
    headers = {'User-Agent': 'Thoth-Console', 'Accept': 'application/vnd.github+json'
               if url == RELEASES else 'application/octet-stream'}
    start = time.monotonic()
    total = 0
    digest = sha256()
    try:
        with build_opener(GitHubRedirect).open(Request(url, headers=headers), timeout=15) as response:
            require(response.status == 200, 'UPDATE_SOURCE')
            while chunk := response.read(128 * 1024):
                total += len(chunk)
                require(total <= size, 'UPDATE_SIZE')
                require(time.monotonic() - start <= 300, 'UPDATE_NETWORK')
                digest.update(chunk)
                try:
                    output.write(chunk)
                except OSError as exc:
                    raise Problem('UPDATE_DISK') from exc
                if progress:
                    progress(total)
    except HTTPError as exc:
        raise Problem('UPDATE_LIMIT' if exc.code in (403, 429) else 'UPDATE_NETWORK') from exc
    except (OSError, HTTPException) as exc:
        raise Problem('UPDATE_NETWORK') from exc
    return total, digest.hexdigest()


def version(tag):
    match = TAG.fullmatch(tag) if isinstance(tag, str) else None
    return tuple(int(n) for n in match.groups('0')) if match else ()


def latest(items, current=BUILD):
    require(isinstance(items, list), 'UPDATE_SOURCE')
    releases = [r for r in items if isinstance(r, dict) and r.get('draft') is False
                and version(r.get('tag_name'))]
    if not releases:
        return {'state': 'empty'}
    release = max(releases, key=lambda r: version(r['tag_name']))
    tag = release['tag_name']
    if version(tag) <= version(current):
        return {'state': 'current', 'tag': tag}
    name = f'Thoth-Console-{tag}-windows-x64.zip'
    url = f'{WEB}/download/{tag}/{name}'
    matches = [a for a in release.get('assets') or [] if isinstance(a, dict) and a.get('name') == name]
    if not matches:
        return {'state': 'missing', 'tag': tag}
    require(len(matches) == 1, 'UPDATE_SOURCE')
    asset = matches[0]
    require(asset.get('browser_download_url') == url and asset.get('state') == 'uploaded', 'UPDATE_SOURCE')
    size, digest = asset.get('size'), asset.get('digest')
    require(type(size) is int and 0 < size <= MAX_ZIP, 'UPDATE_SIZE')
    require(isinstance(digest, str) and re.fullmatch(r'sha256:[0-9a-f]{64}', digest), 'UPDATE_DIGEST')
    return dict(state='available', tag=tag, size=size, sha256=digest[7:],
                preview=release.get('prerelease') is True, notes=str(release.get('body') or '')[:900])


def check():
    from io import BytesIO
    data = BytesIO()
    fetch(RELEASES, MAX_JSON, data)
    try:
        return latest(json.loads(data.getvalue()))
    except (ValueError, RecursionError, TypeError) as exc:
        raise Problem('UPDATE_SOURCE') from exc


def safe_name(name):
    return (isinstance(name, str) and 0 < len(name) <= 220
            and all(re.fullmatch(r'[\w. +@-]+', part, re.ASCII)
                    and not part.endswith(('.', ' ')) and not part.startswith(' ')
                    and not re.fullmatch(r'(con|prn|aux|nul|com[0-9]|lpt[0-9])', part.split('.')[0], re.I)
                    for part in name.split('/')))


def file_hash(path):
    with path.open('rb') as stream:
        return file_digest(stream, 'sha256').hexdigest()


def inspect_bundle(folder, tag):
    """Require an unmodified dedicated app folder, including the absence of extra user files."""
    require(folder.resolve() == folder and folder.is_dir(), 'UPDATE_FOLDER')
    manifest = folder / 'distribution.json'
    require(manifest.is_file() and manifest.resolve() == manifest and manifest.stat().st_size <= MAX_JSON,
            'UPDATE_PACKAGE')
    raw = manifest.read_bytes()
    try:
        files = json.loads(raw)
    except (ValueError, RecursionError) as exc:
        raise Problem('UPDATE_PACKAGE') from exc
    require(isinstance(files, dict) and NEEDED <= files.keys() and len(files) <= 4096
            and all(safe_name(n) for n in files), 'UPDATE_PACKAGE')
    expected = set(files) | {'distribution.json'}
    dirs = {p.as_posix() for n in files for p in Path(n).parents if str(p) != '.'}
    for base, sub, names in os.walk(folder, onerror=lambda e: require(False, 'UPDATE_FOLDER')):
        for leaf in sub + names:
            p = Path(base) / leaf
            rel = p.relative_to(folder).as_posix()
            require(not p.is_symlink() and not p.is_junction() and p.resolve() == p, 'UPDATE_FOLDER')
            if leaf in sub:
                require(rel in dirs, 'UPDATE_FOLDER')
            else:
                require(rel in expected and p.stat().st_nlink == 1, 'UPDATE_FOLDER')
                expected.remove(rel)
    require(not expected, 'UPDATE_PACKAGE')
    for name, signature in files.items():
        require(file_hash(folder / name) == signature, 'UPDATE_PACKAGE')
    require((folder / 'desktop-build.txt').read_text('ascii').strip() == tag, 'UPDATE_PACKAGE')
    return sha256(raw).hexdigest()


def unpack(archive, folder, tag):
    prefix = f'Thoth-Console-{tag}-windows-x64/'
    seen = set()
    with ZipFile(archive) as bundle:
        require(0 < len(bundle.filelist) <= 4096 and
                sum(z.file_size for z in bundle.filelist) <= MAX_FILES, 'UPDATE_SIZE')
        for z in bundle.infolist():
            name = z.filename[len(prefix):]
            require(z.orig_filename == z.filename and z.filename.startswith(prefix) and safe_name(name)
                    and name.lower() not in seen and not (z.flag_bits & 1)
                    and stat.S_IFMT(z.external_attr >> 16) in (0, stat.S_IFREG), 'UPDATE_PACKAGE')
            seen.add(name.lower())
            dest = folder / name
            dest.parent.mkdir(exist_ok=True, parents=True)
            require(dest.resolve() == dest and dest.is_relative_to(folder), 'UPDATE_PACKAGE')
            with bundle.open(z) as src, dest.open('xb') as out:
                shutil.copyfileobj(src, out)
    return inspect_bundle(folder, tag)


def stage(item, work, progress):
    tag = item['tag']
    name = f'Thoth-Console-{tag}-windows-x64.zip'
    archive = work / 'download.zip'
    with archive.open('xb') as out:
        total, digest = fetch(f'{WEB}/download/{tag}/{name}', item['size'], out, progress)
    require(total == item['size'] and digest == item['sha256'], 'UPDATE_DIGEST')
    try:
        return unpack(archive, work / 'next', tag)
    except (BadZipFile, RuntimeError, EOFError, ValueError, NotImplementedError) as exc:
        raise Problem('UPDATE_PACKAGE') from exc
    finally:
        archive.unlink(missing_ok=True)


class Updates:
    """One server-owned download. The web page cannot submit an install path, digest or URL."""
    def __init__(self, store, on_exit=None):
        self.store = store
        self.on_exit = on_exit
        self.lock = Lock()
        self.info = {'state': 'idle'}
        self.pending = None
        self.expires = 0

    def handle(self, body):
        action = body.get('action')
        require(isinstance(action, str) and action in ('check', 'status', 'download', 'install', 'cancel')
                and set(body) == ({'action'} if action in ('check', 'status') else {'action','ticket'}),
                'BAD_COMMAND')
        with self.lock:
            state = self.info['state']
            if action == 'status':
                return self.info.copy()
            if action == 'check':
                require(state not in ('checking', 'downloading', 'ready', 'installing'), 'UPDATE_BUSY')
                self.info = {'state': 'checking'}
            else:
                require(DESKTOP and self.on_exit is not None and not self.store.readonly, 'UPDATE_DESKTOP')
                require(isinstance(body['ticket'], str) and body['ticket'] == self.info.get('ticket'),
                        'UPDATE_EXPIRED')
                if action == 'download':
                    require(state == 'available' and time.monotonic() < self.expires, 'UPDATE_EXPIRED')
                    item = self.info.copy()
                    self.info.pop('ticket')
                    self.info.update(state='downloading', received=0)
                    Thread(target=self._download, args=(item,), daemon=False).start()
                else:
                    require(state == 'ready' and self.pending is not None, 'UPDATE_EXPIRED')
                    work, manifest = self.pending
                    if action == 'cancel':
                        self.pending = None
                        self.info = {'state': 'idle'}
                        atexit.unregister(work.cleanup)
                        work.cleanup()
                    else:
                        self._install(Path(work.name), manifest)
                return self.info.copy()
        try:
            result = check()
        except Exception:
            with self.lock:
                self.info = {'state': 'idle'}
            raise
        with self.lock:
            if result['state'] == 'available' and DESKTOP and self.on_exit:
                result['ticket'] = secrets.token_hex(16)
                self.expires = time.monotonic() + 900
            self.info = result
            return result.copy()

    def _validate_current(self):
        paths = [self.store.home] + [Path(p['root']).resolve() for p in self.store.projects() if p['root']]
        require(APP.parent != APP and not any(p.is_relative_to(APP) for p in paths), 'UPDATE_FOLDER')
        try:
            return inspect_bundle(APP, BUILD)
        except Problem as exc:
            raise Problem('UPDATE_FOLDER') from exc

    def _download(self, item):
        def progress(count):
            with self.lock:
                self.info['received'] = count
        try:
            self._validate_current()
            work = tempfile.TemporaryDirectory(prefix='.thoth-update-', dir=APP.parent, delete=False)
            try:
                signature = stage(item, Path(work.name), progress)
            except Exception:
                work.cleanup()
                raise
            with self.lock:
                atexit.register(work.cleanup)
                self.pending = (work, signature)
                self.info.update(state='ready', ticket=secrets.token_hex(16))
            return
        except Problem as exc:
            error = exc.code
        except OSError:
            error = 'UPDATE_DISK'
        except Exception:
            error = 'UPDATE_PACKAGE'
        with self.lock:
            self.info = {'state': 'failed', 'error': error}

    def _install(self, work, signature):
        # The helper runs outside the application tree. Never leave a temporary
        # directory finalizer active once it owns the new and backup folders.
        old = self._validate_current()
        require(inspect_bundle(work / 'next', self.info['tag']) == signature, 'UPDATE_PACKAGE')
        runner = work / 'Update.exe'
        shutil.copyfile(APP / 'Dev Panorama.exe', runner)
        folder = base64.b64encode(APP.name.encode()).decode('ascii')
        subprocess.Popen([runner, '--apply', str(os.getppid()), folder, old, signature],
                         cwd=work, creationflags=subprocess.CREATE_NO_WINDOW)
        atexit.unregister(self.pending[0].cleanup)
        self.info = {'state':'installing', 'tag':self.info['tag']}
        self.on_exit()

