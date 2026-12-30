"""Read-only, bounded Git snapshots. Never checkout, stage or edit user files."""
import hashlib
import os
import re
import stat
import subprocess
import unicodedata
from pathlib import Path


class Problem(Exception):
    def __init__(self, code, detail=None):
        super().__init__(code)
        self.code = code
        self.detail = detail


def require(ok, code, detail=None):
    if not ok:
        raise Problem(code, detail)


def normalize_scope(value):
    require(isinstance(value, str) and 0 < len(value) <= 240, 'INVALID_SCOPE')
    parts = value.replace('\\', '/').split('/')
    for name in parts:
        require(re.fullmatch(r'[\w. @+-]+', name) and name == name.strip()
                and not name.endswith('.') and not name.startswith('-')
                and name.casefold() not in ('.git', '.panorama')
                and not name.casefold().startswith('.env')
                and not name.casefold().endswith(('.key', '.pem', '.pfx'))
                and not re.fullmatch(r'(?i)(?:con|prn|aux|nul|com\d|lpt\d)(?:\..*)?', name),
                'INVALID_SCOPE')
    return '/'.join(parts)


def overlaps(left, right):
    def key(path):
        return unicodedata.normalize('NFC', path).casefold() + '/'
    return key(left).startswith(key(right)) or key(right).startswith(key(left))


def git(root, *args, allowed=(0,)):
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith('GIT_')}
    env.update(GIT_OPTIONAL_LOCKS='0', GIT_LITERAL_PATHSPECS='0' if args[0] == 'check-ignore' else '1',
               GIT_TERMINAL_PROMPT='0', GIT_NO_LAZY_FETCH='1')
    try:
        result = subprocess.run(['git', '-c', 'core.fsmonitor=false',
                                 '-c', 'core.untrackedCache=false', *args], cwd=root,
                                stdin=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                stdout=subprocess.PIPE, env=env, timeout=6,
                                creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise Problem('GIT_UNAVAILABLE') from exc
    require(result.returncode in allowed, 'GIT_UNAVAILABLE')
    return result.stdout


def check_root(path):
    try:
        root = Path(path).resolve(strict=True)
        require(root.is_dir() and (root / '.git').exists(), 'GIT_ROOT_REQUIRED')
        require(git(root, 'rev-parse', '--show-prefix').strip() == b'', 'GIT_ROOT_REQUIRED')
        return str(root)
    except (OSError, RuntimeError, ValueError) as exc:
        raise Problem('GIT_ROOT_REQUIRED') from exc


def safe_path(root, path, exact=False):
    current = root
    for part in normalize_scope(path).split('/'):
        current = current / part
        try:
            info = current.lstat()
        except FileNotFoundError:
            return None
        if exact:
            require(part in os.listdir(current.parent), 'INVALID_SCOPE')
        require(not stat.S_ISLNK(info.st_mode)
                and not (getattr(info, 'st_file_attributes', 0) & 0x400)
                and (stat.S_ISDIR(info.st_mode) or
                     (stat.S_ISREG(info.st_mode) and info.st_nlink == 1)), 'UNSAFE_PATH')
    require(current.resolve(strict=True) == current, 'UNSAFE_PATH')
    return current


def snapshot(root, scope, *, manifest=None):
    """Fingerprint the index and bytes of non-ignored files in the approved scope."""
    require(root, 'NO_ROOT')
    try:
        root = Path(root)
        require(check_root(root) == str(root), 'UNSAFE_PATH')
        target = safe_path(root, scope, exact=True)
        require(not git(root, 'check-ignore', '--', scope, allowed=(0, 1)), 'IGNORED_SCOPE')
        head = git(root, 'rev-parse', '--quiet', '--verify', 'HEAD', allowed=(0, 1)).strip().decode('ascii')
        require(head, 'HEAD_REQUIRED')
        index = git(root, 'ls-files', '--stage', '-z', '--', scope)
        require(all(line.startswith(b'100') and line.split(b'\t', 1)[0].endswith(b' 0')
                    for line in index.split(b'\0') if line), 'UNSAFE_PATH')
        staged = {}
        for line in index.split(b'\0'):
            if line:
                record, filename = line.split(b'\t', 1)
                staged[filename] = hashlib.sha256(record).hexdigest()
        listing = ('ls-files', '--cached', '--others', '--exclude-standard', '-z', '--', scope)
        names = git(root, *listing).split(b'\0')
        require(not target or len(names) > 1, 'INVALID_SCOPE')
        require(len(names) <= 3001, 'SCOPE_TOO_LARGE')
        digest = hashlib.sha256(index)
        count = size = 0
        verified = {}
        for name in sorted(filter(None, names)):
            rel = name.decode('utf-8')
            require(rel == scope or rel.startswith(scope + '/'), 'INVALID_SCOPE')
            path = safe_path(root, rel)
            digest.update(name + b'\0')
            if path is None:
                digest.update(b'missing\0')
                verified[rel] = None
                if manifest is not None:
                    manifest[rel] = [None, staged.get(name)]
                continue
            info = path.stat()
            require(stat.S_ISREG(info.st_mode), 'UNSAFE_PATH')
            size += info.st_size
            require(size <= 128 * 1024 * 1024, 'SCOPE_TOO_LARGE')
            with path.open('rb') as handle:
                data = hashlib.file_digest(handle, 'sha256').digest()
            after = path.stat()
            require(identity(info) == identity(after), 'WORKTREE_CHANGED')
            verified[rel] = identity(after)
            digest.update(str(info.st_mode).encode() + b'\0' + data)
            if manifest is not None:
                manifest[rel] = [str(info.st_mode) + ':' + data.hex(), staged.get(name)]
            count += 1
        require(names == git(root, *listing).split(b'\0'), 'WORKTREE_CHANGED')
        for rel, expected in verified.items():
            path = safe_path(root, rel)
            require((identity(path.stat()) if path else None) == expected, 'WORKTREE_CHANGED')
        require(head == git(root, 'rev-parse', '--verify', 'HEAD').strip().decode('ascii')
                and index == git(root, 'ls-files', '--stage', '-z', '--', scope), 'WORKTREE_CHANGED')
        return {'head': head, 'digest': digest.hexdigest(), 'files': count}
    except (OSError, UnicodeError, RuntimeError) as exc:
        raise Problem('UNSAFE_PATH') from exc


def identity(info):
    return info.st_ino, info.st_size, info.st_mtime_ns, info.st_mode


def compare(old, current, before, after, limit=40):
    """Compare D05 summaries losslessly. D06 file lists are supplementary only."""
    changed = old is not None and old != current
    result = {'current': current, 'matches': None if old is None else not changed,
              'head_changed': bool(old and old['head'] != current['head']),
              'has_manifest': before is not None, 'changes': [], 'total': 0}
    if not changed or before is None:
        return result
    for path in sorted(before.keys() | after.keys()):
        prior, old_index = before.get(path, (None, None))
        latest, new_index = after.get(path, (None, None))
        if prior == latest and old_index == new_index:
            continue
        result['total'] += 1
        if len(result['changes']) < limit:
            state = ('index' if prior == latest else 'added' if prior is None else
                     'deleted' if latest is None else 'modified')
            result['changes'].append({'path': path, 'kind': state, 'index': old_index != new_index})
    return result
