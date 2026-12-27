#!/usr/bin/env bash
# Starts a llama.cpp server for one open-weight model on this machine (CPU only).
#   ci/llama.sh <hf-repo> <file.gguf> <context-tokens>
# Needs MODEL_API_KEY in the environment. Listens on 0.0.0.0:8080.
set -euo pipefail
repo="$1"; file="$2"; ctx="${3:-32768}"
dir=/mnt/llama
sudo mkdir -p "$dir" && sudo chown "$USER" "$dir"

if [ ! -x "$dir/bin/llama-server" ]; then
  asset=$(curl -fsSL -H "Authorization: Bearer ${GH_TOKEN:-}" \
      https://api.github.com/repos/ggml-org/llama.cpp/releases/latest \
    | python3 -c "
import json, sys
names = [a['browser_download_url'] for a in json.load(sys.stdin)['assets']]
pick = [u for u in names if 'ubuntu-x64' in u and not any(w in u for w in ('vulkan', 'cuda', 'rocm', 'sycl', 'openvino'))]
print(pick[0] if pick else '')")
  if [ -n "$asset" ]; then
    echo "llama.cpp: $asset"
    curl -fsSL -o "$dir/llama.pkg" "$asset"
    mkdir -p "$dir/unpacked"
    case "$asset" in
      *.zip) unzip -q "$dir/llama.pkg" -d "$dir/unpacked" ;;
      *) tar -xf "$dir/llama.pkg" -C "$dir/unpacked" ;;
    esac
    server=$(find "$dir/unpacked" -name llama-server -type f | head -1)
    mkdir -p "$dir/bin" && cp -a "$(dirname "$server")"/. "$dir/bin/"
  else
    echo "llama.cpp: no ready-made build found, building it"
    git clone -q --depth 1 https://github.com/ggml-org/llama.cpp "$dir/src"
    cmake -S "$dir/src" -B "$dir/build" -DCMAKE_BUILD_TYPE=Release -DLLAMA_CURL=OFF -DBUILD_SHARED_LIBS=OFF > /dev/null
    cmake --build "$dir/build" --target llama-server -j "$(nproc)" > /dev/null
    mkdir -p "$dir/bin" && cp "$dir/build/bin/llama-server" "$dir/bin/"
  fi
  chmod +x "$dir/bin/llama-server"
fi

model="$dir/$(basename "$file")"
if [ ! -s "$model" ]; then
  echo "model: $repo/$file"
  curl -fL --retry 5 --retry-delay 5 -C - -o "$model" "https://huggingface.co/$repo/resolve/main/$file"
fi
ls -l "$model"

export LD_LIBRARY_PATH="$dir/bin:${LD_LIBRARY_PATH:-}"
nohup "$dir/bin/llama-server" -m "$model" -c "$ctx" -t "$(nproc)" -tb "$(nproc)" -np 1 --jinja \
  --host 0.0.0.0 --port 8080 --api-key "$MODEL_API_KEY" --no-webui ${LLAMA_ARGS:-} > "$dir/server.log" 2>&1 &
echo $! > "$dir/server.pid"
for _ in $(seq 1 240); do
  if curl -fs -o /dev/null http://127.0.0.1:8080/health; then echo "llama.cpp is up"; exit 0; fi
  if ! kill -0 "$(cat "$dir/server.pid")" 2> /dev/null; then echo "llama.cpp stopped:"; tail -30 "$dir/server.log"; exit 1; fi
  sleep 5
done
echo "llama.cpp did not come up in 20 minutes:"; tail -30 "$dir/server.log"; exit 1
