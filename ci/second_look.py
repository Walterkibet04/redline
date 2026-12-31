# Copyright 2026 Walter Kibet
# SPDX-License-Identifier: Apache-2.0
"""Only the second engineer, on work that is already finished. For practice runs.

Puts what an earlier run delivered (the folder earlier/ of the entry, filled by ci/earlier.sh) into the job's
container, lets Redline's reviewer look at it once for each way named in LOOKS, and hands the work in as it was. What
the grader found wrong with that work is known, so the reviewer's marks can be held against it: this is what a review
is worth, without the engineer who has to act on it. The marks go to the run's log, which is sealed.

    LOOKS="plain rules"     plain: the reviewer as the entry has it
                            rules: with the brief's rules as a numbered list, to settle one by one
"""

import json
import os
import pathlib
import posixpath
import shlex
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import harness  # pylint: disable=g-import-not-at-top,wrong-import-position
import ledger  # pylint: disable=g-import-not-at-top,wrong-import-position
import taskbridge  # pylint: disable=g-import-not-at-top,wrong-import-position


async def solve(session: taskbridge.Session) -> str:
  harness.shorten_clock(session)
  await session.exec("mkdir -p /tmp/.redline && touch /tmp/.redline/start && sleep 1")
  given = ROOT / "earlier" / "files"
  for path in sorted(p for p in given.rglob("*") if p.is_file()):
    target = "/" + path.relative_to(given).as_posix()
    await session.exec(f"mkdir -p {shlex.quote(posixpath.dirname(target))}")
    await session.write_file(target, path.read_bytes())
  answer = (ROOT / "earlier" / "final_message.md").read_text(encoding="utf-8")
  desk = harness.Redline(session)
  handed_in = bool(ledger.wanted(session.instruction))
  files = "\n".join(await desk.files())
  await desk.stash("finished")
  await session.log(f"finished work in place: {len(files.splitlines())} files")
  for way in os.environ.get("LOOKS", "plain rules").split():
    harness.RULES = way == "rules"
    reviewer = harness.Reviewer(session)
    reviewer.label = f"{way} turn"
    try:
      marks = await reviewer.review(session.instruction, desk.register, files, answer, handed_in=handed_in)
    except Exception as exc:  # pylint: disable=broad-exception-caught
      await session.log(f"{way}: broke off ({type(exc).__name__}: {str(exc)[:300]})")
      marks = []
    for n, mark in enumerate(marks, 1):
      await session.log(f"{way}, mark {n}: {json.dumps(mark, ensure_ascii=False)}")
    must = sum(m["severity"].lower() == "must" for m in marks)
    await session.log(
        f"{way}: {len(marks)} marks, {must} of them must be fixed, {reviewer.turns} turns, {reviewer.tokens / 1e6:.2f}M tokens"
    )
    await desk.unstash("finished")
  return answer


if __name__ == "__main__":
  taskbridge.run(solve)
