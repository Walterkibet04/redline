#!/usr/bin/env bash
# Sends one cell's run back from the test machine, as git refs that an ordinary clone does not fetch:
#   refs/runs/done/<id>   summary.json: numbers only
#   refs/runs/log/<id>    the whole run folder, sealed with ci/results.pub (it quotes the practice jobs, which may
#                         not be shared, so only the holder of the private key can open it)
#   refs/runs/art/<id>    for cells marked "publish": the delivered files and the final message, as they go into
#                         artifacts/
#   refs/runs/more/<id>   for hosted models: the model's answers, sealed for a run that goes on from this one
# and drops the cell's claim, so the plan moves on.
#   bash ci/send.sh <cell.json>
set -uo pipefail
cell="$1"
id=$(python3 ci/cell.py get "$cell" id)
task=$(python3 ci/cell.py get "$cell" task)
run="${RUN_DIR:-/mnt/run}"
origin="${RUNS_REMOTE:-https://x-access-token:${GH_TOKEN:-}@github.com/${GITHUB_REPOSITORY:-}}"
mkdir -p "$run" 2> /dev/null || { sudo mkdir -p "$run" && sudo chown -R "$USER" "$run"; }
[ -f "$run/summary.json" ] || python3 ci/cell.py summary "$cell" "$run" || echo '{}' > "$run/summary.json"

push() {  # <folder> <ref>: the folder becomes one commit with no parent
  local dir="$1" ref="$2"
  git -C "$dir" init -q
  git -C "$dir" add -A
  git -C "$dir" -c user.name=runs -c user.email=runs@users.noreply.github.com commit -qm "$id"
  for _ in 1 2 3; do
    git -C "$dir" push -q "$origin" "+HEAD:$ref" && return 0
    sleep 10
  done
  echo "could not push $ref"; return 1
}

# No key of ours may leave with the run.
for secret in "${HF_TOKEN:-}" "${GH_TOKEN:-}" "${VERTEX_API_KEY:-}" "${PROVIDER_KEY:-}"; do
  if [ -n "$secret" ] && grep -rlF -- "$secret" "$run" > /dev/null 2>&1; then
    echo "a key was found in the run folder; the log is not sent"
    rm -rf "$run/eval" "$run"/*.log
  fi
done

work=$(mktemp -d)
mkdir "$work/done" "$work/log" "$work/art" "$work/before"

# A cell runs once. If the plan started it on a second machine while the first still worked, the result that came
# back first stands and this one is not sent: a cell's numbers do not change after they were read.
attempt=$(python3 ci/cell.py get "$cell" attempt 2> /dev/null || echo 1)
git -C "$work/before" init -q
if git -C "$work/before" fetch -q --depth 1 "$origin" "refs/runs/done/$id" 2> /dev/null; then
  reported=$(git -C "$work/before" show FETCH_HEAD:summary.json 2> /dev/null \
    | python3 -c "import json, sys; print(int(json.load(sys.stdin).get('attempt', 1)))" 2> /dev/null || echo 0)
  if [ "$reported" -ge "${attempt:-1}" ]; then
    echo "$id was already reported by another machine: that result stands, this one is not sent"
    git push -q "$origin" ":refs/runs/claim/$id" 2> /dev/null || true
    exit 0
  fi
fi
cp "$run/summary.json" "$work/done/"
push "$work/done" "refs/runs/done/$id"

# The sealed log: without the staged copy of the task, and without any single file over 40 MB.
(cd "$run" && find . -type f -size +40M -not -path './eval/tasks/*' > "$work/big.txt")
key=$(openssl rand -hex 32)
tar -C "$run" --exclude=./eval/tasks -X "$work/big.txt" -czf - . \
  | openssl enc -aes-256-ctr -pbkdf2 -pass "pass:$key" -out "$work/log/run.tar.gz.enc"
printf %s "$key" | openssl pkeyutl -encrypt -pubin -inkey ci/results.pub -pkeyopt rsa_padding_mode:oaep \
  -pkeyopt rsa_oaep_md:sha256 -out "$work/log/run.key.enc"
split -b 45M -d "$work/log/run.tar.gz.enc" "$work/log/run.tar.gz.enc." && rm "$work/log/run.tar.gz.enc"
echo "sealed log: $(du -sh "$work/log" | cut -f1)"
push "$work/log" "refs/runs/log/$id"

if [ "$(python3 ci/cell.py get "$cell" publish)" = "true" ] && [ -d "$run/eval/artifacts/$task" ]; then
  cp -r "$run/eval/artifacts/$task" "$work/art/$task"
  rm -f "$work/art/$task/trajectory.json"
  cp "$run/eval/artifacts/manifest.json" "$work/art/" 2> /dev/null || true
  push "$work/art" "refs/runs/art/$id"
fi

replies="${REPLIES:-/mnt/proxy/replies}"
if [ -n "${PROVIDER_KEY:-}" ] && [ -n "$(ls -A "$replies" 2> /dev/null)" ]; then
  mkdir "$work/more"
  bash ci/replies.sh seal "$replies" "$work/more/replies.enc" && push "$work/more" "refs/runs/more/$id"
fi

git push -q "$origin" ":refs/runs/claim/$id" 2> /dev/null || true
echo "sent $id"
