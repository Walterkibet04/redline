## Delivered

**`/filesystem/final_batch4__structural_task7_roof_deck_design__blind/output/submission.zip`** containing at its root:

- **`deck_design.xlsx`** — sheets `Zones` (8 zones, 14 rectangles), `DesignBasis` (all 17 keys), `Drifts` (4 rows), `CalcSummary` (8 rows), `Diaphragm` (S05, S06, S07, S08, S10), `BOM`.
- **`roof_deck_plan.dxf`** — 14 closed `LWPOLYLINE`s on `S-DECK-ZONE`, 8 zone labels on `S-DECK-TEXT`, 302 framing entities on `S-FRAMING`, openings on `S-OPENING`, in feet, grid coordinates.
- **`constraint_register.xlsx`** — 145 register rows, one document/one clause/one value each, citing only current revisions (T-118 register).
- **`design_basis.md`** — governing documents, snow/seismic bases, diaphragm analysis, zoning rationale, open items.

## The design

NORDECK B-36, 18 and 22 gage only (16 gage: 14-week lead vs 9-week release allowance — not available), support pattern **36/9** throughout, SCREW-10 sidelaps, 4/span over most of the roof, 5/span in the east zone. 8 zones, 14 rectangles, 2 gages, 2 patterns (limits: 12/14/2/3).

Key results: pg = 63 psf, pf = 43.66 psf, γ = 22.19 pcf, Lr = 20 psf unreduced, qh = 29.93 psf, a = 12.8 ft; wpx = 26.73 psf (18 + 20 % of pf, since pf > 30), **Fpx = 195.4 kip**; wind 118 / 152 kip. Drift surcharges: MEP-PH-1 W 104.3 psf, SCR-N S 89.5 psf, parapet N 34.0 psf, RTU-1 E 98.2 psf. Max diaphragm shear 1,046 plf vs 1,226 plf capacity; max deflection 1.03 in (limit 1.60); chord 34.3 kip (capacity 38.0); regularising springs carry 0.6 % (< 2 %); classification **semi-rigid**. BOM: 35,064 sf 18 gage, 7,128 sf 22 gage, 21,096 support fasteners, 9,638 sidelap connectors; installed cost ≈ **239,500 USD** at CP-RD-2026 rates.

## Assumptions / items the client must resolve

1. **Deck bearing**: 2.5 in top-chord width shared by two sheets = ~1.25 in per sheet vs the 1.5 in required (joist schedule N1/N2 vs criteria 10.6) — RFI to the EOR; reactions have huge margin against the catalogue end-reaction values.
2. **Collector splice**: unamplified collector force 42–45 kip at the BF-X1/X2 bays, **84.5 kip amplified by Ω₀ = 2.0** vs the 58.0 kip splice capacity — the clause 7.4 cap ("need not exceed the force the diaphragm can deliver") applies, but the splice should be reviewed; the force varies only 41–45 kip over the whole catalogue G' range, so no deck selection removes it.
3. IFC model Rev C taken as geometry of record (SCR-N/SCR-E relocated); A-201 Rev B, criteria Rev 1 and the 2019 Butte summary excluded as superseded; drift bands reported face-outward; zone rectangles cover the full plan with framed openings taken out of the areas and BOM.