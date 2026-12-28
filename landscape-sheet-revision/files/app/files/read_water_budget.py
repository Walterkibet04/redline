import pandas as pd

wb_path = '/app/files/Reports-Studies/DSR_Ph3_Water_Budget.xlsx'
xls = pd.ExcelFile(wb_path)
print("Sheets:", xls.sheet_names)

df_totals = pd.read_excel(wb_path, sheet_name='Totals')
print("\nTotals:")
print(df_totals)
