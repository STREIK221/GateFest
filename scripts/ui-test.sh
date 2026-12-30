#!/usr/bin/env bash
set -Eeuo pipefail
cd "$(dirname "$0")/.."
source .venv/bin/activate
mkdir -p .qa
export QA_DIR=$(mktemp -d "$PWD/.qa/run.XXXXXXXX")
export DATABASE_URL="sqlite:///$QA_DIR/test.db"
export PYTHONPATH="$PWD"
alembic upgrade head
(cd "$QA_DIR" && python -m backend.bootstrap)
cd frontend
npm run build
export QA_PORT=$(python -c 'import socket;s=socket.socket();s.bind(("127.0.0.1",0));print(s.getsockname()[1])')
uvicorn backend.main:app --port "$QA_PORT" --no-access-log &
pid=$!
trap 'kill "$pid" 2>/dev/null || true' EXIT
for i in {1..50}; do
 if curl -sf "http://127.0.0.1:$QA_PORT/api/health"; then break; fi
 sleep .2
done
kill -0 "$pid"
npm test
