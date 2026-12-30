# Copyright 2026 Walter Kibet
# SPDX-License-Identifier: Apache-2.0
"""Prints what the provider's account allows for each hosted model of the plan: calls and tokens a minute, and prices.

With a model's name, writes a cell for it to the given file instead, for ci/hosted.sh.
    BASETEN_API_KEY=... python3 ci/limits.py [<name in plan/queue.json> <cell.json>]
"""

import json
import os
import pathlib
import sys
import urllib.error
import urllib.request

API = "https://api.baseten.co/v1/model_apis/"

models = {k: m for k, m in json.loads(pathlib.Path("plan/queue.json").read_text())["models"].items()
          if m.get("kind") == "hosted"}
if len(sys.argv) > 2:
  pathlib.Path(sys.argv[2]).write_text(json.dumps({"id": "key", "model": models[sys.argv[1]]}))
  sys.exit()
for name, model in models.items():
  request = urllib.request.Request(API + model["slug"], headers={"Authorization": f"Bearer {os.environ[model['key']]}"})
  try:
    with urllib.request.urlopen(request, timeout=60) as reply:
      told = json.load(reply)
    kept = {k: v for k, v in told.items() if "limit" in k or "cost" in k or "price" in k or k == "context_length"}
    print(f"{name}: {model['slug']}: {json.dumps(kept)}")
  except urllib.error.HTTPError as error:
    print(f"{name}: {model['slug']}: HTTP {error.code} {error.read()[:200].decode('utf-8', 'replace')}")
