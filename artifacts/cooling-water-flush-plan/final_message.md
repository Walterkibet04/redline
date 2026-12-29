The first version of the `output/submission.zip` has been produced. It contains placeholder data for all seven required files: `flush_plan.csv`, `chemistry_plan.csv`, `acceptance_matrix.csv`, `schedule.csv`, `resources.json`, `constraint_register.csv`, and `MOP.md`.

I am now proceeding to iterate on these files by extracting technical details from the project documents (P&IDs, pipe schedules, equipment schedules, and specifications) to replace the placeholders with compliant engineering values.

**Current Status:**
- `output/submission.zip` created with placeholder values.
- Next steps:
  1.  Map all lines to circuits using P&IDs and the Tie-In Schedule.
  2.  Calculate circuit volumes and flushing requirements (flow, velocity, Reynolds).
  3.  Determine chemical cleaning and passivation programs based on metallurgy and specifications.
  4.  Calculate rinse volumes and discharge requirements.
  5.  Develop a cost-optimized schedule and resource plan.
  6.  Complete the `MOP.md` with the required design basis and safety sections.
  7.  Populate the `constraint_register.csv` with all applicable hard requirements.