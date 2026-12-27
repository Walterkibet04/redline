"""Measures how fast a local model answers on this machine. No task data is used: the prompt is made up here."""

import json
import os
import subprocess
import sys
import time
import urllib.request

URL = "http://127.0.0.1:8080/v1/chat/completions"
KEY = os.environ["MODEL_API_KEY"]
TOOLS = [{
    "type": "function",
    "function": {
        "name": "bash",
        "description": "Run a bash command and return its output.",
        "parameters": {"type": "object", "properties": {"command": {"type": "string"}}, "required": ["command"]},
    },
}]


def ask(messages, max_tokens=400, **extra):
  body = json.dumps({"model": "local", "messages": messages, "tools": TOOLS, "max_tokens": max_tokens, **extra})
  request = urllib.request.Request(
      URL, body.encode(), {"Content-Type": "application/json", "Authorization": f"Bearer {KEY}"}
  )
  start = time.time()
  with urllib.request.urlopen(request, timeout=3600) as reply:
    data = json.load(reply)
  message = data["choices"][0]["message"]
  timing = data.get("timings") or {}
  return {
      "seconds": round(time.time() - start, 1),
      "prompt_tokens": data.get("usage", {}).get("prompt_tokens"),
      "new_prompt_tokens": timing.get("prompt_n"),
      "prompt_tokens_per_s": round(timing.get("prompt_per_second") or 0, 1),
      "output_tokens": data.get("usage", {}).get("completion_tokens"),
      "output_tokens_per_s": round(timing.get("predicted_per_second") or 0, 1),
      "tool_calls": [c["function"]["name"] + " " + c["function"]["arguments"][:80] for c in message.get("tool_calls") or []],
      "text": (message.get("content") or "")[:160],
      "thinking_chars": len(message.get("reasoning_content") or ""),
  }, message


def memory():
  pid = open("/mnt/llama/server.pid").read().strip()
  rss = subprocess.run(["ps", "-o", "rss=", "-p", pid], capture_output=True, text=True).stdout.strip()
  free = subprocess.run(["free", "-m"], capture_output=True, text=True).stdout.splitlines()[1].split()
  return {"server_rss_mb": int(rss or 0) // 1024, "machine_total_mb": int(free[1]), "machine_available_mb": int(free[6])}


def schedule(rows):
  lines = ["Panel schedule LP-2A, 208Y/120 V, 3 phase, 4 wire, 225 A main lugs.", "ckt | load | VA | breaker | wire"]
  for n in range(1, rows + 1):
    lines.append(f"{n} | receptacles room {100 + n} | {180 * (3 + n % 7)} | 20 A 1P | 12 AWG")
  return "\n".join(lines)


def main():
  out = {"model": sys.argv[1], "cpu": os.cpu_count(), "runs": {}}
  system = "You are an engineer working in a Linux container. Use the bash tool to act."
  short, _ = ask([{"role": "system", "content": system}, {"role": "user", "content": "List the files in /app."}])
  out["runs"]["short prompt"] = short
  long_messages = [
      {"role": "system", "content": system},
      {"role": "user", "content": "Find the total connected load in VA of this panel. Write a script for it.\n\n" + schedule(420)},
  ]
  first, message = ask(long_messages)
  out["runs"]["long prompt, first call"] = first
  out["memory after long prompt"] = memory()
  if message.get("tool_calls"):
    call = message["tool_calls"][0]
    long_messages += [
        {"role": "assistant", "content": message.get("content"), "tool_calls": message["tool_calls"]},
        {"role": "tool", "tool_call_id": call["id"], "content": "exit code 0\n" + schedule(60)},
    ]
  else:
    long_messages += [{"role": "assistant", "content": message.get("content") or "ok"}, {"role": "user", "content": schedule(60)}]
  second, _ = ask(long_messages)
  out["runs"]["next turn, 60 new lines"] = second
  print(json.dumps(out, indent=1))
  with open("bench.json", "w") as f:
    json.dump(out, f, indent=1)
  with open(os.environ.get("GITHUB_STEP_SUMMARY", "/dev/null"), "a") as f:
    f.write(f"### {out['model']}\n```json\n{json.dumps(out, indent=1)}\n```\n")


if __name__ == "__main__":
  main()
