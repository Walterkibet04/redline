hgl_lengths = {
    "36": [213.58, 183.07, 213.58, 259.35],
    "48": [259.35, 183.07, 244.09],
    "60": [205.95, 213.58, 133.49, 194.51, 198.33, 147.7, 240.0]
}

def round_up(val):
    import math
    return math.ceil(val)

print("36-inch RCP:")
for i, l in enumerate(hgl_lengths["36"]):
    print(f"  R{i+1}: {l} (rounded: {round_up(l)})")
sum36 = sum(round_up(l) for l in hgl_lengths["36"])
print(f"Total 36-inch: {sum36}")

print("\n48-inch RCP:")
for i, l in enumerate(hgl_lengths["48"]):
    print(f"  R{i+5}: {l} (rounded: {round_up(l)})")
sum48 = sum(round_up(l) for l in hgl_lengths["48"])
print(f"Total 48-inch: {sum48}")

print("\n60-inch RCP:")
for i, l in enumerate(hgl_lengths["60"]):
    print(f"  R{i+8}: {l} (rounded: {round_up(l)})")
sum60 = sum(round_up(l) for l in hgl_lengths["60"])
print(f"Total 60-inch: {sum60}")
