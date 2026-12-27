# Copyright 2026 Walter Kibet
# SPDX-License-Identifier: Apache-2.0
"""The site survey: what is in the project folder, before the model spends a token.

Engineers open a job by going through the document list. An agent that starts
with `ls` spends ten or twenty turns on the same thing and still misses the
superseded revision. `SCRIPT` runs once inside the task container, uses only the
Python standard library, and prints one line per file: its size, what it is and
a hint of what it says (sheet names, page counts, titles, mail headers), then
the tools the container offers.
"""

from __future__ import annotations

import base64

import taskbridge

LIMIT = 14_000  # characters of survey the first message carries

SCRIPT = r'''
import csv, io, json, os, re, shutil, struct, subprocess, sys, time, zipfile
from importlib import util

roots, limit, start = sys.argv[2:], int(sys.argv[1]), time.time()
SKIP = {".git", "node_modules", "__pycache__", ".venv", "venv", ".cache"}
MARK = re.compile(r"\b(rev(?:ision)?[ ._-]?[A-Z0-9]{1,3}|superseded|void|draft|preliminary|not for construction|"
                  r"addendum(?: ?\d+)?|bulletin(?: ?\d+)?|asi[ -]?\d+|issued for [a-z ]{3,24}|as[- ]built|obsolete|other[ _-]scope|withdrawn|not[ _-]used|"
                  r"(?:19|20)\d\d[-/.]\d\d[-/.]\d\d)\b", re.I)


def run(*argv):
    try:
        return subprocess.run(argv, capture_output=True, timeout=8).stdout.decode("utf-8", "replace")
    except Exception:
        return ""


def squeeze(text, size=110):
    text = re.sub(r"\s+", " ", re.sub(r"[^\x20-\x7e\u00a0-\uffff]+", " ", text)).strip()
    return text[:size]


def pdf(path):
    info = run("pdfinfo", path)
    pages = re.search(r"Pages:\s+(\d+)", info)
    size = re.search(r"Page size:\s+([\d.]+) x ([\d.]+)", info)
    text = run("pdftotext", "-l", "1", "-layout", path, "-") if pages else ""
    if not pages:
        with open(path, "rb") as f:
            data = f.read(40_000_000)
        counts = [int(n) for n in re.findall(rb"/Count\s+(\d+)", data)]
        pages_n = max(counts or [len(re.findall(rb"/Type\s*/Page[^s]", data))])
    else:
        pages_n = int(pages.group(1))
    out = f"{pages_n} page{'s' * (pages_n != 1)}"
    if size:
        out += f", {float(size.group(1)) / 72:.0f}x{float(size.group(2)) / 72:.0f} in"
    return out, text


def sheet(path):
    with zipfile.ZipFile(path) as z:
        book = z.read("xl/workbook.xml").decode("utf-8", "replace")
        names = re.findall(r'<sheet [^>]*?name="([^"]*)"', book)
        dims = []
        for n in range(1, min(len(names), 12) + 1):
            try:
                head = z.open(f"xl/worksheets/sheet{n}.xml").read(4000).decode("utf-8", "replace")
                dims.append((re.search(r'<dimension ref="([^"]*)"', head) or [None, "?"])[1])
            except KeyError:
                dims.append("?")
    return "sheets: " + ", ".join(f"{a} {b}" for a, b in zip(names, dims)) + (" ..." if len(names) > 12 else ""), ""


def word(path):
    with zipfile.ZipFile(path) as z:
        body = z.read("word/document.xml").decode("utf-8", "replace")
    text = re.sub(r"<[^>]+>", "", re.sub(r"</w:p>", " | ", body))
    return f"{len(text.split())} words", text[:3000]


def table(path):
    with open(path, encoding="utf-8", errors="replace", newline="") as f:
        head = f.readline()
        rows = sum(1 for _ in f)
    return f"{rows} rows: {squeeze(head, 150)}", ""


def keys(path):
    with open(path, encoding="utf-8", errors="replace") as f:
        data = json.load(f)
    if isinstance(data, dict):
        return "keys: " + ", ".join(list(map(str, data))[:14]), ""
    return f"list of {len(data)}" if isinstance(data, list) else type(data).__name__, ""


def mail(path):
    with open(path, encoding="utf-8", errors="replace") as f:
        head = f.read(6000)
    fields = {k.lower(): v for k, v in re.findall(r"^(From|Date|Subject):\s*(.*)$", head, re.M | re.I)}
    return " / ".join(fields.get(k, "") for k in ("date", "from", "subject")), head


def drawing(path):
    with open(path, encoding="utf-8", errors="replace") as f:
        data = f.read(30_000_000)
    layers = re.findall(r"\n\s*0\r?\nLAYER\r?\n(?:.*\r?\n)*?\s*2\r?\n(.*)\r?\n", data[:3_000_000])[:12]
    texts = re.findall(r"\n\s*0\r?\n(?:TEXT|MTEXT|ATTRIB)\r?\n", data)
    return f"DXF, {len(texts)} texts, layers: {', '.join(l.strip() for l in layers)}", ""


def model(path):
    with open(path, encoding="utf-8", errors="replace") as f:
        data = f.read(60_000_000)
    schema = re.search(r"FILE_SCHEMA\s*\(\s*\(\s*'([^']*)'", data)
    kinds = {}
    for k in re.findall(r"=\s*(IFC[A-Z]+)\s*\(", data):
        kinds[k] = kinds.get(k, 0) + 1
    physical = [k for k in sorted(kinds, key=kinds.get, reverse=True)
                if not re.search(r"POINT|DIRECTION|PLACEMENT|PROPERTY|REL|FACE|LOOP|LINE|SHAPE|SOLID|PROFILE|STYLE", k)]
    return f"{schema.group(1) if schema else 'IFC'}: " + ", ".join(f"{k} {kinds[k]}" for k in physical[:10]), ""


def picture(path):
    with open(path, "rb") as f:
        head = f.read(300_000)
    if head[:8] == b"\x89PNG\r\n\x1a\n":
        w, h = struct.unpack(">II", head[16:24])
        return f"{w}x{h} px", ""
    if head[:2] == b"\xff\xd8":
        i = 2
        while i + 9 < len(head):
            if head[i] != 0xFF:
                break
            kind, size = head[i + 1], struct.unpack(">H", head[i + 2:i + 4])[0]
            if 0xC0 <= kind <= 0xCF and kind not in (0xC4, 0xC8, 0xCC):
                h, w = struct.unpack(">HH", head[i + 5:i + 9])
                return f"{w}x{h} px", ""
            i += 2 + size
    return "image", ""


def archive(path):
    with zipfile.ZipFile(path) as z:
        names = z.namelist()
    return f"{len(names)} files: {', '.join(names[:8])}", ""


def words(path):
    with open(path, encoding="utf-8", errors="replace") as f:
        text = f.read(200_000)
    plain = re.sub(r"<(script|style).*?</\1>|<[^>]+>", " ", text, flags=re.S | re.I) if path.endswith(("html", "htm")) else text
    return f"{text.count(chr(10)) + 1} lines", plain[:3000]


KINDS = {"pdf": pdf, "xlsx": sheet, "xlsm": sheet, "docx": word, "csv": table, "tsv": table, "json": keys,
         "geojson": keys, "eml": mail, "dxf": drawing, "ifc": model, "png": picture, "jpg": picture, "jpeg": picture,
         "zip": archive, **dict.fromkeys("txt md html htm py ini cfg yaml yml xml log fds inp idf r sh".split(), words)}

lines, total, folders = [], 0, 0
for root in roots:
    if not os.path.isdir(root):
        continue
    for folder, dirs, files in os.walk(root):
        dirs[:] = sorted(d for d in dirs if d not in SKIP)
        if not files:
            continue
        folders += 1
        lines.append(f"\n{folder}/")
        for n, name in enumerate(sorted(files)):
            total += 1
            path = os.path.join(folder, name)
            if n >= 60:
                if n == 60:
                    lines.append(f"  ... and {len(files) - 60} more files here")
                continue
            hint = text = ""
            try:
                size = os.path.getsize(path)
                reader = KINDS.get(name.rsplit(".", 1)[-1].lower())
                if reader and size and time.time() - start < 70:
                    hint, text = reader(path)
            except Exception as exc:
                hint = f"unreadable: {type(exc).__name__}"
            marks = list(dict.fromkeys(m.group(0).strip().lower() for m in MARK.finditer(name + " " + text)))[:4]
            unit = f"{size / 1e6:.1f} MB" if size > 1e6 else f"{size / 1e3:.0f} KB" if size > 1e3 else f"{size} B"
            line = f"  {name} ({unit}{', ' + hint if hint else ''})"
            if text:
                line += f" \"{squeeze(text)}\""
            if marks:
                line += f" [{'; '.join(marks)}]"
            lines.append(line)

has = [m for m in ("numpy scipy pandas openpyxl docx reportlab fitz pypdf PyPDF2 pdfplumber ezdxf ifcopenshell shapely "
                   "networkx ortools pulp cvxpy highspy matplotlib PIL cv2 pytesseract trimesh lxml sympy").split()
       if util.find_spec(m)]
cli = [c for c in "libreoffice soffice pdftotext pdftoppm pdfinfo tesseract gs qpdf inkscape gdalinfo freecadcmd node java"
       .split() if shutil.which(c)]
print(f"{total} files in {folders} folders.")
print("\n".join(lines))
print(f"\nPython {sys.version.split()[0]} with: {', '.join(has) or 'the standard library only'}")
print(f"Commands: {', '.join(cli) or 'none of the usual document tools'}")
'''


def trim(text: str, limit: int = LIMIT) -> str:
  """Shortens a survey to `limit` characters, hints first and file names last."""
  if len(text) <= limit:
    return text
  lines = text.split("\n")
  for size in (160, 110, 80, 60):
    short = [l if len(l) <= size else l[: size - 2] + " …" for l in lines]
    if sum(map(len, short)) + len(short) <= limit:
      return "\n".join(short)
  head = "\n".join(short)[: limit - 400]
  tail = "\n".join(lines[-3:])
  return f"{head}\n[... the list is cut here; list the rest with bash]\n{tail}"


async def survey(session: taskbridge.Session, roots: list[str]) -> str:
  """Runs the survey in the task container; returns "" when it cannot run."""
  code = base64.b64encode(SCRIPT.encode()).decode()
  folders = " ".join(f"'{r}'" for r in roots)
  command = (
      "command -v python3 >/dev/null || exit 9; mkdir -p /tmp/.redline &&"
      f" echo {code} | base64 -d > /tmp/.redline/survey.py &&"
      f" python3 /tmp/.redline/survey.py 60000 {folders} 2>&1"
  )
  try:
    result = await session.exec(command, 100)
  except taskbridge.TaskError as exc:
    await session.log(f"survey failed: {exc}")
    return ""
  if result.get("exit_code") != 0:
    await session.log(f"survey failed: {str(result.get('output'))[-300:]}")
    return ""
  return trim(result["output"].strip())
