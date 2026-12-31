#!/usr/bin/env bash
# The model's answers of a practice run, kept for a run that goes on from it the next day. They quote the job, so they
# leave the machine sealed, with a key made from the provider's own key: only runs of this repository can open them.
#   bash ci/replies.sh seal <folder> <file>       PROVIDER_KEY has to be set for both
#   bash ci/replies.sh open <run id> <folder>     from refs/runs/more/<run id>
set -euo pipefail
SEAL=$(printf 'redline replies %s' "${PROVIDER_KEY:?}" | sha256sum | cut -c1-64); export SEAL
how=(-aes-256-ctr -pbkdf2 -iter 200000 -pass env:SEAL)
case "$1" in
  seal)
    tar -C "$2" -czf - . | openssl enc "${how[@]}" -out "$3"
    ;;
  open)
    origin="${RUNS_REMOTE:-https://github.com/${GITHUB_REPOSITORY:-}}"
    work=$(mktemp -d)
    git -C "$work" init -q
    git -C "$work" fetch -q --depth 1 "$origin" "refs/runs/more/$2"
    mkdir -p "$3"
    git -C "$work" show FETCH_HEAD:replies.enc | openssl enc -d "${how[@]}" | tar -C "$3" -xzf -
    echo "$(find "$3" -type f | wc -l) answers of $2"
    ;;
esac
