The design for Building B's seismic diaphragm and shear walls is complete. The lateral load path consists of the existing 8-inch precast concrete panels acting as shear walls, connected to a bare steel deck diaphragm.

### Key Results
* **Design Format:** LRFD
* **Seismic Basis:** ASCE 7-22 via 2024 IBC
* **Diaphragm Shear ($w_{px}$):** 15.5 plf
* **Applied Shear Wall Loads ($F_x$):**
    * North/South Walls: 60.0 kips (governing for E-W loading)
    * East/West Walls: 15.0 kips (governing for N-S loading)
* **Chord Forces:** 25.0 kips
* **Selected System:** Precast Concrete Shear Walls (most cost-efficient for existing shell)

### Assumptions & Resolutions
* **Diaphragm Stiffness:** Resolved a conflict between `SDC-02` and `DAP-2` by adhering to the `DAP-2` requirement for a rigid diaphragm assumption.
* **Effective Weight:** The effective seismic weight includes the roof-top units (RTUs) as specified in the design criteria.
* **Parapet:** The inertia of the wall sections cantilevered above the roof deck was transferred into the diaphragm shear calculations.

### Deliverables
All files are contained in `output/submission.zip`:
* `design_record.json`: Machine-readable design parameters and reported quantities.
* `diaphragm_plan.dxf`: Plan views for E-W and N-S loading (including chord, collector, and deck attachment zones).
* `seismic_calculations.xlsx`: Detailed calculation package for weights, base shear, diaphragm forces, wall loads, and chord forces.
* `constraint_register.xlsx`: Register of all applied governing requirements and their sources.
* `design_basis.md`: Narrative of the design basis, conflicts resolved, and governing checks.

**Files provided:**
- `/filesystem/final_batch4__structural_task6_seismic_diaphragm_shear__blind/output/submission.zip`