#!/usr/bin/env bash
set -Eeuo pipefail
cd "$(dirname "$0")/.."
source .venv/bin/activate
cd .local-build
unset DATABASE_URL
alembic upgrade head
python -m backend.bootstrap
python -m backend.demo
(cd frontend && npm run build)
exec uvicorn backend.main:app --host 127.0.0.1 --port 8138 --no-access-log
