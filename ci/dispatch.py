# Copyright 2026 Walter Kibet
# SPDX-License-Identifier: Apache-2.0
"""Picks the next cells of plan/queue.json to run and claims them.

A cell is one practice job with one model and one set of harness switches. A cell is finished when
refs/runs/done/<id> exists, and taken while refs/runs/claim/<id> is younger than a job can last. A model may say how
many of its cells run at once (limit) and, where a provider gives so many tokens a day, how many of them start in one
day, UTC (per_day). A batch may go on from the runs of another (continues): each of its cells waits until that run is
back. Prints `cells=<json list>` and `count=<n>` for the workflow.
"""

import json
import pathlib
import subprocess
import sys
import time

CLAIM_SECONDS = 6.5 * 3600  # a job lasts six hours at most
SHORTEST_CLAIM = 4 * 3600  # no claim runs out sooner: tools, the model and a job's image come before its minutes
MAX_LOST = 2  # machines a cell may lose in a row without ever reporting back, before the plan stops starting it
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
                "ref": batch.get("ref", plan.get("ref", "")),  # the commit of this repository the cell runs
                "attempts": batch.get("attempts", plan.get("attempts", 2)),  # for a run that ends without a measurement
                "kit": plan["kit"],
                "llama": plan["llama"],
                # the run this one goes on from: its answers come first, word for word
                "continues": batch.get("continues", "").format(task=task, model=model, n=n),
                # finished work that only the reviewer looks at: a run's id, or "reference" for the organisers' own
                "look_at": batch.get("look_at", "").format(task=task, model=model, n=n),
            }


def main():
  plan = json.loads(pathlib.Path("plan/queue.json").read_text())
  git("fetch", "-q", "--prune", "origin", "+refs/runs/claim/*:refs/runs/claim/*", "+refs/runs/done/*:refs/runs/done/*",
      check=False)
  done = {}
  for ref in git("for-each-ref", "--format=%(refname)", "refs/runs/done").splitlines():
    try:
      done[ref.split("refs/runs/done/", 1)[1]] = json.loads(git("show", f"{ref}:summary.json"))
    except (subprocess.CalledProcessError, ValueError):
      done[ref.split("refs/runs/done/", 1)[1]] = {}
  git("hash-object", "-t", "tree", "-w", "/dev/null")  # the empty tree, for the claims
  now, taken = time.time(), set()
  # A claim holds a slot for as long as its cell can last. A machine that is lost never drops its claim, and should
  # not keep the slot for the rest of the six hours. A cell lasts well beyond its job's minutes: a judged job is
  # graded by the same slow model, up to three passes, and that has taken longer than the job itself. A claim that
  # runs out while its machine still works starts the cell a second time, so three times the minutes are allowed.
  minutes = {cell["id"]: cell["minutes"] for cell in cells(plan)}
  longest = max(minutes.values(), default=360)
  lost = {}  # cells whose claim outlived its job: the machine went away, and nothing came back
  for ref in git("for-each-ref", "--format=%(refname) %(committerdate:unix) %(contents:subject)",
                 "refs/runs/claim").splitlines():
    name, stamp, subject = (ref.split(" ", 2) + [""])[:3]
    cell_id = name.split("refs/runs/claim/", 1)[1]
    lifetime = min(CLAIM_SECONDS, max(SHORTEST_CLAIM, minutes.get(cell_id, longest) * 3 * 60))
    if now - int(stamp) < lifetime:
      taken.add(cell_id)
    else:
      tries = subject.rsplit(" try ", 1)[-1] if " try " in subject else "1"
      lost[cell_id] = int(tries) if tries.isdigit() else 1
  free = max(0, plan.get("slots", 16) - len(taken))
  picked, waiting, finished, given_up = [], 0, 0, []
  busy = {}  # cells running per model: a model behind a rate limit takes only a few at a time
  for name in taken:
    busy[name.split(".")[2]] = busy.get(name.split(".")[2], 0) + 1
  today = dict(busy)  # and those that drew on today's allowance: the running ones, and the ones that ended today
  for name, summary in done.items():
    if name not in taken and str(summary.get("date", "")).startswith(time.strftime("%Y-%m-%d", time.gmtime(now))):
      today[name.split(".")[2]] = today.get(name.split(".")[2], 0) + 1
  for cell in cells(plan):
    if cell["id"] in taken:
      continue
    before = done.get(cell["id"])
    if before is not None:
      # A cell that ended without a measurement (the machine or the evaluator failed) gets another try.
      if before.get("measured") is True or before.get("attempt", 1) >= cell["attempts"]:
        finished += 1
        continue
    if lost.get(cell["id"], 0) >= MAX_LOST:  # it takes the machine down every time: leave it
      given_up.append(cell["id"])
      continue
    cell["attempt"] = 1 if before is None else before.get("attempt", 1) + 1
    key = cell["id"].split(".")[2]
    if (
        len(picked) >= free
        or busy.get(key, 0) >= cell["model"].get("limit", 99)
        or today.get(key, 0) >= cell["model"].get("per_day", 99)
        or cell["continues"] and cell["continues"] not in done
    ):
      waiting += 1
      continue
    busy[key], today[key] = busy.get(key, 0) + 1, today.get(key, 0) + 1
    commit = git("-c", "user.name=runs", "-c", "user.email=runs@users.noreply.github.com",
                 "commit-tree", EMPTY_TREE, "-m", f"{cell['id']} try {lost.get(cell['id'], 0) + 1}")
    pushed = subprocess.run(["git", "push", "-q", "origin", f"+{commit}:refs/runs/claim/{cell['id']}"], check=False)
    if pushed.returncode == 0:
      picked.append(cell)
  print(f"{finished} finished, {len(taken)} running, {len(picked)} started now, {waiting} waiting", file=sys.stderr)
  for cell_id in given_up:
    print(f"  left out, its machine was lost {lost[cell_id]} times: {cell_id}", file=sys.stderr)
  for cell in picked:
    print(f"  start {cell['id']}" + (f" (try {cell['attempt']})" if cell["attempt"] > 1 else ""), file=sys.stderr)
  print("cells=" + json.dumps(picked))
  print(f"count={len(picked)}")


if __name__ == "__main__":
  main()
