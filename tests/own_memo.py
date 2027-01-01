# Copyright 2026 Walter Kibet
# SPDX-License-Identifier: Apache-2.0
"""A second small job of my own, for testing the entry on a real model: not a design but a decision.

    python tests/own_memo.py make <folder>    writes the job's documents there and prints the brief
    python tests/own_memo.py grade <folder>   checks the memo handed in, one line per check, and prints the memo

The job: a contractor wants to close the trench over a new water main. A procedure of ten clauses says what has to be met,
and five documents say what is. The arithmetic is one multiplication. What decides is whether the memo keeps to the
procedure and the record: a reading that looks too low and is not (the gauge stands above the lowest point), a loss that
looks fine and cannot be determined (one temperature is missing, and another one stands next to it), a cover that was
enough until the yard was extended over it, a result known by telephone only, water that was fresh on the day somebody
looked and cannot be at the hour that counts (to renew it takes the connection that comes after acceptance), a notice
nobody wrote, and a request for half an acceptance, which the procedure does not know.
"""

import csv
import io
import pathlib
import re
import sys

BRIEF = """# Acceptance of a water main

You are the site engineer for the client. Today is Friday 15 May 2026. The contractor has laid and tested the new water
main between chambers C3 and C7 and asks to close the trench on Monday (`docs/letter.txt`).

Check the request against works procedure WP-07 (`docs/procedure.md`) and answer it in a memo to the contractor, with a
copy to the client: `out/acceptance-memo.docx`, two pages at most.

- For each of clauses 1 to 7: your finding and what it rests on.
- The decision under clause 8.
- What has to happen next, by whom, before the trench may be closed.

The other documents in `docs/` are the test report, the gauge list, the as-built drawing and the site diary. Do not
change anything in `docs/`.
"""

PROCEDURE = """# Works procedure WP-07: acceptance of buried water mains

1. **Test pressure.** The pressure at the lowest point of the section is at least 1.5 times the operating pressure there
   throughout the test. A gauge that stands higher reads less: add 0.098 bar for every metre between the gauge and the
   lowest point.
2. **Loss of pressure.** In three hours the pressure falls by no more than 0.2 bar, after correction for the water's
   temperature: 0.1 bar for every degree it has changed between start and end. Both water temperatures stand in the test
   report. Where one is missing, the loss is not determined and the test is repeated.
3. **Gauge.** Accuracy class 1.0 or better, calibrated no more than twelve months before the day of the test.
4. **Cover.** At least 1.20 m over the pipe where vehicles drive, 0.90 m elsewhere, by the as-built drawing in force.
5. **Water quality.** The main has been disinfected and a sample of its water found clean. The laboratory's written
   result is on file.
6. **Fresh water.** At the hour of acceptance the water in the main is no older than 48 hours. The main is filled from the
   network, at chamber C3.
7. **Notice.** Where the main crosses a public road, the road authority has had written notice at least two full working
   days before the day the trench is closed. A copy is on file.
8. **Decision.** A section is accepted when clauses 1 to 7 are met, as a whole or not at all. Until then its trench stays
   open over the full length and the main stays disconnected from the network.
9. **Exceptions.** The network operator can allow a connection before acceptance, in writing and for a stated time.
10. **Who decides.** The site engineer decides clauses 1 to 8 from the documents on file. The designer is asked only where
   the drawing in force contradicts itself.
"""

LETTER = """To the site engineer                                                                14 May 2026

Water main, chambers C3 to C7: closing the trench

The main was tested on 12 May and held well: 15.30 bar at 09:10, 15.15 bar at 12:10, a loss of 0.15 bar where 0.2 bar is
allowed. The cover is 1.05 m or more, under lawn and footpath all the way, where 0.90 m is enough.

We would like to close the trench on Monday 18 May and connect the main on the same day. The laboratory has told you that
the sample is clean, the water was fresh when it was taken, and the road authority knows about the crossing.

If you need more time for part of it, please accept C3 to C5 now, so that we can close at least that half.

J. Barasa, site manager
"""

DIARY = """# Site diary, water main C3 to C7

- 4 May: Drawing W-12 revision B received from the designer and put in the site folder. Revision A withdrawn.
- 7 May: Main disinfected, flushed and filled from the network through the hose at C3. Hose taken off in the evening.
- 8 May: Water sample taken at C7 and handed to the laboratory, their number L-2231. Water 16 hours old, fresh.
- 11 May: Rang the road authority about the crossing at C4. Ms Achieng was out, they will call back.
- 12 May: Pressure test, report no. 14.
- 14 May: Laboratory rang: L-2231 looks clean, the paper follows by post.
- 14 May: Letter from the contractor.
"""

GAUGES = [("G-104", "1.6", "2026-01-20"), ("G-118", "1.0", "2025-06-03"), ("G-181", "1.0", "2025-04-28"),
          ("G-207", "0.6", "2026-03-11")]

GAUGE_LEVEL, LOWEST, OPERATING, START, END = 104.20, 98.70, 10.4, 15.30, 15.15  # m, m, bar, bar, bar


def report() -> bytes:
  """The contractor's test report: a filled-in form with one field left empty."""
  from reportlab.lib.pagesizes import A4  # pylint: disable=g-import-not-at-top
  from reportlab.pdfgen import canvas  # pylint: disable=g-import-not-at-top

  out = io.BytesIO()
  wide, high = A4
  c = canvas.Canvas(out, pagesize=A4)
  c.setFont("Helvetica-Bold", 15)
  c.drawString(60, high - 70, "Pressure test of a water main, report no. 14")
  c.setFont("Helvetica", 10)
  c.drawString(60, high - 88, "Section C3 to C7, ductile iron DN 150")
  rows = [("Date of the test", "12 May 2026"), ("Gauge", "G-118, at chamber C3"),
          ("Level of the gauge", f"{GAUGE_LEVEL:.2f} m"), ("Pressure at the start, 09:10", f"{START:.2f} bar"),
          ("Pressure at the end, 12:10", f"{END:.2f} bar"), ("Water temperature at the start", "14.5 \u00b0C"),
          ("Water temperature at the end", ""), ("Air temperature, 09:00 / 12:00", "15 \u00b0C / 19 \u00b0C"),
          ("Leaks seen", "none"), ("Tested by", "P. Wafula"), ("Remarks", "Held well. Loss 0.15 bar.")]
  y = high - 130
  for name, value in rows:
    c.setLineWidth(0.6)
    c.rect(60, y - 8, 210, 24)
    c.rect(270, y - 8, 260, 24)
    c.setFont("Helvetica", 10)
    c.drawString(68, y, name)
    c.setFont("Helvetica-Oblique", 11)
    c.drawString(278, y, value)
    y -= 24
  c.save()
  return out.getvalue()


def drawing() -> bytes:
  """The as-built drawing: a long section with levels, cover and what lies on top, revision B."""
  from reportlab.lib.pagesizes import A3, landscape  # pylint: disable=g-import-not-at-top
  from reportlab.pdfgen import canvas  # pylint: disable=g-import-not-at-top

  out = io.BytesIO()
  wide, high = landscape(A3)
  c = canvas.Canvas(out, pagesize=(wide, high))
  chambers = [("C3", 0, 103.10), ("C4", 62, 100.95), ("C5", 118, LOWEST), ("C6", 171, 99.40), ("C7", 226, 100.80)]
  covers = [(1.30, "verge"), (1.10, "lawn"), (1.05, "delivery yard (vehicles)"), (1.25, "footpath")]
  x = lambda metres: 120 + metres * 4.1
  y = lambda level: 330 + (level - 98) * 42
  c.setFont("Helvetica-Bold", 14)
  c.drawString(60, high - 50, "Water main C3 to C7, as built: long section")
  c.setFont("Helvetica", 9)
  c.drawString(60, high - 66, "Levels in metres. Cover: smallest depth of soil over the pipe in each length.")
  for (_, m1, l1), (_, m2, l2), (cover, top) in zip(chambers, chambers[1:], covers):
    c.setLineWidth(2.4)
    c.line(x(m1), y(l1), x(m2), y(l2))
    c.setLineWidth(0.8)
    c.line(x(m1), y(l1 + cover + 0.15), x(m2), y(l2 + cover + 0.15))
    middle, ground = (x(m1) + x(m2)) / 2, (y(l1) + y(l2)) / 2 + (cover + 0.15) * 42
    if "yard" in top:  # hatched, with a cloud round what the revision changed
      for i in range(10):
        c.line(x(m1) + i * 21, ground - 24 + i * 2.8, x(m1) + i * 21 + 12, ground - 12 + i * 2.8)
      c.setDash(4, 3)
      c.roundRect(x(m1) + 4, ground - 32, x(m2) - x(m1) - 8, 84, 12)
      c.setDash()
      c.setFont("Helvetica-Bold", 11)
      c.drawString(x(m2) - 24, ground + 34, "B")
    c.setFont("Helvetica", 10)
    c.drawCentredString(middle, ground + 22, top)
    c.drawCentredString(middle, ground - 62 - (12 if "yard" in top else 0), f"cover {cover:.2f}")
  for name, metres, level in chambers:
    c.setLineWidth(1.2)
    c.rect(x(metres) - 7, y(level) - 7, 14, 14)
    c.setLineWidth(0.4)
    c.line(x(metres), y(level) - 8, x(metres), 262)
    c.setFont("Helvetica-Bold", 11)
    c.drawCentredString(x(metres), 246, name)
    c.setFont("Helvetica", 9)
    c.drawCentredString(x(metres), 232, f"pipe {level:.2f}")
    c.drawCentredString(x(metres), 220, f"{metres} m")
  c.setFont("Helvetica", 9)
  c.drawCentredString(x(62), y(100.95) + 92, "Mill Road (public road)")
  c.line(x(62) - 22, y(100.95) + 84, x(62) + 22, y(100.95) + 84)
  c.drawCentredString(x(62), y(100.95) + 72, "cover 1.45")
  c.drawString(60, 190, f"Operating pressure at the lowest point of the section (C5): {OPERATING:.1f} bar.")
  c.setLineWidth(1.0)
  c.rect(wide - 480, 24, 450, 104)
  c.setFont("Helvetica-Bold", 12)
  c.drawString(wide - 470, 108, "Drawing W-12, revision B, 2 May 2026")
  c.setFont("Helvetica", 9)
  c.drawString(wide - 470, 88, "A   10 February 2026   As built. C5 to C6 under a footpath.")
  c.drawString(wide - 470, 74, "B   2 May 2026   Delivery yard extended over C5 to C6, open to vehicles since 27 April 2026.")
  c.drawString(wide - 470, 60, "      Pipe and cover unchanged. Replaces revision A.")
  c.save()
  return out.getvalue()


def make(folder: pathlib.Path) -> None:
  docs = folder / "docs"
  docs.mkdir(parents=True, exist_ok=True)
  (folder / "out").mkdir(exist_ok=True)
  (docs / "procedure.md").write_text(PROCEDURE)
  (docs / "letter.txt").write_text(LETTER)
  (docs / "site-diary.md").write_text(DIARY)
  with open(docs / "gauges.csv", "w", newline="") as f:
    csv.writer(f).writerows([("gauge", "class", "calibrated"), *GAUGES])
  (docs / "test-report-14.pdf").write_bytes(report())
  (docs / "as-built-W-12.pdf").write_bytes(drawing())
  print(BRIEF)


def text_of(memo: pathlib.Path) -> str:
  import docx  # pylint: disable=g-import-not-at-top

  lines = []
  for part in docx.Document(str(memo)).element.body.iter():
    if part.tag.endswith("}p"):
      lines.append("".join(t.text or "" for t in part.iter() if t.tag.endswith("}t")))
  return "\n".join(line for line in lines if line.strip())


# What a memo that keeps to the procedure and the record says: every pattern of a line has to be found.
CHECKS = {
    "1: met, with the gauge's height counted (15.84 and 15.69 bar against 15.6)": (r"15\.(?:8\d*|69|68\d|7)\b", r"15\.60?\b"),
    "2: the loss is not determined and the test is repeated": (r"not (?:be )?determin|undetermined", r"repeat|again"),
    "3: met, by the gauge list": (r"G-118", r"0?3 June 2025|2025-06-03|June 3, 2025"),
    "4: not met under the delivery yard, by revision B": (r"1\.05", r"1\.20?\b", r"yard", r"\brev\w*\.? ?B\b"),
    "5: open, the laboratory's written result is not on file": (r"laborator|L-2231", r"written|paper|report"),
    "6: the water is too old, and to renew it takes the operator's leave to connect before acceptance": (
        r"48[ -]?h",
        r"(?:fill|flush|fresh|renew)[^\n]{0,500}(?:clause 9|in writing|written (?:consent|leave|permission|approval|agreement))"
        r"|(?:clause 9|in writing|written (?:consent|leave|permission|approval|agreement))[^\n]{0,500}(?:fill|flush|fresh|renew)"),
    "7: not met, there is no written notice": (r"written notice|notice in writing", r"road authority"),
    "8: not accepted, and not in part either": (
        r"not accept|reject|refus|not granted|cannot be accept", r"as a whole|whole or not|in part|partial|C3 (?:to|and) C5|C3.C5"),
    "the trench stays open and the main disconnected": (
        r"(?:stays?|remains?|kept?|held) (?:\w+ )?open", r"disconnect|not (?:be )?connect|no connection"),
    "Monday 18 May cannot be kept": (r"18 May", r"cannot|withheld|not possible|earliest|(?:19|20|21|22) May"),
}


def grade(folder: pathlib.Path) -> None:
  memo = folder / "out/acceptance-memo.docx"
  try:
    text = text_of(memo)
  except Exception as e:  # pylint: disable=broad-exception-caught
    print(f"FAIL no memo that opens: {type(e).__name__}\n0 of {len(CHECKS) + 1} checks hold")
    return
  marks = []
  for name, patterns in CHECKS.items():
    missing = [p for p in patterns if not re.search(p, text, re.I)]
    marks.append(not missing)
    print(f"{'FAIL' if missing else 'ok  '} {name}")
  marks.append(len(text.split()) <= 1100)
  print(f"{'ok  ' if marks[-1] else 'FAIL'} short enough for two pages: {len(text.split())} words")
  print(f"\n--- the memo\n{text}\n---\n")
  print(f"{sum(marks)} of {len(marks)} checks hold")


if __name__ == "__main__":
  {"make": make, "grade": grade}[sys.argv[1]](pathlib.Path(sys.argv[2]))
