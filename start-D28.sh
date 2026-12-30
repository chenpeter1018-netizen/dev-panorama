#!/bin/sh
set -eu
cd -P "$(dirname "$0")"
for interpreter in python3 python; do
  if command -v "$interpreter" >/dev/null 2>&1 && "$interpreter" -I -B -c 'import sqlite3, sys; sys.exit(sys.version_info < (3,12))' 2>/dev/null; then
    exec "$interpreter" -I -B panorama/launch.py "$@"
  fi
done
printf '%s\n' 'Python 3.12+ with SQLite is required. See START-HERE.html.' '需要 Python 3.12 或更高版本及 SQLite。请查看 START-HERE.html。' >&2
exit 1
