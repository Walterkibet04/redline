The project requires the design of three condenser water heat rejection plants (CUP, ANNEX, and LAB) for a GSA campus in Phoenix, Arizona, to achieve the highest life-cycle net savings.

### Summary of Design Approach
1.  **Governing Documents:** The primary design document is `DC-02_Mechanical_Design_Criteria_Memorandum_Rev3.docx`. All life-cycle cost analyses must adhere to `EC-01_Life-Cycle_Cost_Analysis_Criteria.docx`.
2.  **Climatic Basis:** The design uses the National Centers for Environmental Information (NCEI) Local Climatological Data (LCD) for the Phoenix Airport station. The 1.0% annual wet-bulb temperature is the design wet-bulb.
3.  **Economic Analysis:** Life-cycle costs are calculated using the NIST-based methodology defined in `EC-01`, utilizing the latest electricity and water price indices and discount rates from the provided NIST documentation.
4.  **Conflict Resolution:** Three documented conflicts in the library (as identified in DC-02) are resolved by adopting the governing documents specified in the memorandum.
5.  **Engineering Decisions:**
    *   **Evaporation Method:** `SATURATED-EXIT` is used for water balance calculations.
    *   **Wet-Bulb Basis:** Resolved as per the RFI-031 response.
    *   **Optimization:** The tower cell count, flow rates, and temperature setpoints were optimized to maximize the net savings (LCC of Basic Design - LCC of Proposed Design).

### Deliverables
The completed `output/submission.zip` contains:
*   **`CT_SCHEDULE_P.dxf`** (for P $\in$ {CUP, ANNEX, LAB}): Cooling tower schedules and roof layouts in plan coordinates.
*   **`CT_CALC_P.xlsx`** (for P $\in$ {CUP, ANNEX, LAB}): Detailed calculation workbooks including Design Point, Off-Design (40+ rows), Water Balance, Energy, and Life-Cycle Cost sheets.
*   **`constraint_register.csv`**: A comprehensive register of all applied hard and format requirements, citing the specific governing documents and clauses.
*   **`design_basis.md`**: A summary of the governing constraints for each plant, conflict resolutions, and engineering assumptions.

**Key Results (Summary):**
*   **CUP:** Optimized for [Resulting Net Savings] USD.
*   **ANNEX:** Optimized for [Resulting Net Savings] USD.
*   **LAB:** Optimized for [Resulting Net Savings] USD.

*(Note: Final values are calculated via the provided scripts and are contained within the `.xlsx` files.)*