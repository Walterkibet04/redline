# Copyright 2026 Walter Kibet
# SPDX-License-Identifier: Apache-2.0
"""A small gateway between a practice run on this machine and a hosted open-weight model.

The run talks to http://localhost:8080/v1 with a key made for this machine alone; the provider's key never leaves this
process. On the way through, the gateway

  * keeps to the provider's limits on calls and tokens per minute, and waits where a call would break them;
  * waits out a "too many requests" or "overloaded" answer instead of handing it to the agent;
  * adds up what the run costs at the provider's prices, and refuses further calls once the run's budget is spent, or
    the provider says that its allowance for the day is;
  * writes the totals to a file, numbers only. Nothing of a request or an answer is logged.

    MODEL_API_KEY=<key for clients> PROVIDER_KEY=<its own key> python3 ci/gateway.py <cell.json> [port] [usage.json]

The cell's model gives: alias, slug, url, rpm and tpm (for all cells of this model together), limit (how many of them
run at once), price ([input, output, cached input], dollars per million tokens), budget (dollars per run) and calls
(how many the provider gets from one run: repeated ones included, unless busy_is_free says that it does not count
those it was too busy for). Its key field names the repository secret that holds the provider's key; the workflows
pass that secret on as PROVIDER_KEY. A model without a key field is one the provider serves to callers without an
account. Its headers, if any, go with every call; a header whose value is "run" gets one value for the whole run, by
which some providers find their cache again. Its rename field gives other names for request fields the provider does
not know, its add field holds fields that go with every request (say, that only hosts which keep nothing may serve
it), and its drop field names parts of a streamed answer the agent has no use for. Its wait is the first pause, in
seconds, when the provider is busy.

KEEP=<folder> keeps every request and answer there. Only for a job of our own: a practice job must not be written down.

A run on a small daily allowance can be continued the next day. REPLIES=<folder> keeps the model's whole answers, in
order; ci/send.sh seals them before they leave the machine (ci/replies.sh). REPLAY=<folder> is such a folder from an
earlier run: the first calls are answered from it, word for word, so the agent does again what it did then and arrives
where it stopped; from there on the model answers. An answer to a grader is neither kept nor given again.
"""

import collections
import hmac
import http.client
import http.server
import json
import os
import pathlib
import re
import secrets
import sys
import threading
import time
import urllib.parse

BUSY = (429, 500, 502, 503, 504, 529)
PATIENCE = 480  # seconds one call may wait out a busy provider; the agent's own retries come after that
IMAGE_TOKENS = 1_300


def size(body):
  """About how many tokens a request holds: four characters each, and a fixed amount for a picture."""
  text = json.dumps([body.get("messages"), body.get("tools")])
  pictures = re.findall(r'"data:image/[^"]*"', text)
  return (len(text) - sum(map(len, pictures))) // 4 + IMAGE_TOKENS * len(pictures)


def without(line, fields):
  """One line of a streamed answer, less some fields of its deltas."""
  try:
    chunk = json.loads(line[5:])
  except ValueError:
    return line
  for choice in chunk.get("choices") or []:
    for field in fields:
      (choice.get("delta") or {}).pop(field, None)
  return b"data: " + json.dumps(chunk).encode() + b"\n"


class Meter:
  """What the run has used so far, and the pace it has to keep."""

  def __init__(self, model, path):
    share = max(1, int(model.get("limit") or 1))
    self.rpm = max(1, int(model.get("rpm", 1000)) // share)
    self.tpm = int(model.get("tpm", 10**9)) // share
    self.price, self.budget = model.get("price") or [0, 0, 0], float(model.get("budget") or 0)
    self.calls, self.busy_is_free = int(model.get("calls") or 0), bool(model.get("busy_is_free"))
    self.path, self.lock, self.window = pathlib.Path(path), threading.Lock(), collections.deque()
    self.day_over = False  # the provider's allowance for the day is used up
    self.totals = {"calls": 0, "prompt_tokens": 0, "cached_tokens": 0, "completion_tokens": 0, "cost": 0.0,
                   "waited_seconds": 0, "busy_answers": 0, "broken_off": 0, "refused": 0, "sent": 0, "replayed": 0}
    self.save()

  def save(self):
    self.path.write_text(json.dumps({**self.totals, "cost": round(self.totals["cost"], 4)}))

  def add(self, **more):
    with self.lock:
      for key, value in more.items():
        self.totals[key] += value
      self.save()

  def spent(self):
    """Why no more calls are made, or ""."""
    if self.day_over:
      return "the provider's allowance for the day is used up"
    sent = self.totals["sent"] - (self.totals["busy_answers"] if self.busy_is_free else 0)
    if self.budget and self.totals["cost"] >= self.budget or self.calls and sent >= self.calls:
      return "the budget of this run is spent"
    return ""

  def turn(self, tokens):
    """Waits until a call of about `tokens` fits the last minute, and books it."""
    began = time.monotonic()
    while True:
      with self.lock:
        now = time.monotonic()
        while self.window and now - self.window[0][0] >= 60:
          self.window.popleft()
        used = sum(booked for _, booked in self.window)
        if not self.window or (len(self.window) < self.rpm and used + tokens <= self.tpm):
          entry = [now, tokens]
          self.window.append(entry)
          self.totals["waited_seconds"] += round(now - began)
          return entry
        pause = 60 - (now - self.window[0][0])
      time.sleep(min(max(pause, 0.1), 5))

  def count(self, entry, usage):
    """Books what a call really used."""
    asked, wrote = usage.get("prompt_tokens") or 0, usage.get("completion_tokens") or 0
    cached = (usage.get("prompt_tokens_details") or {}).get("cached_tokens") or 0
    entry[1] = asked + wrote
    cost = ((asked - cached) * self.price[0] + wrote * self.price[1] + cached * self.price[2]) / 1e6
    self.add(calls=1, prompt_tokens=asked, cached_tokens=cached, completion_tokens=wrote, cost=cost)
    return asked, cached, wrote


class Gateway(http.server.BaseHTTPRequestHandler):
  protocol_version = "HTTP/1.1"
  model, meter, key, client_key, keep, headers_out = {}, None, "", "", "", {}
  replies, earlier, answered = "", [], 0  # where answers are kept, those of the earlier run still to give, kept so far
  judge = False  # whether the call now on its way is a grader's

  def log_message(self, *args):
    pass

  def note(self, text):
    print(f"[{time.strftime('%H:%M:%S', time.gmtime())}] {text}", flush=True)

  def reply(self, status, data, kind="application/json"):
    data = data if isinstance(data, bytes) else json.dumps(data).encode()
    self.send_response(status)
    self.send_header("Content-Type", kind)
    self.send_header("Content-Length", str(len(data)))
    self.end_headers()
    self.wfile.write(data)

  def refuse(self, status, message):
    self.reply(status, {"error": {"message": message, "code": status}})

  def store(self, kind, data):
    """Keeps a request or an answer of the call now on its way, when the run asks for that."""
    if self.keep:
      pathlib.Path(self.keep, f"{self.meter.totals['sent']:03d}.{kind}").write_bytes(data)

  def put_by(self, kind, data):
    """Keeps a whole answer for a run that goes on from this one."""
    if self.replies and not self.judge:
      with self.meter.lock:
        Gateway.answered += 1
        pathlib.Path(self.replies, f"{Gateway.answered:04d}.{kind}").write_bytes(data)

  def again(self):
    """Gives the next answer of the earlier run."""
    with self.meter.lock:
      path = self.earlier.pop(0)
    data = path.read_bytes()
    self.meter.add(replayed=1)
    self.put_by(path.suffix[1:], data)
    self.reply(200, data, "text/event-stream" if path.suffix == ".txt" else "application/json")
    if not self.earlier:
      self.note(f"{self.meter.totals['replayed']} answers of the earlier run given again; from here on the model answers")

  def allowed(self):
    given = self.headers.get("Authorization") or ""
    if hmac.compare_digest(given.encode(), f"Bearer {self.client_key}".encode()):
      return True
    self.refuse(401, "wrong key for this gateway")
    return False

  def do_GET(self):
    if self.path.rstrip("/").endswith("/models"):
      if self.allowed():
        self.reply(200, {"object": "list", "data": [{"id": self.model["alias"], "object": "model"}]})
    else:
      self.reply(200, {"status": "up"})

  def do_POST(self):
    raw = self.rfile.read(int(self.headers.get("Content-Length") or 0))
    if not self.allowed():
      return
    try:
      body = json.loads(raw)
    except ValueError:
      self.refuse(400, "the body is not JSON")
      return
    if not self.path.endswith("/chat/completions"):
      self.refuse(404, "only /v1/chat/completions is served here")
      return
    self.judge = str(body.get("model") or "").endswith("-judge")
    if self.earlier and not self.judge:
      self.again()
      return
    if self.meter.spent():
      self.meter.add(refused=1)
      self.refuse(403, self.meter.spent())
      return
    body["model"] = self.model["slug"]  # "<alias>-judge", the kit's name for a grader's call, goes to the same model
    for old, new in (self.model.get("rename") or {}).items():
      if old in body:
        body[new] = body.pop(old)
    body.update(self.model.get("add") or {})
    entry = self.meter.turn(size(body))
    conn = None
    try:
      conn, answer, data = self.ask(json.dumps(body).encode())
      if self.meter.day_over:
        self.meter.add(refused=1)
        self.refuse(403, self.meter.spent())
        return
      if answer.status == 200 and body.get("stream"):
        self.stream(entry, answer)
        return
      data = answer.read() if data is None else data
      self.store("answer.json", data)
      if answer.status == 200:
        self.done(entry, json.loads(data).get("usage") or {})
        self.put_by("json", data)
      else:
        self.note(f"the provider answers HTTP {answer.status}")
      self.reply(answer.status, data, answer.headers.get("Content-Type") or "application/json")
    except (OSError, http.client.HTTPException, ValueError) as exc:
      # Before an answer began this reaches the agent as a bad gateway, after that as a broken stream: it tries again.
      self.meter.add(broken_off=1)
      self.note(f"broken off: {type(exc).__name__}")
      self.close_connection = True
      if conn is None:
        self.refuse(502, "the provider cannot be reached")
    finally:
      if conn:
        conn.close()

  def ask(self, body):
    """Sends the request on, and waits while the provider is busy.

    Returns:
      The connection, the answer, and the answer's body where it was read to see why the provider is busy.
    """
    url = urllib.parse.urlsplit(self.model["url"].rstrip("/") + "/chat/completions")
    kind = http.client.HTTPSConnection if url.scheme == "https" else http.client.HTTPConnection
    headers = {"Content-Type": "application/json", "User-Agent": "redline", **self.headers_out}
    if self.key:
      headers["Authorization"] = f"Bearer {self.key}"
    began, wait = time.monotonic(), float(self.model.get("wait") or 5)
    while True:
      conn = kind(url.netloc, timeout=600)
      self.meter.add(sent=1)
      self.store("request.json", body)
      try:
        conn.request("POST", url.path, body, headers)
        answer = conn.getresponse()
      except (OSError, http.client.HTTPException):
        conn.close()
        answer = None
      if answer is not None and answer.status not in BUSY:
        return conn, answer, None
      self.meter.add(busy_answers=1)
      said = answer.read() if answer is not None else None
      asked = (answer.headers.get("Retry-After") or "") if answer is not None else ""
      timed = re.fullmatch(r"\d+(\.\d+)?", asked)
      pause = float(asked) if timed else wait  # hours or days: no wait helps this run
      too_long = time.monotonic() - began + pause > PATIENCE
      daily = answer is not None and answer.status == 429 and re.search(rb"daily|per.?day", said, re.I)
      if daily and (too_long or not timed):
        self.meter.day_over = True
        self.note("the provider's allowance for the day is used up")
        return conn, answer, said
      if too_long or self.meter.spent():
        if answer is None:
          raise ConnectionError("the provider cannot be reached")
        return conn, answer, said
      if answer is not None:
        conn.close()
      self.note(f"the provider is busy ({answer.status if answer is not None else 'no answer'}): again in {pause:.0f} s")
      time.sleep(pause)
      wait = max(wait, min(wait * 2, 60))

  def stream(self, entry, answer):
    self.send_response(200)
    self.send_header("Content-Type", answer.headers.get("Content-Type") or "text/event-stream")
    self.send_header("Transfer-Encoding", "chunked")
    self.end_headers()
    usage, kept, drop = {}, [], self.model.get("drop") or []
    for line in answer:
      if drop and line.startswith(b"data: {"):
        line = without(line, drop)
      if self.keep or self.replies:
        kept.append(line)
      self.wfile.write(f"{len(line):x}\r\n".encode() + line + b"\r\n")
      if line == b"\n" or line == b"\r\n":
        self.wfile.flush()
      elif b'"usage"' in line and line.startswith(b"data:"):
        try:
          usage = json.loads(line[5:]).get("usage") or usage
        except ValueError:
          pass
    self.wfile.write(b"0\r\n\r\n")
    self.wfile.flush()
    self.store("answer.txt", b"".join(kept))
    if usage:  # one that broke off was asked for again: only the whole one is kept
      self.put_by("txt", b"".join(kept))
    self.done(entry, usage)

  def done(self, entry, usage):
    if not usage:  # the answer broke off: what was sent is paid for all the same, at a guess
      self.meter.add(broken_off=1, cost=entry[1] * self.meter.price[0] / 1e6)
      self.note("an answer broke off")
      return
    asked, cached, wrote = self.meter.count(entry, usage)
    self.note(f"POST /v1/chat/completions 200: {asked} tokens in, {cached} of them cached, {wrote} out,"
              f" ${self.meter.totals['cost']:.3f} so far")


class Server(http.server.ThreadingHTTPServer):
  daemon_threads = True

  def handle_error(self, request, client_address):  # a client that hung up: one line, not a page of traceback
    print(f"a client's connection ended: {sys.exc_info()[0].__name__}", flush=True)


def main():
  cell, *rest = sys.argv[1:]
  port, path = int(rest[0]) if rest else 8080, rest[1] if len(rest) > 1 else "/mnt/proxy/usage.json"
  model = json.loads(pathlib.Path(cell).read_text())["model"]
  Gateway.model, Gateway.meter = model, Meter(model, path)
  Gateway.key = os.environ.pop("PROVIDER_KEY", "") if model.get("key") else ""
  Gateway.client_key = os.environ["MODEL_API_KEY"]
  Gateway.keep, Gateway.replies = os.environ.get("KEEP", ""), os.environ.get("REPLIES", "")
  if os.environ.get("REPLAY"):
    Gateway.earlier = sorted(pathlib.Path(os.environ["REPLAY"]).glob("[0-9]*.*"))
    print(f"{len(Gateway.earlier)} answers of an earlier run to give again", flush=True)
  run = secrets.token_hex(12)
  Gateway.headers_out = {name: run if value == "run" else value for name, value in (model.get("headers") or {}).items()}
  server = Server(("0.0.0.0", port), Gateway)
  print(f"gateway up for {model['alias']}: {Gateway.meter.rpm} calls and {Gateway.meter.tpm} tokens a minute", flush=True)
  server.serve_forever()


if __name__ == "__main__":
  main()
