# Copyright 2026 Walter Kibet
# SPDX-License-Identifier: Apache-2.0
"""Picks the next cells of plan/queue.json to run and claims them.

A cell is one practice job with one model and one set of harness switches. A cell is finished when
refs/runs/done/<id> exists, and taken while refs/runs/claim/<id> is younger than a job can last. Prints
`cells=<json list>` and `count=<n>` for the workflow.
"""

import json
import pathlib
import subprocess
import sys
import time

CLAIM_SECONDS = 6.5 * 3600  # a job lasts six hours at most
EMPTY_TREE = "4b825dc642cb6eb9a060e54bf8d69288fbee4904"


def git(*args, check=True):
  return subprocess.run(["git", *args], capture_output=True, text=True, check=check).stdout.strip()


def cells(plan):
  for batch in plan["batches"]:
    for n in range(1, batch.get("runs", 1) + 1):
      for task in batch["tasks"]:
        for model in batch["models"]:
          for config in batch["configs"]:
            yield {
                "id": f"{batch['name']}.{task}.{model}.{config}.{n}",
                "task": task,
                "model": plan["models"][model],
                "config": config,
                "env": {**plan["configs"][config], **batch.get("env", {})},
                "minutes": batch.get("minutes", plan["minutes"]),
                "publish": bool(batch.get("publish", False)),
                "kit": plan["kit"],
                "llama": plan["llama"],
            }


def main():
  plan = json.loads(pathlib.Path("plan/queue.json").read_text())
  git("fetch", "-q", "--prune", "origin", "+refs/runs/claim/*:refs/runs/claim/*", check=False)
  done = {line.split("refs/runs/done/", 1)[1] for line in git("ls-remote", "origin", "refs/runs/done/*").splitlines()}
  git("hash-object", "-t", "tree", "-w", "/dev/null")  # the empty tree, for the claims
  now, taken = time.time(), set()
  for ref in git("for-each-ref", "--format=%(refname) %(committerdate:unix)", "refs/runs/claim").splitlines():
    name, stamp = ref.rsplit(" ", 1)
    if now - int(stamp) < CLAIM_SECONDS:
      taken.add(name.split("refs/runs/claim/", 1)[1])
  free = max(0, plan.get("slots", 16) - len(taken - done))
  picked = []
  for cell in cells(plan):
    if len(picked) >= free:
      break
    if cell["id"] in done or cell["id"] in taken:
      continue
    commit = git("-c", "user.name=runs", "-c", "user.email=runs@users.noreply.github.com",
                 "commit-tree", EMPTY_TREE, "-m", cell["id"])
    pushed = subprocess.run(["git", "push", "-q", "origin", f"+{commit}:refs/runs/claim/{cell['id']}"], check=False)
    if pushed.returncode == 0:
      picked.append(cell)
  left = sum(1 for c in cells(plan) if c["id"] not in done) - len(picked) - len(taken - done)
  print(f"{len(done)} done, {len(taken - done)} running, {len(picked)} started now, {max(left, 0)} waiting",
        file=sys.stderr)
  for cell in picked:
    print("  start " + cell["id"], file=sys.stderr)
  print("cells=" + json.dumps(picked))
  print(f"count={len(picked)}")


if __name__ == "__main__":
  main()
