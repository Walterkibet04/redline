import pandas as pd

tracker_path = '/app/files/Correspondence/DSR_Ph3_Resubmittal_Tracker.xlsx'
xls = pd.ExcelFile(tracker_path)
print("Sheets:", xls.sheet_names)

# Read Comment Response Log
df_log = pd.read_excel(tracker_path, sheet_name='Comment Response Log')
print("\nComment Response Log (First 5 rows):")
print(df_log.head())

# Read Milestones
df_milestones = pd.read_excel(tracker_path, sheet_name='Milestones')
print("\nMilestones:")
print(df_milestones)
