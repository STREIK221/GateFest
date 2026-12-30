#!/usr/bin/env bash
set -Eeuo pipefail
umask 077
base="$HOME/gatefest"
cd "$base/current"
pidfile="$base/service.pid"
export DATABASE_URL="sqlite:///$base/festival.db"
running(){
 [[ -f "$pidfile" ]] && read -r pid < "$pidfile" && [[ "$pid" =~ ^[1-9][0-9]*$ ]] && grep -aq 'backend.main:app' "/proc/$pid/cmdline" && [[ "$(readlink "/proc/$pid/cwd")" == "$(pwd -P)" ]]
}
case "${1:-}" in
 start)
 if ! running; then
  nohup "$PWD/.venv/bin/uvicorn" backend.main:app --host 127.0.0.1 --port 8000 --no-access-log > "$base/service.log" 2>&1 < /dev/null &
  echo "$!" > "$pidfile"
 fi
 curl --retry 8 --retry-connrefused --retry-delay 1 -fsS http://127.0.0.1:8000/api/health
 running
 ;;
 stop)
 if running; then
  kill "$pid"
  for i in {1..50}; do if ! running; then break; fi; sleep .2; done
  if running; then echo 'Не удалось остановить сервер'; exit 1; fi
 fi
 rm -f "$pidfile"
 ;;
 *) echo 'Используйте start или stop'; exit 2;;
esac
