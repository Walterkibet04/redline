import pandas as pd

wb_path = '/app/files/Reports-Studies/DSR_Ph3_Water_Budget.xlsx'
df_inputs = pd.read_excel(wb_path, sheet_name='Inputs & Rates')
print("\nInputs & Rates:")
print(df_inputs)
