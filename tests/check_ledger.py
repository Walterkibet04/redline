# Copyright 2026 Walter Kibet
# SPDX-License-Identifier: Apache-2.0
"""Checks the register look-up on a small made-up project folder: python tests/check_ledger.py"""

import json
import os
import pathlib
import subprocess
import sys
import tempfile
import time
import zipfile

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
import ledger  # pylint: disable=g-import-not-at-top

ROWS = '''document,clause,requirement,value
EDS-4 Electrical Design Standard,2.1,Feeder load,91 kVA
EDS-4 Electrical Design Standard / S-101,2.2,Feeder load,92 kVA
EDS-4 Electrical Design Standard,"2.3, 2.4",Feeder loads,93 kVA
EDS-4 Electrical Design Standard,2.5,Limits,"95 kVA; 7 circuits; 3 ways"
EDS-4 Electrical Design Standard,2.6,Feeder load,see sheet Loads
EDS-4 Electrical Design Standard,2.7,Clear width,"15'-6"""
EDS-4 Electrical Design Standard,9.9.9,Feeder load,99 kVA
EDS-4 Electrical Design Standard,2.8,Our own result,88.437 kVA
EDS-4 Rev 1,2.1,Feeder load,70 kVA
'''
EXPECTED = {"two": 2, "many": 1, "vague": 1, "feet": 1, "clause": 1, "value": 1, "dead": 1, "silent": 1}

# A register in columns the brief named itself: no clause column, and cells written the brief's way.
OWN = '''id,requirement,source,value,where_met
R1,Feeder 1 load,"EDS-4 2.1, 2.2",91 kVA,out/report.md
R2,Clear width,RFI-007 / EDS-4,"15'-6""; 3 ways; 7 circuits",out/report.md
R3,Feeder 1 load,EDS-4 Rev 1,70 kVA,out/report.md
'''

BRIEFS = [
    ("Deliver `constraint_register.xlsx`, one row per requirement: document, clause, value.",
     {"name": "constraint_register.xlsx", "sheet": "", "clause": "yes"}),
    ("| `Register` | `document`, `clause`, `requirement`, `value` |", {"name": "", "sheet": "register", "clause": "yes"}),
    ("Deliver `requirements-register.csv` with the columns `id,requirement,source`.",
     {"name": "requirements-register.csv", "sheet": "", "clause": ""}),
    ("Fill in `disposition_register.csv`, one row per review comment.", None),
    ("Item 54 on the verification register has to close before Friday.", None),
]


def main():
  for text, want in BRIEFS:
    assert ledger.wanted(text) == want, (text, ledger.wanted(text))
  with tempfile.TemporaryDirectory() as tmp:
    job = pathlib.Path(tmp)
    (job / "docs/archive").mkdir(parents=True)
    (job / "out").mkdir()
    (job / "docs/EDS-4_Electrical_Design_Standard_REV2.txt").write_text(
        "".join(f"2.{n} Feeder {n} shall not exceed {90 + n} kVA.\n\n" for n in range(1, 10)))
    (job / "docs/archive/EDS-4_Electrical_Design_Standard_REV1.txt").write_text("SUPERSEDED\n2.1 Feeder 1 shall not exceed 70 kVA.\n")
    (job / "docs/RFI-007_Door_Width.txt").write_text("Response: the clear width shall be 15.5 ft.\n")
    time.sleep(1.1)
    (job / "start").touch()
    time.sleep(1.1)
    (job / "out/constraint_register.csv").write_text(ROWS)

    def look_up(**more):
      ask = {"name": "constraint_register.csv", "sheet": "", "roots": [tmp], "since": str(job / "start"), **more}
      done = subprocess.run([sys.executable, "-c", ledger.SCRIPT, json.dumps(ask)], capture_output=True, text=True, check=True)
      return json.loads(done.stdout)

    found = look_up()
    assert {k: found[k] for k in EXPECTED} == EXPECTED, found
    package = job / "out/package.zip"
    with zipfile.ZipFile(package, "w") as z:
      z.writestr("report.md", "no register in here")
    assert "not inside the package" in look_up(goal=str(package))["text"]
    with zipfile.ZipFile(package, "w") as z:
      z.write(job / "out/constraint_register.csv", "constraint_register.csv")
    assert look_up(goal=str(package))["path"].startswith(str(package))
    os.remove(package)
    assert look_up(name="another_register.csv")["state"] == "missing"
    kept = [["H1", "Feeder 1 shall not exceed 91 kVA", "EDS-4 2.1"], ["H2", "Clear width at least 15.5 ft", "RFI-007"],
            ["S1", "Spare breaker spaces: 20 percent", "EDS-4 3.4"]]
    found = look_up(kept=kept)
    assert found["left_out"] == 1 and "S1: Spare breaker spaces" in found["text"], found["text"]
    (job / "out/constraint_register.csv").write_text(OWN)
    assert look_up()["state"] == "empty"  # the brief wants document and clause, and this has no clause column
    found = look_up(clause="")
    assert found["rows"] == 3 and found["dead"] == 1 and not any(found[k] for k in EXPECTED if k != "dead"), found
    (job / "out/constraint_register.csv").write_text("id,requirement,status\nR1,Feeder 1 load,met\n")
    assert look_up(clause="")["state"] == "own"
    (job / "out/constraint_register.csv").write_text(ROWS.split("\n")[0] + "\n")
    assert look_up()["state"] == look_up(clause="")["state"] == "empty"
    (job / "out/constraint_register.xlsx").write_text("typed as text")
    assert look_up(name="constraint_register.xlsx")["state"] == "unreadable"
  print("ledger: ok")


if __name__ == "__main__":
  main()
