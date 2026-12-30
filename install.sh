#!/usr/bin/env bash
set -Eeuo pipefail
umask 077
trap 'rc=$?; echo "Установка прервана, строка $LINENO, код $rc, прошло $SECONDS с. После устранения причины повторите bash install.sh" >&2; exit "$rc"' ERR
repo='https://github.com/STREIK221/GateFest.git'
revision='55e5da5bb7de439191a61caf1062e5c5441c114d'
if [[ ! "$repo" =~ ^https:// || ! "$revision" =~ ^[0-9a-f]{40}$ ]]; then
 echo "Не собран релиз. Требуются опубликованные HTTPS-репозиторий и SHA исходников." >&2
 exit 2
fi
[[ "$EUID" != 0 && -r /etc/debian_version && "$(cat /etc/debian_version)" == 13.7 ]] || { echo "Запустите обычным пользователем Debian 13.7"; exit 3; }
[[ $(df -Pk "$HOME" | awk 'END{print $4}') -ge 4194304 ]] || { echo 'Нужно 4 ГиБ свободного места для сборки'; exit 4; }
echo '1/5 · Системные зависимости'
sudo apt update
sudo apt install -y --no-install-recommends git ca-certificates curl python3-venv python3-pip nodejs npm chromium fonts-dejavu-core graphviz
base="$HOME/gatefest"
mkdir -p "$base"
build=$(mktemp -d "$base/build.XXXXXXXX")
echo "2/5 · Сборка $build"
git init -q "$build"
cd "$build"
GIT_TERMINAL_PROMPT=0 git fetch --depth=1 "$repo" "$revision"
git checkout -q --detach FETCH_HEAD
test "$(git rev-parse HEAD)" = "$revision"
scripts/check-boundary.sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --no-cache-dir -r requirements.txt
export npm_config_audit=false npm_config_fund=false
(cd frontend && npm ci)
npm install --prefix .tools --save-exact opencode-ai@1.19.6
echo '3/5 · Генерация OpenCode'
bash scripts/agent.sh
echo '4/5 · Проверка сборки на временных данных'
export CHROMIUM=/usr/bin/chromium
python -m pytest -q backend
python -m pytest -q backend/agent_contract.py
scripts/ui-test.sh
export QA_DIR="$build/.qa/full"
mkdir "$QA_DIR"
export DATABASE_URL="sqlite:///$QA_DIR/full.db" QA_PORT=18263 ASSEMBLED=1 PYTHONPATH="$build"
alembic upgrade head
alembic check
(cd "$QA_DIR" && python -m backend.bootstrap)
python -m backend.demo
python -m backend.demo
uvicorn backend.main:app --host 127.0.0.1 --port "$QA_PORT" --no-access-log &
child=$!
trap 'kill "$child" 2>/dev/null || true' EXIT
curl -fsS --retry 10 --retry-connrefused "http://127.0.0.1:$QA_PORT/api/health"
kill -0 "$child"
(cd frontend && npm test -- assembled.spec.js)
kill "$child"
wait "$child" || true
trap - EXIT
echo '5/5 · Рабочая БД и запуск'
unset ASSEMBLED QA_DIR QA_PORT
export DATABASE_URL="sqlite:///$base/festival.db"
if [[ -f "$base/service.pid" ]]; then "$base/current/scripts/service.sh" stop; fi
alembic upgrade head
(cd "$base" && python -m backend.bootstrap)
python -m backend.demo
python - <<'PY'
from backend.db import engine
from backend.scheduling import generate
with engine.connect() as c:
 assert c.exec_driver_sql("PRAGMA integrity_check").scalar()=="ok"
 assert not c.exec_driver_sql("PRAGMA foreign_key_check").first()
PY
if [[ ! -f "$base/initialized" ]]; then
 python -c 'from backend.db import engine; from backend.scheduling import generate; generate(engine, True)'
 touch "$base/initialized"
fi
ln -sfnT "$build" "$base/current"
scripts/service.sh start
echo "Готово за $SECONDS с. http://127.0.0.1:8000 · Организатор — $base/.organizer. Для посетителя создайте тестовый аккаунт."
du -sh "$base"
