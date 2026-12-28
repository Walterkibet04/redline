#!/usr/bin/env bash
# Runs the competition kit's own check of this entry on the test machine: build, start, the smoke task, the MCP
# task and a cancelled task. A scripted stand-in plays the model (tests/check_model.py), so what this tests is the
# entry's plumbing, on a copy that points at the stand-in. The entry itself is not changed. No task data.
#   bash ci/check.sh
set -euo pipefail
export PATH="$HOME/.local/bin:$PATH"
command -v uv > /dev/null || curl -LsSf https://astral.sh/uv/install.sh 2> /dev/null | sh > /dev/null 2>&1
kit=/tmp/kit
if [ ! -d "$kit/kit" ]; then
  pin=$(python3 -c "import json; print(json.load(open('plan/queue.json'))['kit'])")
  git init -q "$kit"
  git -C "$kit" fetch -q --depth 1 https://github.com/google-research/ple "$pin"
  git -C "$kit" checkout -q FETCH_HEAD
fi

copy=$(mktemp -d)/redline
cp -r "${GITHUB_WORKSPACE:-$PWD}" "$copy"
echo '{"model": {"alias": "stand-in", "env": {}}, "env": {}, "minutes": 0}' > /tmp/check-cell.json
(cd "$copy" && uv run -q --with pyyaml python ci/cell.py entry /tmp/check-cell.json submission.yaml)
python3 tests/check_model.py 8081 2> /tmp/check-model.log &
printf 'MODEL_API_KEY=%s\n' "$(openssl rand -hex 16)" > /tmp/check.env

code=0
(cd "$kit" && uv run -q python -m kit check "$copy" --env-file /tmp/check.env \
  --model-base-url http://localhost:8081/v1 --cancel-test) || code=$?
echo
echo "the stand-in answered $(wc -l < /tmp/check-model.log) model calls; the check ended with code $code"
