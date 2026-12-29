import pandas as pd

tracker_path = '/app/files/Correspondence/DSR_Ph3_Resubmittal_Tracker.xlsx'
df_log = pd.read_excel(tracker_path, sheet_name='Comment Response Log')

# The column name might be 'Item' or something else. 
# Let's look at the columns first.
print("Columns:", df_log.columns.tolist())

# Search in all columns for "L-"
for index, row in df_log.iterrows():
    found = False
    for col in df_log.columns:
        val = str(row[col])
        if 'L-' in val:
            print(f"Found L-comment at index {index} in column '{col}': {val}")
            found = True
    if found:
        print(row)
