# Copyright 2026 Walter Kibet
# SPDX-License-Identifier: Apache-2.0
"""A stand-in for the evaluator: speaks the serve protocol against a folder on this machine.

    python tests/fake_evaluator.py ws://127.0.0.1:8765 <workdir> "<instruction>" [seconds]

No Docker and no task data: for testing the harness's own logic.
"""

import asyncio
import base64
import json
import os
import sys

import websockets


async def main(url, workdir, instruction, seconds):
  log, usage = [], []
  async with websockets.connect(url, max_size=None, ping_interval=None) as ws:
    await ws.send(json.dumps({
        "type": "task", "protocol": 1, "session": "test", "instruction": instruction, "workdir": workdir,
        "limits": {"agent_timeout_sec": seconds, "exec_timeout_sec": 600, "max_output_bytes": 100000,
                   "max_write_bytes": 10000000},
        "mcp_servers": [],
    }))

    async def answer(m):
      kind, reply = m["type"], {"type": "result", "id": m["id"]}
      try:
        if kind == "exec":
          proc = await asyncio.create_subprocess_exec(
              "bash", "-c", m["command"], cwd=workdir, stdout=asyncio.subprocess.PIPE,
              stderr=asyncio.subprocess.STDOUT)
          try:
            out, _ = await asyncio.wait_for(proc.communicate(), m.get("timeout_sec") or 120)
            reply.update(ok=True, exit_code=proc.returncode, output=out.decode("utf-8", "replace")[-100000:],
                         truncated=False, timed_out=False)
          except asyncio.TimeoutError:
            proc.kill()
            reply.update(ok=True, exit_code=124, output="", truncated=False, timed_out=True)
        elif kind == "read_file":
          path = m["path"] if m["path"].startswith("/") else os.path.join(workdir, m["path"])
          data = open(path, "rb").read()
          reply.update(ok=True, content_b64=base64.b64encode(data[:10_000_000]).decode(), size=len(data),
                       truncated=len(data) > 10_000_000)
        elif kind == "write_file":
          path = m["path"] if m["path"].startswith("/") else os.path.join(workdir, m["path"])
          os.makedirs(os.path.dirname(path), exist_ok=True)
          with open(path, "ab" if m.get("append") else "wb") as f:
            f.write(base64.b64decode(m["content_b64"]))
          reply.update(ok=True, size=os.path.getsize(path))
        else:
          reply.update(ok=False, error=f"unknown request {kind}")
      except Exception as exc:  # pylint: disable=broad-exception-caught
        reply.update(ok=False, error=f"{type(exc).__name__}: {exc}")
      await ws.send(json.dumps(reply))

    tasks = set()
    async for frame in ws:
      m = json.loads(frame)
      if m["type"] == "log":
        log.append(m["text"])
        print("  log:", m["text"][:2000])
      elif m["type"] == "usage":
        usage.append(m)
      elif m["type"] in ("done", "error"):
        print(f"\n== {m['type']} after {len(usage)} model calls ==")
        print(m.get("final_message") or m.get("message"))
        return
      else:
        t = asyncio.create_task(answer(m))
        tasks.add(t)
        t.add_done_callback(tasks.discard)


if __name__ == "__main__":
  asyncio.run(main(sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4]) if len(sys.argv) > 4 else 3600))
