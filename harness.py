# Copyright 2026 Walter Kibet
# SPDX-License-Identifier: Apache-2.0
"""Redline: an engineering agent that marks up its own work before it issues it.

`base.Agent` is the kit's reference loop (Apache 2.0, unchanged). Redline adds
four things an engineering office has and a coding agent lacks. Each can be
switched off, so every one of them can be measured on its own:

  SURVEY    the document list: what is in the folder, read without the model
  LOOK      eyes: drawings rendered to pictures, whole sheet first, then zoom
  REGISTER  the requirements register: every limit written down with its source
            and a command that checks it; work with a failing hard limit does
            not leave the office
  REVIEW    a second engineer who sees the brief, the register and the files,
            but not how the first one got there
"""

from __future__ import annotations

import json
import os
import posixpath
import re
import shlex
import time
from typing import Any

import base
import look
import survey
import taskbridge


def on(name: str) -> bool:
  return os.environ.get(name, "1").strip().lower() not in ("0", "false", "off", "no")


SURVEY, LOOK, REGISTER, REVIEW = (on(n) for n in ("SURVEY", "LOOK", "REGISTER", "REVIEW"))
# The two smaller rules: no answer is accepted while nothing has been delivered, and a turn that is all thinking
# brings the effort down.
GUARD = on("GUARD")
SEES = on("SEES")  # off for a model that takes no pictures: look then returns the page's text only
MAX_MINUTES = float(os.environ.get("MAX_MINUTES", "0"))  # a shorter time limit of our own, for test runs; 0 is none
RESULT_CHARS = int(os.environ.get("RESULT_CHARS", "0"))  # a tighter cap on one tool result, for small models; 0 is none
# Extra fields for every model request, as JSON: test runs use it to switch a local model's thinking off.
REQUEST_EXTRA = json.loads(os.environ.get("REQUEST_EXTRA") or "{}")
# How hard the model thinks at each moment of the job, e.g. "open=high,work=low,marks=high,review=medium". The moments
# are: open (the first call, on the brief), work (an ordinary turn), marks (the first call after the work is sent
# back) and review (the second engineer). A moment left out keeps the endpoint's own setting; with no plan at all,
# every call is made as the kit's loop makes it.
EFFORT_PLAN = dict(part.split("=", 1) for part in os.environ.get("EFFORT_PLAN", "").split(",") if "=" in part)
LEVELS = ["none", "minimal", "low", "medium", "high", "xhigh", "max"]
MAX_ROUNDS = int(os.environ.get("MAX_ROUNDS", "3"))  # times the work can be sent back
EMPTY_HANDED = 2  # times an answer is refused while nothing has been delivered
REVIEW_TURNS = int(os.environ.get("REVIEW_TURNS", "40"))  # model calls one review may take
REVIEW_SHARE = 0.25  # of the time left, at most, for one review
MIN_ROUND_SEC = 420  # no new round starts with less time than this before the wrap-up
IMAGE_TOKENS = 1_300  # what a picture costs in a prompt, roughly
KEEP_IMAGES = 6  # newest pictures kept when the conversation is shortened

# Dollars per million tokens (input, output, cached input): the price table fixed for the competition.
PRICES = {
    "gemini-4-carbon": (4.00, 20.00, 0.20),
    "gemini-4-neon": (3.00, 15.00, 0.15),
    "gemini-4-hydrogen": (1.50, 7.50, 0.075),
    "gemini-4-argon": (4.00, 20.00, 0.20),
    "gemini-3.8-flash": (1.50, 7.50, 0.15),
    "gemini-3.1-pro-preview": (2.00, 12.00, 0.20),
    "gemma-4-26b": (0.15, 0.60, 0.015),
    "gpt-oss-120b": (0.09, 0.36, 0.09),
    "glm-5.2": (1.40, 4.40, 0.14),
    "llama-4-maverick": (0.35, 1.15, 0.35),
}
MAX_COST = float(os.environ.get("MAX_COST", "0"))  # dollars per task; 0 means no limit

SYSTEM = """You are the engineer responsible for one job, working in a Linux container with no internet access. Your \
tools act inside it; bash starts in {workdir}.{mcp}

How the job is judged: a checker opens the files you deliver and tests them against the brief, the project documents \
and the codes they cite. Missing one hard limit (safety, code, clearance, capacity, a "shall") costs more than \
everything else you do well, so a compliant design comes first and a cheap or elegant one second.

How to work:
1. Read the whole brief. List every file it asks for, with the exact path, name and format.
2. Find the documents that govern. Folders hold superseded revisions, drafts and unrelated sheets: compare revision \
letters, dates and transmittals, and say in your deliverable which document you relied on. When two documents \
disagree, follow the later or the stricter one, and report the conflict.{look}{register}
4. Compute with code, never by hand, and keep the scripts. Carry units. Check each key number a second way.
5. Write every deliverable early, then improve it. Produce office and CAD formats with code, so they are real files of \
that format. In a report, give the answer first, then the basis: each figure with its document, sheet or page.
6. If the brief rewards a cheaper, shorter or lighter design, get a compliant one first. Then write a script that tries \
the alternatives, throws out every one that breaks a hard limit, and keeps the best.
7. Before you finish, open every deliverable again as the checker will.

You have about {minutes} minutes; the time left is shown after the results of your tools.

When the work is done, answer without calling a tool. Give the path of each file, the key results with units, what you \
assumed, and anything in the documents that the client must resolve. That answer is judged together with the files."""

LOOK_TEXT = """ Use look to see a drawing, scan or figure: the whole page first, then a box around the part you need. \
Do not trust a drawing's text layer alone."""

REGISTER_TEXT = """
3. Keep the requirements register with the register tool. Before you design, enter every requirement you can find: \
"hard" for limits that make the work unsafe, non-compliant or unusable when missed, "format" for paths, names, sheets, \
columns and units, "goal" for what should be as low or high as possible, "soft" for the rest. Give each one its \
source. For every hard and format entry write a check: a bash command that exits 0 only when the delivered files meet \
it. A check reads the deliverable itself and works the number out again; it never repeats a value you typed. Run them \
with run_checks as you go."""

REVIEWER = """You are the checking engineer. A colleague has finished a job, and nothing is issued until you have \
marked it up. You get the brief, the requirements register and the list of delivered files. Your tools act inside the \
same Linux container (bash starts in {workdir}, no internet).{mcp}{look}

Work independently:
- Open every deliverable, and the project documents behind the figures that matter most.
- Work the governing numbers out again from the source documents with your own script. Do not read the colleague's \
scripts first.
- Look for what a register misses: a limit nobody wrote down, a superseded document used as current, a part of the \
brief left out, a unit or rounding slip, two deliverables that disagree, a file that does not open or is in the wrong \
place.
- Do not create or change any file outside /tmp.

You have about {minutes} minutes. Finish with a JSON list and nothing else. One object for each finding, worst first:
[{{"severity": "must" or "should", "where": "file and place", "problem": "what is wrong, with your number and theirs", \
"fix": "what to do"}}]
Use "must" only for something you verified that breaks the brief, a code or a project document. Answer [] if the work \
can be issued."""

EMPTY = """Nothing has been delivered yet: no file has been created or changed, so as it stands the job scores zero. \
An imperfect deliverable scores more than none, and you have {minutes} minutes left. Read the project documents, write a \
first complete version of every file the brief asks for, at the exact path it names, then improve it. Answer again \
only when the files exist. (If the brief asks for no file at all, give your full answer again.)"""

SENT_BACK = """Your work came back with marks. Fix each one in the delivered files, or, if a mark is wrong, say why in \
your final answer. Change nothing that is already right. Never drop or loosen a check to make it pass: fix the work. \
Run the checks again before you finish.

{marks}"""

REGISTER_TOOLS = [
    base.tool(
        "register",
        "Enter, correct or drop requirements in the job's register. An entry with an id that exists replaces it.",
        ["entries"],
        entries={
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "id": {"type": "string", "description": "Short and stable, such as H3 or F1."},
                    "kind": {"type": "string", "enum": ["hard", "format", "soft", "goal"]},
                    "text": {"type": "string", "description": "The requirement, with its number and unit."},
                    "source": {"type": "string", "description": "Document, sheet, page or clause it comes from."},
                    "check": {
                        "type": "string",
                        "description": "Bash command that exits 0 only when the delivered files meet it.",
                    },
                    "drop": {"type": "boolean", "description": "Remove this entry."},
                },
                "required": ["id"],
            },
        },
    ),
    base.tool("run_checks", "Run every check in the register and show which entries hold.", []),
]
LOOK_TOOL = base.tool(
    "look",
    "Show a page of a PDF or a picture (png, jpg, tif, gif, bmp). Look at the whole page first, then pass box to zoom"
    " in on a detail, a title block or a table.",
    ["path"],
    path={"type": "string"},
    page={"type": "integer", "description": "From 1 (default 1)."},
    box={
        "type": "array",
        "items": {"type": "number"},
        "description": "Part to show, as fractions of the page: [left, top, right, bottom]. [0.5, 0.5, 1, 1] is the"
        " lower right quarter.",
    },
)


class Register:
  """The job's requirements, each with its source and the command that checks it."""

  ORDER = {"hard": 0, "format": 1, "goal": 2, "soft": 3}

  def __init__(self):
    self.entries: dict[str, dict[str, Any]] = {}

  def update(self, entries: Any) -> str:
    if isinstance(entries, str):
      entries = json.loads(entries)
    if isinstance(entries, dict):
      entries = [entries]
    added = changed = dropped = 0
    for new in entries:
      key = str(new.get("id", "")).strip()
      if not key:
        return "error: every entry needs an id"
      if new.get("drop"):
        dropped += self.entries.pop(key, None) is not None
        continue
      old = self.entries.get(key)
      entry = {**(old or {}), **{k: v for k, v in new.items() if k in ("kind", "text", "source", "check") and v}}
      if entry.get("kind") not in self.ORDER:
        entry["kind"] = "soft"
      if not entry.get("text"):
        return f"error: entry {key} needs a text"
      if old and old.get("check") != entry.get("check"):
        entry.pop("holds", None)
      self.entries[key] = entry
      added, changed = added + (old is None), changed + (old is not None)
    bare = [k for k, e in self.entries.items() if e["kind"] in ("hard", "format") and not e.get("check")]
    note = f" Still without a check: {', '.join(bare[:20])}." if bare else ""
    return f"{added} added, {changed} changed, {dropped} dropped; {len(self.entries)} entries now.{note}"

  def sorted(self) -> list[tuple[str, dict[str, Any]]]:
    return sorted(self.entries.items(), key=lambda kv: (self.ORDER[kv[1]["kind"]], kv[0]))

  def table(self, checks: bool = False) -> str:
    rows = []
    for key, e in self.sorted():
      state = {True: "holds", False: "FAILS"}.get(e.get("holds"), "not checked")
      row = f"{key} [{e['kind']}] {e['text']} (source: {e.get('source') or 'not given'}) - {state}"
      if checks and e.get("check"):
        row += f"\n    check: {e['check'][:400]}"
      rows.append(row)
    return "\n".join(rows)

  def failing(self, *kinds: str) -> list[str]:
    return [k for k, e in self.sorted() if e["kind"] in kinds and e.get("holds") is False]


def rank(effort: str | None) -> int:
  return LEVELS.index(effort) if effort in LEVELS else LEVELS.index("high")


class Plain(base.Agent):
  """The kit's reference loop, with nothing changed in how it works.

  Two things are added around it, for both this loop and Redline: a line in the log for every model turn, and the
  settings that test runs on small local models need (a tighter cap on tool results, extra request fields).
  """

  def __init__(self, session: taskbridge.Session):
    super().__init__(session)
    if REQUEST_EXTRA:
      self.effort = {**self.effort, "extra_body": REQUEST_EXTRA}
    self.turns, self.clock, self.label = 0, time.monotonic(), "turn"

  async def report(self, reply: base.Reply) -> None:
    await super().report(reply)
    self.turns += 1
    usage, now = reply.usage, time.monotonic()
    said = " ".join(base.visible(reply.text).split())[:160]
    await self.session.log(
        f"{self.label} {self.turns}: {reply.finish}, {int(now - self.clock)} s,"
        f" in {getattr(usage, 'prompt_tokens', None)}, out {getattr(usage, 'completion_tokens', None)},"
        f" thought {len(reply.reasoning or '')} chars, said {len(reply.text or '')} chars,"
        f" calls {[c.get('name') for c in reply.calls.values()]}" + (f" | {said}" if said else "")
    )
    self.clock = now

  async def run_tool(self, name: str, args: dict[str, Any]) -> str:
    result = await super().run_tool(name, args)
    if RESULT_CHARS and len(result) > RESULT_CHARS:
      result = base.clip(result, RESULT_CHARS) + (
          f"\n[shown up to {RESULT_CHARS} characters: read the part you need with head, tail, sed -n or grep]"
      )
    return result


class Desk(Plain):
  """The reference agent with pictures: shared by the engineer and the reviewer."""

  def __init__(self, session: taskbridge.Session):
    super().__init__(session)
    self.pictures: list[dict[str, Any]] = []  # waiting to be shown after the tool results
    self.sees = LOOK and SEES
    self.marked, self.ceiling, self.usual = False, None, dict(self.effort)
    self.spent = 0.0
    if LOOK:
      self.tools.append(LOOK_TOOL)

  async def report(self, reply: base.Reply) -> None:
    usage = reply.usage
    if usage is not None:
      cached = getattr(getattr(usage, "prompt_tokens_details", None), "cached_tokens", 0) or 0
      price = PRICES.get(base.MODEL.lower())
      if price:
        fresh = max((usage.prompt_tokens or 0) - cached, 0)
        self.spent += (fresh * price[0] + (usage.completion_tokens or 0) * price[1] + cached * price[2]) / 1e6
    await super().report(reply)

  async def run_tool(self, name: str, args: dict[str, Any]) -> str:
    if name != "look":
      return await super().run_tool(name, args)
    await self.session.log(f"look {json.dumps(args)[:200]}")
    try:
      path = self.path(str(args["path"]))
      data = await look.fetch(self.session, path)
      jpeg, about = look.render(
          data, posixpath.basename(path), taskbridge.positive_int(args.get("page"), 1), args.get("box")
      )
    except (look.LookError, taskbridge.TaskError, KeyError) as exc:
      return f"error: {exc}"
    except Exception as exc:  # pylint: disable=broad-exception-caught
      return f"error: {type(exc).__name__}: {exc}"
    if self.sees:
      self.pictures.append(look.message(jpeg, about.split("\n")[0]))
    return base.clip(about, 8_000)

  def speaks(self) -> bool:
    """Whether what this agent says now should stand as the job's final message if the run is cut short."""
    return False

  def moment(self) -> str:
    """Names where the job stands, for the effort plan."""
    if self.turns == 0:
      return "open"
    marked, self.marked = self.marked, False
    return "marks" if marked else "work"

  def think(self, effort: str) -> None:
    """Asks for `effort` on the calls that follow, in the way the endpoint takes it."""
    if not self.effort:  # the endpoint refused the setting earlier
      return
    self.effort = {**self.effort, "reasoning_effort": effort}
    extra = self.effort.get("extra_body") or {}
    kwargs = extra.get("chat_template_kwargs") or {}
    if "enable_thinking" in kwargs:  # a local model whose template has a switch instead of levels
      on = effort not in ("none", "off", "minimal")
      self.effort["extra_body"] = {**extra, "chat_template_kwargs": {**kwargs, "enable_thinking": on}}

  def pace(self) -> None:
    """Follows the effort plan, never above the level a runaway has brought the job down to."""
    if not self.effort or not (EFFORT_PLAN or self.ceiling):
      return
    want = EFFORT_PLAN.get(self.moment())
    if self.ceiling is not None and rank(want or self.usual.get("reasoning_effort")) > rank(self.ceiling):
      want = self.ceiling
    if want:
      self.think(want)
    else:
      self.effort = dict(self.usual)  # a moment the plan leaves out: as the endpoint is usually asked

  async def calm(self) -> None:
    """After a turn that was all thinking and no act: less effort from here on."""
    now = (self.effort or {}).get("reasoning_effort")
    kwargs = ((self.effort or {}).get("extra_body") or {}).get("chat_template_kwargs") or {}
    if "enable_thinking" in kwargs:  # a switch, not levels: off
      self.ceiling = "none"
    else:
      self.ceiling = LEVELS[max(rank(now) - 1, LEVELS.index("low"))]
    self.think(self.ceiling)
    await self.session.log(f"a whole turn went on thinking: effort {now} -> {self.ceiling}")

  def show_pictures(self) -> None:
    self.messages += self.pictures
    self.pictures = []

  def drop_pictures(self, keep: int) -> int:
    """Replaces all but the newest `keep` pictures with a line of text."""
    shown = [m for m in self.messages if isinstance(m.get("content"), list)]
    old = shown[: len(shown) - keep] if keep else shown
    for m in old:
      m["content"] = f"{m['content'][0]['text']} [shown earlier; look again if you need it]"
    return len(old)

  def estimate_prompt_tokens(self) -> int:
    pictures = [m for m in self.messages if isinstance(m.get("content"), list)]
    rest = [m for m in self.messages if not isinstance(m.get("content"), list)]
    return sum(len(json.dumps(m)) for m in rest) // 4 + IMAGE_TOKENS * len(pictures)

  async def remedy(self, error: str) -> bool:
    if self.sees and re.search(r"image|vision|multimodal|image_url", error, re.I) and self.drop_pictures(0):
      self.sees = False  # this endpoint takes no pictures: the text layer has to do
      await self.session.log("the model takes no pictures; going on with text only")
      return True
    return await super().remedy(error)

  async def compact(self, force: bool = False) -> bool:
    if self.drop_pictures(0 if force else KEEP_IMAGES):
      self.prompt_tokens = self.estimate_prompt_tokens()
      if self.prompt_tokens <= self.compact_at():
        return True
    return await super().compact(force)

  async def work(self, turns: int | None = None, until: float = 0) -> str | None:
    """Goes on with the conversation until the model answers without a tool call.

    Args:
      turns: Model calls allowed, or None.
      until: Seconds of task time that must stay when this ends.

    Returns:
      The answer, or None when time, turns or money ran out first.
    """
    nudges, head = 0, ""
    while True:
      left = self.session.time_left()
      if left is not None and left < max(self.finish_margin, until):
        return None
      if turns is not None:
        if turns <= 0:
          return None
        turns -= 1
      if MAX_COST and self.spent >= MAX_COST:
        await self.session.log(f"spent ${self.spent:.2f}, the limit for one task")
        return None
      self.pace()
      try:
        reply = await self.complete(head=head, reserve=max(self.finish_margin, until))
      except (base.OutOfTime, base.CutOff):
        return None
      arguments = [base.parse_arguments(call) for call in reply.calls.values()]
      if reply.text or reply.calls:
        self.messages.append(reply.message())
      text = base.visible(head + reply.text)
      if text and self.speaks():
        self.session.final_message = text
      if not reply.calls:
        if base.visible(reply.text) and reply.finish == "length":
          nudges, head = 0, head + reply.text
          self.messages.append({
              "role": "user",
              "content": "Your reply was cut off. Go on where it stopped, and put long content in files.",
          })
          continue
        if base.visible(reply.text) or nudges >= 2:
          return text
        nudges += 1
        if reply.finish == "length" and GUARD:  # the whole allowance went on thinking
          await self.calm()
          self.messages.append({
              "role": "user",
              "content": (
                  "Your last turn used its whole output allowance on thinking and did nothing. Settle on the next"
                  " step and take it now with one tool call; work in small steps from here."
              ),
          })
          continue
        self.messages.append({"role": "user", "content": "Go on with the job. When it is done, give your answer."})
        continue
      nudges, head = 0, ""
      for call, args in zip(reply.calls.values(), arguments):
        result = await self.run_tool(call["name"], args) if isinstance(args, dict) else args
        if reply.finish == "length" and isinstance(args, str):
          result += " Your reply hit the output limit; write large files in parts."
        self.messages.append({"role": "tool", "tool_call_id": call["id"], "content": result})
      left = self.session.time_left()
      if left is not None:
        self.messages[-1]["content"] += f"\n[{int(left // 60)} minutes left]"
      self.show_pictures()
      if self.prompt_tokens > self.compact_at():
        await self.compact()


# Never listed, copied or restored: caches, and the data folders of the applications some jobs run.
SKIP = "-not -path '*/__pycache__/*' -not -path '*/.apps_data/*' -not -path '*/.git/*'"
READS = re.compile(r"(^|[_.-])(get|list|read|search|find|view|show|fetch|query|describe|count|open|export|download)", re.I)


class Reviewer(Desk):
  """The second engineer. Sees the brief, the register and the files, never the first one's reasoning."""

  def __init__(self, session: taskbridge.Session):
    super().__init__(session)
    self.label = "review turn"
    # reads only: no write_file, no edit_file, and of the task's own tools only those that look things up
    self.tools = [t for t in self.tools if t["function"]["name"] in ("bash", "read_file", "look")]

  def moment(self) -> str:
    return "review"

  async def connect_mcp(self) -> str:
    text = await super().connect_mcp()
    keep = {name for name, (_, tool) in self.mcp.items() if READS.search(tool["name"])}
    self.mcp = {name: value for name, value in self.mcp.items() if name in keep}
    own = ("bash", "read_file", "look", "mcp_find", "mcp_call")
    self.tools = [t for t in self.tools if t["function"]["name"] in own or t["function"]["name"] in keep]
    return text if self.mcp else ""

  async def review(self, brief: str, register: Register, files: str, answer: str) -> list[dict[str, str]]:
    mcp = await self.connect_mcp()
    left = self.session.time_left()
    until = 0 if left is None else left * (1 - REVIEW_SHARE)
    self.finish_margin = min(base.FINISH_MARGIN_SEC, (left or 1e9) / 4)
    minutes = "30" if left is None else str(max(3, int(left * REVIEW_SHARE / 60)))
    self.messages = [
        {
            "role": "system",
            "content": REVIEWER.format(
                workdir=self.session.workdir, mcp=mcp, look=LOOK_TEXT if LOOK else "", minutes=minutes
            ),
        },
        {
            "role": "user",
            "content": (
                f"## Brief\n{brief}\n\n## Requirements register\n{register.table() or '(none was kept)'}\n\n"
                f"## Delivered files\n{files}\n\n## The colleague's covering note\n{answer[:6000]}"
            ),
        },
    ]
    text = await self.work(REVIEW_TURNS, until)
    if text is None:
      self.messages.append({"role": "user", "content": "Time is up. Give your JSON list of findings now."})
      try:
        text = base.visible((await self.complete(tool_choice="none", reserve=30, head=None)).text)
      except Exception as exc:  # pylint: disable=broad-exception-caught
        await self.session.log(f"review ended without findings: {str(exc)[:200]}")
        return []
    return parse_findings(text)


def parse_findings(text: str) -> list[dict[str, str]]:
  """Reads the reviewer's JSON list, forgiving a code fence or a sentence around it."""
  for start in [m.start() for m in re.finditer(r"\[", text)]:
    try:
      found, _ = json.JSONDecoder().raw_decode(text[start:])
    except ValueError:
      continue
    if isinstance(found, list) and all(isinstance(f, dict) for f in found):
      return [
          {k: str(f.get(k, "")) for k in ("severity", "where", "problem", "fix")} for f in found if f.get("problem")
      ]
  return []


class Redline(Desk):
  """The engineer in charge of the job."""

  def __init__(self, session: taskbridge.Session):
    super().__init__(session)
    self.register = Register()
    self.versions: list[tuple[tuple[int, int, int], int, str]] = []  # (marks), round, answer
    if REGISTER:
      self.tools += REGISTER_TOOLS

  def speaks(self) -> bool:
    return not self.versions  # once a round is closed, its covering note stands until the next one is

  # -- the job -----------------------------------------------------------------

  async def run(self) -> str:
    session = self.session
    await session.exec("mkdir -p /tmp/.redline && touch /tmp/.redline/start")
    mcp = await self.connect_mcp()
    left = session.time_left()
    self.finish_margin = base.FINISH_MARGIN_SEC if left is None else min(base.FINISH_MARGIN_SEC, max(left, 0) / 4)
    brief = session.instruction
    if SURVEY:
      found = await survey.survey(session, self.roots())
      if found:
        brief += (
            "\n\n---\nThe project folder, surveyed for you (size, contents and any revision or status marks in"
            f" brackets):\n{found}"
        )
    self.messages = [
        {
            "role": "system",
            "content": SYSTEM.format(
                workdir=session.workdir,
                mcp=mcp,
                minutes=int(left / 60) if left else "unlimited",
                look=LOOK_TEXT if LOOK else "",
                register=REGISTER_TEXT if REGISTER else "\n3. Note every requirement before you design.",
            ),
        },
        {"role": "user", "content": brief},
    ]
    for turn in range(MAX_ROUNDS + 1):
      answer = await self.insist(await self.work())
      if answer is None:
        return await self.close("Time is almost up.")
      session.final_message = answer or session.final_message
      marks, sheet = await self.mark_up(answer, last=turn == MAX_ROUNDS)
      await self.keep(marks, turn, answer)
      left = session.time_left()
      if not sheet or turn == MAX_ROUNDS or (left is not None and left < self.finish_margin + MIN_ROUND_SEC):
        break
      self.messages.append({"role": "user", "content": SENT_BACK.format(marks=sheet)})
      self.marked = True
    return await self.issue()

  async def insist(self, answer: str | None) -> str | None:
    """Sends the engineer back to work while there is an answer but nothing delivered."""
    for _ in range(EMPTY_HANDED if GUARD else 0):
      if answer is None or self.versions or self.mcp or await self.files():
        break
      left = self.session.time_left()
      await self.session.log("an answer, but no file: sent back to work")
      self.messages.append(
          {"role": "user", "content": EMPTY.format(minutes="plenty of" if left is None else int(left // 60))}
      )
      self.marked = True
      answer = await self.work()
    return answer

  def roots(self) -> list[str]:
    """The folders worth surveying: the working directory and any the brief names."""
    named = re.findall(r"(?<![\w.])(/(?:app|filesystem|data|workspace|project|home|mnt|srv)[\w./-]*)", self.session.instruction)
    found = [self.session.workdir]
    for path in named:
      top = "/" + path.strip("/").split("/")[0]
      if not any(top == r or top.startswith(r.rstrip("/") + "/") for r in found):
        found.append(top)
    return found[:4]

  # -- the register ------------------------------------------------------------

  async def run_tool(self, name: str, args: dict[str, Any]) -> str:
    if name == "register" and REGISTER:
      try:
        result = self.register.update(args.get("entries") or [])
      except (ValueError, AttributeError, TypeError) as exc:
        result = f"error: entries is a list of objects ({exc})"
      await self.session.log(f"register: {result}")
      return result
    if name == "run_checks" and REGISTER:
      return await self.run_checks()
    return await super().run_tool(name, args)

  async def run_checks(self) -> str:
    """Runs every check command and returns what holds and what does not."""
    lines, ran = [], 0
    for key, entry in self.register.sorted():
      if not entry.get("check"):
        continue
      ran += 1
      try:
        result = await self.session.exec(entry["check"], 180)
      except taskbridge.TaskError as exc:
        result = {"exit_code": 1, "output": str(exc)}
      entry["holds"] = result["exit_code"] == 0
      if not entry["holds"]:
        said = (result.get("output") or "").strip()[-600:]
        lines.append(f"{key} [{entry['kind']}] FAILS: {entry['text']}\n    {said or 'exit code ' + str(result['exit_code'])}")
    fails = len(lines)
    await self.session.log(f"checks: {ran - fails} of {ran} hold")
    if not ran:
      return "The register has no checks yet. Give every hard and format entry one."
    return f"{ran - fails} of {ran} checks hold.\n" + "\n".join(lines)

  # -- marking up --------------------------------------------------------------

  async def files(self) -> list[str]:
    """Files created or changed since the job began."""
    where = " ".join(shlex.quote(r) for r in self.roots())
    result = await self.session.exec(
        f"find {where} -type f -newer /tmp/.redline/start {SKIP} -printf '%s %p\\n' 2>/dev/null | sort -k2 | head -400",
        60,
    )
    return [l for l in (result.get("output") or "").splitlines() if re.match(r"\d+ /", l)]

  async def mark_up(self, answer: str, last: bool) -> tuple[tuple[int, int, int], str]:
    """Checks the finished work.

    Args:
      answer: The engineer's covering note.
      last: Whether no round is left, so a review would change nothing.

    Returns:
      (failing hard checks, failing format checks, review findings marked
      "must"), and the marks as text for the engineer ("" when it can be issued).
    """
    sheet, must = [], 0
    files = await self.files()
    if not files and not self.versions and not self.mcp:
      return (99, 99, 99), (
          "No file has been written yet. If the brief asks for files, write every one of them now, at the paths it"
          " names. If it asks for nothing but your answer, say so and give the answer again in full."
      )
    if REGISTER:
      checked = await self.run_checks()
      hard, form = self.register.failing("hard"), self.register.failing("format")
      if hard or form:
        sheet.append("Checks that do not hold:\n" + checked)
      bare = [k for k, e in self.register.sorted() if e["kind"] == "hard" and not e.get("check")]
      if not self.register.entries:
        sheet.append("The register is empty. Enter the brief's requirements, each with a check, and run them.")
      elif bare and not self.versions:
        sheet.append(f"Hard requirements nobody has checked: {', '.join(bare)}. Write a check for each, and run it.")
    else:
      hard, form = [], []
    left = self.session.time_left()
    if REVIEW and not last and (left is None or left > self.finish_margin + 2 * MIN_ROUND_SEC):
      await self.stash("before-review")
      reviewer = Reviewer(self.session)
      findings = await reviewer.review(
          self.session.instruction, self.register, "\n".join(files), answer
      )
      self.spent += reviewer.spent
      await self.unstash("before-review")  # the reviewer changes nothing, whatever it did
      must = sum(f["severity"].lower() == "must" for f in findings)
      await self.session.log(f"review: {len(findings)} findings, {must} of them must be fixed")
      if must or (findings and not self.versions):
        sheet.append(
            "The checking engineer's marks:\n"
            + "\n".join(
                f"{n}. [{f['severity']}] {f['where']}: {f['problem']} Fix: {f['fix']}"
                for n, f in enumerate(findings[:20], 1)
            )
        )
    return (len(hard), len(form), must), "\n\n".join(sheet)

  # -- versions ----------------------------------------------------------------

  async def stash(self, name: str) -> None:
    """Keeps a copy of every file the job has written so far, with its checksum."""
    paths = [l.split(" ", 1)[1] for l in await self.files()]
    await self.session.write_file(f"/tmp/.redline/{name}.list", "".join(p + "\n" for p in paths))
    await self.session.exec(
        f"cd / && tar -cf /tmp/.redline/{name}.tar -T /tmp/.redline/{name}.list --ignore-failed-read 2>/dev/null;"
        f" xargs -r -d '\\n' -a /tmp/.redline/{name}.list sha256sum -- > /tmp/.redline/{name}.sums 2>/dev/null; true",
        300,
    )

  async def unstash(self, name: str) -> None:
    """Puts the job's files back as they were at `stash(name)`.

    Only files that differ are written, and files that appeared since are removed, so a file nobody touched (an
    application's own data, say) is never rewritten under a running program.
    """
    where = " ".join(shlex.quote(r) for r in self.roots())
    result = await self.session.exec(
        f"cd / && n=/tmp/.redline/{name} && [ -f $n.tar ] || exit 0;"
        " sha256sum -c $n.sums 2>/dev/null | sed -n 's/: FAILED.*$//p' | sed 's|^/||' > $n.back;"
        " [ -s $n.back ] && tar -xf $n.tar -C / -T $n.back 2>/dev/null;"
        f" find {where} -type f -newer $n.tar {SKIP} 2>/dev/null | grep -vxFf $n.list > $n.new;"
        " [ -s $n.new ] && xargs -r -d '\\n' -a $n.new rm -f --;"
        " echo \"$(wc -l < $n.back) put back, $(wc -l < $n.new) removed\"",
        300,
    )
    said = (result.get("output") or "").strip()
    if said and not said.startswith("0 put back, 0 removed"):
      await self.session.log(f"{name}: {said[-120:]}")

  async def keep(self, marks: tuple[int, int, int], turn: int, answer: str) -> None:
    await self.stash(f"round-{turn}")
    self.versions.append((marks, turn, answer))
    await self.session.log(f"round {turn}: hard {marks[0]}, format {marks[1]}, review {marks[2]}, spent ${self.spent:.2f}")

  async def issue(self) -> str:
    """Issues the version with the fewest marks, the latest one among equals."""
    marks, turn, answer = min(self.versions, key=lambda v: (v[0][0], v[0][1], -v[1]))
    if turn != self.versions[-1][1]:
      await self.unstash(f"round-{turn}")
      await self.session.log(f"round {turn} is issued: later rounds broke something")
    self.session.final_message = answer
    return answer

  async def close(self, why: str) -> str:
    """Ends the job when time or money runs out, on the best version there is."""
    text = await self.finish(why)
    if self.versions and REGISTER and self.register.entries:
      await self.run_checks()
      now = (len(self.register.failing("hard")), len(self.register.failing("format")))
      best = min(self.versions, key=lambda v: (v[0][0], v[0][1], -v[1]))
      if best[0][:2] < now:
        await self.unstash(f"round-{best[1]}")
        await self.session.log(f"round {best[1]} is issued: the last changes broke something")
        return best[2]
    return text

  async def compact(self, force: bool = False) -> bool:
    before = len(self.messages)
    done = await super().compact(force)
    if done and len(self.messages) < before and self.register.entries and len(self.messages) > 2:
      notes = self.messages[2]
      if isinstance(notes.get("content"), str):  # the register survives a summary word for word
        notes["content"] += "\n\nThe requirements register as it stands:\n" + self.register.table()
    return done


def shorten_clock(session: taskbridge.Session) -> None:
  """Makes the task end after MAX_MINUTES for this harness, if that is sooner than the task's own limit."""
  if not MAX_MINUTES:
    return
  import time  # pylint: disable=g-import-not-at-top

  end, clock = time.monotonic() + MAX_MINUTES * 60, session.time_left

  def time_left() -> float:
    left, ours = clock(), end - time.monotonic()
    return ours if left is None else min(left, ours)

  session.time_left = time_left


async def solve(session: taskbridge.Session) -> str:
  shorten_clock(session)
  if not (SURVEY or LOOK or REGISTER or REVIEW or GUARD):
    return await Plain(session).run()  # the kit's own loop, for comparison
  try:
    return await Redline(session).run()
  except Exception as exc:  # pylint: disable=broad-exception-caught
    # Whatever went wrong in the extras, the job still has to be delivered: go on with the plain loop.
    await session.log(f"redline stopped ({type(exc).__name__}: {str(exc)[:300]}); going on with the plain loop")
    left = session.time_left()
    if left is not None and left < 120:
      return session.final_message
    return await Plain(session).run()
