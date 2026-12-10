# Crack width: fake_concrete_12pxmm_tilt20.jpg

Segmentation: classical. Scale: ArUco marker, perspective corrected, 0.0849 mm/px.

| | width (mm) |
|---|---|
| max | 2.060 |
| p95 | 1.953 |
| mean | 0.725 |
| median | 0.464 |

16284 points along the crack skeleton.

## Against code limits (max width)

| code | case | limit (mm) | max measured |
|---|---|---|---|
| EC2 | RC, exposure X0 / XC1 (appearance only) | 0.40 | exceeds |
| EC2 | RC, exposure XC2-XC4, XD1-XD2, XS1-XS3 | 0.30 | exceeds |
| EC2 | Bonded prestressed, X0-XC4 | 0.20 | exceeds |
| ACI 224R | Dry air or protective membrane (0.016 in.) | 0.41 | exceeds |
| ACI 224R | Humidity, moist air, soil (0.012 in.) | 0.30 | exceeds |
| ACI 224R | Deicing chemicals (0.007 in.) | 0.18 | exceeds |
| ACI 224R | Seawater and seawater spray, wetting and drying (0.006 in.) | 0.15 | exceeds |
| ACI 224R | Water-retaining structures (0.004 in.) | 0.10 | exceeds |

Sources: EN 1992-1-1:2004, Eurocode 2, Table 7.1N; ACI 224R-01, Control of Cracking in Concrete Structures, Table 4.1.
These are design limits on a calculated width under a given load combination, so this is a flag for inspection, not a code check. The measured max is the widest point on the visible surface; p95 is less sensitive to one bad pixel at a spall or junction.
