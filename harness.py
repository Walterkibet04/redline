# Copyright 2026 Walter Kibet
# SPDX-License-Identifier: Apache-2.0
"""Redline: an engineering agent that marks up its own work before it issues it.

`base.Agent` is the kit's reference loop (Apache 2.0, unchanged). Redline adds
five things an engineering office has and a coding agent lacks. Each can be
switched off, so every one of them can be measured on its own:

  SURVEY    the document list: what is in the folder, read without the model
  LOOK      eyes: drawings rendered to pictures, whole sheet first, then zoom
  REGISTER  the requirements register: every limit written down with its source
            and a command that checks it; work with a failing hard limit does
            not leave the office
  REVIEW    a second engineer who sees the brief, the register and the files,
            but not how the first one got there
  LEDGER    where the brief asks for a requirements register of its own, every
            row of the one handed in is looked up in the project documents
"""

from __future__ import annotations

import hashlib
import json
import os
import posixpath
import re
import shlex
import time
from typing import Any

import base
import brief
import ledger
import look
import survey
import taskbridge


def on(name: str, usual: str = "1") -> bool:
  return os.environ.get(name, usual).strip().lower() not in ("0", "false", "off", "no")


SURVEY, LOOK, REGISTER, REVIEW, LEDGER = (on(n) for n in ("SURVEY", "LOOK", "REGISTER", "REVIEW", "LEDGER"))
# The smaller rules: no answer is accepted while nothing has been delivered, a turn that is all thinking brings the
# effort down, and a call repeated with the same result is pointed out.
GUARD = on("GUARD")
# Trim a full conversation in one step down to LOW_WATER of its limit, not a little on every turn: what comes before
# the trimmed part then stays word for word the same for many turns, so the endpoint's prompt cache keeps serving it.
STEADY = on("STEADY")
LOW_WATER = float(os.environ.get("LOW_WATER", "0.7"))
STEADY_KEEP = 4  # tool results at the end of the conversation that a trim never touches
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
# When the job is asked for its deliverable, while there is none: after this many model turns or this share of the time
# (or of the model tokens the job may use), whichever comes first. At the first pair for a first version, before the
# analysis; at the next two for a complete one. "0" switches the reminders off, and the hold point with them.
ISSUE_BY = [
    (int(a), float(b))
    for a, b in (part.split(",") for part in os.environ.get("ISSUE_BY", "25,0.15;60,0.35;90,0.5").split(";") if "," in part)
]
# Once there is a deliverable: the turns, or the share of the time, tokens or calls, after which one that nobody has
# written again is pointed out, so that a first version does not end up as the last. "0" switches this off.
RENEW = [float(n) for n in os.environ.get("RENEW", "30,0.2").split(",")]
# The hold point, for a job that reads on through the reminders: from here until the deliverable exists the results of
# its calls are cut short. It also comes when no more than HOLD_PACE turns fit in the time or the tokens left. "0"
# switches it off.
HOLD_AT = [float(n) for n in os.environ.get("HOLD_AT", "120,0.6").split(",")] if ISSUE_BY else [0.0]
HOLD_PACE = 5
HOLD_CHARS = 1_500
HOLD_TURNS = 40  # at most, so that a brief read wrongly never blocks a job; a large package has taken 21
REGISTER_BY = (15, 45)  # turns after which an empty register is pointed out
# A busy or failing endpoint is waited out for about forty minutes. The kit's loop gives up after four, and a job has
# hours.
WAITS = base.RETRY_WAITS + (240,) * 9
REVIEW_TURNS = int(os.environ.get("REVIEW_TURNS", "40"))  # model calls one review may take
REVIEW_SHARE = 0.25  # of the time left, at most, for one review
# Hands the reviewer the brief's rules as a numbered list, picked out by a script, to settle one by one.
RULES = on("RULES", "0")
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
# Model tokens one job may use: input and output together, input served from a cache included. The competition's own
# limit is 100 million a job. This one comes first, so the job is closed properly, with room for the closing calls and
# for calls that broke off before their usage was reported. 0 means no limit.
MAX_TOKENS = float(os.environ.get("MAX_TOKENS", "90e6"))
# Model calls one job may use, notes and review included, for an endpoint that gives so many a day. 0 means no limit,
# and then the model hears nothing about it.
MAX_CALLS = int(os.environ.get("MAX_CALLS", "0"))
LATE = 0.8  # of MAX_TOKENS or MAX_CALLS: from here on no review starts, and every turn says how many more there can be

SYSTEM = """You are the engineer responsible for one job, working in a Linux container with no internet access. Your \
tools act inside it; bash starts in {workdir}.{mcp}

How the job is judged: a checker opens the files you deliver and tests them against the brief, the project documents \
and the codes they cite. Missing one hard limit (safety, code, clearance, capacity, a "shall") costs more than \
everything else you do well, so a compliant design comes first and a cheap or elegant one second.

How to work:
1. Read the whole brief. List every file it asks for, with the exact path, name and format.
2. Issue first, then improve. Before the analysis, produce every file the brief asks for, from its templates where it \
gives any: complete in format (each sheet, column, key and section), with your best guess for what is not known yet. \
Use one script that takes your results from one file and builds each deliverable in its own step, so that an error in \
one does not cost the others. Run it and open what came out. From then on whatever you settle goes into the results \
and the script runs again: what is on disk is never further behind than your last step. Keep a list of the guesses, \
and leave none at the end. This is about files: send, submit or post nothing before it is final.
3. Find the documents that govern. Folders hold superseded revisions, drafts and unrelated sheets: compare revision \
letters, dates and transmittals, and say in your deliverable which document you relied on. When two documents \
disagree, follow the later or the stricter one, and report the conflict.{look}{register}
5. Compute with code, never by hand, and keep the scripts. Carry units. Check each key number a second way.
6. Produce office and CAD formats with code, so they are real files of that format. In a report, give the answer first, \
then the basis: each figure with its document, sheet or page.
7. When the job is to check, verify, approve or answer something, decide as the engineer of record:
   - The procedure, standard or clause that governs is your list. Go through it item by item: each determination it \
asks for, each condition (also the ones that hold), each duty, with who owed it to whom and whether the record shows it \
done.
   - Take each condition at the moment it has to hold. Work out from the diagrams and the other rules what will be \
open, closed, energised, filled or built at that moment, and whether the condition can hold then. A test or a \
confirmation from another day and another state does not carry over, and two rules that are each met on paper can still \
exclude each other: say so, and say what the rules offer as the way out.
   - Decide on the record. Where it lacks something the rule needs, the answer is the one the rule gives for that case \
(inconclusive, withheld, not verified, flagged, carried as it stands), with what is missing and who has to supply it. \
An assumed or derived figure, the nearest match or a value from another reference does not replace it, not even marked \
as indicative.
   - Check the premise before the arithmetic: where the thing is, what has been built above, below and around it \
since, who may authorise it, and whether each cited revision and date is the one on the document itself. Where the \
premise fails, settle it from the record and carry it through every check that rests on it: a conflict noted in one \
paragraph, with the rest of the work still standing on the old premise, is not settled.
   - Settle what the rules settle; do not pass it up as a question.
   - An all-clear needs more proof than a refusal. Before you write that nothing stands in the way, try to break it \
from every document you have: what feeds, holds, drains or controls what, and what has to come first.
   - Say what follows: what may go ahead, what is held and until what, who has to act, what your figures leave out. \
Then walk through the steps you ask for in their order, with the state of the plant at each one: is it possible, and do \
the rules allow it, when its turn comes? Whatever bears on the decision goes into the document, not only into your \
closing answer.
8. If the brief rewards a cheaper, shorter or lighter design, get a compliant one first. Then write a script that tries \
the alternatives, throws out every one that breaks a hard limit, and keeps the best.
9. Before you finish, open every deliverable again as the checker will. Then read the brief once more, sentence by \
sentence, and find for each rule in it the place in the files that meets it.

You have about {minutes} minutes; the time left is shown after the results of your tools.{calls} One reply carries about \
{limit} tokens (some {lines} lines of code): a longer tool call is cut off and lost, so write a long file in parts, or \
with a short program that generates it.

When the work is done, answer without calling a tool. Give the path of each file, the key results with units, what you \
assumed, and anything in the documents that the client must resolve. That answer is judged together with the files."""

CALLS_TEXT = """ You also have {calls} replies in all, and no more: plan the job for them, and put tool calls that do \
not depend on each other into one reply."""

LOOK_TEXT = """ Use look to see a drawing, scan or figure: the whole page first, then a box around the part you need. \
Do not trust a drawing's text layer alone."""

REGISTER_TEXT = """
4. Keep the requirements register with the register tool. Before you design, enter every requirement you can find: \
"hard" for limits that make the work unsafe, non-compliant or unusable when missed, "format" for paths, names, sheets, \
columns and units, "goal" for what should be as low or high as possible, "soft" for the rest. Give each one its \
source. For every hard and format entry write a check: a bash command that exits 0 only when the delivered files meet \
it. A check reads the deliverable itself and works the number out again; it never repeats a value you typed. Run them \
with run_checks as you go."""

LEDGER_TEXT = """
   This job also hands in a requirements register of its own ({name}). The register tool does not write it: you do. \
Each of its rows is looked up, and a requirement the design meets earns nothing when no row shows it in a form that \
can be traced. Fill it as you read, not at the end: after each document, add its rows to the file while the clause \
numbers are in front of you. The brief's own rules for the register come first; where it is silent:
   - One requirement in a row: one document by its number, that document's own clause, one value. A clause that sets \
three limits takes three rows. When two documents carry the same requirement (a standard and the project criteria, a \
survey and a model), each gets its own row; never name both in one.
   - The value is the figure the clause prints, as a decimal number with its unit (15.5 ft, not 15'-6"): not your \
result, not your working, not "see sheet". From a table, name the table, the line and its figure.
   - Where a document has no clause numbers, name the place in its own words: "response", "note 4", "row 27, cost cap".
   - Not only limits. Also the rule behind each calculation, each table or catalogue line a number comes from, each \
dimension corrected by an RFI, a survey or a model, each cap on cost, count or time.
   - Nothing from a superseded document, another building, or a clause you have not opened.
   Put the rows the design rests on first. run_checks looks the register up as well."""

LEDGER_MARKS = """The requirements register you hand in, {path}, was looked up row by row in the project documents \
({rows} rows). These rows a reader cannot trace:
{found}
Correct or split them, unless the brief allows them as they are; a document listed last needs a row only if your \
design rests on it."""

LEDGER_NONE = {
    "missing": "The brief asks for a requirements register ({name}), and none has been written yet.",
    "empty": "The requirements register {path} holds no row yet, or no header with a document and a clause column.",
    "bare": "The requirements register {path} holds no row yet.",
    "unreadable": "The requirements register {path} cannot be opened as the file its name says it is. Write it again.",
}

LEDGER_REVIEW = """
- The brief asks for a requirements register, and each of its rows will be looked up. Check the rows behind the \
governing numbers at their source: document, clause, value. Then name the rules, table lines, corrections and caps the \
design rests on that no row shows."""

RULES_REVIEW = """
- The brief's rules are also listed one by one, as a script picked them out. Settle every one of them, and begin your \
list with one more object that says how: {"met": [numbers], "not_tested": [numbers]}."""

REVIEWER = """You are the checking engineer. A colleague has finished a job, and nothing is issued until you have \
marked it up. You get the brief, the requirements register and the list of delivered files. Your tools act inside the \
same Linux container (bash starts in {workdir}, no internet).{mcp}{look}

Work independently:
- Open every deliverable, and the project documents behind the figures that matter most.
- Go through the brief sentence by sentence. For each rule in it, however small, find the place in the files that \
meets it, and test the file with a script where that is possible: one rule passed over can cost the whole job.
- Work the governing numbers out again from the source documents with your own script. Do not read the colleague's \
scripts first.
- Look for what a register misses: a limit nobody wrote down, a superseded document used as current, a part of the \
brief left out, a unit or rounding slip, two deliverables that disagree, a file that does not open or is in the wrong \
place.
- If the job checks, verifies, approves or answers something, hold it against the governing procedure item by item. \
Look for a determination or a condition passed over, a figure or a conclusion the record does not carry, a premise \
nobody checked against the latest drawings and field records, or one found false and not carried through the rest, a \
condition that cannot hold at the moment it is needed, a next step that is not possible or not allowed when its turn \
comes, a duty or a permission not followed up, a question passed up that the rules settle, and a consequence left \
unsaid. If the answer is that nothing stands in the way, try to break it \
yourself before you let it pass.{ledger}{rules}
- Do not create or change any file outside /tmp.

You have about {minutes} minutes and {turns} replies: put tool calls that do not depend on each other into one reply. \
Finish with a JSON list and nothing else. One object for each finding, worst first:
[{{"severity": "must" or "should", "where": "file and place", "problem": "what is wrong, with your number and theirs", \
"fix": "what to do"}}]
Use "must" only for something you verified that breaks the brief, a code or a project document. Answer [] if the work \
can be issued."""

EMPTY = """Nothing has been delivered yet: no file has been created or changed, so as it stands the job scores zero. \
An imperfect deliverable scores more than none, and you have {minutes} minutes left. Read the project documents, write a \
first complete version of every file the brief asks for, at the exact path it names, then improve it. Answer again \
only when the files exist. (If the brief asks for no file at all, give your full answer again.)"""

EMPTY_NAMED = """The job is not issued: {path} {state}, so as it stands it scores zero. An imperfect deliverable \
scores more than none, and you have {minutes} minutes left. Write a first complete version of it now, at exactly \
that path and in the format the brief asks for, then improve it. Answer again only when it is there."""

ISSUE_FIRST = """
[{clock}, and {path} {state}. Issue the first version now, before the analysis: from the brief's templates where it \
gives any, complete in format, with your best guess where a number is still missing. It takes a call or two, and from \
then on every result goes straight into it.]"""

ISSUE_NOW = """
[{clock}, and {path} {state}. Issue a first complete version of it now from what you \
already know: every file, sheet and field the brief asks for, valid in format, with your best current numbers. Then \
go on improving it in place. A job that ends before its deliverable exists scores zero, whatever the working behind \
it is worth.]"""

ISSUE_LATE = """
[{clock}, and {path} {state}. Stop the analysis here. Next steps, in this order: write it complete and valid, open it \
again as the checker will, and only then go back to refining. The job goes on hold if it is not there soon.]"""

UNREGISTERED = """
[{turns} turns in, the requirements register is empty. Enter with one register call every requirement you have read so \
far: id, kind, text with its number and unit, source. Older results drop out of this conversation as it grows; what \
stands in the register is given back to you.]"""

HOLD = """Hold point. {clock}, and {path} {state}. A job that ends like this scores zero, whatever the working \
behind it is worth, so reading and analysis stop here. With your next call write every file the brief asks for: \
complete in format (each sheet, column, key and section), with the best numbers you have. Where a number is still \
missing, put your best estimate and list it as open. Build each file in its own step, so that an error in one does not \
cost the others, and pack what there is.{how} Until the file is there, what your calls return is cut to \
{chars} characters; after that it comes in full again, and you improve the file in place."""

HELD = """
[on hold: {path} {state}. Write it now, each file in its own step, and pack what there is; what calls return is cut to \
{chars} characters until it is there.]"""

OUTDATED = """
[{path} has not been written again for {turns} turns. Put into it now whatever you have settled since, so that it holds \
your results and not your first guesses. Then go on.]"""

RELEASED = """
[{path} is there: the hold is lifted, and what your calls return comes in full again. Open it once as the checker \
will, then go on improving it in place.]"""

UNISSUED = """

Where the job stands, as the harness sees it: {turns} turns in, {path} {state}. A first complete version of it comes \
before any more reading or analysis."""

HANDOVER = """No closing summary was written before the job ended. What stands, as the harness recorded it:
{facts}"""

SHAM = """The job is not issued as the brief asks: {path} {state}. A checker opens the file with the program for \
its format and fails on anything else. You have {minutes} minutes left. Keep what you wrote, and write the file \
again at exactly that path with a tool that produces the real format: {tool}. Open it once to see that it reads \
back, then answer."""

WRONG_TOOL = """error: nothing was written. {name} writes plain text, and a .{kind} file is not text: a checker \
opens it with the program for that format and fails on anything else. Build {path} in bash with {tool}, then open \
it once to see that it reads back."""

PLAIN_TEXT = """No tool can be called at this point, and nothing you call will run. Answer in plain text, now."""

STATES = {
    "missing": "does not exist yet",
    "stale": "still holds what it held when the job began",
    "sham": "is not what its name says",
}
FOLDER_STATES = {
    "missing": "has no file in it yet",
    "stale": "holds only what was there when the job began",
    "sham": "holds a file that is not what its name says",
}
GOAL_SUMS = "/tmp/.redline/goal.sums"  # in the task container: what the deliverable held at the start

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
    self.paces: list[float] = []  # seconds the last few turns took, tools included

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
    self.paces, self.clock = (self.paces + [now - self.clock])[-5:], now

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
    self.order = ""  # said to the model on its own, after the tool results
    self.recent: list[str] = []  # the last few calls and what they returned, to notice a loop
    self.returns: list[str] = []  # what the last few calls returned, whatever was asked
    self.cut_run = 0  # tool calls in a row that were cut off at the output limit
    self.spent, self.tokens, self.calls = 0.0, 0.0, 0
    if LOOK:
      self.tools.append(LOOK_TOOL)

  async def stream(
      self, messages: list[dict[str, Any]], tool_choice: str, reserve: float, head: str | None = None
  ) -> base.Reply:
    """One model call. Asked for text only (its notes, a summary, the findings), some models call a tool all the same."""
    reply = await super().stream(messages, tool_choice, reserve, head)
    if tool_choice != "none" or not GUARD or not reply.calls or base.visible(reply.text):
      return reply
    await self.report(reply)
    self.book(reply)
    await self.session.log("asked for text, and a tool was called: asked once more")
    return await super().stream([*messages, {"role": "user", "content": PLAIN_TEXT}], tool_choice, reserve, head)

  async def record(self, reply: base.Reply) -> None:
    await super().record(reply)
    self.book(reply)

  def book(self, reply: base.Reply) -> None:
    """Counts one answered call and its tokens against what the job may use."""
    self.calls += 1
    usage = reply.usage
    if usage is None:  # an endpoint that reports nothing: the conversation's own size has to do
      self.tokens += self.prompt_tokens
    else:  # some endpoints leave the thinking out of the output and count it in the total only
      parts = (usage.prompt_tokens or 0) + (usage.completion_tokens or 0)
      self.tokens += max(parts, getattr(usage, "total_tokens", 0) or 0)

  def running_out(self) -> bool:
    """Whether most of the job's model tokens or calls are used."""
    return bool(MAX_TOKENS and self.tokens >= LATE * MAX_TOKENS or MAX_CALLS and self.calls >= LATE * MAX_CALLS)

  def kept_back(self) -> int:
    """Model calls kept for the closing answer."""
    return 1

  def calls_left(self) -> int:
    """How many more turns the job's model calls allow."""
    return max(0, MAX_CALLS - self.kept_back() - self.calls)

  def turns_left(self) -> str:
    """Said under every turn's results once the job's model tokens or calls are running out."""
    if not self.running_out():
      return ""
    turns = max(0, int((MAX_TOKENS - self.tokens) // max(self.prompt_tokens, 1))) if MAX_TOKENS else MAX_CALLS
    turns = min(turns, self.calls_left()) if MAX_CALLS else turns
    return f"\n[about {turns} more turns fit in what this job may use: finish within them, the deliverable first]"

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
    result = await self.use(name, args)
    if GUARD:
      key = hashlib.sha1(json.dumps([name, args, result[:4000]], sort_keys=True, default=str).encode()).hexdigest()
      self.recent = (self.recent + [key])[-8:]
      same = self.recent.count(key)
      if same >= 3:
        if same == 3:
          await self.session.log(f"the same {name} call with the same result a third time: pointed out")
        result += (
            f"\n[This exact call has now returned this exact result {same} times in your last {len(self.recent)}"
            " calls. Repeating it changes nothing. Decide what the result tells you and take a different step.]"
        )
      elif len(result) > 40:  # a reworded call that comes back with the same answer is the same step
        back = hashlib.sha1((name + result[:4000]).encode()).hexdigest()
        self.returns = (self.returns + [back])[-10:]
        if self.returns.count(back) >= 4:
          if self.returns.count(back) == 4:
            await self.session.log(f"four {name} calls in the last ten came back the same: pointed out")
          result += (
              f"\n[{self.returns.count(back)} of your last {len(self.returns)} calls returned exactly this, though"
              " you worded them differently. There is nothing more behind it: use what it says, or read the source"
              " another way (the whole file once, a different tool, a picture of the page).]"
          )
    return result

  async def use(self, name: str, args: dict[str, Any]) -> str:
    """Runs one tool: `look` here, the rest as the kit's loop does."""
    if GUARD and name in ("write_file", "edit_file"):
      kind = brief.packed(str(args.get("path") or ""))
      if kind:  # text typed into a file named .docx is not a Word file, and the grader opens it as one
        await self.session.log(f"{name} to a .{kind} path: refused, it writes text")
        return WRONG_TOOL.format(name=name, kind=kind, path=args.get("path"), tool=brief.PACKED[kind])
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

  async def tick(self) -> str:
    """Called after every round of tool results; what it returns is added under them."""
    return ""

  def part_lines(self) -> int:
    """About how many lines of code fit in one reply with room to spare."""
    return max(20, self.output_ceiling // 40)

  def cut_note(self) -> str:
    """What to say under a tool call that was cut off at the output limit; firmer when it happens again."""
    lines = self.part_lines()
    if self.cut_run <= 1:
      return (
          f" The call was cut off at the output limit of about {self.output_ceiling} tokens, so nothing ran. Send long"
          f" content in parts of at most {lines} lines: the first part with > and the rest with >>."
      )
    return (
        f" Cut off again: {self.cut_run} calls in a row have done nothing. Do not send it whole another time. Either"
        f" write it in parts of at most {lines} lines (> for the first, >> to append the rest), or write a short"
        " program that builds the content with loops instead of typing it out."
    )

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
    if force or not STEADY:
      return await super().compact(force)
    # The kit's loop trims one old result on every turn once the limit is reached, and each trim changes the
    # conversation eight results back, so the endpoint reads everything after it afresh, every turn. Here the old
    # results go in one step, down to a low-water mark, and nothing more is touched until the limit comes round
    # again.
    target, unread = int(self.compact_at() * LOW_WATER), {id(m) for m in self.unread()}
    results = [m for m in self.messages if m["role"] == "tool"]
    size, cuts = self.estimate_prompt_tokens(), 0
    for m in results[:-STEADY_KEEP]:  # oldest first; the newest few are never touched
      if size <= target:
        break
      if len(m["content"]) > 600 and id(m) not in unread:
        size -= (len(m["content"]) - 400) // 4
        m["content"] = m["content"][:400] + "\n[... removed to save context; run the tool again if needed ...]"
        cuts += 1
    if cuts:
      await self.session.log(f"context: cut {cuts} old tool results in one step, to about {size} tokens")
      self.prompt_tokens = self.estimate_prompt_tokens()
      # A step that frees little would have to be repeated within a few turns: then the notes are the better step.
      if self.prompt_tokens <= self.compact_at() * (1 + LOW_WATER) / 2:
        return True
    return await super().compact(force)  # nothing left to trim: the kit's notes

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
      if MAX_TOKENS and self.tokens >= MAX_TOKENS:
        await self.session.log(f"{self.tokens / 1e6:.1f} million model tokens used, the limit for one job")
        return None
      if MAX_CALLS and not self.calls_left():
        await self.session.log(f"{self.calls} of {MAX_CALLS} model calls used")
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
      cut = reply.finish == "length" and any(isinstance(args, str) for args in arguments)
      self.cut_run = self.cut_run + 1 if cut else 0
      if self.cut_run == 2:
        await self.session.log("a second tool call in a row cut off at the output limit: told to write in parts")
      for call, args in zip(reply.calls.values(), arguments):
        result = await self.run_tool(call["name"], args) if isinstance(args, dict) else args
        if reply.finish == "length" and isinstance(args, str):
          result += self.cut_note()
        self.messages.append({"role": "tool", "tool_call_id": call["id"], "content": result})
      left = self.session.time_left()
      if left is not None:
        more = f" and {self.calls_left()} replies" if MAX_CALLS else ""
        self.messages[-1]["content"] += f"\n[{int(left // 60)} minutes{more} left]"
      self.messages[-1]["content"] += await self.tick() + self.turns_left()
      self.show_pictures()
      if self.order:
        self.messages.append({"role": "user", "content": self.order})
        self.order, self.marked = "", True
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

  async def review(
      self, text: str, register: Register, files: str, answer: str, handed_in: bool = False
  ) -> list[dict[str, str]]:
    mcp = await self.connect_mcp()
    left = self.session.time_left()
    until = 0 if left is None else left * (1 - REVIEW_SHARE)
    self.finish_margin = min(base.FINISH_MARGIN_SEC, (left or 1e9) / 4)
    minutes = "30" if left is None else str(max(3, int(left * REVIEW_SHARE / 60)))
    # Half of the calls left at most: the engineer needs the others to put right what the review finds.
    turns = min(REVIEW_TURNS, max(2, self.calls_left() // 2)) if MAX_CALLS else REVIEW_TURNS
    rules = brief.rules(text) if RULES else []
    listed = "## The brief's rules, one by one\n" + "\n".join(f"{n}. {r}" for n, r in enumerate(rules, 1)) + "\n\n"
    self.messages = [
        {
            "role": "system",
            "content": REVIEWER.format(
                workdir=self.session.workdir,
                mcp=mcp,
                look=LOOK_TEXT if LOOK else "",
                ledger=LEDGER_REVIEW if handed_in else "",
                rules=RULES_REVIEW if rules else "",
                minutes=minutes,
                turns=turns,
            ),
        },
        {
            "role": "user",
            "content": (
                f"## Brief\n{text}\n\n{listed if rules else ''}"
                f"## Requirements register\n{register.table() or '(none was kept)'}\n\n"
                f"## Delivered files\n{files}\n\n## The colleague's covering note\n{answer[:6000]}"
            ),
        },
    ]
    said = await self.work(turns, until)
    if said is None:
      self.messages.append({"role": "user", "content": "Time is up. Give your JSON list of findings now."})
      try:
        said = base.visible((await self.complete(tool_choice="none", reserve=30, head=None)).text)
      except Exception as exc:  # pylint: disable=broad-exception-caught
        await self.session.log(f"review ended without findings: {str(exc)[:200]}")
        return []
    if rules and (count := re.search(r'"met"\s*:\s*\[([^\]]*)\]\s*,\s*"not_tested"\s*:\s*\[([^\]]*)\]', said)):
      met, untested = (len(re.findall(r"\d+", part)) for part in count.groups())
      await self.session.log(f"the brief's rules: {met} of {len(rules)} met, {untested} not tested")
    return parse_findings(said)


def parse_findings(text: str) -> list[dict[str, str]]:
  """Reads the reviewer's JSON list, forgiving a code fence, a sentence around it or one object that is broken."""
  for opening in "[{":  # the list as a whole, or else what can be read of it, object by object
    found, end = [], 0
    for m in re.finditer(re.escape(opening), text):
      if m.start() < end:
        continue
      try:
        value, length = json.JSONDecoder().raw_decode(text[m.start() :])
      except ValueError:
        continue
      end = m.start() + length
      found += [f for f in (value if isinstance(value, list) else [value]) if isinstance(f, dict) and f.get("problem")]
    if found:
      return [{k: str(f.get(k, "")) for k in ("severity", "where", "problem", "fix")} for f in found]
  return []


class Redline(Desk):
  """The engineer in charge of the job."""

  def __init__(self, session: taskbridge.Session):
    super().__init__(session)
    self.register = Register()
    self.versions: list[tuple[tuple[int, int, int], int, str]] = []  # (marks), round, answer
    self.goal: list[dict[str, str]] = []  # the files the brief names as deliverables, best evidence first
    self.budget: float | None = None  # seconds the job had at its start
    self.reminded, self.issued = 0, False
    self.seen = (0, 0.0, "")  # when the deliverable was last looked at: turn, share of the job used, fingerprint
    self.held, self.holds = 0, 0  # turns since the hold point (0 while the job is not on hold), and holds so far
    self.asked = 0  # times an empty register was pointed out
    self.sham: list[str] = []  # [what, kind] when the deliverable is not what its name says: ["text", "docx"]
    self.ledger: dict[str, str] | None = None  # the requirements register the brief asks for, if it asks for one
    self.traced = ""  # what the last mark-up said about it
    if REGISTER:
      self.tools += REGISTER_TOOLS

  def speaks(self) -> bool:
    return not self.versions  # once a round is closed, its covering note stands until the next one is

  def kept_back(self) -> int:
    """None while nothing is delivered: that call is worth more as one more try, and the harness writes the note."""
    return 1 if self.issued or self.versions or not self.goal else 0

  # -- the job -----------------------------------------------------------------

  async def run(self) -> str:
    session = self.session
    await session.exec("mkdir -p /tmp/.redline && touch /tmp/.redline/start")
    mcp = await self.connect_mcp()
    left = session.time_left()
    self.finish_margin = base.FINISH_MARGIN_SEC if left is None else min(base.FINISH_MARGIN_SEC, max(left, 0) / 4)
    self.budget = left
    if GUARD:
      self.goal = brief.targets(session.instruction, session.workdir)
      if self.goal:
        await session.log(f"the brief asks for {self.goal[0]['path']} ({self.goal[0]['why']})")
        try:  # what is there before any work: often nothing, sometimes a stub to replace
          await session.exec(brief.mark_command(self.goal[0], self.roots(), GOAL_SUMS), 120)
        except taskbridge.TaskError:
          self.goal = []
    if LEDGER and REGISTER:
      self.ledger = ledger.wanted(session.instruction)
      if self.ledger:
        await session.log(f"the brief asks for a requirements register: {self.ledger_name()}")
    text = session.instruction
    if SURVEY:
      found = await survey.survey(session, self.roots())
      if found:
        text += (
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
                calls=CALLS_TEXT.format(calls=MAX_CALLS) if MAX_CALLS else "",
                limit=self.output_ceiling,
                lines=self.part_lines(),
                look=LOOK_TEXT if LOOK else "",
                register=(REGISTER_TEXT if REGISTER else "\n4. Note every requirement before you design.")
                + (LEDGER_TEXT.format(name=self.ledger_name()) if self.ledger else ""),
            ),
        },
        {"role": "user", "content": text},
    ]
    for turn in range(MAX_ROUNDS + 1):
      answer = await self.insist(await self.work())
      if answer is None:
        out = MAX_TOKENS and self.tokens >= MAX_TOKENS or MAX_CALLS and not self.calls_left()
        return await self.close("This job has used all it may." if out else "Time is almost up.")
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
      if answer is None or self.versions:
        break
      state, path = await self.standing()
      if state == "ok":
        break
      minutes = "plenty of" if (left := self.session.time_left()) is None else int(left // 60)
      if path and state == "sham":
        await self.session.log(f"an answer, but {path} {self.words(state)}: sent back to work")
        note = SHAM.format(path=path, state=self.words(state), minutes=minutes, tool=self.maker())
      elif path:
        await self.session.log(f"an answer, but {path} {self.words(state)}: sent back to work")
        note = EMPTY_NAMED.format(path=path, state=self.words(state), minutes=minutes)
      else:
        await self.session.log("an answer, but no file: sent back to work")
        note = EMPTY.format(minutes=minutes)
      self.messages.append({"role": "user", "content": note})
      self.marked = True
      answer = await self.work()
    return answer

  def words(self, state: str) -> str:
    """How a state of the deliverable reads in a sentence after its path."""
    folder = bool(self.goal) and self.goal[0]["how"] == "folder"
    if state == "sham" and len(self.sham) == 2:
      what, kind = self.sham
      found = f"is not a real .{kind} file (plain text or another format under that name)"
      if what == "empty":
        found = "is empty"
      return f"holds a .{kind} file that {found}" if folder else found
    return (FOLDER_STATES if folder else STATES)[state]

  def maker(self) -> str:
    """A tool that writes a real file of the kind the deliverable was found not to be."""
    return brief.PACKED.get(self.sham[1] if len(self.sham) == 2 else "", "a library for that format")

  async def standing(self) -> tuple[str, str]:
    """Where the deliverable stands: ("ok" | "missing" | "stale", its path).

    With a file the brief names, that file is what counts: it has to exist and to differ from what was there when
    the job began (a starting stub nobody replaced is "stale"). When the brief names none, any file written since
    the start counts, as before; and a job that works through applications may deliver into them, so there a
    missing file proves nothing unless the brief gave its full path.
    """
    goal = self.goal[0] if self.goal else None
    if goal and not (self.mcp and goal["how"] == "name"):
      try:
        result = await self.session.exec(brief.check_command(goal, self.roots(), GOAL_SUMS), 120)
      except taskbridge.TaskError:
        return "ok", ""  # the check itself failed: never hold a job back on that
      said = (result.get("output") or "").split()
      if said and said[0] in STATES:
        self.sham = said[1:3] if said[0] == "sham" else []
        return said[0], goal["path"]
      return "ok", goal["path"]
    if self.mcp or await self.files():
      return "ok", ""
    return "missing", ""

  async def tick(self) -> str:
    return await self.unregistered() + await self.unissued()

  async def unregistered(self) -> str:
    """Points out a requirements register nobody has written in, twice at most."""
    if not (REGISTER and GUARD) or self.register.entries or self.versions or self.asked >= len(REGISTER_BY):
      return ""
    if self.turns < REGISTER_BY[self.asked]:
      return ""
    self.asked += 1
    await self.session.log(f"turn {self.turns}: the register is still empty, pointed out")
    return UNREGISTERED.format(turns=self.turns)

  async def unissued(self) -> str:
    """Sees to it that something is issued (reminders, and then the hold point), and that it is kept up to date."""
    if self.versions or not self.goal or not ISSUE_BY:
      return ""
    left = self.session.time_left()
    minutes = 0.0 if left is None or not self.budget else 1 - left / self.budget
    tokens = self.tokens / MAX_TOKENS if MAX_TOKENS else 0.0
    calls = self.calls / MAX_CALLS if MAX_CALLS else 0.0
    used = max(minutes, tokens, calls)
    if self.issued:
      return await self.outdated(used)
    hold = self.held > 0 or self.hold_due(used, left)
    if not hold:
      if self.reminded >= len(ISSUE_BY):
        return ""
      turns, share = ISSUE_BY[self.reminded]
      if self.turns < turns and used < share:
        return ""
    state, path = await self.standing()
    if state == "ok" or not path:
      self.issued, held, self.held = True, self.held, 0
      self.seen = (self.turns, used, await self.fingerprint())
      if held > 0:
        await self.session.log(f"turn {self.turns}: {path} is there, the hold is lifted after {held} turns")
        return RELEASED.format(path=path)
      return ""
    clock = f"{self.turns} turns in"
    if calls > max(minutes, tokens):
      clock += f", {self.calls} of {MAX_CALLS} replies used"
    elif tokens > minutes:
      clock += f", {tokens:.0%} of the model tokens this job may use spent"
    elif self.budget and left is not None:
      clock += f", {int((self.budget - left) // 60)} of about {int(self.budget // 60)} minutes used"
    if hold:
      return await self.hold(clock[0].upper() + clock[1:], path, state)
    self.reminded += 1
    await self.session.log(
        f"turn {self.turns}, {minutes:.0%} of the time and {max(tokens, calls):.0%} of the tokens or calls used, and {path}"
        f" {self.words(state)}: reminder {self.reminded}"
    )
    how = ""
    if state == "sham":
      how = f"\n[A real file of that kind is written with {self.maker()}, not typed as text.]"
    more = len(ISSUE_BY) - self.reminded  # reminders still to come
    note = ISSUE_FIRST if more > 1 else ISSUE_NOW if more or self.reminded == 1 else ISSUE_LATE
    return note.format(clock=clock, path=path, state=self.words(state)) + how

  async def fingerprint(self) -> str:
    """What the deliverable holds now, in sixteen characters; "" when that cannot be told."""
    try:
      result = await self.session.exec(brief.print_command(self.goal[0], self.roots()), 120)
    except taskbridge.TaskError:
      return ""
    return (result.get("output") or "").strip()

  async def outdated(self, used: float) -> str:
    """Points out a deliverable that has stood still while the work went on."""
    turns, share, before = self.seen
    if len(RENEW) < 2 or self.turns - turns < RENEW[0] and used - share < RENEW[1]:
      return ""
    now = await self.fingerprint()
    self.seen = (self.turns, used, now)
    if not now or now != before:
      return ""
    path = self.goal[0]["path"]
    await self.session.log(f"turn {self.turns}: {path} has not been written again for {self.turns - turns} turns, pointed out")
    return OUTDATED.format(path=path, turns=self.turns - turns)

  def hold_due(self, used: float, left: float | None) -> bool:
    """Whether the job goes on hold: by turns, by the share of the time, or because few turns still fit.

    A hold that was given up comes back once, for the last few turns.
    """
    if len(HOLD_AT) < 2 or self.holds > 1:
      return False
    if not self.holds and (self.turns >= HOLD_AT[0] or used >= HOLD_AT[1]):
      return True
    if MAX_TOKENS and MAX_TOKENS - self.tokens < HOLD_PACE * self.prompt_tokens:
      return True
    if MAX_CALLS and self.calls_left() <= HOLD_PACE:
      return True
    if left is None or len(self.paces) < 3:
      return False
    return left - self.finish_margin < HOLD_PACE * sum(self.paces) / len(self.paces)

  async def hold(self, clock: str, path: str, state: str) -> str:
    """Puts the job on hold, or keeps it there, until its deliverable exists."""
    self.held, chars = self.held + 1, f"{HOLD_CHARS:,}"
    if self.held == 1:
      self.holds += 1
      await self.session.log(f"turn {self.turns}: hold point, {path} {self.words(state)}")
      how = f" A real file of that kind is written with {self.maker()}, not typed as text." if state == "sham" else ""
      self.order = HOLD.format(clock=clock, path=path, state=self.words(state), how=how, chars=chars)
      return ""
    if self.held > HOLD_TURNS:
      await self.session.log(f"turn {self.turns}: nothing after {HOLD_TURNS} turns on hold, the hold is given up")
      self.held = 0
      return ""
    return HELD.format(path=path, state=self.words(state), chars=chars)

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
      checked, traced = await self.run_checks(), await self.trace()
      return f"{checked}\n\n{traced}" if traced else checked
    result = await super().run_tool(name, args)  # with the note on repeated calls
    return base.clip(result, HOLD_CHARS) if self.held > 0 else result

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

  def ledger_name(self) -> str:
    return (self.ledger or {}).get("name") or "the sheet named Register"

  async def trace(self) -> str:
    """Looks up the requirements register the job hands in; "" when none is asked for or every row can be traced."""
    if not self.ledger:
      return ""
    goal = self.goal[0]["path"] if self.goal else ""
    kept = [  # the brief's own demands on format and paths are not project requirements
        [key, e["text"][:300], str(e.get("source") or "")[:120]]
        for key, e in self.register.sorted()
        if e["kind"] in ("hard", "soft") and not re.match(r"\W*(?:the )?brief\b", str(e.get("source") or ""), re.I)
    ]
    found = await ledger.look_up(self.session, self.ledger, self.roots(), goal, kept[:80])
    if found is None:
      return ""
    if not found["rows"]:
      if found.get("state") == "own":
        await self.session.log("register handed in: in columns of the brief's own, not looked up")
        return ""
      state = found.get("state") if found.get("state") in LEDGER_NONE else "missing"
      if state == "empty" and not self.ledger.get("clause"):
        state = "bare"
      await self.session.log(f"register handed in: {state}")
      return LEDGER_NONE[state].format(name=self.ledger_name(), path=found.get("path"))
    counts = ", ".join(f"{k} {v}" for k, v in found.items() if isinstance(v, int) and v)
    await self.session.log(f"register handed in: {counts}")
    if not found.get("text"):
      return ""
    return LEDGER_MARKS.format(path=found.get("path"), rows=found["rows"], found=found["text"])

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
    state, path = ("ok", "") if self.versions else await self.standing()
    if state != "ok" and path:
      return (99, 99, 99), (
          f"{path} {self.words(state)}. Write it now, complete and in the format the brief asks for; nothing else counts"
          " until it is there."
      )
    if state != "ok":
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
    traced = await self.trace()
    # Rows are pointed out once: those the engineer has left as they are stay his call. A register with nothing in it
    # is pointed out every time.
    if traced and (traced != self.traced or not traced.startswith(LEDGER_MARKS[:36])):
      sheet.append(traced)
    self.traced = traced
    left = self.session.time_left()
    late = self.running_out() or (left is not None and left <= self.finish_margin + 2 * MIN_ROUND_SEC)
    if REVIEW and not last and not late:
      await self.stash("before-review")
      reviewer = Reviewer(self.session)
      reviewer.tokens, reviewer.calls = self.tokens, self.calls  # one count for the job, whoever is at the desk
      try:
        findings = await reviewer.review(
            self.session.instruction, self.register, "\n".join(files), answer, handed_in=bool(self.ledger)
        )
      except Exception as exc:  # pylint: disable=broad-exception-caught
        await self.session.log(f"the review broke off ({type(exc).__name__}: {str(exc)[:200]}): the work stands without it")
        findings = []
      self.spent, self.tokens, self.calls = self.spent + reviewer.spent, reviewer.tokens, reviewer.calls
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
    await self.session.log(
        f"round {turn}: hard {marks[0]}, format {marks[1]}, review {marks[2]}, spent ${self.spent:.2f},"
        f" {self.tokens / 1e6:.1f}M tokens"
    )

  def best(self) -> tuple[tuple[int, int, int], int, str]:
    """The version with the fewest marks, the latest one among equals."""
    return min(self.versions, key=lambda v: (v[0][0], v[0][1], -v[1]))

  def failing(self) -> tuple[int, int]:
    """How many hard and format checks did not hold when they last ran."""
    return len(self.register.failing("hard")), len(self.register.failing("format"))

  async def issue(self) -> str:
    """Issues the best version."""
    _, turn, answer = self.best()
    if turn != self.versions[-1][1]:
      await self.unstash(f"round-{turn}")
      await self.session.log(f"round {turn} is issued: later rounds broke something")
    self.session.final_message = answer
    return answer

  async def close(self, why: str) -> str:
    """Ends the job when time, tokens, calls or money run out, on the best version there is."""
    text = "" if MAX_CALLS and self.calls >= MAX_CALLS else await self.finish(why)
    if self.versions and REGISTER and self.register.entries:
      await self.run_checks()
      best = self.best()
      if best[0][:2] < self.failing():
        await self.unstash(f"round-{best[1]}")
        await self.session.log(f"round {best[1]} is issued: the last changes broke something")
        return best[2]
    return text or await self.handover()

  async def shut(self) -> str:
    """Ends a job whose model answers no more: the best version with its note, or better work since, with the facts."""
    if not self.versions:
      return await self.handover()
    marks, turn, answer = self.best()
    if REGISTER and self.register.entries:
      await self.run_checks()
      if self.failing() < marks[:2]:
        return await self.handover()
    await self.unstash(f"round-{turn}")
    return answer

  async def handover(self) -> str:
    """A covering note of facts, for a job that ends before the engineer has written one.

    Graders read the final message. An empty one says nothing about a deliverable that may well be in place, so
    the harness states what it can see: the deliverable the brief names, the files written, the register.
    """
    try:
      state, path = await self.standing()
      files = await self.files()
    except taskbridge.TaskError:
      return ""
    facts = []
    if path:
      facts.append(f"- The deliverable the brief names, {path}: {'in place' if state == 'ok' else self.words(state)}.")
    if files:
      names = [line.split(" ", 1)[1] for line in files]
      facts.append(
          "- Files created or changed during the job:\n"
          + "\n".join(f"  {name}" for name in names[:40])
          + (f"\n  and {len(names) - 40} more" if len(names) > 40 else "")
      )
    else:
      facts.append("- No file was created or changed.")
    if REGISTER and self.register.entries:
      failing = self.register.failing("hard", "format")
      facts.append(
          f"- Requirements register: {len(self.register.entries)} entries; "
          + (f"checks that do not hold: {', '.join(failing)}." if failing else "no check is failing.")
      )
    await self.session.log("no closing summary from the model: the harness hands over what it recorded")
    return HANDOVER.format(facts="\n".join(facts))

  async def compact(self, force: bool = False) -> bool:
    before = len(self.messages)
    done = await super().compact(force)
    if done and len(self.messages) < before and len(self.messages) > 2:
      notes = self.messages[2]
      if isinstance(notes.get("content"), str):
        if self.register.entries:  # the register survives a summary word for word
          notes["content"] += "\n\nThe requirements register as it stands:\n" + self.register.table()
        if self.goal and self.reminded and not (self.issued or self.versions):  # and so does what is missing
          state, path = await self.standing()
          if state != "ok" and path:
            notes["content"] += UNISSUED.format(turns=self.turns, path=path, state=self.words(state))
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
  if not (SURVEY or LOOK or REGISTER or REVIEW or GUARD):  # LEDGER works through the register's tools
    return await Plain(session).run()  # the kit's own loop, for comparison
  base.RETRY_WAITS = WAITS
  redline, plain = Redline(session), Plain(session)
  try:
    return await redline.run()
  except Exception as exc:  # pylint: disable=broad-exception-caught
    # Whatever went wrong in the extras, the job still has to be delivered: go on with the plain loop.
    await session.log(f"redline stopped ({type(exc).__name__}: {str(exc)[:300]}); going on with the plain loop")
    left = session.time_left()
    if left is not None and left < 120:
      return session.final_message
    try:
      return await plain.run()
    except Exception as again:  # pylint: disable=broad-exception-caught
      if plain.turns or not redline.turns or (await redline.standing())[0] != "ok":
        raise
      # The endpoint answers no more, for either loop, and there is work in the folder: close the job on it.
      await session.log(f"the model answers no more ({type(again).__name__}): closing on what is there")
      return await redline.shut()
