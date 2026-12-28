import pandas as pd

tab_path = '/app/files/Design-Drafting/Landscape/DSR_Ph3_Turf_Planting_Tabulation.xlsx'
xls = pd.ExcelFile(tab_path)
print("Sheets:", xls.sheet_names)

# Common Area Areas A1:F31
df_common = pd.read_excel(tab_path, sheet_name='Common Area Areas')
print("\nCommon Area Areas:")
print(df_common.head())

# Frontage &am ... (likely Frontage & Medians)
# Let's check the sheet names again and list them.
