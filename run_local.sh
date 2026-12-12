#!/bin/sh
set -eu
cd "$(dirname "$0")"
if [ -z "${PYTHON_BIN:-}" ]; then
  if [ -x /Library/Developer/CommandLineTools/Library/Frameworks/Python3.framework/Versions/3.9/bin/python3.9 ]; then
    PYTHON_BIN=/Library/Developer/CommandLineTools/Library/Frameworks/Python3.framework/Versions/3.9/bin/python3.9
    export PYTHONPATH="$(dirname "$0")/../.venv/lib/python3.9/site-packages${PYTHONPATH:+:$PYTHONPATH}"
  else
    PYTHON_BIN=python3
    if [ ! -x .venv/bin/uvicorn ]; then
      "$PYTHON_BIN" -m venv .venv
      .venv/bin/python -m pip install -r requirements.txt
    fi
    PYTHON_BIN="$(pwd)/.venv/bin/python"
  fi
fi
export VG_AUTH_REQUIRED="${VG_AUTH_REQUIRED:-true}"
export VG_SESSION_SECRET="${VG_SESSION_SECRET:-$("$PYTHON_BIN" -c 'import secrets; print(secrets.token_urlsafe(48))')}"
exec "$PYTHON_BIN" -m uvicorn main:app --host 127.0.0.1 --port 8000
