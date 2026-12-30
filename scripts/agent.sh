#!/usr/bin/env bash
set -Eeuo pipefail
umask 077
root=$PWD
work=$(mktemp -d "$root/.agent.XXXXXXXX")
mkdir -p "$work"/{home,src/backend,src/frontend/src,src/scripts}
cp -R .opencode "$work/src/"
cp backend/*.py "$work/src/backend/"
cp frontend/src/{main.tsx,style.css} "$work/src/frontend/src/"
cp frontend/assembled.spec.js "$work/src/frontend/"
cp scripts/bench.py "$work/src/scripts/"
files=(backend/demo.py backend/conflicts.py frontend/src/Unplaced.tsx frontend/src/Schedule.tsx)
for f in "${files[@]}"; do test ! -e "$root/$f" || exit 1; done
cat > "$work/src/opencode.json" <<'JSON'
{"$schema":"https://opencode.ai/config.json","permission":{"*":"deny","read":{"*":"allow","*.env":"deny"},"glob":"allow","grep":"allow","skill":"allow","external_directory":"deny","edit":{"*":"deny","backend/demo.py":"allow","backend/conflicts.py":"allow","frontend/src/Unplaced.tsx":"allow","frontend/src/Schedule.tsx":"allow"}}}
JSON
cd "$work/src"
git init -q
git add .
git -c user.email=build@example.test -c user.name=GateFest commit -qm baseline
cli(){
 exec env -i HOME="$work/home" PATH="/usr/bin:/bin" LANG=C.UTF-8 XDG_CONFIG_HOME="$work/home/config" XDG_DATA_HOME="$work/home/data" XDG_CACHE_HOME="$work/home/cache" timeout -k 5 1200 "$root/.tools/node_modules/.bin/opencode" "$@"
}
(cli debug skill) > "$work/skills.json"
python - "$work/skills.json" <<'PYTHON'
import json,sys
found={skill["name"] for skill in json.load(open(sys.argv[1]))}
missing={"schedule-ui","demo-data","schedule-conflicts"}-found
if missing:raise SystemExit(f"Не найдены навыки: {sorted(missing)}")
PYTHON
unset model
(cli models opencode) > "$work/models"
for name in deepseek-v4.1-flash-free mimo-v2.6-flash-free nemotron-3.5-lightning-free beam-free flint-40b-free glm-5.3-flash-free iceman-free inkling-2-small-free longcat-2.5-free minimax-m3.1-flash-free nemotron-3.5-super-vl-free; do
 if grep -Fxq "opencode/$name" "$work/models"; then model="opencode/$name"; break; fi
done
echo "${model:?Нет доступной модели из списка ТЗ}" | tee "$work/model"
echo "Журнал OpenCode: $work/run.log"
trap 'git status --short --untracked-files=all > "$work/changes"' EXIT
cli run --model "$model" "$(cat "$root/docs/OPENCODE_PROMPT.md")" > "$work/run.log" 2>&1 &
job=$!
while kill -0 "$job" 2>/dev/null; do
 if grep -F 'small=false' "$work/home/data/opencode/log/opencode.log" 2>/dev/null | grep -F 'Free usage limit reached' >/dev/null; then
   echo 'OpenCode: Free usage limit reached. Повторите после восстановления бесплатной квоты.' | tee -a "$work/run.log" >&2
   kill -TERM "$job" 2>/dev/null || true
   wait "$job" || true
   exit 75
 fi
 sleep 2
done
wait "$job"
git diff HEAD --exit-code --quiet
for file in $(git ls-files --others --exclude-standard); do
 case "$file" in backend/demo.py|backend/conflicts.py|frontend/src/Schedule.tsx|frontend/src/Unplaced.tsx) ;; *) echo "Посторонний файл: $file" >&2; exit 1 ;; esac
done
for f in "${files[@]}"; do test -s "$f" && test ! -L "$f" || exit 1; done
for f in "${files[@]}"; do install -m 600 "$f" "$root/$f"; done
