#!/usr/bin/env python3
"""Build /filesystem/Corwyn_PTO_Memo.docx — DER Program Office determination memo
re: Permission to Operate, Corwyn Office Complex PV (PXA-2023-0629).
Re-run after any change of the settled results below; the docx is regenerated whole."""
from docx import Document
from docx.shared import Pt, Inches, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT
import datetime

OUT = "/filesystem/Corwyn_PTO_Memo.docx"

# ---------------------------------------------------------------- settled results
SITE = "Corwyn Office Complex PV"
APP = "PXA-2023-0629"
FEEDER = "ALN-072"
CAPACITY = "700 kW ac (five Vexlar VX-140C inverters, 140 kW ac each)"
PTO_DATE = "08/04/2025"
RECORD_DATE = "07/14/2025"
DETERMINATION = ("Determination: Permission to Operate can issue on 08/04/2025. "
                 "Nothing on the record reviewed by this Office stands in the way.")

doc = Document()

# base styles
st = doc.styles["Normal"]
st.font.name = "Calibri"
st.font.size = Pt(10.5)
for sec in doc.sections:
    sec.top_margin = Inches(0.9); sec.bottom_margin = Inches(0.9)
    sec.left_margin = Inches(0.95); sec.right_margin = Inches(0.95)

def para(text, bold=False, size=None, space_after=6, italic=False, align=None):
    p = doc.add_paragraph()
    r = p.add_run(text)
    r.bold = bold; r.italic = italic
    if size: r.font.size = Pt(size)
    p.paragraph_format.space_after = Pt(space_after)
    if align: p.alignment = align
    return p

def heading(text, size=11.5):
    p = doc.add_paragraph()
    r = p.add_run(text); r.bold = True; r.font.size = Pt(size)
    p.paragraph_format.space_before = Pt(10); p.paragraph_format.space_after = Pt(4)
    return p

def bullet(text, bold_lead=None):
    p = doc.add_paragraph(style="List Bullet")
    if bold_lead:
        r = p.add_run(bold_lead); r.bold = True
        p.add_run(text)
    else:
        p.add_run(text)
    p.paragraph_format.space_after = Pt(3)
    return p

def table(rows, widths=None, header=True):
    t = doc.add_table(rows=0, cols=len(rows[0]))
    t.style = "Table Grid"
    t.alignment = WD_TABLE_ALIGNMENT.LEFT
    for i, row in enumerate(rows):
        cells = t.add_row().cells
        for j, val in enumerate(row):
            cells[j].text = ""
            p = cells[j].paragraphs[0]
            r = p.add_run(str(val)); r.font.size = Pt(9.5)
            if header and i == 0: r.bold = True
            p.paragraph_format.space_after = Pt(1)
    if widths:
        for j, w in enumerate(widths):
            for row in t.rows:
                row.cells[j].width = Inches(w)
    return t

# ---------------------------------------------------------------- letterhead
para("ALLENIOM UTILITIES — DER PROGRAM OFFICE", bold=True, size=13, space_after=1)
para("4200 Veldmere Boulevard, Halston, Alleron 01HA · (612) 555-0100 · der.program@alleniom.com",
     size=8.5, space_after=10, italic=True)

p = doc.add_paragraph(); p.alignment = WD_ALIGN_PARAGRAPH.CENTER
r = p.add_run("MEMORANDUM"); r.bold = True; r.font.size = Pt(14)
p.paragraph_format.space_after = Pt(8)

hdr = [
    ["TO:", "Lena Kovalchuk, SOC Shift Supervisor, System Operations Center"],
    ["FROM:", "Reviewing Engineer, P.E. — DER Program Office (for signature)"],
    ["DATE:", RECORD_DATE],
    ["SUBJECT:", "Permission to Operate — %s (%s), feeder %s: determination on the record as of %s; "
                 "requested PTO date %s" % (SITE, APP, FEEDER, RECORD_DATE, PTO_DATE)],
    ["FILE:", "Interconnection file %s — Corwyn Realty Partners, 2400 Corwyn Parkway, Wrenford, Alleron 04WR" % APP],
    ["RESPONSE TO:", "Corwyn Realty Partners' request of 07/10/2025 (Nadia Ferreira-Holt) and your inquiry of this Office"],
]
t = doc.add_table(rows=0, cols=2); t.style = "Table Grid"
for k, v in hdr:
    c = t.add_row().cells
    c[0].text = ""; c[1].text = ""
    r1 = c[0].paragraphs[0].add_run(k); r1.bold = True; r1.font.size = Pt(9.5)
    r2 = c[1].paragraphs[0].add_run(v); r2.font.size = Pt(9.5)
    c[0].width = Inches(1.15); c[1].width = Inches(5.45)
doc.add_paragraph()

# ---------------------------------------------------------------- 1. determination
heading("1.  Determination")
para(DETERMINATION, bold=True)
para("On the interconnection record for %s as it stands at %s, every condition that the "
     "Interconnection Service Agreement and the program standards place in this Office's custody is "
     "satisfied on paper: the ISA is executed, the authority having jurisdiction has given final "
     "approval, the witness test is complete and passed, the installed inverter is carried on the "
     "current Certified Equipment List, the revenue meter is set and tested, there is no unpaid "
     "construction work-order balance, no notice of impending withdrawal, and no hold of any kind on "
     "this application. Nothing has to be cured by anyone — Corwyn Realty Partners included — before "
     "08/04/2025 on the matters this memo covers." % (SITE, RECORD_DATE))
para("Four matters are under separate review by their owners and are outside this memo and outside "
     "this determination (Section 5). This Office has been asked whether anything on the record stands "
     "in the way of PTO on 08/04/2025; as to the record this Office keeps, it does not. If any of the four "
     "separately reviewed matters is not closed by its owner before 08/04/2025, that owner must say so "
     "on its own record; nothing in this Office's record indicates that any of them cannot be closed "
     "before that date.")

# ---------------------------------------------------------------- 2. basis
heading("2.  Basis — the Permission-to-Operate conditions of the ISA")
para("ISA-Corwyn-Office-Complex, Rev Final, executed 09/12/2024, Article 6.2, states that parallel "
     "operation begins only with the Company's written permission to operate, issued once four "
     "conditions are met. Each is met on the record:")
table([
    ["ISA Art. 6.2 condition", "Status on the record (as of %s)" % RECORD_DATE, "Document of record"],
    ["Interconnection Service Agreement executed",
     "Executed 09/12/2024 (Company 09/12/2024; Corwyn Realty Partners 09/10/2024). Capacity and POI "
     "are material terms (Art. 2.6); the as-built facility matches them (five VX-140C inverters, "
     "140 kW ac each = 700 kW ac; POI at the Company's recloser on feeder ALN-072), so no "
     "post-execution change under DIS-01 Rev 4 §7 / Tariff §12.6 has occurred.",
     "ISA-Corwyn-Office-Complex Rev Final; Executed Summary; Brantley Electric equipment schedule "
     "E-101 Rev C (06/24/2025)"],
    ["Company's facilities commissioned and accepted",
     "Revenue meter RM-0629 set and tested by Alleniom Metering; delivered and registers verified "
     "07/08/2025. The RTU and POI recloser acceptances of 07/08/2025 are recorded on the commissioning "
     "checklist, but the installation, configuration and commissioning tests of the Company's RTU and "
     "POI recloser are under separate review (SCADA/EMS Engineering; Distribution Protection "
     "Engineering) and are not relied on here (Section 5).",
     "Commissioning checklist CX-CW-01 Rev 2 (07/14/2025)"],
    ["Telemetry live at the System Operations Center",
     "Confirmed live at the SOC by you, SOC Shift Supervisor, 07/08/2025, recorded on the commissioning "
     "checklist. TCS-02 §5 requires the SOC Shift Supervisor on shift to confirm §5 at the moment PTO "
     "is issued; that confirmation is yours to make again on 08/04/2025. The site is not on the SOC "
     "PTO-Hold Log (DER-EQP-SOC-PTOH, as of 07/14/2025), which lists only sites without installed, "
     "end-to-end-commissioned RTUs presenting valid points.",
     "CX-CW-01 Rev 2; TCS-02 §5; DER-EQP-SOC-PTOH (07/14/2025)"],
    ["Witness test complete",
     "Held 07/08/2025 under switching order DO-2025-0677 with the SOC observing; record WT-0629-01 "
     "(Rev 0, 07/08/2025) signed by the witness engineer M. Halbrook, P.E. All test points passed: "
     "voltage and frequency trip tests on INV-C1 to INV-C5 (worst clearing times per group: 0.15 s "
     "against the 0.16 s limit, 1.98 s against the 2.0 s limit, 12.9 s against the 13.0 s limit, 20.9 s "
     "against the 21.0 s limit and 299.7 s against the 300 s limit — every test point within its "
     "limit), ride-through settings "
     "verified value-by-value against the Category III table, DER-side disconnects proven, "
     "facility anti-islanding at 608 kW export with all five inverters down in 0.39–0.46 s against "
     "the 2.0 s limit (which also satisfies ISA Art. 8.2), and enter-service resumption at "
     "301–304 s against the 300 s minimum.",
     "WT-0629-01 Rev 0; ENG-PRC-014 Rev 3 §4.2–§4.3; IEEE 1547.1-2020"],
    ["Authority having jurisdiction — final approval of the customer's facilities",
     "City of Wrenford Certificate of Final Approval under electrical permit WEP-25-0317 issued "
     "07/02/2025, final inspection approved with no corrections; the certificate states the permitted "
     "work may be energized and operated in parallel on the utility's permission. The 07/08/2025 "
     "witness-test parallel operation therefore took place after final approval, as the permit "
     "requires.",
     "Permit WEP-25-0317 (05/27/2025); Certificate of Final Approval (07/02/2025)"],
], widths=[1.7, 3.3, 1.6])
doc.add_paragraph()

# ---------------------------------------------------------------- 3. witness test / CEL
heading("3.  Witness test requirement and certified-equipment check")
bullet("Under ENG-PRC-014 Rev 3 §3 and §4.1, a witness-test waiver is available only where every "
       "inverter and every protective device at the facility is carried on the current CEL edition. "
       "The commissioning coordinator's determination on CX-CW-01 Rev 2 is correct: the five Vexlar "
       "VX-140C inverters are carried on CEL-2025-Q2 (Inverters tab, row 18; UL 1741-SB; certification "
       "of record effective 09/16/2024 — matching the Vexlar certificate of conformance "
       "VX-CC-25-0522 of 05/22/2025, firmware family 4.2, UL 1741 including Supplement SB, "
       "IEEE 1547-2018 Category III, all type tests passed), but the SWBD-PV breakers are protective "
       "devices not carried on the CEL, so the facility is ineligible for a waiver and an on-site "
       "witness test is required. That test was held and passed (Section 2). PTO is not being issued "
       "against a waiver, so the waiver rule is not a path anyone needs to rely on.",
       bold_lead="Waiver correctly not used. ")
bullet("CEL-2025-Q2 (published 04/30/2025, superseding CEL-2024-Q4) is the current edition on the "
       "record date, and it is the edition the checklist cites. The next scheduled edition "
       "(CEL-2025-Q3, planned 07/31/2025) falls before 08/04/2025; if it is published before PTO and "
       "delists the VX-140C, ENG-PRC-014 Rev 3 §3 would not revive a waiver need — the on-site witness "
       "test of 07/08/2025 is complete and is not conditioned on later CEL contents. The certificate of "
       "conformance supporting the listing relied upon is on file, as §4.3 requires.",
       bold_lead="Current CEL edition. ")
bullet("CX-CW-01 Rev 2 carries the CEL edition identifier and the CEL row reference for the installed "
       "model, the witness-test-required determination, the signed witness record, the certificate of "
       "conformance and the customer correspondence, satisfying each ENG-PRC-014 §4.3 documentation "
       "element. The commissioning record is complete on its face; under §4.3 it is a prerequisite to "
       "PTO issuance by the SOC, and it is in place.",
       bold_lead="Commissioning record complete. ")

# ---------------------------------------------------------------- 4. negative checks
heading("4.  Checks that could have stood in the way and did not")
table([
    ["Check", "Result on the record (as of %s)" % RECORD_DATE, "Source"],
    ["Program queue posture", "Active — not on hold. Status \u201ccommissioning\u201d, queue date 07/11/2023. "
     "(Queue position itself is under separate review with Meera Vellanki and is not relied on here.)",
     "2025-07-14 Active Queue Report; On-Hold Queue Report 07/14/2025"],
    ["Holds and flags", "PXA-2023-0629 does not appear on the Abnormality Hold List, the Standards "
     "Conflict Hold List (SCR-HL-004 Rev 12), the On-Hold Queue Report, the SOC PTO-Hold Log, or the "
     "Completed Sites Awaiting Utility Equipment register (its RTU and recloser are installed).",
     "Screening lists and equipment registers, all as of 07/14/2025"],
    ["Payment", "No Corwyn construction work-order invoice or open balance appears on the Construction "
     "Work-Order Payment Ledger as of 07/14/2025, and no Tariff §12.5 payment-default notice has been "
     "issued; no payment hold exists. (ISA Art. 10.1.)",
     "Construction WO Payment Ledger (FIN-GL, 07/14/2025); Tariff §12.5"],
    ["Withdrawal exposure", "No Notice of Impending Withdrawal/Cancellation has been issued to this "
     "application (Tariff §12.4 log, ICQ-WNL-STANDING Rev 2025.28, as of 07/14/2025).",
     "Withdrawal Notice Log"],
    ["Aggregation / existing DER", "The existing-DER register (as of 07/14/2025) shows no DER at "
     "2400 Corwyn Parkway; there is no legacy equipment at this PCC to aggregate under DIS-01 Rev 4 "
     "§3.4, and no shared-POI question under §3.5.",
     "Existing-DER Register Extract"],
    ["Capacity and configuration", "As-built 700 kW ac at the POI matches the ISA material term "
     "(five \u00d7 140 kW ac VX-140C; 18 strings of 17 Ardenne AM-550 modules per canopy). No "
     "post-execution change to capacity or POI, so DIS-01 Rev 4 §7 / Tariff §12.6 (withdrawal and "
     "re-application) is not triggered. Classification is unchanged: commercial small-scale "
     "500 kW–1 MW, Table 5-1 Category 2.",
     "ISA Art. 2; equipment, string and combiner, and cable schedules Rev C (06/24/2025)"],
    ["Station service for telemetry", "The RTU enclosure is fed from a dedicated 20 A circuit through "
     "a 1.5 kVA online UPS; the record shows 5.5 h ride-through at the RTU load, above the 4 h minimum "
     "of TCS-02 §3.4 (and above it even on the data sheet's 20 percent end-of-life derating).",
     "Equipment schedule E-101 Rev C; Corvane OL-1500R data sheet; TCS-02 §3.4"],
    ["Permit conditions", "The permit's bar on energizing before final approval was respected: the "
     "only pre-PTO parallel operation was the 07/08/2025 witness test, after the 07/02/2025 final "
     "approval, under switching order DO-2025-0677 with the SOC observing, as ISA Art. 6.1 permits.",
     "WEP-25-0317; WT-0629-01; ISA Art. 6.1"],
], widths=[1.35, 3.75, 1.5])
doc.add_paragraph()

# ---------------------------------------------------------------- 5. separate review
heading("5.  Matters under separate review — not for this memo")
para("The following four matters are under separate review and are outside this memo and this "
     "determination. This Office expresses no view on them and has not relied on them; the record "
     "items noted in Section 2 for the RTU and POI recloser are listed there only to identify where "
     "those reviews live. Nothing else is under separate review. Each owner should confirm closure on "
     "its own record before 08/04/2025; nothing known to this Office prevents that.")
table([
    ["Matter under separate review", "Owner"],
    ["Installation, configuration and commissioning tests of the Company's RTU and POI recloser at the "
     "site", "SCADA/EMS Engineering (Marcus Deele); Distribution Protection Engineering"],
    ["The POI recloser's settings and the protection coordination study behind them (held outside these "
     "records)", "Distribution Protection Engineering (N. Achterberg, P.E.)"],
    ["The site's queue position", "Meera Vellanki, Interconnection Studies (weekly queue reports)"],
    ["The system impact study and its conditions (held outside these records)",
     "Ivo Grantham, DER Planning Group"],
], widths=[4.35, 2.25])

# ---------------------------------------------------------------- 6. actions
heading("6.  What has to be settled before Permission to Operate, and by whom")
bullet("Nothing. No condition within this Office's custody remains "
       "open, and no cure, submission or payment is outstanding against Corwyn Realty Partners as of "
       "%s. Every Article 6.2 condition in this Office's custody was satisfied on or before "
       "07/08/2025, well ahead of 08/04/2025." % RECORD_DATE, bold_lead="DER Program Office: ")
bullet("Confirm live telemetry at the moment PTO is issued (TCS-02 §5 — the confirmation is made "
       "again on shift at that time, not carried forward), issue the written Permission to Operate "
       "for 08/04/2025, and observe the first parallel operation after PTO with the POI recloser under "
       "active SCADA supervision (ISA Art. 6.3; DPS-07 Rev 2 §6.3).", bold_lead="System Operations Center (Lena Kovalchuk): ")
bullet("Close out their separate reviews and confirm closure on their own records before 08/04/2025 "
       "(Section 5). The commissioning checklist's 07/08/2025 entries for the RTU acceptance, valid "
       "points at SCADA, POI recloser site acceptance items 1 to 7, recloser settings and DER-side "
       "protection review are theirs to stand behind, not this Office's.",
       bold_lead="SCADA/EMS Engineering, Distribution Protection Engineering, Interconnection Studies, DER Planning Group: ")
bullet("Nothing to settle. Its request of 07/10/2025 is complete and accurate against the record "
       "(construction complete 06/27/2025; witness test 07/08/2025; final approval 07/02/2025). After "
       "PTO its continuing obligations apply and are noted for the file: test the DER-side protective "
       "functions on a schedule not longer than comparable Company equipment and keep the records "
       "available (ISA Art. 9.2; DPS-07 §6.4); give the SOC five business days' notice of planned "
       "outages longer than one day (ISA Art. 8.6); make no change to equipment or settings without "
       "the Company's written consent (ISA Art. 8.7); report and remedy any loss of telemetry (TCS-02 "
       "§4.3; ISA Art. 7.2); maintain the Article 11.3 insurance and provide a certificate on the "
       "Company's request.", bold_lead="Corwyn Realty Partners: ")

# ---------------------------------------------------------------- 7. documents relied on
heading("7.  Documents relied on (with revisions)")
docs = [
    "ISA-Corwyn-Office-Complex, Rev Final, 09/12/2024 (executed agreement and Executed Summary)",
    "Commissioning checklist CX-CW-01, Rev 2, 07/14/2025 (coordinator S. Rennick)",
    "Witness test record WT-0629-01, Rev 0, 07/08/2025 (witness engineer M. Halbrook, P.E.)",
    "Vexlar certificate of conformance VX-CC-25-0522, 05/22/2025 (Ingrid Marsh, Vexlar Energy QA)",
    "City of Wrenford electrical permit WEP-25-0317 (05/27/2025) and Certificate of Final Approval (07/02/2025)",
    "Corwyn Realty Partners PTO request, 07/10/2025 (Nadia Ferreira-Holt)",
    "Brantley Electric schedules E-101/E-201/E-301/E-401, Rev C, 06/24/2025 (K. Osei)",
    "ENG-PRC-014 DER Witness Test & Waiver Procedure, Rev 3, 04/30/2025",
    "CEL-2025-Q2 Certified Equipment List, published 04/30/2025 (current edition; CEL-2024-Q4 superseded and not relied on)",
    "DIS-01 DER Interconnection Standard, Rev 4, 03/01/2024; DPS-07 Distribution Protection Standard, Rev 2; TCS-02 Telemetry & Communications Standard, Rev 1",
    "APUC-filed Tariff §12 (Interconnection Provisions), Vol. III, Sheet 214, effective 03/01/2024",
    "Queue, screening, equipment and financial registers as of 07/14/2025 (Active and On-Hold Queue Reports; Abnormality Hold List; SCR-HL-004 Rev 12; DER-EQP-SOC-PTOH; DER-EQP-COMPL Rev 3; Existing-DER Register Extract; Construction WO Payment Ledger; Withdrawal Notice Log ICQ-WNL-STANDING Rev 2025.28)",
]
for d in docs:
    bullet(d)
para("No conflict between the documents reviewed required resolution: the ISA, the standards and the "
     "tariff are consistent on the PTO conditions, and the one superseded document in play "
     "(CEL-2024-Q4) was not relied on for any determination. Where the record carries both a "
     "checklist entry and the underlying signed record (RTU and POI recloser acceptances), this memo "
     "has pointed to the underlying owner rather than adopting the entry, because those matters are "
     "under separate review.", italic=True)

# ---------------------------------------------------------------- signature
doc.add_paragraph()
para("Determination issued for the DER Program Office by the reviewing engineer of record. This "
     "determination is made on the record as it stands at %s; if any document of record changes before "
     "%s, or if any owner in Section 5 reports an unresolved matter, reconfirm before issuing."
     % (RECORD_DATE, PTO_DATE), italic=True, size=9.5)
sig = doc.add_table(rows=0, cols=2)
for k, v in [("Signature:", "________________________________________"),
             ("Name and title:", "________________________________________, P.E."),
             ("Office:", "Reviewing Engineer — DER Program Office, Alleniom Utilities"),
             ("Date:", "______________, 2025")]:
    c = sig.add_row().cells
    r1 = c[0].paragraphs[0].add_run(k); r1.bold = True; r1.font.size = Pt(10)
    r2 = c[1].paragraphs[0].add_run(v); r2.font.size = Pt(10)
    c[0].width = Inches(1.35); c[1].width = Inches(5.25)
for tset in doc.tables:
    tset.style = tset.style

doc.save(OUT)
print("saved", OUT)
