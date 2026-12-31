#!/usr/bin/env bash
# Starts the gateway to a hosted open-weight model on port 8080 and asks the model a few short questions through it,
# so a bad key, an empty account or a call the provider does not take shows before a practice job is spent on it.
#   bash ci/hosted.sh <cell.json>
# Needs MODEL_API_KEY (what clients of the gateway present) and, for a model that names one, the provider's own key
# in PROVIDER_KEY.
set -euo pipefail
cell="$1"
: "${MODEL_API_KEY:?}"
name=$(python3 ci/cell.py get "$cell" model.key)
[ -z "$name" ] || : "${PROVIDER_KEY:?the repository has no $name secret}"
mkdir -p /mnt/proxy
python3 ci/limits.py "$cell" | head -1 | cut -c1-200 || true  # how much of the day's allowance is left, where it is told
export REPLIES=/mnt/proxy/replies; mkdir -p "$REPLIES"
earlier=$(python3 ci/cell.py get "$cell" continues)
if [ -n "$earlier" ]; then  # this run goes on where an earlier one stopped
  bash ci/replies.sh open "$earlier" /mnt/proxy/earlier
  export REPLAY=/mnt/proxy/earlier
fi
nohup python3 ci/gateway.py "$cell" 8080 /mnt/proxy/usage.json > /mnt/proxy/proxy.log 2>&1 &
echo $! > /mnt/proxy/proxy.pid
for _ in $(seq 1 30); do
  curl -fs -o /dev/null http://127.0.0.1:8080/health && break
  kill -0 "$(cat /mnt/proxy/proxy.pid)" 2> /dev/null || { echo "the gateway stopped:"; tail -5 /mnt/proxy/proxy.log | cut -c1-300; exit 1; }
  sleep 1
done
head -1 /mnt/proxy/proxy.log
python3 ci/ask.py "$(python3 ci/cell.py get "$cell" model.alias)" "$(python3 ci/cell.py get "$cell" model.env.SEES)"
