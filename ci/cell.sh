#!/usr/bin/env bash
# Runs one cell of the test plan on this machine: one practice job, one open-weight model (run here, or a hosted
# one behind a gateway), one set of switches. Everything the run writes goes to /mnt/run, which ci/send.sh seals before it leaves the machine.
#
# This log is public and the practice jobs are not, so nothing a job contains may be printed here: the run's
# own output goes to files, and only times, sizes and scores are echoed.
#   bash ci/cell.sh <cell.json>
set -euo pipefail
cell="$1"
get() { python3 ci/cell.py get "$cell" "$1"; }
step() { echo "[$(date -u +%H:%M:%S)] $*"; }
run=/mnt/run
sudo chown "$USER" /mnt && mkdir -p "$run" /mnt/kit /mnt/ple
date -u +%s > "$run/started"
task=$(get task); minutes=$(get minutes)

step "room: more swap, and Docker's files on the big disk"
sudo fallocate -l 12G /mnt/swap2 && sudo chmod 600 /mnt/swap2 && sudo mkswap -q /mnt/swap2 \
  && sudo swapon /mnt/swap2 || true
# The image layers of a job are unpacked on the system disk whatever Docker's own folder is, and the jobs with
# application servers bring large images: clear the toolchains this machine ships with and a job never uses.
sudo rm -rf /usr/share/dotnet /usr/local/lib/android /opt/ghc /usr/local/.ghcup /opt/hostedtoolcache/CodeQL \
  /usr/share/swift 2> /dev/null || true
df -h / | awk 'NR==2 {print "  / free: " $4}'
sudo systemctl stop docker docker.socket
sudo mkdir -p /mnt/docker /etc/docker
[ -s /etc/docker/daemon.json ] || echo '{}' | sudo tee /etc/docker/daemon.json > /dev/null
sudo cp /etc/docker/daemon.json /etc/docker/daemon.json.before
jq '. + {"data-root": "/mnt/docker"}' /etc/docker/daemon.json.before | sudo tee /etc/docker/daemon.json > /dev/null
if ! sudo systemctl start docker; then
  echo "  Docker did not start on the big disk; back to where it was"
  sudo cp /etc/docker/daemon.json.before /etc/docker/daemon.json && sudo systemctl start docker
fi
docker info --format '  Docker {{.ServerVersion}}, {{.NCPU}} CPUs, {{.MemTotal}} bytes, files in {{.DockerRootDir}}'
free -m | awk 'NR>1 {print "  " $1, $2 " MB"}'; df -h /mnt | awk 'NR==2 {print "  /mnt free: " $4}'

# When memory runs short, the job should be the one to fail, not the machine's own agent: a lost machine sends
# nothing back and keeps its slot until the claim runs out.
for pid in $(pgrep -f 'Runner\.(Listener|Worker)' || true); do
  echo -900 | sudo tee "/proc/$pid/oom_score_adj" > /dev/null 2>&1 || true
done

step "tools: uv, Harbor, the competition kit"
curl -LsSf https://astral.sh/uv/install.sh 2> /dev/null | sh > /dev/null 2>&1
export PATH="$HOME/.local/bin:$PATH"
uv tool install -q harbor==0.20.0 --with websockets
git init -q /mnt/kit
git -C /mnt/kit fetch -q --depth 1 https://github.com/google-research/ple "$(get kit)"
git -C /mnt/kit checkout -q FETCH_HEAD

MODEL_API_KEY=$(openssl rand -hex 24); export MODEL_API_KEY
if [ "$(get model.kind)" = express ]; then
  step "model: $(get model.alias), through Vertex AI in express mode"
  bash ci/express.sh "$(get model.alias)"
  model_log=/mnt/proxy/proxy.log; answered='POST /v1/chat/completions'
elif [ "$(get model.kind)" = hosted ]; then
  step "model: $(get model.slug), hosted, through a gateway on this machine"
  REASONING_EFFORT=$(get model.env.REASONING_EFFORT) bash ci/hosted.sh "$cell"
  model_log=/mnt/proxy/proxy.log; answered='POST /v1/chat/completions'
else
  step "model: $(get model.alias) ($(get model.file)), on this machine"
  MODEL_ALIAS=$(get model.alias) LLAMA_ARGS=$(get model.args) \
    bash ci/llama.sh "$(get model.repo)" "$(get model.file)" "$(get model.ctx)" "$(get model.mmproj)"
  model_log=/mnt/llama/server.log; answered='prompt eval time'
fi
unset VERTEX_API_KEY PROVIDER_KEY
cp /dev/null "$run/model.log"

step "task: $task"
uvx -q --from huggingface_hub hf download google/physical-engineerings-last-exam --repo-type dataset \
  --include "tasks/$task/*" --local-dir /mnt/ple > "$run/download.log" 2>&1
[ -f "/mnt/ple/tasks/$task/task.toml" ] || { echo "the task did not download"; exit 1; }
echo "  $(du -sh "/mnt/ple/tasks/$task" | cut -f1)"

look_at=$(get look_at)
if [ -n "$look_at" ]; then
  step "finished work to look at: $look_at"
  bash ci/earlier.sh "$look_at" "$task" earlier
fi

step "entry: this commit with the cell's settings"
uv run -q --with pyyaml python ci/cell.py entry "$cell" submission.yaml
printf 'MODEL_API_KEY=%s\n' "$MODEL_API_KEY" > /mnt/kit/local.env

step "run: up to $minutes minutes for the agent, then grading"
(
  while sleep 300; do
    echo "[$(date -u +%H:%M:%S)]   $(free -m | awk 'NR==2 {print $7}') MB free," \
      "$(grep -c "$answered" "$model_log" || true) model calls answered," \
      "$(docker ps -q 2> /dev/null | wc -l) containers up"
  done
) &
beat=$!
code=0
(cd /mnt/kit && env -u HF_TOKEN -u GH_TOKEN -u GITHUB_TOKEN uv run -q python eval/run.py "$GITHUB_WORKSPACE" \
  --env-file /mnt/kit/local.env --model-base-url http://localhost:8080/v1 --tasks "$task" \
  --tasks-dir /mnt/ple/tasks --out "$run/eval" --trials 1 --attempts 1) > "$run/eval.log" 2>&1 || code=$?
kill "$beat" 2> /dev/null || true
pkill -f "sleep 300" 2> /dev/null || true
cp "$model_log" "$run/model.log"
[ -f /mnt/proxy/usage.json ] && cp /mnt/proxy/usage.json "$run/usage.json"
grep -c "$answered" "$model_log" > "$run/model-calls" || true
echo "$code" > "$run/exit-code"
step "the evaluation ended with code $code"
python3 ci/cell.py summary "$cell" "$run"
