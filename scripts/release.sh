#!/usr/bin/env bash
set -Eeuo pipefail
cd "$(dirname "$0")/.."
scripts/check-boundary.sh
test -z "$(git status --porcelain)"
repo=$(git remote get-url origin)
[[ "$repo" =~ ^https://[a-zA-Z0-9.-]+/[a-zA-Z0-9._/-]+$ ]]
revision=$(git rev-parse HEAD)
GIT_TERMINAL_PROMPT=0 git -c credential.helper= ls-remote "$repo" | awk -v sha="$revision" '$1==sha{found=1} END{exit !found}'
mkdir -p dist
sed "s|^repo=.*$|repo='$repo'|;s|^revision=.*$|revision='$revision'|" install.sh > dist/install.sh
chmod +x dist/install.sh
echo "dist/install.sh · $revision"
