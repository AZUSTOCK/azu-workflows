#!/usr/bin/env sh
set -eu
SCRIPT_DIR="$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd)"
cd "$SCRIPT_DIR"
export PYTHONUTF8=1
if command -v python3 >/dev/null 2>&1; then
    exec python3 tools/init_workflow.py "$@"
elif command -v python >/dev/null 2>&1; then
    exec python tools/init_workflow.py "$@"
else
    printf '%s\n' "[ERROR] Python 3.9+ not found in PATH." >&2
    exit 1
fi
