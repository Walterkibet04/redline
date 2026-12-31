# Copyright 2026 Walter Kibet
# SPDX-License-Identifier: Apache-2.0
"""Reads a brief for the files it asks to be delivered.

A job is graded on the files it leaves behind, and a brief nearly always names them: "write your deliverable to
`/x/out/result.zip`", "Save it as Memo.docx", "Hand in `model/site.ifc`". Knowing the names lets the
harness tell an issued job from one that is still all scripts and notes, and a real deliverable from the starting
stub nobody replaced.

Nothing here is tied to one job: it is a reading of ordinary English instructions, and when a brief names no file
the list comes back empty and the harness falls back to "any file written since the start".
"""

from __future__ import annotations

import posixpath
import re

# A file name as a brief writes it: optional folders, a stem, an extension. Backticks and quotes are stripped.
FILE = re.compile(r"(?<![\w/.-])((?:/|\.{1,2}/)?(?:[\w.+-]+/)*[\w.+()-]*\w\.[A-Za-z][A-Za-z0-9]{1,4})(?![\w/])")
# Words that hand a file over, the way they appear just before its name.
HANDS_OVER = re.compile(
    r"\b(?:write|save|saved|submit|produce|deliver|return|issue|export|create|upload|name|named|called|titled|"
    r"deliverable|deliverables|script at|file at|output file|answer (?:in|to|as))\b[^.;:!?\n]{0,90}$",
    re.I,
)
# Words that mark a file as something to read, not to write.
READS = re.compile(
    r"\b(?:read|review|check|compare|against|from|see|open|using|use|per|in|is in|are in|through|and)\s*[`\"']?$", re.I
)
# A folder to put the answer in: "under `output/`", "into the deliverables/ directory".
FOLDER = re.compile(
    r"\b(?:under|in|into|to|inside)\s+(?:the\s+)?[`'\"]?((?:/|\./)?(?:[\w.-]+/)*"
    r"(?:output|outputs|out|submission|submissions|deliverable|deliverables|answer)/)[`'\"]?",
    re.I,
)
OUT_FOLDER = re.compile(r"(^|/)(output|outputs|out|submission|submissions|deliverable|deliverables|answer)(/|$)", re.I)
# What a deliverable is not: code the brief quotes, web addresses, version numbers, abbreviations.
NOT_A_FILE = re.compile(r"^(?:e\.g|i\.e|etc|vs|no|fig|rev|ver|sec|eq|approx|www\..*|.*\.(?:com|org|net|gov|io))$", re.I)
EXTENSIONS = (
    "zip docx doc xlsx xls xlsm csv pdf json md txt ifc dxf dwg py ipynb pptx eml msg html xml yaml yml png jpg svg"
    " geojson kml step stl inp out log rtf odt ods tsv tar gz"
).split()


def targets(text: str, workdir: str) -> list[dict[str, str]]:
  """Lists the files a brief asks for.

  Args:
    text: The brief.
    workdir: The job's working directory, for names given relative to it.

  Returns:
    One dict per file, best evidence first: `path` (absolute, or a bare name when the brief gives no folder),
    `how` ("path", "name", or "folder" when the brief names only a folder to fill) and `why` (the words that made
    it a deliverable).
  """
  found: dict[str, dict[str, str]] = {}
  for m in FILE.finditer(text):
    name = m.group(1).strip("`'\"")
    stem, ext = posixpath.splitext(posixpath.basename(name))
    if ext[1:].lower() not in EXTENSIONS or NOT_A_FILE.match(name) or not stem or stem.startswith("."):
      continue
    before = text[max(0, m.start() - 120) : m.start()].rstrip("`'\"*( ")
    line = before.split("\n")[-1] if "\n" in before[-100:] else before
    hands, reads = HANDS_OVER.search(line), READS.search(line)
    folder = OUT_FOLDER.search(posixpath.dirname(name))
    score = (3 if hands else 0) + (2 if folder else 0) - (3 if reads and not hands else 0)
    if hands and reads and not folder:  # "save ... using X.docx": the nearer word wins
      score = 3 if hands.end() - len(hands.group(0)) > reads.start() else 0
    if score < 2:
      continue
    if name.startswith("/"):
      path, how = posixpath.normpath(name), "path"
    elif "/" in name:
      path, how = posixpath.normpath(posixpath.join(workdir, name)), "path"
    else:
      path, how = name, "name"
    why = (hands.group(0) if hands else "in an output folder").strip()[:60]
    key = posixpath.basename(path)
    old = found.get(key)
    # one entry per file name: a full path beats a bare name, then the stronger evidence
    rank = (how == "path", score)
    if old is None or rank > (old["how"] == "path", int(old["score"])):
      found[key] = {"path": path, "how": how, "why": why, "score": str(score)}
  ranked = sorted(found.values(), key=lambda t: (-int(t["score"]), t["how"] != "path"))
  if not ranked:  # no file named: "save your answer under `output/`" names a folder to fill
    for m in FOLDER.finditer(text):
      line = text[max(0, m.start() - 120) : m.start()].split("\n")[-1]
      if HANDS_OVER.search(line + " ") or re.search(r"\b(save|write|put|place|store)\b", line, re.I):
        name = m.group(1)
        path = posixpath.normpath(name if name.startswith("/") else posixpath.join(workdir, name))
        return [{"path": path, "how": "folder", "why": " ".join(line.split())[-60:]}]
  if any(int(t["score"]) >= 3 for t in ranked):  # named outright: an output folder alone is weaker evidence
    top = [t for t in ranked if int(t["score"]) >= 3]
    ranked = top + [t for t in ranked if int(t["score"]) < 3 and posixpath.dirname(t["path"]) in {
        posixpath.dirname(x["path"]) for x in top}]
  return [{k: v for k, v in t.items() if k != "score"} for t in ranked[:8]]


def _find(target: dict[str, str], roots: list[str]) -> str:
  """The `find` that lists a target's files and their checksums, one checksum per line."""
  q = _quote(target["path"])
  if target["how"] == "path":
    where = f"{q} -maxdepth 0"
  elif target["how"] == "folder":
    where = q
  else:
    where = " ".join(_quote(r) for r in roots) + f" -name {q}"
  return f"find {where} -type f -exec sha256sum {{}} + 2>/dev/null | cut -d' ' -f1 | sort -u"


# Words and signs by which a sentence of a brief sets a rule, in the widest sense. Better one sentence too many: the
# list is for a checker who settles them one by one.
RULE = re.compile(
    r"\b(must|shall|should|may not|cannot|never|only|no|not|none|nothing|every|each|all|any|least|most|exactly|same|"
    r"both|within|between|without|unless|before|after|inside|outside|minimum|maximum|limit(?:ed)?|required?|requires|"
    r"in (?:feet|metres|meters|mm|inches|kW|sf)|names?|format|columns?|sheets?|one)\b|[<>\u2264\u2265=]|\d",
    re.I,
)
MOST_RULES = 120


def rules(text: str) -> list[str]:
  """The sentences of a brief that seem to set a rule, in their order."""
  found = []
  text = re.sub(r"(?s)```.*?```", " ", text)
  for block in re.split(r"\n\s*\n|\n(?=\s*(?:[-*+\u2022]|\d+[.)])\s)|\n(?=\s*\|)", text):
    line = " ".join(block.split())
    if not line or line.startswith("#") or re.fullmatch(r"[\s|:\-]+", line):
      continue
    line = re.sub(r"^(?:[-*+\u2022]|\d+[.)])\s+", "", line)
    for part in re.split(r"(?<=[.!?;])\s+(?=[\"'`*(\[]*[A-Za-z0-9])", line):
      if len(part) >= 12 and RULE.search(part):
        found.append(part.strip()[:400])
  return found[:MOST_RULES]


# A file's name is a claim. A checker opens a .docx as a .docx and fails on plain text saved under that name, so
# these kinds are checked by their first bytes. Each comes with a tool that writes a real one.
PACKED = {
    "docx": "python-docx (`from docx import Document`)",
    "docm": "python-docx (`from docx import Document`)",
    "xlsx": "openpyxl",
    "xlsm": "openpyxl",
    "pptx": "python-pptx",
    "zip": "`zip`, or Python's zipfile",
    "pdf": "a PDF library such as reportlab, or `soffice --headless --convert-to pdf` from a document",
}


def packed(path: str) -> str | None:
  """The kind of `path` (its extension, lower case) if a text write cannot produce such a file, else None."""
  ext = posixpath.splitext(path)[1][1:].lower()
  return ext if ext in PACKED else None


def _kinds(target: dict[str, str], roots: list[str], store: str) -> str:
  """Shell that prints `empty <ext>` or `text <ext>` for the first target file that is not what its name says.

  Office files and archives are zip packages and start with PK; a PDF carries %PDF in its first kilobyte. Nothing
  is printed when every such file is real, and when the target has none of these kinds. A file that is word for
  word what `mark_command` saw at the start is the job's own and is left alone.
  """
  q = _quote(target["path"])
  if target["how"] == "path":
    where = f"{q} -maxdepth 0"
  elif target["how"] == "folder":
    where = q
  else:
    where = " ".join(_quote(r) for r in roots) + f" -name {q}"
  names = " -o ".join(f"-iname '*.{ext}'" for ext in PACKED)
  return (
      f"find {where} -type f \\( {names} \\) 2>/dev/null | sort | while IFS= read -r f; do "
      'e=$(printf %s "${f##*.}" | tr A-Z a-z); '
      f'grep -qx "$(sha256sum "$f" | cut -d" " -f1)" {store} 2>/dev/null && continue; '
      'if [ ! -s "$f" ]; then echo "empty $e"; break; fi; '
      'if [ "$e" = pdf ]; then head -c 1024 "$f" | LC_ALL=C grep -q "%PDF" || { echo "text $e"; break; }; '
      'else [ "$(head -c 2 "$f" | tr -d "\\0")" = PK ] || { echo "text $e"; break; }; fi; '
      "done"
  )


def mark_command(target: dict[str, str], roots: list[str], store: str) -> str:
  """A bash command for the start of a job: notes what the target holds before any work (often nothing, or a stub)."""
  return f"{_find(target, roots)} > {store}"


def print_command(target: dict[str, str], roots: list[str]) -> str:
  """A bash command that prints a fingerprint of what the target holds: the same one as long as nobody writes it."""
  return f"{_find(target, roots)} | sha256sum | cut -c1-16"


def check_command(target: dict[str, str], roots: list[str], store: str) -> str:
  """A bash command that prints where the target stands: `ok`, `missing`, `stale`, or `sham <what> <ext>`.

  `stale` means every file there is word for word what `mark_command` saw at the start: a stub nobody replaced, or
  templates nobody filled in. Content is compared, not dates, so a file copied with its old date still counts.
  `sham` means a file is there and new, but is not what its name says: `empty docx`, or `text docx` for plain text
  (or anything else) saved under a Word file's name.

  Args:
    target: One entry of what `targets` returned.
    roots: Folders to search for a target known by name only.
    store: The file `mark_command` wrote.
  """
  return (
      f"now=$({_find(target, roots)}); "
      'if [ -z "$now" ]; then echo missing; '
      f'elif [ -n "$(comm -13 {store} <(echo "$now") 2>/dev/null)" ] || [ ! -e {store} ]; then '
      f'bad=$({_kinds(target, roots, store)}); if [ -n "$bad" ]; then echo "sham $bad"; else echo ok; fi; '
      "else echo stale; fi"
  )


def _quote(text: str) -> str:
  return "'" + text.replace("'", "'\\''") + "'"
