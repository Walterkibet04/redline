#!/usr/bin/env bash
# Fetches finished work for a run that only looks at it (ci/second_look.py): its files and its final message.
#   bash ci/earlier.sh <run id> <task> <folder>      what that run delivered, from refs/runs/art/<run id>
#   bash ci/earlier.sh reference <task> <folder>     the organisers' own run, from their submission template
set -euo pipefail
work=$(mktemp -d)
git -C "$work" init -q
if [ "$1" = reference ]; then
  git -C "$work" fetch -q --depth 1 https://github.com/physical-engineerings-last-exam/submission-template \
    22c26a93a9e4974b16e4351faab0e860ff9fb24f
  from="artifacts/$2"
else
  git -C "$work" fetch -q --depth 1 "${RUNS_REMOTE:-https://github.com/${GITHUB_REPOSITORY:-}}" "refs/runs/art/$1"
  from="$2"
fi
git -C "$work" checkout -q FETCH_HEAD -- "$from"
mkdir -p "$3"
cp -r "$work/$from/files" "$work/$from/final_message.md" "$3/"
echo "  $(find "$3/files" -type f | wc -l) files, $(du -sh "$3" | cut -f1)"
