# Copyright 2026 Walter Kibet
# SPDX-License-Identifier: Apache-2.0
"""Prints what a provider's account reaches for one hosted model of the plan: its limits and prices where the provider
tells them, else the names of the models it serves that look like the one asked for; on OpenRouter also how many of
the day's free calls are used.

    PROVIDER_KEY=... python3 ci/limits.py <cell.json>
"""

import json
import os
import pathlib
import re
import sys
import urllib.error
import urllib.request

model = json.loads(pathlib.Path(sys.argv[1]).read_text())["model"]
told_by = "https://api.baseten.co/v1/model_apis/" + model["slug"] if "baseten.co" in model["url"] else None


def get(url):
  request = urllib.request.Request(url, headers={"User-Agent": "redline"})
  if model.get("key"):
    request.add_header("Authorization", "Bearer " + os.environ["PROVIDER_KEY"])
  with urllib.request.urlopen(request, timeout=60) as reply:
    return json.load(reply)


try:
  if "openrouter.ai" in model["url"]:  # the rest of this answer tells the key's name: only these two are printed
    account = get(model["url"].rstrip("/") + "/key")["data"]
    print({k: account.get(k) for k in ("free_model_daily_requests", "is_free_tier")})
  answer = get(told_by or model["url"].rstrip("/") + "/models")
  if told_by:
    print({k: v for k, v in answer.items() if "limit" in k or "cost" in k or "price" in k or k == "context_length"})
  else:
    names = sorted(str(m.get("id")) for m in (answer.get("data") if isinstance(answer, dict) else answer) or [])
    family = re.split(r"[^a-z]+", model["alias"].lower())[0]
    found = "is there" if model["slug"] in names else "is NOT there"
    print(f"{len(names)} models; {model['slug']} {found}; like it: {[n for n in names if family in n.lower()][:40]}")
except (OSError, ValueError, KeyError) as error:  # an HTTP error is an OSError too
  body = error.read()[:300].decode("utf-8", "replace") if isinstance(error, urllib.error.HTTPError) else ""
  print(f"no list from the provider: {error} {body}")
