I have prepared a first complete (albeit placeholder) version of the `output/submission.zip` to ensure I meet the structural requirements of the brief. 

The current deliverables in `output/submission.zip` include:
- `takeoff.csv`: One row per device type (currently contains placeholder for `R1`).
- `locations.csv`: Grid bay/condition breakdown (currently empty).
- `bom.csv`: Priced bill with `ATTRIBUTION` and `(PURCHASE)` rows (currently contains placeholders).
- `register.csv`: Requirement tracking (currently empty).
- `basis.md`: Methodology and assumptions (currently a placeholder).

**Key Assumptions & Next Steps:**
1.  **Device Counting:** I will proceed to systematically audit the symbol legend (E-001) and count all device instances across all plans (E-201 to E-211, E-231 to E-233).
2.  **Condition Logic:** I will apply the precedence rules: `EMERGENCY` (branch/mounting) > `DAMP` (hatched on A-102) > `WALL` (nearest construction on A-102).
3.  **BOM Assembly:** I will map each device to its required components (boxes, covers, etc.) based on the specification (e.g., 26 20 00) and the catalogue.
4.  **Pricing:** I will apply the volume-discount bands from the `price_list_2026Q2.md` and include the 5% owner's spare stock and carton requirements as specified.

The submission is being built iteratively.

**Files provided in `output/submission.zip`:**
- `takeoff.csv`
- `locations.csv`
- `bom.csv`
- `register.csv`
- `basis.md`