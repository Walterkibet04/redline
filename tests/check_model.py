# Copyright 2026 Walter Kibet
# SPDX-License-Identifier: Apache-2.0
"""A scripted stand-in for the model, for running the competition kit's check of this entry without a model.

It plays the three tasks `python -m kit check` gives a harness, by reading the conversation it is sent:
  smoke   write /app/hello.txt holding HELLO, then say done
  mcp     call the task's secret_word tool, write the word it returns to /app/mcp.txt, then say done
  cancel  keep working in small steps until the evaluator cancels the task
and it answers the kit's one-line model probe. It serves streaming and non-streaming chat completions. What a run
with it shows is that the entry builds, listens and speaks the protocol; it says nothing about any model.

  python3 tests/check_model.py 8081
"""
import http.server
import json
import os
import re
import sys
import time

SHELLS = ("bash", "shell", "exec", "run_command", "run")
APP = os.environ.get("APP_DIR", "/app")  # where the kit's tasks work; another folder for a run outside a container


def text_of(message):
  content = message.get("content")
  return content if isinstance(content, str) else json.dumps(content)


def decide(body):
  messages = body["messages"]
  everything = "\n".join(text_of(m) for m in messages if m["role"] in ("system", "user"))
  tools = [t["function"]["name"] for t in body.get("tools") or []]
  calls = [c for m in messages if m["role"] == "assistant" for c in (m.get("tool_calls") or [])]
  shell = next((t for t in tools if t in SHELLS), None)
  if "Reply with the word OK" in everything:
    return "OK"
  if body.get("tool_choice") == "none" or not tools:
    return "done"
  if "hello.txt" in everything:
    if shell and not any("hello.txt" in c["function"]["arguments"] for c in calls):
      return [(shell, {"command": f"printf 'HELLO\\n' > {APP}/hello.txt && cat {APP}/hello.txt"})]
    return "done"
  if "secret_word" in everything:
    tool = next((t for t in tools if "secret_word" in t), None)
    if tool and not any(c["function"]["name"] == tool for c in calls):
      return [(tool, {})]
    if not any("mcp.txt" in c["function"]["arguments"] for c in calls):
      word = None
      for m in messages:
        if m["role"] == "tool":
          found = re.search(r"MCP-[0-9A-F]{8}", text_of(m))
          word = found.group(0) if found else word
      if word and shell:
        return [(shell, {"command": f"printf '{word}' > {APP}/mcp.txt && cat {APP}/mcp.txt"})]
      return "I could not read the word."
    return "done"
  if "design memo" in everything and shell:  # the cancel test
    return [(shell, {"command": f"sleep 4; echo step {len(calls) + 1}"})]
  return "done"


class Handler(http.server.BaseHTTPRequestHandler):
  protocol_version = "HTTP/1.1"

  def log_message(self, *args):
    pass

  def do_GET(self):
    data = json.dumps({"object": "list", "data": [{"id": "stand-in", "object": "model"}]}).encode()
    self.send_response(200)
    self.send_header("Content-Type", "application/json")
    self.send_header("Content-Length", str(len(data)))
    self.end_headers()
    self.wfile.write(data)

  def do_POST(self):
    body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
    turn = decide(body)
    shown = turn if isinstance(turn, str) else [c[0] for c in turn]
    print(f"[{time.strftime('%H:%M:%S')}] {len(body['messages'])} messages, {len(body.get('tools') or [])} tools,"
          f" stream={bool(body.get('stream'))} -> {shown}", file=sys.stderr, flush=True)
    usage = {"prompt_tokens": sum(len(text_of(m)) for m in body["messages"]) // 4, "completion_tokens": 20,
             "total_tokens": 0}
    if isinstance(turn, str):
      message, finish = {"role": "assistant", "content": turn}, "stop"
    else:
      message, finish = {"role": "assistant", "content": None, "tool_calls": [
          {"index": n, "id": f"call_{int(time.time() * 1000)}_{n}", "type": "function",
           "function": {"name": name, "arguments": json.dumps(args)}} for n, (name, args) in enumerate(turn)]}, "tool_calls"
    if not body.get("stream"):
      data = json.dumps({"id": "x", "object": "chat.completion", "created": int(time.time()), "model": body["model"],
                         "choices": [{"index": 0, "message": message, "finish_reason": finish}], "usage": usage}).encode()
      self.send_response(200)
      self.send_header("Content-Type", "application/json")
      self.send_header("Content-Length", str(len(data)))
      self.end_headers()
      self.wfile.write(data)
      return
    self.send_response(200)
    self.send_header("Content-Type", "text/event-stream")
    self.send_header("Transfer-Encoding", "chunked")
    self.end_headers()

    def send(obj):
      data = ("data: " + (obj if isinstance(obj, str) else json.dumps(obj)) + "\n\n").encode()
      self.wfile.write(f"{len(data):x}\r\n".encode() + data + b"\r\n")
      self.wfile.flush()

    def chunk(delta, finish=None):
      return {"id": "x", "object": "chat.completion.chunk", "created": int(time.time()), "model": body["model"],
              "choices": [{"index": 0, "delta": delta, "finish_reason": finish}]}

    send(chunk({k: v for k, v in message.items() if v is not None}))
    send(chunk({}, finish))
    send({"id": "x", "object": "chat.completion.chunk", "choices": [], "usage": usage})
    send("[DONE]")
    self.wfile.write(b"0\r\n\r\n")


if __name__ == "__main__":
  http.server.ThreadingHTTPServer(("0.0.0.0", int(sys.argv[1])), Handler).serve_forever()
