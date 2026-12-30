#!/bin/bash
# Publish only this site's static files on a dedicated Ubuntu host.
# Arguments: full Git commit ID, SHA-256 of the sorted public file manifest.
set -euo pipefail
[[ $EUID == 0 && ${1:-} =~ ^[0-9a-f]{40}$ && ${2:-} =~ ^[0-9a-f]{64}$ ]] || exit 2
rev=$1
base=/srv/thothai.net
config=/etc/caddy/Caddyfile
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
exec 9>/run/lock/thoth-site.lock
flock -n 9
echo "Preparing $rev"
if [[ ! -f $base/managed ]]; then
    if [[ -e $base || -e /etc/caddy || -e /etc/nginx || -e /var/www ]] ||
       [[ -n $(ss -H -ltn '( sport = :80 or sport = :443 )') ]]; then
        echo "Existing web service or site detected. Stopping."; exit 3
    fi
elif [[ -f $base/config.sha256 ]]; then
    sha256sum -c "$base/config.sha256"
elif [[ -e $config ]]; then
    echo "Inspect unfinished Caddy setup first."; exit 4
fi
for host in thothai.net www.thothai.net; do
    getent ahostsv4 "$host" | awk 'NR==1{print $1}' || { echo "DNS unavailable for $host"; exit 5; }
done
curl --retry 2 --max-time 75 -fsSL "https://codeload.github.com/chenpeter1018-netizen/dev-panorama/zip/$rev" -o "$work/site.zip"
python3 - "$work" "$rev" "$2" <<'PY'
import hashlib, sys, zipfile
from pathlib import Path

path, rev, expected = sys.argv[1:]
out = Path(path) / 'web'
files = ['LICENSE.txt', 'LICENSE-MIT-legacy.txt', 'site.js', 'style.css', 'media/compass.svg', 'thoth-demo.zip']
files.extend(['download.html', 'download.en.html', 'download.css', 'media/orbit.svg', 'release.json'])
for page in ['index.html', 'index.en.html']:
    files.extend([page, 'demo/' + page])
for screen in ['thoth', 'overview', 'tasks', 'handoff']:
    for lang in ['zh', 'en']:
        files.append(f'media/{screen}-{lang}.webp')
for lang in ['zh', 'en']:
    for width in (800, 1280, 1914):
        files.append(f'media/thoth-{lang}-{width}.avif')
manifest = hashlib.sha256()
with zipfile.ZipFile(Path(path) / 'site.zip') as archive:
    for name in sorted(files):
        obj = archive.getinfo(f'dev-panorama-{rev}/site/{name}')
        if obj.file_size > 4000000:
            raise SystemExit('Unexpected size: ' + name)
        data = archive.read(obj)
        manifest.update(f'{hashlib.sha256(data).hexdigest()}  {name}\n'.encode())
        target = out / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
if manifest.hexdigest() != expected:
    raise SystemExit('Site manifest mismatch')
print('Verified', len(files), 'static files')
PY
# Mirror only the exact public release advertised by this verified site.
# Stage everything before touching the live symlink. Keep the previous site on failure.
python3 - "$work/web" <<'PY'
from hashlib import sha256
import json, re, subprocess, sys
from pathlib import Path

web = Path(sys.argv[1])
meta = json.loads((web / 'release.json').read_text('utf8'))
version = meta['version']
if not re.fullmatch(r'D[1-9][0-9]{0,4}(?:\.[0-9]{1,5}){0,2}', version):
    raise SystemExit('Unexpected release version')
expected = {f'Thoth-Console-{version}-{kind}.zip{ext}'
            for kind in ('windows-x64', 'source') for ext in ('', '.sha256')}
if len(meta['files']) != 4 or {item['name'] for item in meta['files']} != expected:
    raise SystemExit('Unexpected release assets')
folder = web / 'packages' / version
folder.mkdir(parents=True)
origin = 'https://github.com/chenpeter1018-netizen/dev-panorama/releases/download'
for item in meta['files']:
    name, size = item['name'], item['size']
    if not (0 < size <= 128 * 1024 * 1024):
        raise SystemExit('Invalid download size')
    target = folder / name
    subprocess.run(['curl', '-fsSL', '--proto', '=https', '--proto-redir', '=https',
                    '--max-time', '110', '--retry', '2', '--max-filesize', str(size),
                    f'{origin}/{version}/{name}', '-o', str(target)], check=True)
    if target.stat().st_size != size or sha256(target.read_bytes()).hexdigest() != item['sha256']:
        raise SystemExit('Release checksum mismatch: ' + name)
    print('Verified', name, flush=True)
PY
cat > "$work/Caddyfile" <<'CFG'
www.thothai.net {
    redir https://thothai.net{uri} permanent
}

thothai.net {
    root * /srv/thothai.net/current
    encode gzip
    header {
        X-Content-Type-Options nosniff
        X-Frame-Options DENY
        Referrer-Policy strict-origin-when-cross-origin
        Permissions-Policy "camera=(), microphone=(), geolocation=()"
    }
    @main not path /demo/*
    header @main Content-Security-Policy "default-src 'self'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'; object-src 'none'"
    header /demo/* Content-Security-Policy "default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; connect-src 'none'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'"
    header /media/* Cache-Control "public, max-age=3600"
    header /media/*.avif Content-Type image/avif
    header /packages/* Content-Disposition "attachment"
    file_server
}
CFG
umask 022
install -d -m 755 "$base" "$base/releases"
touch "$base/managed"
if [[ ! -e $config ]]; then
    export DEBIAN_FRONTEND=noninteractive NEEDRESTART_MODE=l
    apt-get -qq update
    apt-get -qq install --no-install-recommends -y caddy
    cp -p "$config" "$base/Caddyfile.original"
fi
caddy validate --config "$work/Caddyfile" --adapter caddyfile
release=$(mktemp -d "$base/releases/$rev.XXXXXX")
cp -R "$work/web/." "$release/"
chmod -R u=rwX,go=rX "$release"
previous=$(readlink "$base/current" || true)
cp -p "$config" "$work/prior"
activate() {
    ln -s "$1" "$base/swap.$$"
    mv -Tf "$base/swap.$$" "$base/current"
}
activate "$release"
install -m 644 "$work/Caddyfile" "$config"
systemctl enable caddy
if ! systemctl start caddy || ! systemctl reload caddy; then
    if [[ -n $previous ]]; then activate "$previous"; fi
    cp -p "$work/prior" "$config"
    systemctl reload caddy || true
    exit 6
fi
sha256sum "$config" > "$base/config.sha256"
echo "Active $rev"
for attempt in {1..16}; do
    if curl -fsS --max-time 8 --resolve thothai.net:443:127.0.0.1 https://thothai.net/ -o "$work/result" 2>/dev/null && cmp -s "$work/result" "$release/index.html"; then
        echo "HTTPS and content verified"
        exit 0
    fi
    sleep 3
done
echo "Check certificate issuance"
journalctl -u caddy -n 5 --no-pager
exit 7
