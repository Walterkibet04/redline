# Copyright 2026 Walter Kibet
# SPDX-License-Identifier: Apache-2.0
"""Helpers for ci/cell.sh: reading a cell of the test plan, writing its entry, and summing up its run.

  cell.py get <cell.json> <field.path>          one value of the cell
  cell.py entry <cell.json> <submission.yaml>   rewrite the entry so it calls the cell's local model
  cell.py summary <cell.json> <run dir>         numbers only, safe to publish: summary.json, and a line here
"""

import json
import os
import pathlib
import subprocess
import sys
import time


def load(path):
  return json.loads(pathlib.Path(path).read_text())


def get(cell, field):
  value = cell
  for key in field.split("."):
    value = value.get(key, "") if isinstance(value, dict) else ""
  return value if isinstance(value, str) else json.dumps(value)


def entry(cell, path):
  """Points the entry at the cell's local model and sets its switches. Local runs only: never committed."""
  import yaml  # pylint: disable=g-import-not-at-top

  spec = yaml.safe_load(pathlib.Path(path).read_text())
  spec["model_api"] = "openai-compatible/" + cell["model"]["alias"]
  spec["model_base_url"] = "https://llm.example.org/v1"  # a placeholder: --model-base-url gives the real one
  env = {**(spec.get("env") or {}), **cell["model"].get("env", {}), **cell.get("env", {})}
  env["MAX_MINUTES"] = str(cell["minutes"])
  if str(env.get("MAX_CALLS", "")).startswith("+"):  # so many more than the earlier run's answers this one starts from
    env["MAX_CALLS"] = int(env["MAX_CALLS"]) + sum(p.is_file() for p in pathlib.Path("/mnt/proxy/earlier").glob("*"))
  spec["env"] = {k: str(v) for k, v in env.items()}
  if cell.get("look_at"):  # no engineer in this run: only the reviewer, on work that is already finished
    spec["serve"] = spec["serve"].replace("{src}/serve.py", "{src}/ci/second_look.py")
  pathlib.Path(path).write_text(yaml.safe_dump(spec, sort_keys=False, width=1000))


def out(cmd, cwd=None):
  try:
    return subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, check=False).stdout.strip()
  except OSError:
    return ""


def summary(cell, run):
  """Sums the run up in numbers and names that hold nothing of the task itself."""
  run = pathlib.Path(run)
  row = {}
  try:
    results = load(run / "eval" / "results.json")
    row = next((t for t in results.get("tasks", []) if t.get("id") == cell["task"]), {})
  except (OSError, ValueError):
    results = {}
  started = int((run / "started").read_text()) if (run / "started").exists() else None
  calls = int((run / "model-calls").read_text().strip() or 0) if (run / "model-calls").exists() else None
  used = load(run / "usage.json") if (run / "usage.json").exists() else None  # a hosted model: what the gateway counted
  meta = next(pathlib.Path("/mnt/ple/.cache").rglob("task.toml.metadata"), None) if os.path.isdir("/mnt/ple") else None
  summed = {
      "id": cell["id"],
      "attempt": cell.get("attempt", 1),
      "task": cell["task"],
      "model": cell["model"]["alias"],
      "model_file": cell["model"].get("file"),
      "model_kind": cell["model"].get("kind", "local"),
      "config": cell.get("config"),
      "env": {**cell["model"].get("env", {}), **cell.get("env", {})},
      "agent_minutes": cell["minutes"],
      "exit_code": int((run / "exit-code").read_text()) if (run / "exit-code").exists() else None,
      # numbers and fixed words only: the status text can quote the grader, so it stays in the sealed log
      "score": row.get("score"),
      "reward": row.get("reward"),
      "measured": row.get("measured"),
      "kind": row.get("kind"),
      "seconds": row.get("seconds"),
      "tokens": row.get("tokens"),
      "judge_model": results.get("judge_model"),
      "model_calls": calls,
      "used": used,
      "wall_minutes": round((time.time() - started) / 60, 1) if started else None,
      "commit": out(["git", "rev-parse", "HEAD"]),
      "kit": out(["git", "rev-parse", "HEAD"], "/mnt/kit"),
      "llama_cpp": out(["cat", "/mnt/llama/bin/commit"]),
      "dataset": meta.read_text().split("\n")[0] if meta else None,
      "cpu": out(["bash", "-c", "grep -m1 'model name' /proc/cpuinfo | cut -d: -f2"]),
      "date": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
  }
  (run / "summary.json").write_text(json.dumps(summed, indent=1))
  print(
      f"{summed['id']}: score {summed['score']}, {summed['kind']}, {summed['seconds']} s of agent time,"
      f" {summed['model_calls']} model calls, tokens {summed['tokens']}"
  )
  with open(os.environ.get("GITHUB_STEP_SUMMARY", os.devnull), "a") as f:
    f.write(
        "| cell | score | outcome | agent s | model calls |\n|---|---|---|---|---|\n"
        f"| {summed['id']} | {summed['score']} | {summed['kind']} | {summed['seconds']} | {summed['model_calls']} |\n"
    )


if __name__ == "__main__":
  command, cell_file, *rest = sys.argv[1:]
  the_cell = load(cell_file)
  if command == "get":
    print(get(the_cell, rest[0]))
  elif command == "entry":
    entry(the_cell, rest[0])
  elif command == "summary":
    summary(the_cell, rest[0])
