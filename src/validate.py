"""Run the width pipeline on fake photos of the test pattern and compare
against the known widths.

    python src/validate.py            # writes outputs/validation/*.csv and tables.md

Each skeleton point is traced back to the sheet through the (known) camera
homography and assigned to the nearest crack. Only the labelling uses the true
geometry; the measurement itself only sees the photo and the 30 mm marker.
"""
import os

import cv2
import numpy as np
import pandas as pd

import make_test_pattern as tp
from measure_crack import measure

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "outputs", "validation")

CASES = [
    # name,                       px/mm, tilt, surface,   rectify, blur
    ("paper 8 px/mm",               8,   0,  "paper",    True,  0.8),
    ("paper 12 px/mm",             12,   0,  "paper",    True,  0.8),
    ("paper 20 px/mm",             20,   0,  "paper",    True,  0.8),
    ("paper 12 px/mm soft focus",  12,   0,  "paper",    True,  1.6),
    ("paper 12, tilt 20",          12,  20,  "paper",    True,  0.8),
    ("paper 12, tilt 35",          12,  35,  "paper",    True,  0.8),
    ("paper 12, tilt 20, no rect", 12,  20,  "paper",    False, 0.8),
    ("paper 12, tilt 35, no rect", 12,  35,  "paper",    False, 0.8),
    ("concrete 12 px/mm",          12,   0,  "concrete", True,  0.8),
    ("concrete 20 px/mm",          20,   0,  "concrete", True,  0.8),
    ("concrete 12, tilt 20",       12,  20,  "concrete", True,  0.8),
]


def sheet_coords(res, H_true, pts):
    xy = pts[:, ::-1].astype(np.float64).reshape(-1, 1, 2)   # (row, col) -> (x, y)
    if res["H"] is not None:
        xy = cv2.perspectiveTransform(xy, np.linalg.inv(res["H"]))
    return cv2.perspectiveTransform(xy, np.linalg.inv(H_true)).reshape(-1, 2)


def assign(XY):
    best = np.full(len(XY), -1)
    best_d = np.full(len(XY), np.inf)
    for ln in tp.lines():
        d, along = tp.distance_to_centreline(XY[:, 0], XY[:, 1], ln)
        # stay 2 mm clear of the crack ends, where the skeleton tapers off
        ok = (d < 0.5 + ln["w"] / 2) & (np.abs(along) < tp.LINE_LEN / 2 - 2) & (d < best_d)
        best[ok], best_d[ok] = ln["i"], d[ok]
    return best


def run_case(name, ppmm, tilt, surface, rectify, blur, seed=1):
    img, H_true = tp.fake_photo(ppmm, tilt, surface, blur_px=blur, seed=seed)
    res = measure(img, marker_mm=tp.MARKER_MM, rectify_photo=rectify)
    XY = sheet_coords(res, H_true, res["points"])
    label = assign(XY)
    rows = []
    for ln in tp.lines():
        w = res["widths_mm"][label == ln["i"]]
        # fraction of the (trimmed) crack length that got skeleton points, roughly
        expected = (tp.LINE_LEN - 4) / (res["mm_per_px"] / res["upsample"])
        cover = min(1.0, len(w) / expected)
        found = cover > 0.5
        rows.append(dict(case=name, px_per_mm=ppmm, tilt=tilt, surface=surface, rectified=rectify, blur_px=blur,
                         true_mm=ln["w"], found=found, coverage=round(cover, 2), n=len(w),
                         median_mm=np.median(w) if found else np.nan,
                         p95_mm=np.percentile(w, 95) if found else np.nan,
                         max_mm=np.max(w) if found else np.nan))
    stray = int((label < 0).sum())
    return rows, res, stray


def main():
    os.makedirs(OUT, exist_ok=True)
    all_rows, strays = [], []
    for case in CASES:
        rows, res, stray = run_case(*case)
        all_rows += rows
        strays.append(dict(case=case[0], stray_points=stray, total_points=len(res["points"]),
                           mm_per_px=res["mm_per_px"]))
        found = sum(r["found"] for r in rows)
        print(f"{case[0]:30s} found {found}/{len(rows)}  stray {stray}")

    df = pd.DataFrame(all_rows)
    df["error_mm"] = df["median_mm"] - df["true_mm"]
    df["error_pct"] = 100 * df["error_mm"] / df["true_mm"]
    df.to_csv(os.path.join(OUT, "validation_long.csv"), index=False, float_format="%.4f")
    pd.DataFrame(strays).to_csv(os.path.join(OUT, "stray_points.csv"), index=False)

    med = df.pivot(index="true_mm", columns="case", values="median_mm")[[c[0] for c in CASES]]
    p95 = df.pivot(index="true_mm", columns="case", values="p95_mm")[[c[0] for c in CASES]]
    med.to_csv(os.path.join(OUT, "median_width_table.csv"), float_format="%.3f")

    with open(os.path.join(OUT, "tables.md"), "w") as f:
        f.write("Median measured width (mm) per crack. Blank = not found (less than half its length detected).\n\n")
        f.write(med.to_markdown(floatfmt=".3f") + "\n\n")
        f.write("95th percentile width (mm).\n\n")
        f.write(p95.to_markdown(floatfmt=".3f") + "\n\n")
        found = df[df.found]
        f.write("Error of the median by true width, all cases where found (mm):\n\n")
        f.write(found.groupby("true_mm")["error_mm"].agg(["mean", "min", "max", "count"]).to_markdown(floatfmt=".3f") + "\n")
    print(med.round(3).to_string())


if __name__ == "__main__":
    main()
