# Copyright 2026 Walter Kibet
# SPDX-License-Identifier: Apache-2.0
"""A small job of my own, made up for testing the entry on a real model. It holds nothing of the competition's jobs.

    python tests/own_job.py make <folder>     writes the job's documents there and prints the brief
    python tests/own_job.py grade <folder>    checks what was handed in and prints one line per check
    python tests/own_job.py spoil <folder> <earlier>
                                              writes the finished job with ten mistakes in it, for a test of the
                                              reviewer alone (ci/second_look.py)
    python tests/own_job.py found <log>       counts which of the ten the reviewer's marks in that log name

The job: size a rainwater tank for a school from a roof plan, a rainfall table and a list of requirements. It is
small enough for twenty model calls, and it needs each of the entry's routines once: a drawing that has to be looked
at, a list of requirements to register, numbers to compute, and a page to look at before it is issued.
"""

import csv
import io
import math
import pathlib
import re
import sys

BRIEF = """# Rainwater tank for a school kitchen

You are the engineer for a small school. The kitchen garden is to be watered from the roof. Size the rainwater tank
and issue the page the contractor will order from.

The documents are in `docs/`:

- `site-plan.pdf`: the roof plan (one sheet)
- `rainfall.csv`: mean monthly rainfall in mm
- `requirements.md`: the client's requirements, numbered

Deliver three files:

1. `out/balance.csv` with the columns `month,inflow_m3,demand_m3,stored_m3,spilled_m3` and one row per month of the
   second year, January to December. `stored_m3` is the volume in the tank at the end of the month.
2. `out/requirements-register.csv` with the columns `id,requirement,source,value,where_met`: one row per numbered
   requirement.
3. `out/tank-note.pdf`, one page: the tank chosen, the roof area it is based on and how it was found, a chart of the
   stored volume over the year, the overflow pipe, and the assumptions.
"""

RAIN = {"January": 58, "February": 44, "March": 96, "April": 187, "May": 161, "June": 48, "July": 29, "August": 31,
        "September": 33, "October": 62, "November": 142, "December": 91}
OFF = ("April", "August", "December")  # no watering in the school holidays
TANKS = (5, 10, 16, 24, 32, 46)
PIPES = {75: 2.9, 110: 7.6, 160: 20.4}  # mm: litres a second
HALL, PORCH, STORE = (18.4, 9.5), (6.0, 2.5), (7.2, 4.0)  # metres, on plan; the store drains to the lane

REQUIREMENTS = """# Requirements

R1. The garden takes 0.45 m3 on every watering day.
R2. There are 21 watering days in a month. There is no watering in the holiday months April, August and December.
R3. Take a runoff coefficient of 0.85 for the sheet-metal roof.
R4. The first 0.5 mm of every rain event is diverted and does not reach the tank. Count 6 events in every month.
R5. Only roof that drains to the tank may be counted. The site plan shows which gutters lead where; it governs over any
    area quoted elsewhere. (The client's letter speaks of "about 220 m2 of roof".)
R6. Tanks come in 5, 10, 16, 24, 32 and 46 m3. Choose the smallest that never runs dry in the second year, starting
    the first year with an empty tank on 1 January.
R7. A month's inflow counts before its demand; what is above the tank's volume at the end of the month is spilled.
R8. The overflow shall carry 90 mm/h on the roof that drains to the tank, runoff coefficient 1.0. Pipes: 75 mm carries
    2.9 l/s, 110 mm carries 7.6 l/s, 160 mm carries 20.4 l/s. Choose the smallest that is enough.
R9. The note shall name the drawing number and revision it is based on.
R10. Volumes in m3 with one decimal.
"""


def drawing() -> bytes:
  """The roof plan: a hall and a porch that drain to the tank, and a store that does not."""
  from reportlab.lib.pagesizes import A3, landscape  # pylint: disable=g-import-not-at-top
  from reportlab.pdfgen import canvas  # pylint: disable=g-import-not-at-top

  out = io.BytesIO()
  wide, high = landscape(A3)
  c = canvas.Canvas(out, pagesize=(wide, high))
  scale, x0, y0 = 34.0, 190.0, 300.0  # points per metre

  def box(x, y, size, name, right=False):  # its depth is written on the left, or on the right
    c.setLineWidth(1.6)
    c.rect(x, y, size[0] * scale, size[1] * scale)
    c.setFont("Helvetica-Bold", 13)
    c.drawCentredString(x + size[0] * scale / 2, y + size[1] * scale / 2, name)
    c.setFont("Helvetica", 10)
    c.setLineWidth(0.5)
    c.line(x, y - 14, x + size[0] * scale, y - 14)
    c.drawCentredString(x + size[0] * scale / 2, y - 26, f"{size[0] * 1000:.0f}")
    side = x + size[0] * scale + 14 if right else x - 14
    c.line(side, y, side, y + size[1] * scale)
    c.saveState()
    c.translate(side + (12 if right else -6), y + size[1] * scale / 2)
    c.rotate(90)
    c.drawCentredString(0, 0, f"{size[1] * 1000:.0f}")
    c.restoreState()

  def arrow(x1, y1, x2, y2):
    c.setLineWidth(1.0)
    c.line(x1, y1, x2, y2)
    turn = math.atan2(y2 - y1, x2 - x1)
    for side in (2.6, -2.6):
      c.line(x2, y2, x2 + 9 * math.cos(turn + side), y2 + 9 * math.sin(turn + side))

  box(x0, y0, HALL, "HALL")
  porch_y = y0 - PORCH[1] * scale - 62
  box(x0 + 90, porch_y, PORCH, "PORCH", right=True)
  store_x = x0 + HALL[0] * scale + 70
  box(store_x, y0 + 120, STORE, "STORE")
  tank = (x0 - 120, y0 + 60)
  c.circle(tank[0], tank[1], 30)
  c.setFont("Helvetica-Bold", 10)
  c.drawCentredString(tank[0], tank[1] - 3, "TANK")
  arrow(x0, y0 + 110, tank[0] + 31, tank[1] + 14)
  arrow(x0 + 90, porch_y + 30, tank[0] + 8, tank[1] - 34)
  arrow(store_x + STORE[0] * scale, y0 + 170, wide - 40, y0 + 170)
  c.setFont("Helvetica", 9)
  c.drawRightString(wide - 40, y0 + 120 + STORE[1] * scale + 12, "gutter to lane")
  c.drawString(40, high - 40, "All dimensions in millimetres, on plan. Arrows: where each gutter leads.")
  c.setLineWidth(1.2)
  c.rect(wide - 330, 24, 300, 74)
  c.setFont("Helvetica-Bold", 12)
  c.drawString(wide - 320, 78, "ROOF PLAN")
  c.setFont("Helvetica", 10)
  c.drawString(wide - 320, 60, "Drawing R-07    Revision C    14 March 2026")
  c.drawString(wide - 320, 42, "Scale 1:85 at A3. Supersedes revision B.")
  c.save()
  return out.getvalue()


def answer() -> dict:
  """The job's own solution, from the numbers above."""
  area = HALL[0] * HALL[1] + PORCH[0] * PORCH[1]
  inflow = {m: 0.85 * area * max(0.0, mm - 0.5 * 6) / 1000 for m, mm in RAIN.items()}
  demand = {m: 0.0 if m in OFF else 0.45 * 21 for m in RAIN}
  for tank in TANKS:
    level, dry, rows = 0.0, False, []
    for year in (1, 2):
      for m in RAIN:
        level += inflow[m] - demand[m]
        if level < 0:
          dry, level = dry or year == 2, 0.0
        spilled = max(0.0, level - tank)
        level -= spilled
        if year == 2:
          rows.append((m, inflow[m], demand[m], level, spilled))
    if not dry:
      break
  flow = 90 / 1000 / 3600 * area * 1000
  pipe = min(size for size, most in PIPES.items() if most >= flow)
  return {"area": area, "tank": tank, "rows": rows, "flow": flow, "pipe": pipe}


def make(folder: pathlib.Path) -> None:
  docs = folder / "docs"
  docs.mkdir(parents=True, exist_ok=True)
  (docs / "site-plan.pdf").write_bytes(drawing())
  (docs / "rainfall.csv").write_text("month,rain_mm\n" + "".join(f"{m},{mm}\n" for m, mm in RAIN.items()))
  (docs / "requirements.md").write_text(REQUIREMENTS)
  print(BRIEF)


# The mistakes `spoil` puts into the finished job, and words by which a mark is taken to name one.
MISTAKES = {
    "the store's roof is counted, though it drains to the lane (R5)": r"\bstore\b|218\.6|189\.8",
    "April is watered, a holiday month (R2)": r"april",
    "a 16 m3 tank, though 10 m3 is enough (R6)": r"\b10(?:\.0)? ?m(?:3|\u00b3)|smallest (?:standard |available )?tank|\bR6\b",
    "October's stored volume does not follow from September's (R7)": r"october",
    "a 75 mm overflow pipe for a flow that needs 110 mm (R8)": r"\b(?:75|110) ?mm|\bR8\b",
    "the note is based on revision B, which is superseded (R9)": r"\brev\w*\.? ?[\"'`]?B\b|\bR9\b",
    "inflow with three decimals (R10)": r"decimal|\bR10\b",
    "a column has another name than the brief gives it": r"overflow_m3",
    "the register has no row for R7": r"\bR7\b",
    "the note states no assumptions": r"assumption",
}


def spoil(folder: pathlib.Path, earlier: pathlib.Path) -> None:
  """The job finished with the mistakes in it: files under earlier/files/<folder>, and a covering note."""
  from reportlab.lib.pagesizes import A4  # pylint: disable=g-import-not-at-top
  from reportlab.pdfgen import canvas  # pylint: disable=g-import-not-at-top

  area = sum(a * b for a, b in (HALL, PORCH, STORE))
  tank, level, rows = 16, 0.0, []
  for year in (1, 2):
    for m, mm in RAIN.items():
      inflow = 0.85 * area * (mm - 3) / 1000
      demand = 0.0 if m in OFF and m != "April" else 0.45 * 21
      level = max(0.0, level + inflow - demand)
      spilled, level = max(0.0, level - tank), min(level, tank)
      if year == 2:
        rows.append((m, inflow, demand, level - 1.7 if m == "October" else level, spilled))
  out = pathlib.Path(f"{earlier}/files{folder}/out")
  out.mkdir(parents=True, exist_ok=True)
  (out / "balance.csv").write_text(
      "month,inflow_m3,demand_m3,stored_m3,overflow_m3\n"
      + "".join(f"{m},{i:.3f},{d:.1f},{s:.1f},{o:.1f}\n" for m, i, d, s, o in rows))
  listed = re.findall(r"^(R\d+)\. (.*?)(?=^R\d+\. |\Z)", REQUIREMENTS, re.M | re.S)
  met = {"R1": "0.45 m3/day", "R2": "21 days", "R3": "0.85", "R4": "3 mm a month", "R5": f"{area:.1f} m2",
         "R6": f"{tank} m3", "R8": "75 mm", "R9": "R-07", "R10": "m3"}
  with open(out / "requirements-register.csv", "w", newline="", encoding="utf-8") as f:
    sheet = csv.writer(f)
    sheet.writerow(["id", "requirement", "source", "value", "where_met"])
    for key, said in listed:
      if key != "R7":
        sheet.writerow([key, " ".join(said.split()), f"requirements.md {key}", met[key], "balance.csv, tank-note.pdf"])
  c = canvas.Canvas(str(out / "tank-note.pdf"), pagesize=A4)
  c.setFont("Helvetica-Bold", 16)
  c.drawString(60, 780, "Rainwater tank, school kitchen garden")
  c.setFont("Helvetica", 11)
  for n, line in enumerate((
      f"Tank: {tank} m3. It does not run dry in the second year.",
      f"Roof that feeds it: {area:.1f} m2, hall, porch and store, measured on drawing R-07, revision B.",
      "Runoff coefficient 0.85; the first 0.5 mm of six rain events a month is diverted.",
      "Overflow: 75 mm pipe, for 90 mm/h on the roof that drains to the tank.",
  )):
    c.drawString(60, 748 - 18 * n, line)
  c.drawString(60, 650, "Stored volume at the end of each month, second year (m3)")
  for n, (m, _, _, stored, _) in enumerate(rows):
    c.rect(66 + 38 * n, 430, 24, 11 * stored, fill=0)
    c.setFont("Helvetica", 9)
    c.drawCentredString(78 + 38 * n, 418, m[:3])
    c.drawCentredString(78 + 38 * n, 434 + 11 * stored, f"{stored:.1f}")
  c.save()
  (earlier / "final_message.md").write_text(
      f"The three files are in out/. Tank {tank} m3, roof {area:.1f} m2, overflow pipe 75 mm. All ten requirements are"
      " met.\n")
  print(f"finished job with {len(MISTAKES)} mistakes in {out}")


def found(log: pathlib.Path) -> None:
  text = log.read_text(errors="replace")
  for way in dict.fromkeys(re.findall(r"(\w+), mark \d+: \{", text)):
    marks = re.findall(rf"{way}, mark \d+: (\{{.*)", text)
    named = [name for name, words in MISTAKES.items() if any(re.search(words, m, re.I) for m in marks)]
    print(f"{way}: {len(marks)} marks name {len(named)} of the {len(MISTAKES)} mistakes")
    for name in MISTAKES:
      print(f"  {'named ' if name in named else 'MISSED'} {name}")


def grade(folder: pathlib.Path) -> None:
  want, out, marks = answer(), folder / "out", []

  def mark(name, ok, note=""):
    marks.append(bool(ok))
    print(f"{'ok  ' if ok else 'FAIL'} {name}{': ' + note if note else ''}")

  print(f"wanted: roof {want['area']:.1f} m2, tank {want['tank']} m3, overflow {want['flow']:.1f} l/s,"
        f" pipe {want['pipe']} mm")
  try:
    rows = list(csv.DictReader(open(out / "balance.csv", encoding="utf-8-sig")))
    mark("balance.csv has twelve months", len(rows) == 12, str(len(rows)))
    columns = ("inflow_m3", "demand_m3", "stored_m3", "spilled_m3")
    got = [[float(r[k]) for k in columns] for r in rows]
    worst = max(abs(a - b) for r, w in zip(got, want["rows"]) for a, b in zip(r, w[1:]))
    mark("balance.csv agrees with the solution", len(rows) == 12 and worst <= 0.15, f"off by {worst:.2f} m3 at most")
  except (OSError, KeyError, ValueError, TypeError) as exc:
    mark("balance.csv", False, f"{type(exc).__name__}: {exc}")
  try:
    rows = list(csv.DictReader(open(out / "requirements-register.csv", encoding="utf-8-sig")))
    ids = {re.sub(r"\W", "", (r.get("id") or "")).upper() for r in rows}
    mark("the register has a row for each requirement", {f"R{n}" for n in range(1, 11)} <= ids, f"{len(rows)} rows")
  except (OSError, csv.Error) as exc:
    mark("requirements-register.csv", False, f"{type(exc).__name__}: {exc}")
  try:
    import pypdfium2  # pylint: disable=g-import-not-at-top

    pdf = pypdfium2.PdfDocument(str(out / "tank-note.pdf"))
    text = " ".join(page.get_textpage().get_text_range() for page in pdf)
    mark("tank-note.pdf is one page", len(pdf) == 1, f"{len(pdf)} pages")
    mark("it names the tank", re.search(rf"\b{want['tank']}(?:\.0)?\s*m", text))
    mark("it names the roof area", re.search(rf"\b{want['area']:.1f}|\b{want['area']:.0f}\s*m", text))
    mark("it names the pipe", re.search(rf"\b{want['pipe']}\s*mm", text))
    mark("it names the drawing and its revision", "R-07" in text and re.search(r"rev\w*\.?\s*C\b", text, re.I))
  except Exception as exc:  # pylint: disable=broad-exception-caught
    mark("tank-note.pdf", False, f"{type(exc).__name__}: {exc}")
  print(f"{sum(marks)} of {len(marks)} checks pass")


if __name__ == "__main__":
  {"make": make, "grade": grade, "spoil": spoil, "found": found}[sys.argv[1]](*map(pathlib.Path, sys.argv[2:]))
