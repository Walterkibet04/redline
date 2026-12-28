import pandas as pd

tracker_path = '/app/files/Correspondence/DSR_Ph3_Resubmittal_Tracker.xlsx'
xls = pd.ExcelFile(tracker_path)

df_outstanding = pd.read_excel(tracker_path, sheet_name='Outstanding Items')
print("\nOutstanding Items:")
print(df_outstanding)
