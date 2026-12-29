# Estimate Section 2 values:
# 2.04: 870 LF @ 172 = 149640
# 2.06: 687 LF @ 258 = 177246
# 2.08: 1334 LF @ 372 = 496248
# 2.30: 12 EA @ 4850 = 58200
# 2.34: 2 EA @ 3900 = 7800
# 2.35: 14 EA @ 6400 = 89600
# 2.39: 60 CY @ 1150 = 69000
# 2.40: 2 EA @ 5400 = 10800
# 2.42: 500 SY @ 86 = 43000
# 2.44: 10000 CY @ 9.75 = 97500
# 2.45: 1 LS @ 28000 = 28000
# 2.46: 1400 LF @ 34 = 47600
# 2.99: 1 LS @ 2300 = 2300
# Total Section 2: 1276934

# New values:
# 2.04: 872 LF @ 172 = 149984
# 2.06: 689 LF @ 258 = 177762
# 2.08: 1336 LF @ 372 = 496872
# others stay same

old_subtotal = 1276934
new_subtotal = (872 * 172) + (689 * 258) + (1336 * 372) + 58200 + 7800 + 89600 + 69000 + 10800 + 43000 + 97500 + 28000 + 47600 + 2300
print(f"Old Subtotal: {old_subtotal}")
print(f"New Subtotal: {new_subtotal}")

# Grand Total calculation:
# Old Construction Subtotal: 4856565.75
# Old Section 9 Subtotal: 500000
# Old Grand Total: 5357000

# New Construction Subtotal:
# 4856565.75 - 1276934 + new_subtotal
# ... wait, let's just sum all sections
# Section 1: 504191.75
# Section 2: new_subtotal
# Section 3: 1037800
# Section 4: 1031100
# Section 5: 517200
# Section 6: 389340
# Section 7: 40000
# Section 8: 60000
# Section 9: 500000

new_const_subtotal = 504191.75 + new_subtotal + 1037800 + 1031100 + 517200 + 389340 + 40000 + 60000
new_grand_total = new_const_subtotal + 500000
print(f"New Construction Subtotal: {new_const_subtotal}")
print(f"New Grand Total (before rounding): {new_grand_total}")

# Round up to next $1000
import math
rounded_grand_total = math.ceil(new_grand_total / 1000) * 1000
print(f"Rounded Grand Total: {rounded_grand_total}")
