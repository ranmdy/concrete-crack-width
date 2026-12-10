# Crack width limits I check measured widths against, in mm.
#
# EN 1992-1-1:2004 Table 7.1N, recommended w_max. RC and unbonded prestressed
# members under the quasi-permanent combination, bonded prestressed under the
# frequent combination. National annexes can and do change these.
# ACI 224R-01 Table 4.1, "guide to reasonable crack widths, reinforced concrete
# under service loads". ACI gives inches; the mm are ACI's own conversions.
#
# Both are design limits on a calculated crack width under a stated load
# combination. A width measured on a surface photo is not the same quantity,
# so treat the comparison as a flag for a closer look, not a pass/fail verdict.

LIMITS = [
    ("EC2", "RC, exposure X0 / XC1 (appearance only)", 0.4),
    ("EC2", "RC, exposure XC2-XC4, XD1-XD2, XS1-XS3", 0.3),
    ("EC2", "Bonded prestressed, X0-XC4", 0.2),
    ("ACI 224R", "Dry air or protective membrane (0.016 in.)", 0.41),
    ("ACI 224R", "Humidity, moist air, soil (0.012 in.)", 0.30),
    ("ACI 224R", "Deicing chemicals (0.007 in.)", 0.18),
    ("ACI 224R", "Seawater and seawater spray, wetting and drying (0.006 in.)", 0.15),
    ("ACI 224R", "Water-retaining structures (0.004 in.)", 0.10),
]

# the one most people mean when they say "the 0.3 mm limit"
HEADLINE = 0.3

SOURCES = {
    "EC2": "EN 1992-1-1:2004, Eurocode 2, Table 7.1N",
    "ACI 224R": "ACI 224R-01, Control of Cracking in Concrete Structures, Table 4.1",
}


def check(max_width_mm):
    rows = []
    for code, case, limit in LIMITS:
        rows.append((code, case, limit, max_width_mm > limit))
    return rows
