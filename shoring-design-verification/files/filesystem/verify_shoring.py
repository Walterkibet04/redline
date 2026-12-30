import math

# Design Parameters from Kesterline Rev2 Supplement
# Excavation Depth: El. 750.0 (grade) down to subgrade.
# Rev 2 says excavation depth is El. 725.0 (implied by sheet pile toe/heave calcs?)
# Let's look at the supplement text again.
# Kesterline Rev 2 says:
# "Mmax = 62.4 kip-ft/ft at El. 733.1"
# "Mallow = 121 kip-ft/ft (FS = 1.94)"
# "Predicted Deflection = 1.3 in"
# "Allowable H/200 = 1.44 in"

# Let's check the soil properties from GIR Rev 2
# Aquitard (CL): El 738 to 720.
# Shallow sand: El 742 phreatic.
# Deep aquifer: El 738 piezometric.

# The excavation is for the Block B Plant Room.
# S-201 Foundation Plan shows Block B footing/foundation.
# Pile design: 16-in dia, 62 ft, tips El 686-690.

# Kesterline Rev2 Section R2.1: "active aquifer depressurization"
# Section R2.3: "Layered effective-stress plus hydrostatic lateral loading"

# Let's look at the Kesterline summary table:
# R2.1: "Relief-well installation... hold point"
# R2.7: "Predicted Deflection = 1.3 in; Allowable H/200 = 1.44 in"

# Let's verify the H/200 limit. 
# If H/200 = 1.44, then H = 1.44 * 200 = 288 inches = 24 feet.
# If excavation starts at El 750 and goes to El 726 (for example), H = 24 ft.
# If the deflection is 1.3 in, it's within 1.44 in.

# What about the impact on permanent work?
# Block B permanent work: Piles (16-in dia, 62 ft) and Basement Mat.
# The excavation is "beneath Block B". 
# If the excavation is deep, it might affect the piles or the mat.
# The piles are 62 ft deep, tips at 686-690.
# If the excavation is at El 725, it's well above the pile tips.
# However, lateral movement of the shoring could affect the pile capacity or the mat settlement.

# Let's find the exact excavation depth in the Kesterline PDF.
# "Mmax = 62.4 kip-ft/ft at El. 733.1"
# This suggests the excavation depth is likely around El 725 or 726.

def check_deflection(predicted, allowable):
    return predicted <= allowable

def check_moment(m_max, m_allow):
    return m_max <= m_allow

# Values from Rev 2 Supplement
m_max = 62.4
m_allow = 121.0
fs_moment = m_allow / m_max

pred_deflection = 1.3
allowable_deflection = 1.44

print(f"Moment Check: {'PASS' if check_moment(m_max, m_allow) else 'FAIL'} (FS={fs_moment:.2f})")
print(f"Deflection Check: {'PASS' if check_deflection(pred_deflection, allowable_deflection) else 'FAIL'}")

