#!/usr/bin/env bash
# Tries the entry on one of Google's own models, through the organisers' model proxy with their settings, on the free
# plan of the Gemini API. That plan takes twenty calls a day per model and may learn from what it is sent, so nothing
# of the competition's jobs is used here. Four things can be tried:
#   job     a small design job of my own (tests/own_job.py), run by the entry's server and a stand-in evaluator
#   memo    a small job of my own where a decision has to be taken and written down (tests/own_memo.py)
#   look    the reviewer alone, on the design job finished with ten mistakes in it (ci/second_look.py)
#   check   the competition kit's own check of the unchanged entry, with this model answering for the entry's
#
#   PROVIDER_KEY=<Gemini API key> bash ci/google.sh job|memo|look|check <model> [calls] [minutes] ["SWITCH=value ..."]
# AGENT=<commit> takes the agent as it was at that commit and everything around it as it is now.
# Writes to /mnt/run what ci/send.sh sends back, and /mnt/cell.json for it.
set -euo pipefail
what=$1 model=$2 calls=${3:-18} minutes=${4:-45} switches=${5:-}
: "${PROVIDER_KEY:?the repository has no GEMINI_API_KEY secret}"
here=${GITHUB_WORKSPACE:-$PWD}
agent=${AGENT:-}
own=own_job.py; [ "$what" = memo ] && own=own_memo.py
export PATH="$HOME/.local/bin:$PATH"
step() { echo "[$(date -u +%H:%M:%S)] $*"; }
folders="/mnt/run /mnt/proxy /mnt/job /opt/harness /opt/job /opt/python"
# shellcheck disable=SC2086
sudo mkdir -p $folders && sudo chown "$USER" /mnt $folders
date -u +%s > /mnt/run/started
if [ -n "$agent" ]; then
  step "the agent as it was at $agent"
  git fetch -q --depth 1 origin "$agent"
  git checkout -q FETCH_HEAD -- harness.py brief.py survey.py ledger.py look.py base.py
fi
command -v uv > /dev/null || curl -LsSf https://astral.sh/uv/install.sh 2> /dev/null | sh > /dev/null 2>&1

step "the competition kit"
kit=/mnt/kit
if [ ! -d $kit/kit ]; then
  git init -q $kit
  git -C $kit fetch -q --depth 1 https://github.com/google-research/ple "$(jq -r .kit plan/queue.json)"
  git -C $kit checkout -q FETCH_HEAD
fi

step "the organisers' model proxy, asked for $model"
proxy_key=$(openssl rand -hex 24)
MODEL_API_KEY=$(openssl rand -hex 24); export MODEL_API_KEY
cp $kit/kit/model_proxy/*.py /mnt/proxy/
uv run -q --no-project --with pyyaml python - "$model" $kit/kit/model_proxy/config.yaml /mnt/proxy/config.yaml <<'PY'
import sys
import yaml
model, theirs, ours = sys.argv[1:]
config = yaml.safe_load(open(theirs))
entry = next(m for m in config["model_list"] if m["model_name"] == model)
entry["litellm_params"] = {"model": "gemini/" + model, "api_key": "os.environ/GEMINI_API_KEY"}  # not Vertex AI
config["model_list"] = [entry]
config["litellm_settings"]["num_retries"] = 0  # every try counts against the day's twenty
yaml.safe_dump(config, open(ours, "w"), sort_keys=False)
PY
(cd /mnt/proxy && GEMINI_API_KEY=$PROVIDER_KEY MODEL_PROXY_KEY=$proxy_key nohup uv run -q --no-project --python 3.11 \
  --with 'litellm[proxy,google]==1.90.0' litellm --config config.yaml --host 127.0.0.1 --port 4000 \
  > /mnt/proxy/litellm.log 2>&1) &
for _ in $(seq 1 120); do
  curl -fs -o /dev/null http://127.0.0.1:4000/health/liveliness && break
  sleep 2
done
if ! curl -fs -o /dev/null http://127.0.0.1:4000/health/liveliness; then
  echo "the proxy did not start:"; tail -5 /mnt/proxy/litellm.log | cut -c1-300; exit 1
fi

alias=$model; [ "$what" = check ] && alias=$(sed -n 's/^model_api: google-cloud\///p' submission.yaml)
jq -n --arg id "own.$what.$model.${GITHUB_RUN_NUMBER:-0}" --arg what "$what" --arg alias "$alias" \
  --arg slug "$model" --arg switches "$switches" --argjson calls "$calls" --argjson minutes "$minutes" \
  '{id: $id, task: "own-\($what)",
  minutes: $minutes, switches: $switches, model: {kind: "google", alias: $alias, slug: $slug, key: "GEMINI_API_KEY",
  url: "http://127.0.0.1:4000/v1", rpm: 4, tpm: 240000, calls: $calls}}' > /mnt/cell.json
mkdir -p /mnt/run/calls
KEEP=/mnt/run/calls PROVIDER_KEY=$proxy_key nohup python3 ci/gateway.py /mnt/cell.json 8080 /mnt/run/usage.json \
  > /mnt/run/gateway.log 2>&1 &
for _ in $(seq 1 30); do curl -fs -o /dev/null http://127.0.0.1:8080/health && break; sleep 1; done

if [ "$what" = check ]; then
  step "the kit's check of the entry; $model answers under the name $alias"
  printf 'MODEL_PROXY_URL=http://localhost:8080\nMODEL_PROXY_KEY=%s\n' "$MODEL_API_KEY" > /mnt/kit.env
  code=0
  (cd $kit && env -u PROVIDER_KEY -u GH_TOKEN uv run -q python -m kit check "$here" --env-file /mnt/kit.env) \
    > /mnt/run/check.log 2>&1 || code=$?
  cat /mnt/run/check.log
  result="check ended with code $code"
else
  step "the entry's server, installed the way submission.yaml says"
  export UV_PYTHON_INSTALL_DIR=/opt/python UV_PYTHON_PREFERENCE=only-managed  # where every user can run it
  uv venv -q --python 3.12 /opt/harness/venv
  uv pip install -q --python /opt/harness/venv/bin/python -r requirements.txt
  uv venv -q --python 3.12 /opt/job/venv
  uv pip install -q --python /opt/job/venv/bin/python reportlab matplotlib numpy pandas pypdf pypdfium2 python-docx \
    openpyxl
  command -v pdftotext > /dev/null || sudo apt-get install -qq -y poppler-utils > /dev/null 2>&1 || true
  cp tests/fake_evaluator.py tests/own_job.py tests/own_memo.py /opt/job/
  /opt/job/venv/bin/python "tests/$own" make /mnt/job > /mnt/brief.md
  program=serve.py
  if [ "$what" = look ]; then
    /opt/job/venv/bin/python tests/own_job.py spoil /mnt/job "$here/earlier"
    program=ci/second_look.py
  fi
  # shellcheck disable=SC2086
  env -i HOME="$HOME" PATH=/usr/bin:/bin PORT=8765 MODEL_NAME="$model" MODEL_API="google-cloud/$model" \
    MODEL_BASE_URL=http://127.0.0.1:8080/v1 MODEL_API_KEY="$MODEL_API_KEY" OPENAI_BASE_URL=http://127.0.0.1:8080/v1 \
    OPENAI_API_KEY="$MODEL_API_KEY" COMPACT_AT_TOKENS=150000 MAX_MINUTES="$minutes" $switches \
    nohup /opt/harness/venv/bin/python $program > /mnt/run/serve.log 2>&1 &
  for _ in $(seq 1 60); do (exec 3<> /dev/tcp/127.0.0.1/8765) 2> /dev/null && break; sleep 0.5; done

  step "the job: up to $calls calls and $minutes minutes"
  # What the model runs, it runs as a user of its own, who cannot read this machine's keys.
  id worker > /dev/null 2>&1 || sudo useradd -m worker
  sudo chown -R worker /mnt/job && chmod -R a+rX /opt/job /opt/harness /opt/python
  sudo -u worker /opt/harness/venv/bin/python -c 'import websockets'  # stops here, before a call is spent on it
  sudo -u worker /opt/job/venv/bin/python -c 'import docx, reportlab'
  code=0
  timeout $((minutes * 60 + 600)) sudo -u worker env -i HOME=/home/worker LANG=C.UTF-8 \
    PATH=/opt/job/venv/bin:/usr/bin:/bin /opt/harness/venv/bin/python /opt/job/fake_evaluator.py \
    ws://127.0.0.1:8765 /mnt/job "$(cat /mnt/brief.md)" $((minutes * 60)) > /mnt/run/evaluator.log 2>&1 || code=$?
  sudo cp -r /mnt/job /mnt/run/job && sudo chown -R "$USER" /mnt/run/job
  cat /mnt/run/evaluator.log
  step "what was handed in (the run ended with code $code)"
  find /mnt/run/job -type f -printf '%P %s bytes\n'
  if [ "$what" = look ]; then
    /opt/job/venv/bin/python tests/own_job.py found /mnt/run/evaluator.log | tee /mnt/run/grade.txt
    result=$(grep ' marks name ' /mnt/run/grade.txt | paste -sd ';')
  else
    /opt/job/venv/bin/python "tests/$own" grade /mnt/run/job | tee /mnt/run/grade.txt
    result=$(tail -1 /mnt/run/grade.txt)
  fi
fi
sed "s/$PROVIDER_KEY/<key>/g" /mnt/proxy/litellm.log | grep -v '^$' | tail -400 > /mnt/run/litellm.log
cat /mnt/run/gateway.log
jq --arg result "$result" --argjson began "$(cat /mnt/run/started)" --slurpfile used /mnt/run/usage.json \
  --arg commit "$(git rev-parse HEAD)" --arg agent "$agent" '{id, task, model: .model.slug, switches, agent: $agent,
  result: $result, used: $used[0],
  wall_minutes: ((now - $began) / 6 | round / 10), commit: $commit, attempt: 1}' /mnt/cell.json | tee /mnt/run/summary.json
