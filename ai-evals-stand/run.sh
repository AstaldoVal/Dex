#!/usr/bin/env bash
# AI Evals demo stand. Usage: ./run.sh [--offline] [--reset]
set -e
cd "$(dirname "$0")"
PY=$(command -v python3.12 || command -v python3.11 || command -v python3)
[ -d .venv ] || "$PY" -m venv .venv
.venv/bin/pip install -q -r requirements.txt -r requirements-dev.txt
for a in "$@"; do
  [ "$a" = "--offline" ] && export EVALS_AI_MODE=offline
  [ "$a" = "--reset" ] && rm -f data/stand.db
done
.venv/bin/python -m pytest -q tests
(sleep 2 && open http://localhost:8000 2>/dev/null || true) &
exec .venv/bin/uvicorn app:app --port 8000
