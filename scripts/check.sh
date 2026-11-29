#!/usr/bin/env bash
# Runs every validation step; stops at the first failure.  Usage: ./scripts/check.sh
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
PY="${PYTHON:-$ROOT/backend/.venv/bin/python}"
[ -x "$PY" ] || PY="$ROOT/backend/.venv/Scripts/python.exe"

step() { printf '\n== %s ==\n' "$1"; }

cd "$ROOT/backend"
step "backend: ruff lint";   "$PY" -m ruff check app tests
step "backend: ruff format"; "$PY" -m ruff format --check app tests
step "backend: pytest";      "$PY" -m pytest -q
step "database: SQL parse";  "$PY" "$ROOT/scripts/check_sql.py"

cd "$ROOT/frontend"
step "frontend: typecheck"; npm run typecheck
step "frontend: lint";      npm run lint
step "frontend: tests";     npm test
step "frontend: build";     npm run build

printf '\nAll checks passed.\n'
