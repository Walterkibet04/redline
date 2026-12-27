#!/usr/bin/env bash
# Starts a llama.cpp server for one open-weight model on this machine (CPU only).
#   bash ci/llama.sh <hf-repo> <file.gguf> <context-tokens> [mmproj.gguf]
# Needs MODEL_API_KEY in the environment. Listens on 0.0.0.0:8080 and answers to the name in MODEL_ALIAS.
# LLAMA_REF pins the llama.cpp commit; /mnt/llama/bin may come from a cache of an earlier build.
set -euo pipefail
repo="$1"; file="$2"; ctx="${3:-32768}"; mmproj="${4:-}"
dir=/mnt/llama
sudo mkdir -p "$dir" && sudo chown "$USER" "$dir"

if [ ! -x "$dir/bin/llama-server" ]; then
  echo "llama.cpp: building ${LLAMA_REF:-the newest commit}"
  rm -rf "$dir/src" "$dir/build"
  git init -q "$dir/src"
  git -C "$dir/src" fetch -q --depth 1 https://github.com/ggml-org/llama.cpp "${LLAMA_REF:-HEAD}"
  git -C "$dir/src" checkout -q FETCH_HEAD
  cmake -S "$dir/src" -B "$dir/build" -DCMAKE_BUILD_TYPE=Release -DLLAMA_CURL=OFF -DBUILD_SHARED_LIBS=OFF \
    > "$dir/build.log" 2>&1
  cmake --build "$dir/build" --target llama-server -j "$(nproc)" >> "$dir/build.log" 2>&1 \
    || { tail -30 "$dir/build.log"; exit 1; }
  mkdir -p "$dir/bin" && cp "$dir/build/bin/llama-server" "$dir/bin/"
  git -C "$dir/src" rev-parse HEAD > "$dir/bin/commit"
  rm -rf "$dir/build"
fi
echo "llama.cpp commit $(cat "$dir/bin/commit" 2> /dev/null || echo unknown)"

fetch() {  # <file in the model repository>
  local to="$dir/$(basename "$1")"
  if [ ! -s "$to" ]; then
    curl -fsSL --retry 5 --retry-delay 5 -C - -o "$to" "https://huggingface.co/$repo/resolve/main/$1"
  fi
  echo "$1: $(du -h "$to" | cut -f1)"
}
fetch "$file"
args=(-m "$dir/$(basename "$file")")
if [ -n "$mmproj" ]; then
  fetch "$mmproj"
  args+=(--mmproj "$dir/$(basename "$mmproj")")
fi

# Two slots that share one context, so a second conversation (the review) does not throw away the first one's cache.
nohup "$dir/bin/llama-server" "${args[@]}" -c "$ctx" -t "$(nproc)" -tb "$(nproc)" -np 2 --kv-unified --jinja \
  --alias "${MODEL_ALIAS:-local}" --host 0.0.0.0 --port 8080 --api-key "$MODEL_API_KEY" --no-webui \
  ${LLAMA_ARGS:-} > "$dir/server.log" 2>&1 &
echo $! > "$dir/server.pid"
for _ in $(seq 1 240); do
  if curl -fs -o /dev/null http://127.0.0.1:8080/health; then echo "llama.cpp is up"; exit 0; fi
  if ! kill -0 "$(cat "$dir/server.pid")" 2> /dev/null; then echo "llama.cpp stopped:"; tail -30 "$dir/server.log"; exit 1; fi
  sleep 5
done
echo "llama.cpp did not come up in 20 minutes:"; tail -30 "$dir/server.log"; exit 1
