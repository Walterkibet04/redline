import pandas as pd

tab_path = '/app/files/Design-Drafting/Landscape/DSR_Ph3_Turf_Planting_Tabulation.xlsx'
df_frontage = pd.read_excel(tab_path, sheet_name='Frontage & Trees')
print("\nFrontage & Trees:")
print(df_frontage)
