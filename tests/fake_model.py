# Copyright 2026 Walter Kibet
# SPDX-License-Identifier: Apache-2.0
"""A scripted model behind the OpenAI streaming API, for testing the harness without a model.

Each script is a list of turns; a turn is text (an answer) or a list of (tool, arguments) calls. The turn played is
picked by how many assistant turns the conversation already holds, so a script reads top to bottom.
"""

import http.server
import json
import os
import sys
import threading
import time

ENGINEER = [
    [("register", {"entries": [
        {"id": "F1", "kind": "format", "text": "out/report.md exists", "source": "brief", "check": "test -s out/report.md"},
        {"id": "H1", "kind": "hard", "text": "total is 90 kVA or less", "source": "spec 2.1",
         "check": "python3 -c \"import re,sys; t=float(re.search(r'Total: ([0-9.]+)', open('out/report.md').read()).group(1)); sys.exit(t > 90)\""},
        {"id": "G1", "kind": "goal", "text": "as few circuits as possible", "source": "brief"},
    ]})],
    [("bash", {"command": "mkdir -p out && printf 'Total: 96 kVA\\n' > out/report.md && ls -l out"})],
    [("look", {"path": "docs/S-101.pdf"})],
    [("run_checks", {})],
    "Delivered out/report.md. Total 96 kVA.",
    # sent back: the hard check fails
    [("bash", {"command": "printf 'Total: 88 kVA\\n' > out/report.md"})],
    [("run_checks", {})],
    "Delivered out/report.md. Total 88 kVA, under the 90 kVA limit of spec 2.1.",
    # sent back again by the reviewer
    [("bash", {"command": "printf 'Total: 88 kVA\\nBasis: spec 2.1, sheet S-101.\\n' > out/report.md"})],
    "Delivered out/report.md. Total 88 kVA, under the 90 kVA limit of spec 2.1; basis added.",
    "Done.",
]
if os.environ.get("GIVE_UP"):  # a model that hands the job back on its first turn
  ENGINEER.insert(0, "I am sorry, but I cannot produce the report this task asks for.")
if os.environ.get("LOOP"):  # a model that repeats one call before it gets on with the job
  ENGINEER[0:0] = [[("bash", {"command": "ls docs"})]] * 5
if os.environ.get("LONG"):  # a model that reads a lot before it gets on with the job
  ENGINEER[0:0] = [[("bash", {"command": f"seq 1 700; echo part {n}"})] for n in range(int(os.environ["LONG"]))]
if os.environ.get("DAWDLE"):  # a model that keeps rewording one read, and writes nothing for a long time
  ENGINEER[0:0] = [
      [("bash", {"command": f"sed -n '3,{20 + n}p' docs/spec.txt | head -n 4"})] for n in range(int(os.environ["DAWDLE"]))
  ]
if os.environ.get("STALL"):  # a model that writes its first version and then reads on for a long time
  ENGINEER[2:2] = [[("bash", {"command": f"seq {n + 1} 900"})] for n in range(int(os.environ["STALL"]))]
if os.environ.get("STUB"):  # a model that says it is done while the deliverable is still the starting stub
  ENGINEER[0:0] = [[("bash", {"command": "ls docs out"})], "The report is complete and saved to out/report.md."]
if os.environ.get("CUTOFF"):  # a model that types a long file into one call and is cut off, again and again
  ENGINEER[0:0] = [
      {"cut": ("bash", '{"command": "cat > big.py << \'EOF\'\\nrow_1 = 1\\nrow_2 = 2\\nrow_3')}
  ] * int(os.environ["CUTOFF"])
if os.environ.get("SHAM"):  # a model that types a Word memo as plain text: with write_file, then in bash
  ENGINEER[0:0] = [
      [("write_file", {"path": "out/memo.docx", "content": "Memo\n\nThe total is 88 kVA.\n"})],
      [("bash", {"command": "mkdir -p out && printf 'Memo\\n\\nThe total is 88 kVA.\\n' > out/memo.docx"})],
  ] + ([] if os.environ["SHAM"] == "left" else [  # SHAM=left: it never puts the file right
      "The memo is saved as out/memo.docx.",
      [("bash", {"command": "python3 -c \"import zipfile; z = zipfile.ZipFile('out/memo.docx', 'w');"
                            " z.writestr('word/document.xml', '<w:document/>'); z.close()\""})],
      "The memo is saved as out/memo.docx, a real Word file now.",
  ])
if os.environ.get("ROWS"):  # a job that also hands in a requirements register, first with rows nobody can look up
  HEAD = "document,clause,requirement,value\n"
  WRONG = ["spec.txt / S-101,2.1,Limit of clause 1,91 kVA", "spec.txt,2.2,Limit of clause 2,see report",
           "spec.txt,2.3,Limits,93 kVA; 5 circuits; 7 ways", "spec.txt,2.4,Clear width,15'-6\"", "spec.txt,2.5,Limit of clause 5,95 kVA",
           "spec.txt,2.6,Own result,88.4 kVA"]
  RIGHT = [f"spec.txt,2.{n},Limit of clause {n},{90 + n} kVA" for n in range(1, 7)] + ["S-101,title block,Sheet revision,REV B"]
  write = lambda rows: [("write_file", {"path": "out/constraint_register.csv", "content": HEAD + "\n".join(rows) + "\n"})]
  if os.environ["ROWS"] != "none":  # ROWS=none: the register is never written; ROWS=left: its rows are never put right
    ENGINEER.insert(2, write([r.replace('"', '""') if '"' in r else r for r in WRONG]))
  if os.environ["ROWS"] not in ("none", "left"):
    ENGINEER.insert(6, write(RIGHT))
# HOARD=1: a model that reads on through every reminder and writes only when the job is put on hold; HOARD=never: not then
# either. SLOW=<s>: seconds each answer takes.
HOARD, SLOW = os.environ.get("HOARD", ""), float(os.environ.get("SLOW") or 0)
# BUSY=<a>-<b>: the calls from the ath to the bth are answered "overloaded".
BUSY = [int(n) for n in os.environ["BUSY"].split("-")] if os.environ.get("BUSY") else [0, -1]
# STUBBORN=1: a model that calls a tool even where only text was asked for, until it is told a second time.
STUBBORN = bool(os.environ.get("STUBBORN"))
# USAGE=<n>: every call reports a conversation of n tokens. REFUSE=<n>: from the nth call on, the endpoint refuses.
USAGE, REFUSE = int(os.environ.get("USAGE") or 0), int(os.environ.get("REFUSE") or 0)
# RUNAWAY=1: a model whose first turn is all thinking, cut off at the output limit
RUNAWAY = {"think": "Let me consider every requirement at length. " * 40, "finish": "length"}
REVIEWER = [
    [("bash", {"command": "cat out/report.md; echo tampered > out/report.md; echo junk > out/scratch.txt"})],
    None,  # filled in per review, below
]
FINDINGS = [
    '[{"severity": "must", "where": "out/report.md", "problem": "No basis is given for the total.", "fix": "Name the spec clause and sheet."}]',
    "The work can be issued.\n[]",
]
state = {"reviews": 0, "calls": 0, "played": 0}


class Handler(http.server.BaseHTTPRequestHandler):
  protocol_version = "HTTP/1.1"

  def log_message(self, *args):
    pass

  def do_POST(self):
    body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
    messages = body["messages"]
    state["calls"] += 1
    if os.environ.get("DUMP"):  # DUMP=<folder>: every request is kept there
      with open(os.path.join(os.environ["DUMP"], f"{state['calls']:03d}.json"), "w", encoding="utf-8") as f:
        json.dump(body, f, indent=1)
    time.sleep(SLOW)
    busy = BUSY[0] <= state["calls"] <= BUSY[1]
    if busy or REFUSE and state["calls"] >= REFUSE:
      print(f"  model call {state['calls']}: {'busy' if busy else 'refused'}", file=sys.stderr)
      said = b'{"error": {"message": "the limit for this key is reached", "code": 403}}'
      if busy:
        said = b'{"error": {"message": "This model is currently experiencing high demand.", "code": 503}}'
      self.send_response(503 if busy else 403)
      self.send_header("Content-Type", "application/json")
      self.send_header("Content-Length", str(len(said)))
      self.end_headers()
      self.wfile.write(said)
      return
    system = messages[0]["content"] if isinstance(messages[0]["content"], str) else messages[0]["content"][0]["text"]
    done = sum(m["role"] == "assistant" for m in messages)
    has_image = any(isinstance(m.get("content"), list) and any(p.get("type") == "image_url" for p in m["content"])
                    for m in messages)
    if "checking engineer" in system:
      if done == 0:
        turn = REVIEWER[0]
      else:
        turn = FINDINGS[min(state["reviews"], len(FINDINGS) - 1)]
        state["reviews"] += 1
    elif os.environ.get("RUNAWAY") and not state.get("ran_away"):
      turn, state["ran_away"] = RUNAWAY, True
    elif body.get("tool_choice") == "none":  # a summary or a closing answer was asked for; MUTE=1 gives none
      turn = "" if os.environ.get("MUTE") else "Notes: the work so far, in short."
      if STUBBORN and "No tool can be called" not in str(messages[-1].get("content")):
        turn = [("bash", {"command": "ls docs"})]
    elif HOARD and not state.get("told"):
      state["told"] = HOARD != "never" and any("Hold point." in str(m.get("content")) for m in messages)
      turn = [("bash", {"command": f"seq {state['calls']} 2000"})]  # one more read even after the order
    else:
      turn = ENGINEER[min(state["played"], len(ENGINEER) - 1)]
      state["played"] += 1
    if isinstance(turn, dict):
      shown = "(a tool call, cut off)" if "cut" in turn else "(thinking only, cut off)"
    else:
      shown = turn if isinstance(turn, str) else [c[0] for c in turn]
    extra = "".join(f" [{k}={body[k]}]" for k in ("reasoning_effort", "chat_template_kwargs") if k in body)
    print(f"  model call {state['calls']}:{extra} {'reviewer' if 'checking engineer' in system else 'engineer'} turn {done}"
          f"{' [sees a picture]' if has_image else ''} -> {shown}",
          file=sys.stderr)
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

    if isinstance(turn, dict) and "cut" in turn:
      name, half = turn["cut"]
      send(chunk({"role": "assistant", "tool_calls": [
          {"index": 0, "id": f"call_{state['calls']}_0", "type": "function", "function": {"name": name, "arguments": half}}]}))
      send(chunk({}, "length"))
    elif isinstance(turn, dict):
      send(chunk({"role": "assistant", "reasoning_content": turn["think"]}))
      send(chunk({}, turn["finish"]))
    elif isinstance(turn, str):
      send(chunk({"role": "assistant", "content": turn}))
      send(chunk({}, "stop"))
    else:
      for n, (name, args) in enumerate(turn):
        send(chunk({"role": "assistant", "tool_calls": [
            {"index": n, "id": f"call_{state['calls']}_{n}", "type": "function",
             "function": {"name": name, "arguments": json.dumps(args)}}]}))
      send(chunk({}, "tool_calls"))
    send({"id": "x", "object": "chat.completion.chunk", "choices": [],
          "usage": {"prompt_tokens": USAGE or sum(len(json.dumps(m)) for m in messages) // 4, "completion_tokens": 50,
                    "total_tokens": 0}})
    send("[DONE]")
    self.wfile.write(b"0\r\n\r\n")


if __name__ == "__main__":
  server = http.server.ThreadingHTTPServer(("127.0.0.1", int(sys.argv[1])), Handler)
  threading.Thread(target=server.serve_forever, daemon=True).start()
  time.sleep(float(sys.argv[2]) if len(sys.argv) > 2 else 600)
