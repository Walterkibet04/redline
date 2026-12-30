# Copyright 2026 Walter Kibet
# SPDX-License-Identifier: Apache-2.0
"""The requirements register a job hands in, checked row by row against the project documents.

Some briefs ask for a register of the requirements the design was held to: document, clause, value. Whoever receives
it looks each row up, so a row counts only when it can be traced: one document, that document's own clause, the value
as the clause gives it. Work that is right but written down as "Standard A / Criteria B, 15'-6\"" cannot be traced,
and earns nothing.

`wanted` finds out from the brief whether such a register is asked for. `SCRIPT` runs inside the task container with
the Python standard library (and pdftotext, where there is one). It reads the register the job has written and the
project documents, and reports the rows that cannot be traced and the documents no row cites. No model is involved,
and nothing is changed.
"""

from __future__ import annotations

import base64
import json
import re
import shlex
from typing import Any

import taskbridge

# "register" is also the word for a list of drawings, risks or review comments: only a list of requirements counts.
OTHER = re.compile(r"disposition|risk|asset|drawing|sheet_|equipment|change|rfi|issue|comment|valve|cash|fixed", re.I)
FILE = re.compile(
    r"(?<![\w-])((?:[\w-]*register[\w-]*|(?:requirement|constraint|compliance|traceability)s?[_-](?:matrix|log|table|list|schedule))"
    r"\.(?:xlsx|xlsm|csv|tsv|json))(?![\w-])",
    re.I,
)
SHEET = re.compile(
    r"(?:^\s*\|\s*`?|\*\*|(?:sheet|tab|worksheet)s?\s+(?:named\s+|called\s+)?[`\"'*]*)register[`\"'*]*"
    r"(?=\s*(?:\||[-\u2014\u2013:]|with|has|holds|,|\.))",
    re.I | re.M,
)
SUBJECT = re.compile(r"requirement|constraint|criteri|clause", re.I)
LIMIT = 5_000  # characters of findings one report carries


def wanted(brief: str) -> dict[str, str] | None:
  """The requirements register the brief asks for, or None.

  Returns:
    {"name": file name or "", "sheet": sheet name or "", "clause": "" when the brief never speaks of clauses}. Then
    its columns are its own (id, requirement, source, ...), and none is asked for that it does not name.
  """
  clause = "yes" if re.search(r"clause", brief, re.I) else ""
  names = [m for m in FILE.finditer(brief) if not OTHER.search(m.group(1))]
  for m in sorted(names, key=lambda m: not SUBJECT.search(m.group(1))):
    if SUBJECT.search(brief[max(0, m.start() - 300) : m.end() + 500]):
      return {"name": m.group(1).split("/")[-1], "sheet": "", "clause": clause}
  m = SHEET.search(brief)
  if m and SUBJECT.search(brief[m.start() : m.end() + 300]):
    return {"name": "", "sheet": "register", "clause": clause}
  return None


SCRIPT = r'''
import csv, io, json, os, re, subprocess, sys, time, zipfile
A, start = json.loads(sys.argv[1]), time.time()
BUDGET = A.get("seconds", 80)
SKIP = {".git", "node_modules", "__pycache__", ".venv", "venv", ".cache", ".apps_data", "template", "templates",
        "output", "outputs"}
DEAD = re.compile(r"(?<![a-z])(?:superseded|obsolete|void|withdrawn|archived?|cancell?ed|not[ _-]?used|other[ _-]?(?:scope|building|project))(?![a-z])", re.I)
STAMP = re.compile(r"^\W*(?:status\W+)?(?:superseded|obsolete|void|withdrawn|cancell?ed)\b", re.I)


def numbers(text):
    """The numbers of a text as floats, without those that are part of a name (S-201, W12x26, 24-hour stays 24)."""
    out, text = [], str(text)
    for m in re.finditer(r"(?<![A-Za-z0-9.])[-+]?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?|(?<![A-Za-z0-9.])[-+]?\.\d+", text):
        if m.start() and text[m.start() - 1] in "-_/" and m.start() > 1 and text[m.start() - 2].isalnum() and not text[m.start() - 2].isdigit():
            continue
        try:
            out.append(float(m.group(0).replace(",", "")))
        except ValueError:
            pass
    return out


def norm(text):
    return " ".join(re.sub(r"[^a-z0-9.]+", " ", str(text or "").lower()).replace(". ", " ").split()).strip(".")


def strip(xml):
    text = re.sub(r"<[^>]+>", " ", xml)
    for a, b in (("&amp;", "&"), ("&lt;", "<"), ("&gt;", ">"), ("&quot;", '"'), ("&apos;", "'"), ("&#39;", "'"), ("&#10;", " ")):
        text = text.replace(a, b)
    return text


def book(data):
    """The sheets of a workbook as {name: rows of text}; standard library only."""
    z = zipfile.ZipFile(io.BytesIO(data) if isinstance(data, bytes) else data)
    names, shared = z.namelist(), []
    if "xl/sharedStrings.xml" in names:
        body = z.read("xl/sharedStrings.xml").decode("utf-8", "replace")
        for si in re.findall(r"<si\b[^>]*?(?:/>|>(.*?)</si>)", body, re.S):
            shared.append(strip("".join(re.findall(r"<t\b[^>]*>(.*?)</t>", re.sub(r"<rPh\b.*?</rPh>", "", si, flags=re.S), re.S))))
    rels = dict()
    if "xl/_rels/workbook.xml.rels" in names:
        for rel in re.findall(r"<Relationship\b[^>]*>", z.read("xl/_rels/workbook.xml.rels").decode("utf-8", "replace")):
            i, t = re.search(r'\bId="([^"]*)"', rel), re.search(r'\bTarget="([^"]*)"', rel)
            if i and t:
                rels[i.group(1)] = t.group(1).lstrip("/")
    out = {}
    for tag in re.findall(r"<sheet\b[^>]*>", z.read("xl/workbook.xml").decode("utf-8", "replace")):
        name, rid = re.search(r'\bname="([^"]*)"', tag), re.search(r'\br:id="([^"]*)"', tag)
        part = rels.get(rid.group(1) if rid else "", "")
        part = part if part.startswith("xl/") else "xl/" + part
        if not name or part not in names:
            continue
        rows, body = [], z.read(part).decode("utf-8", "replace")
        for row in re.findall(r"<row\b[^>]*?(?:/>|>(.*?)</row>)", body, re.S):
            cells = {}
            for attrs, inner in re.findall(r"<c\b([^>]*?)(?:/>|>(.*?)</c>)", row, re.S):
                ref = re.search(r'\br="([A-Z]+)\d+"', attrs)
                col = 0
                for ch in ref.group(1) if ref else "":
                    col = col * 26 + ord(ch) - 64
                kind = (re.search(r'\bt="(\w+)"', attrs) or [None, "n"])[1]
                v = re.search(r"<v\b[^>]*>(.*?)</v>", inner or "", re.S)
                if kind == "inlineStr":
                    text = strip("".join(re.findall(r"<t\b[^>]*>(.*?)</t>", inner or "", re.S)))
                elif v is None:
                    continue
                elif kind == "s":
                    n = int(float(v.group(1)))
                    text = shared[n] if n < len(shared) else ""
                else:
                    text = strip(v.group(1))
                    try:
                        text = f"{float(text):.10g}" if kind == "n" else text
                    except ValueError:
                        pass
                cells[col or len(cells) + 1] = text.strip()
            if cells:
                rows.append([cells.get(n, "") for n in range(1, max(cells) + 1)])
        out[strip(name.group(1))] = rows
    return out


# -- the register the job has written ---------------------------------------------------------------------------

def tables(name, data):
    """The tables of a file: [(sheet, rows)]."""
    low = name.lower()
    if low.endswith((".xlsx", ".xlsm")):
        return list(book(data).items())
    text = data.decode("utf-8-sig", "replace")
    if low.endswith(".json"):
        found = json.loads(text)
        while isinstance(found, dict):
            lists = [v for v in found.values() if isinstance(v, list) and v and isinstance(v[0], dict)]
            if not lists:
                return []
            found = max(lists, key=len)
        heads = list(dict.fromkeys(k for r in found for k in r))
        return [("", [heads] + [["" if r.get(h) is None else str(r.get(h)) for h in heads] for r in found])]
    try:
        dialect = csv.Sniffer().sniff(text[:4000], ",;\t|")
    except csv.Error:
        dialect = csv.excel
    return [("", [r for r in csv.reader(io.StringIO(text), dialect)])]


COLUMNS = (("doc", r"document|^doc\b|^source"), ("clause", r"clause|section|paragraph|^ref"), ("value", r"^value|^limit|^criterion|^quantity"),
           ("unit", r"^units?\b"), ("text", r"requirement|^what|descri|subject|item"))


def rows_of(tabs, sheet):
    """The register's rows as dicts with doc, clause, value, unit, text and the row number a person would see.

    Where the brief never speaks of clauses, one source column is enough: such a row has "whole" set.
    """
    best, own = [], not A.get("clause", "yes")
    for name, rows in tabs:
        if sheet and sheet not in name.lower():
            continue
        for h, head in enumerate(rows[:12]):
            cols = {}
            for key, rx in COLUMNS:
                for n, cell in enumerate(head):
                    if n not in cols.values() and len(cell) < 60 and re.search(rx, cell.strip().lower()):
                        cols[key] = n
                        break
            if "doc" in cols and ("clause" in cols or own and len(cols) > 1):
                out = []
                for n, r in enumerate(rows[h + 1:], h + 2):
                    row = {k: (r[c].strip() if c < len(r) else "") for k, c in cols.items()}
                    row = {k: row.get(k, "") for k in ("doc", "clause", "value", "unit", "text")}
                    if row["doc"] or row["clause"]:
                        out.append({**row, "n": n, "whole": "clause" not in cols})
                if len(out) > len(best):
                    best = out
                break
    return best


def find_register():
    """The newest register the job has written, loose or inside a package it has written."""
    if A.get("register"):
        with open(A["register"], "rb") as f:
            return A["register"], rows_of(tables(A["register"], f.read()), A["sheet"])
    since = os.path.getmtime(A["since"]) if os.path.exists(A["since"]) else 0
    want, found = A["name"].lower(), []
    for root in A["roots"] + ["/tmp"]:
        for folder, dirs, files in os.walk(root):
            dirs[:] = [d for d in dirs if d not in SKIP - {"output", "outputs"}]
            for name in files:
                path = os.path.join(folder, name)
                try:
                    when, size = os.path.getmtime(path), os.path.getsize(path)
                except OSError:
                    continue
                if when < since or size > 60e6:
                    continue
                low = name.lower()
                if (want and low == want) or (not want and low.endswith((".xlsx", ".xlsm"))):
                    found.append((when, path, None))
                elif low.endswith(".zip"):
                    try:
                        for inner in zipfile.ZipFile(path).namelist():
                            last = inner.lower().rsplit("/", 1)[-1]
                            if (want and last == want) or (not want and last.endswith((".xlsx", ".xlsm"))):
                                found.append((when, path, inner))
                    except Exception:
                        pass
    goal = A.get("goal") or ""
    if goal.lower().endswith(".zip") and os.path.exists(goal) and not any(f[1] == goal for f in found):
        A["outside"] = goal
    for when, path, inner in sorted(found, key=lambda f: (f[1] == goal, f[0]), reverse=True):
        shown = path + (" (" + inner + ")" if inner else "")
        try:
            data = zipfile.ZipFile(path).read(inner) if inner else open(path, "rb").read()
            tabs = tables(inner or path, data)
            rows = rows_of(tabs, A["sheet"])
        except Exception:
            A.setdefault("state", ["unreadable", shown])
            continue
        if rows:
            return shown, rows
        if want:
            filled = any(sum(any(c.strip() for c in r) for r in rs) > 1 for _, rs in tabs)
            A.setdefault("state", ["own" if filled and not A.get("clause", "yes") else "empty", shown])
    return None, []


# -- the project documents ---------------------------------------------------------------------------------------

def run(*argv):
    try:
        return subprocess.run(argv, capture_output=True, timeout=20).stdout.decode("utf-8", "replace")
    except Exception:
        return ""


def pdf(path):
    text = run("pdftotext", "-layout", path, "-")
    if not text.strip():
        try:
            import fitz
            text = "\f".join(p.get_text() for p in fitz.open(path))
        except Exception:
            pass
    return text


def word(path):
    with zipfile.ZipFile(path) as z:
        body = z.read("word/document.xml").decode("utf-8", "replace")
    body = re.sub(r"</w:tc>", " | ", re.sub(r"</w:tr>", "\n", re.sub(r"</w:p>(?!\s*</w:tc>)", "\n", body)))
    return strip(body.replace("<w:tab/>", " "))


def plain(path):
    with open(path, encoding="utf-8", errors="replace") as f:
        text = f.read(2_000_000)
    return strip(text) if path.lower().endswith((".xml", ".html", ".htm", ".sec")) else text


def cad(path):
    with open(path, encoding="utf-8", errors="replace") as f:
        data = f.read(20_000_000)
    return "\n".join(re.findall(r"\n[ ]*1\r?\n([^\r\n]*[A-Za-z0-9][^\r\n]*)", data)[:4000])


READ = {"pdf": pdf, "docx": word, "dxf": cad, "xlsx": lambda p: "\n".join(f"{n}\n" + "\n".join(" | ".join(c for c in r if c) for r in rows) for n, rows in book(p).items()),
        **dict.fromkeys("txt md csv tsv json xml html htm sec eml log yaml yml".split(), plain)}
READ["xlsm"] = READ["xlsx"]


def names_of(stem):
    """The numbers a document goes by, from its file name: SDC-02_Structural_Criteria_REV2 -> [sdc 02]."""
    parts, got = [p for p in re.split(r"[_ ]+", stem) if p], []
    cfr = re.search(r"(\d+)[_ ]CFR[_ ](?:Part[_ ])?(\d[\d.]*)", stem, re.I)
    if cfr:
        return [f"{cfr.group(1)} cfr {cfr.group(2)}".rstrip(".")]
    spec = re.match(r"(?:(?:section|spec|ufgs)[_ ])?(\d\d)[_ ]?(\d\d)[_ ]?(\d\d)(?![\d-])", stem, re.I)
    if spec:  # a specification section: 23_25_16_Water_Treatment
        return [" ".join(spec.groups())]
    for n, p in enumerate(parts):
        if not re.search(r"\d", p) or re.fullmatch(r"(?:rev|r|v|ch|change|vol|part|page|sheet|p|mod)\.?-?[a-z]?\d*|(?:19|20)\d\d|\d{1,2}", p, re.I):
            continue
        if re.search(r"[A-Za-z]", p):
            got.append(p)
        elif n and re.fullmatch(r"[A-Z]{2,}", parts[n - 1]) and re.search(r"[-.]", p):
            got.append(parts[n - 1] + " " + p)
    if not got:
        got = [p for p in parts[:2] if re.fullmatch(r"[A-Z][A-Z0-9]*(?:-[A-Z0-9]+)+", p)]
    return [norm(p) for p in got]


def words(text):
    return [w for w in re.findall(r"[a-z]{4,}", text.lower()) if w not in ("with", "from", "this", "that", "issue", "extract")]


def documents():
    since = os.path.getmtime(A["since"]) if os.path.exists(A["since"]) else 9e18
    out = []
    for root in A["roots"]:
        for folder, dirs, files in os.walk(root):
            dirs[:] = sorted(d for d in dirs if d.lower() not in SKIP)
            for name in sorted(files):
                path = os.path.join(folder, name)
                stem, _, ext = name.rpartition(".")
                if ext.lower() not in READ or stem.lower() in ("task", "instruction", "instructions", "sha256sums", "requirements"):
                    continue
                if any(d["path"] == path for d in out):
                    continue
                try:
                    if os.path.getmtime(path) >= since or os.path.getsize(path) > 80e6 or time.time() - start > BUDGET:
                        continue
                    text = READ[ext.lower()](path)
                except Exception:
                    continue
                top = [l.strip() for l in text[:2500].split("\n") if l.strip()][:25]
                dead = bool(DEAD.search(os.path.relpath(path, root)) or any(len(l) < 60 and STAMP.match(l) for l in top))
                out.append({"path": path, "file": name, "stem": stem, "ids": names_of(stem), "text": text, "dead": dead,
                            "ext": ext.lower(), "words": words(re.sub(r"[_-]", " ", stem))})
    return out


REVISION = re.compile(r"(?i)(?<![a-z])rev(?:ision)?[ ._-]?([a-z]|\d{1,2})(?![a-z0-9])")


def named(cell, docs):
    """The documents a register row's document cell names: by number, or by title when no number matches."""
    text = " " + norm(cell) + " "
    hits = [d for d in docs if any(" " + i + " " in text for i in d["ids"]) or (len(norm(d["stem"])) > 5 and " " + norm(d["stem"]) + " " in text)]
    if hits:
        rev = REVISION.search(cell)
        same = [d for d in hits if rev and any(m.group(1).lower() == rev.group(1).lower() for m in REVISION.finditer(d["stem"].replace("_", " ")))]
        return same or hits  # Rev 1 and Rev 2 of one document go by the same number: the revision named decides
    have = set(words(cell))
    return [d for d in docs if len(set(d["words"])) >= 2 and len(set(d["words"]) & have) >= max(2, round(0.75 * len(set(d["words"]))))]


# -- what a reader could not trace -------------------------------------------------------------------------------

MUST = re.compile(r"\b(?:shall|must|not exceed|not (?:more|less|fewer) than|no (?:more|less|fewer) than|at least|at most|minimum|maximum|limited to|limit(?:s|ed)?\b|"
                  r"cap(?:ped)?\b|not to exceed|allowable|permissible|required|requires)\b", re.I)
LAW = re.compile(r"(?i)(?<![a-z])(?:cfr|ufc|ufgs|ufs|licen[cs]e|readme|copyright)(?![a-z])|cfr")
IN_DOC = re.compile(r"(?:\bsections?|\bsec\.|\bclauses?|\bcl\.|\bpara(?:graph)?s?\.?|\u00a7)\s*\d", re.I)
VAGUE = re.compile(r"\s*(?:see|refer(?: to)?|as (?:shown|scheduled|noted|per)|per|varies|various|applied|(?:\w+ ){0,2}(?:sheet|tab)$|tbd|n/?a$)\b", re.I)
MODEST = 60_000  # characters: a project document. Longer ones are codes and manuals, which nobody lists clause by clause.


def short(text, n=110):
    text = " ".join(str(text).split())
    return text if len(text) <= n else text[: n - 3] + "..."


def clause_ids(cell):
    """The clause numbers of a clause cell: 6.2.1, Table 5-3, 1926.704(a); not a range such as notes 1-3."""
    cell = re.sub(r"\([^)]*\)", " ", str(cell))  # (Table 6-1) beside a clause names the same place
    got = re.findall(r"(?<![\w.-])(?:[A-Z]{1,2}-?)?\d+(?:[.-]\d+)*\.\d+|(?<=[Tt]able )\d+-\d+", cell)
    first = re.match(r"\s*(\d{1,2})\s*(?:,|;|/|and\b)", cell)
    return list(dict.fromkeys(([first.group(1)] if first and got else []) + got))


def limits_in(value):
    """How many separate limits a value cell packs: parts split by ; , / or 'and' that hold a number of their own."""
    parts = re.split(r";|,(?!\d{3})|\band\b|\s/\s", str(value))
    return sum(1 for part in parts if numbers(part))


def requirement(doc):
    """The first sentence of a document that sets a requirement, or ""."""
    for s in re.split(r"(?<=[.;:])\s+(?=[A-Z0-9(])|\n\s*\n", doc["text"]):
        s = " ".join(s.split())
        if 12 < len(s) < 700 and MUST.search(s) and "...." not in s:
            return s
    return ""


def flat(doc):
    if "norm" not in doc:
        doc["norm"] = " " + norm(doc["text"]) + " "
    return doc["norm"]


def prints(doc, values):
    """Whether a document prints one of these numbers."""
    if "numbers" not in doc:
        doc["numbers"] = {float(f"{v:.6g}") for v in numbers(doc["text"])}
    return any(float(f"{v:.6g}") in doc["numbers"] for v in values)


def audit(rows, docs):
    live, dead = [d for d in docs if not d["dead"]], [d for d in docs if d["dead"]]
    marks, cited = {k: [] for k in ("two", "many", "vague", "feet", "dead", "clause", "value")}, {}
    for r in rows:
        both = named(r["doc"], docs)
        hits, gone = [d for d in both if not d["dead"]], [d for d in both if d["dead"]]
        text = " " + norm(r["doc"]) + " "
        apart = {i for d in hits for i in d["ids"] if " " + i + " " in text and not any(i != j and i in j and " " + j + " " in text for e in hits for j in e["ids"])}
        several = any(not any({i, j} <= set(d["ids"]) for d in docs) for i in apart for j in apart if i < j)
        bare = re.sub(r"(?i)\bsection\s+\d\d ?\d\d ?\d\d(?:\.\d+)*", " ", r["doc"])
        joined = re.search(r"\s/\s|\bvia\b|\s\+\s", bare) and len(re.findall(r"\d", bare)) > 1
        for d in hits:
            cited.setdefault(d["path"], []).append(r)
        if gone and not hits:
            marks["dead"].append((r, gone[0]))
        if r["whole"]:  # columns of the brief's own: how their cells are written is its business
            continue
        if several or joined or IN_DOC.search(bare) or len(clause_ids(r["clause"])) > 1:
            marks["two"].append(r)
        if re.search(r"\d+\s*'\s*-?\s*\d|\d+\s*-\s*\d+/\d+\s*(?:\"|in\b)", r["value"]):
            marks["feet"].append(r)
        if limits_in(r["value"]) > 2:
            marks["many"].append(r)
        if VAGUE.match(r["value"]):
            marks["vague"].append(r)
        readable = [d for d in hits if d["text"].strip()]
        if hits and len(readable) == len(hits) and not several and not joined:
            ids = clause_ids(r["clause"])
            nearby = [norm(c) for c in ids] + [norm(re.sub(r"[.-][^.-]*$", "", c)) for c in ids]
            found = numbers(r["value"])
            if ids and all(d["ext"] in ("pdf", "docx", "md", "txt") for d in readable) and not any(c and c in flat(d) for c in nearby for d in readable):
                marks["clause"].append(r)
            elif found and r not in marks["feet"] and not any(prints(d, found) for d in readable) and not any(prints(d, found) for d in live):
                marks["value"].append(r)  # in no document at all: the design's own result, or a slip
    silent = []
    for d in live:
        if d["path"] in cited or d["ext"] in ("json", "csv", "tsv", "log", "dxf") or not 0 < len(d["text"].strip()) <= MODEST or LAW.search(d["stem"]):
            continue
        said = requirement(d)
        if said:
            silent.append((d, said))
    return marks, silent


def telling(text):
    """What identifies a requirement: its numbers and its longer words."""
    return {f"{v:.6g}" for v in numbers(text)} | {w[:7] for w in re.findall(r"[a-z]{5,}", str(text).lower())}


def left_out(rows, kept):
    """The requirements of the engineer's own register that no row of the handed-in one shows."""
    have = [telling(" ".join((r["doc"], r["clause"], r["text"], r["value"], r["unit"]))) for r in rows]
    out = []
    for key, text, source in kept:
        want = telling(text)
        if want and not any(len(want & h) >= max(1, 0.4 * len(want)) for h in have):
            out.append((key, text, source))
    return out


def report(rows, docs, path):
    marks, silent = audit(rows, docs)
    limit, out = A.get("limit", 6000), []

    def line(r):
        r = r[0] if isinstance(r, tuple) else r
        return f"  row {r['n']}: {short(r['doc'], 60)} | {short(r['clause'], 40)} | {short(r['value'], 80)}"

    def group(title, items, show=line, most=10):
        if items:
            out.append(f"{title} ({len(items)}):")
            out.extend(show(i) for i in items[:most])
            if len(items) > most:
                out.append("  and rows " + ", ".join(str((i[0] if isinstance(i, tuple) else i)["n"]) for i in items[most:most + 80]))

    if A.get("outside"):
        out.append(f"The register is not inside the package handed in, {A['outside']}.")
    group("Rows that cite a document marked superseded, void or archived", marks["dead"], lambda i: line(i[0]) + f"  [{i[1]['file']}]")
    group("Rows that name more than one document or clause, or carry the clause in the document column", marks["two"])
    group("Rows that pack three or more limits into one value", marks["many"])
    group("Rows whose value points elsewhere instead of giving the figure", marks["vague"])
    group("Values in feet and inches or fractions", marks["feet"])
    group("Rows whose clause does not appear in the document they cite", marks["clause"])
    group("Rows whose value no project document prints: a result of the design, not the clause's own figure", marks["value"])
    lost = left_out(rows, A.get("kept") or [])
    if lost:
        out.append(f"Requirements in your own register that have no row in this one ({len(lost)}):")
        out.extend(f"  {key}: {short(text, 110)} (source: {short(source, 60)})" for key, text, source in lost[:15])
    if silent:
        out.append(f"Project documents that set requirements and have no row ({len(silent)}):")
        out.extend(f"  {d['file']}: e.g. \"{short(said, 120)}\"" for d, said in silent[:10])
    text = "\n".join(out)
    if len(text) > limit:
        text = text[:limit].rsplit("\n", 1)[0] + "\n  [more lines left out]"
    return text, {"rows": len(rows), **{k: len(v) for k, v in marks.items()}, "left_out": len(lost), "silent": len(silent)}


if __name__ == "__main__":
    path, rows = find_register()
    if not rows:
        state, where = A.get("state") or ("missing", "")
        print(json.dumps({"rows": 0, "state": state, "path": where}))
    else:
        text, counts = report(rows, documents(), path)
        print(json.dumps({**counts, "path": path, "text": text}))
'''


async def look_up(
    session: taskbridge.Session, want: dict[str, str], roots: list[str], goal: str = "", kept: list[list[str]] | None = None
) -> dict[str, Any] | None:
  """Looks the job's register up in the task container.

  Args:
    want: What `wanted` found in the brief.
    roots: The folders the job works in.
    goal: The deliverable the brief names; when that is a package, the register has to be inside it.
    kept: The requirements the engineer has noted during the job, as [id, text, source].

  Returns:
    {"rows": 0, "state": "missing" | "empty" | "unreadable" | "own", "path"} while there is nothing to look up ("own":
    the register has rows, in columns the brief named itself, and none of them says where a requirement comes from);
    {"rows", "path", "text", and a count for each kind of mark} otherwise; None when the check itself cannot run
    (then nobody is told anything).
  """
  code = base64.b64encode(SCRIPT.encode()).decode()
  ask = json.dumps(
      {**want, "roots": roots, "goal": goal, "kept": kept or [], "since": "/tmp/.redline/start", "limit": LIMIT}
  )
  command = (
      "command -v python3 >/dev/null || exit 9; mkdir -p /tmp/.redline &&"
      f" echo {code} | base64 -d > /tmp/.redline/ledger.py &&"
      f" python3 /tmp/.redline/ledger.py {shlex.quote(ask)}"
  )
  try:
    result = await session.exec(command, 180)
    found = json.loads((result.get("output") or "").strip().splitlines()[-1])
    return found if isinstance(found.get("rows"), int) else None
  except (taskbridge.TaskError, ValueError, IndexError, AttributeError) as exc:
    await session.log(f"the register could not be looked up: {str(exc)[:200]}")
    return None
