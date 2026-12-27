# Copyright 2026 Walter Kibet
# SPDX-License-Identifier: Apache-2.0
"""Asks a local model the same short question with thinking on and off, and reports what came back.

Shows whether a request can switch a model's thinking through `chat_template_kwargs`, and what `reasoning_effort`
does, before a long run depends on it. Uses no task data.
    python3 ci/probe.py
"""

import json
import os
import time
import urllib.request

URL = "http://127.0.0.1:8080/v1/chat/completions"
QUESTION = (
    "A 480 V three-phase feeder carries 310 A over 85 m of copper cable with a resistance of 0.094 ohm/km and a"
    " reactance of 0.085 ohm/km at power factor 0.9. What is the voltage drop in percent? Give one line."
)


def ask(extra):
  body = {"model": os.environ.get("MODEL_ALIAS", "local"), "max_tokens": 500,
          "messages": [{"role": "user", "content": QUESTION}], **extra}
  request = urllib.request.Request(URL, json.dumps(body).encode(), {
      "Content-Type": "application/json", "Authorization": "Bearer " + os.environ["MODEL_API_KEY"]})
  start = time.time()
  try:
    with urllib.request.urlopen(request, timeout=900) as reply:
      data = json.load(reply)
  except urllib.error.HTTPError as error:
    return f"HTTP {error.code}: {error.read()[:200]!r}"
  message = data["choices"][0]["message"]
  return (f"thought {len(message.get('reasoning_content') or '')} chars, said {len(message.get('content') or '')} chars,"
          f" {data['usage']['completion_tokens']} tokens, {time.time() - start:.0f} s,"
          f" finish {data['choices'][0]['finish_reason']}")


for name, extra in [
    ("as the server is set", {}),
    ("enable_thinking false", {"chat_template_kwargs": {"enable_thinking": False}}),
    ("enable_thinking true", {"chat_template_kwargs": {"enable_thinking": True}}),
    ("reasoning_effort low", {"reasoning_effort": "low"}),
    ("reasoning_effort high", {"reasoning_effort": "high"}),
    ("template reasoning_effort low", {"chat_template_kwargs": {"reasoning_effort": "low"}}),
    ("template reasoning_effort high", {"chat_template_kwargs": {"reasoning_effort": "high"}}),
]:
  print(f"{name:32s} {ask(extra)}", flush=True)
