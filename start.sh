#!/usr/bin/env bash
set -eu
cd "$(dirname "$0")"
if [ ! -x .venv/bin/python ]; then
    python3 -m venv .venv
fi
if [ ! -f .venv/.installed ] || [ backend/requirements.txt -nt .venv/.installed ]; then
    .venv/bin/python -m pip install -r backend/requirements.txt
    touch .venv/.installed
fi
if [ ! -f frontend/dist/index.html ]; then
    npm --prefix frontend ci --no-fund --no-audit
    npm --prefix frontend run build
fi
exec .venv/bin/python backend/run.py
