#!/usr/bin/env bash
# Starts a LiteLLM proxy on port 8080 in front of Vertex AI in express mode, and asks the model one short
# question so a bad key or an exhausted quota shows before a practice job is spent on it.
#   bash ci/express.sh <model name> [<model name> ...]
# Needs VERTEX_API_KEY (the express-mode key) and MODEL_API_KEY (what clients of the proxy present).
set -euo pipefail
: "${VERTEX_API_KEY:?the repository has no VERTEX_API_KEY secret}" "${MODEL_API_KEY:?}"
mkdir -p /mnt/proxy
nohup uv run -q --no-project --python 3.11 --with 'litellm[proxy]==1.90.0' litellm --config ci/express.yaml \
  --host 0.0.0.0 --port 8080 > /mnt/proxy/proxy.log 2>&1 &
echo $! > /mnt/proxy/proxy.pid
for _ in $(seq 1 90); do
  curl -fs -o /dev/null http://127.0.0.1:8080/health/liveliness && break
  kill -0 "$(cat /mnt/proxy/proxy.pid)" 2> /dev/null || { echo "the proxy stopped:"; tail -5 /mnt/proxy/proxy.log | cut -c1-300; exit 1; }
  sleep 2
done
fail=0
for name in "$@"; do
  code=$(curl -s -o /mnt/proxy/first.json -w '%{http_code}' http://127.0.0.1:8080/v1/chat/completions \
    -H "Authorization: Bearer $MODEL_API_KEY" -H 'Content-Type: application/json' \
    -d "{\"model\": \"$name\", \"max_tokens\": 300, \"messages\": [{\"role\": \"user\", \"content\": \"Reply with the one word: ready\"}]}")
  python3 - "$code" "$name" <<'PY' || fail=1
import json, sys
code, name = sys.argv[1:3]
try:
  data = json.load(open("/mnt/proxy/first.json"))
except ValueError:
  data = {}
if code == "200":
  usage = data.get("usage", {})
  print(f"{name} answers: {data['choices'][0]['message'].get('content')!r}"
        f" ({usage.get('prompt_tokens')} tokens in, {usage.get('completion_tokens')} out)")
else:
  print(f"{name} does not answer: HTTP {code}: {str((data.get('error') or {}).get('message'))[:400]}")
  sys.exit(1)
PY
done
exit $fail
