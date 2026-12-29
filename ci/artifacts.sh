#!/usr/bin/env bash
# Fills artifacts/ from the practice runs named in plan/artifacts.json. Each of those runs published the files it
# delivered and its final message (refs/runs/art/<id>, see ci/send.sh); the competition kit copies them in exactly
# as it does after a local run, and then reviews the folder by the server's rules.
#   bash ci/artifacts.sh
set -euo pipefail
entry="${GITHUB_WORKSPACE:-$PWD}"
kit="${KIT_DIR:-/tmp/kit}"
export PATH="$HOME/.local/bin:$PATH"

if [ ! -d "$kit/kit" ]; then
  command -v uv > /dev/null || curl -LsSf https://astral.sh/uv/install.sh 2> /dev/null | sh > /dev/null 2>&1
  pin=$(python3 -c "import json; print(json.load(open('plan/queue.json'))['kit'])")
  git init -q "$kit"
  git -C "$kit" fetch -q --depth 1 https://github.com/google-research/ple "$pin"
  git -C "$kit" checkout -q FETCH_HEAD
fi

rm -rf "$entry/artifacts"  # the folder is rebuilt from the list, so a run taken off the list leaves nothing behind
runs=$(python3 -c "import json; print(' '.join(json.load(open('plan/artifacts.json'))['runs']))")
for id in $runs; do
  [[ "$id" =~ ^[A-Za-z0-9._-]+$ ]] || { echo "not a run id: $id"; exit 1; }
  git -C "$entry" fetch -q origin "+refs/runs/art/$id:refs/runs/art/$id"
  from=$(mktemp -d)
  git -C "$entry" archive "refs/runs/art/$id" | tar -x -C "$from"
  said=$(cd "$kit" && uv run -q python -m kit artifacts "$entry" --from "$from" 2>&1) || { echo "$said"; exit 1; }
  sed -n 1p <<< "$said"
done
find "$entry/artifacts" -name trajectory.json -delete  # a run's trajectory quotes its job, which may not be shared

echo
(cd "$kit" && uv run -q python -m kit artifacts "$entry") || true
