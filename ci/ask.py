# Copyright 2026 Walter Kibet
# SPDX-License-Identifier: Apache-2.0
"""Asks a hosted model what a practice run will ask of it, in miniature, and reports what came back.

One streamed conversation of three calls: a tool call with thinking on, the tool's result with the thinking sent back,
and a picture. Prints numbers and the model's few words. Uses no task data.
    MODEL_API_KEY=... python3 ci/ask.py <model alias> [0 when the model takes no pictures]
"""

import base64
import json
import os
import struct
import sys
import time
import urllib.error
import urllib.request
import zlib

URL = os.environ.get("ASK_URL", "http://127.0.0.1:8080/v1/chat/completions")
TOOLS = [{"type": "function", "function": {
    "name": "bash", "description": "Run a shell command.",
    "parameters": {"type": "object", "properties": {"command": {"type": "string"}}, "required": ["command"]}}}]


def red_square(side=64):
  """A PNG of one colour, made here so that no file is needed."""
  def part(kind, data):
    return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
  rows = b"".join(b"\0" + b"\xd0\x10\x10" * side for _ in range(side))
  return (b"\x89PNG\r\n\x1a\n" + part(b"IHDR", struct.pack(">IIBBBBB", side, side, 8, 2, 0, 0, 0))
          + part(b"IDAT", zlib.compress(rows)) + part(b"IEND", b""))


def call(model, messages):
  """One streamed call, as the agent makes it. Returns the message and a line about it."""
  body = {"model": model, "messages": messages, "tools": TOOLS, "tool_choice": "auto", "stream": True,
          "stream_options": {"include_usage": True}, "reasoning_effort": os.environ.get("REASONING_EFFORT") or "high",
          "max_completion_tokens": 2000}
  request = urllib.request.Request(URL, json.dumps(body).encode(), {
      "Content-Type": "application/json", "Authorization": "Bearer " + os.environ["MODEL_API_KEY"]})
  text, thought, calls, usage, finish, start, first = "", "", {}, {}, None, time.time(), None
  with urllib.request.urlopen(request, timeout=600) as reply:
    for line in reply:
      if not line.startswith(b"data: {"):
        continue
      chunk = json.loads(line[6:])
      usage = chunk.get("usage") or usage
      for choice in chunk.get("choices") or []:
        first = first or time.time()
        finish = choice.get("finish_reason") or finish
        delta = choice.get("delta") or {}
        text += delta.get("content") or ""
        thought += delta.get("reasoning_content") or delta.get("reasoning") or ""
        for n, part in enumerate(delta.get("tool_calls") or []):
          held = calls.setdefault(part.get("index", n), {"id": "", "name": "", "arguments": ""})
          held["id"] = part.get("id") or held["id"]
          held["name"] += (part.get("function") or {}).get("name") or ""
          held["arguments"] += (part.get("function") or {}).get("arguments") or ""
  message = {"role": "assistant", "content": text or None}
  if calls:
    message["tool_calls"] = [{"id": c["id"], "type": "function",
                              "function": {"name": c["name"], "arguments": c["arguments"]}} for c in calls.values()]
  if thought:
    message["reasoning_content"] = thought
  cached = (usage.get("prompt_tokens_details") or {}).get("cached_tokens")
  told = (f"{usage.get('prompt_tokens')} in ({cached} cached), {usage.get('completion_tokens')} out, first word after"
          f" {(first or start) - start:.1f} s, whole {time.time() - start:.1f} s, thought {len(thought)} characters,"
          f" finish {finish}, calls {[c['name'] for c in calls.values()]}, said {text.strip()[:80]!r}")
  return message, told


def main():
  model, sees = sys.argv[1], (sys.argv[2:] or ["1"])[0] != "0"
  long_brief = "You are testing a connection. " + "This line only makes the conversation longer. " * 300
  messages = [{"role": "system", "content": long_brief},
              {"role": "user", "content": "Run `echo 21 + 21 | bc` with the bash tool, then tell me the number it prints."}]
  steps = ["a tool call", "its result"] + (["a picture"] if sees else [])
  for step in steps:
    if step == "its result":
      for made in messages[-1].get("tool_calls") or []:
        messages.append({"role": "tool", "tool_call_id": made["id"], "content": "42\n[exit code 0]"})
    if step == "a picture":
      picture = "data:image/png;base64," + base64.b64encode(red_square()).decode()
      messages.append({"role": "user", "content": [
          {"type": "text", "text": "One word: what colour is this square?"},
          {"type": "image_url", "image_url": {"url": picture}}]})
    try:
      message, told = call(model, messages)
    except urllib.error.HTTPError as error:
      print(f"{model}, {step}: HTTP {error.code}: {error.read()[:300].decode('utf-8', 'replace')}")
      sys.exit(1)
    print(f"{model}, {step}: {told}")
    messages.append(message)
    if step == "a tool call" and not message.get("tool_calls"):
      print(f"{model}: no tool call came back")
      sys.exit(1)


if __name__ == "__main__":
  main()
