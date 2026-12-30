#!/usr/bin/env bash
# Starts the gateway to a hosted open-weight model on port 8080 and asks the model a few short questions through it,
# so a bad key, an empty account or a call the provider does not take shows before a practice job is spent on it.
#   bash ci/hosted.sh <cell.json>
# Needs MODEL_API_KEY (what clients of the gateway present) and the provider's key in the variable the cell names.
set -euo pipefail
cell="$1"
name=$(python3 ci/cell.py get "$cell" model.key)
: "${!name:?the repository has no $name secret}" "${MODEL_API_KEY:?}"
mkdir -p /mnt/proxy
nohup python3 ci/gateway.py "$cell" 8080 /mnt/proxy/usage.json > /mnt/proxy/proxy.log 2>&1 &
echo $! > /mnt/proxy/proxy.pid
for _ in $(seq 1 30); do
  curl -fs -o /dev/null http://127.0.0.1:8080/health && break
  kill -0 "$(cat /mnt/proxy/proxy.pid)" 2> /dev/null || { echo "the gateway stopped:"; tail -5 /mnt/proxy/proxy.log | cut -c1-300; exit 1; }
  sleep 1
done
head -1 /mnt/proxy/proxy.log
python3 ci/ask.py "$(python3 ci/cell.py get "$cell" model.alias)" "$(python3 ci/cell.py get "$cell" model.env.SEES)"
