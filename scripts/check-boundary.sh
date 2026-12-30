#!/usr/bin/env bash
set -eu
cd "$(dirname "$0")/.."
for file in backend/{demo,conflicts}.py frontend/src/{Schedule,Unplaced}.tsx; do
 if [[ -e "$file" ]] || git ls-files --error-unmatch "$file" >/dev/null 2>&1; then
   echo "В исходниках найден агентный файл $file" >&2
   exit 1
 fi
done
test -z "$(git ls-files .local-build)"
