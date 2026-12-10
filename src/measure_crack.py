"""Measure crack width in mm from one photo.

    python src/measure_crack.py photo.jpg --marker-mm 30
    python src/measure_crack.py photo.jpg --ruler 812 640 1650 655 50
    python src/measure_crack.py photo.jpg --marker-mm 30 --method sam3-text

Writes <out>_annotated.png, <out>_report.md, <out>_report.json and
<out>_widths.csv (one row per skeleton point).
"""
import argparse
import json
import os

import cv2
import numpy as np

import limits
import scale as sc
import segment as seg
from width import crack_widths, pick_upsample, summarise


def measure(image, marker_mm=None, marker_id=None, mm_per_px=None, ruler=None, rectify_photo=True,
            method="classical", prompt="crack", points=None, roi=None, max_crack_mm=3.0,
            min_crack_mm=5.0, upsample=None, sam_tile=None, k_high=6.0, k_low=3.0):
    out = {"method": method, "scale_source": None}
    work, H, corners = image, None, None

    if marker_mm:
        found, mid = sc.find_marker(image, marker_id)
        if found is None:
            raise SystemExit("No ArUco marker (DICT_4X4_50) found in the photo. Check it is in frame, "
                             "flat, in focus and not washed out by glare.")
        out["marker_id"] = mid
        out["marker_sides_px"] = sc.side_lengths(found).round(1).tolist()
        if rectify_photo:
            work, mmpp, H = sc.rectify(image, found, marker_mm)
            corners = cv2.perspectiveTransform(found.reshape(-1, 1, 2), H).reshape(4, 2)
            out["scale_source"] = "ArUco marker, perspective corrected"
        else:
            mmpp = sc.mm_per_px_from_marker(found, marker_mm)
            corners = found
            out["scale_source"] = "ArUco marker, no perspective correction"
    else:
        if ruler:
            mmpp = sc.mm_per_px_from_ruler(ruler[:2], ruler[2:4], ruler[4])
            out["scale_source"] = "two points on a ruler"
        elif mm_per_px:
            mmpp = mm_per_px
            out["scale_source"] = "given mm per pixel"
        else:
            mmpp = None
        # a marker in the frame still has to be blanked even if it isn't used for scale
        corners, _ = sc.find_marker(image, marker_id)

    h, w = work.shape[:2]
    keep = np.ones((h, w), bool)
    if corners is not None:
        keep &= sc.marker_keepout(work.shape, corners)
    if H is not None:
        # parts of the warped frame that weren't in the photo
        inside = cv2.warpPerspective(np.full(image.shape[:2], 255, np.uint8), H, (w, h), flags=cv2.INTER_NEAREST)
        keep &= cv2.erode(inside, np.ones((9, 9), np.uint8)) > 0
    if roi:
        poly = np.float32([[roi[0], roi[1]], [roi[2], roi[1]], [roi[2], roi[3]], [roi[0], roi[3]]])
        if H is not None:
            poly = cv2.perspectiveTransform(poly.reshape(-1, 1, 2), H).reshape(-1, 2)
        box = np.zeros((h, w), np.uint8)
        cv2.fillPoly(box, [poly.astype(np.int32)], 1)
        keep &= box > 0

    px_per_mm = 1 / mmpp if mmpp else None
    kernel_px = max(15, int(2.5 * max_crack_mm * px_per_mm)) if px_per_mm else 31
    min_len_px = max(20, int(min_crack_mm * px_per_mm)) if px_per_mm else 30
    gray = seg.to_gray(work)

    if method == "classical":
        region = seg.detect_classical(gray, kernel_px, k_high, k_low, min_len_px, keep=keep)
    elif method == "sam3-text":
        region = seg.detect_sam3_text(work, prompt, tile=sam_tile) & keep
    elif method == "sam3-points":
        pts = np.float32(points).reshape(-1, 1, 2)
        if H is not None:
            pts = cv2.perspectiveTransform(pts, H)
        region = seg.detect_sam3_points(work, pts.reshape(-1, 2)) & keep
    else:
        raise ValueError(method)

    k = upsample or pick_upsample(work.shape)
    fine = seg.refine_edges(gray, region, kernel_px, upsample=k, keep=keep)
    grid_pts, widths_px = crack_widths(fine, scale=1.0 / k)
    # skeleton coordinates on the fine grid -> pixel coordinates of the working image
    pts = (grid_pts + 0.5) / k - 0.5

    out.update(work=work, H=H, marker=corners, region=region, fine=fine, upsample=k,
               points=pts, widths_px=widths_px, mm_per_px=mmpp,
               widths_mm=widths_px * mmpp if mmpp else None)
    return out


def annotate(res):
    img = res["work"].copy()
    if img.ndim == 2:
        img = cv2.cvtColor(img, cv2.COLOR_GRAY2BGR)
    h, w = img.shape[:2]
    big = max(h, w)
    fs = big / 1600
    lw = max(1, int(round(big / 800)))

    k = res["upsample"]
    edge = cv2.resize(res["fine"].astype(np.float32), (w, h), interpolation=cv2.INTER_AREA) >= 0.5
    contours, _ = cv2.findContours(edge.astype(np.uint8), cv2.RETR_LIST, cv2.CHAIN_APPROX_NONE)
    cv2.drawContours(img, contours, -1, (255, 255, 0), max(1, lw // 2))

    if res["marker"] is not None:
        cv2.polylines(img, [res["marker"].astype(np.int32)], True, (0, 200, 0), lw)

    widths = res["widths_mm"] if res["widths_mm"] is not None else res["widths_px"]
    unit = "mm" if res["widths_mm"] is not None else "px"
    if len(widths):
        top = max(float(widths.max()), limits.HEADLINE if unit == "mm" else 1.0)
        colours = cv2.applyColorMap(np.uint8(np.clip(widths / top, 0, 1) * 255).reshape(-1, 1), cv2.COLORMAP_TURBO)
        r = max(1, lw)
        for (y, x), c in zip(res["points"], colours.reshape(-1, 3)):
            cv2.circle(img, (int(round(x)), int(round(y))), r, tuple(int(v) for v in c), -1)

        i = int(np.argmax(widths))
        y, x = res["points"][i]
        cv2.circle(img, (int(x), int(y)), int(25 * fs) + 5, (0, 0, 255), lw + 1)
        cv2.putText(img, f"max {widths[i]:.2f} {unit}", (int(x + 30 * fs), int(y - 20 * fs)),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.9 * fs, (0, 0, 255), lw + 1, cv2.LINE_AA)

        s = summarise(widths)
        lines = [f"max {s['max']:.2f}  p95 {s['p95']:.2f}  mean {s['mean']:.2f} {unit}"]
        if unit == "mm":
            lines.append(f"scale {res['mm_per_px']:.4f} mm/px ({res['scale_source']})")
            flag = "EXCEEDS" if s["max"] > limits.HEADLINE else "within"
            lines.append(f"{flag} 0.3 mm (EC2 Table 7.1N XC2-XS, ACI 224R humid)")
        y0 = int(40 * fs) + 10
        for j, t in enumerate(lines):
            org = (int(15 * fs) + 5, y0 + j * int(40 * fs + 8))
            cv2.putText(img, t, org, cv2.FONT_HERSHEY_SIMPLEX, 0.8 * fs, (0, 0, 0), lw + 3, cv2.LINE_AA)
            cv2.putText(img, t, org, cv2.FONT_HERSHEY_SIMPLEX, 0.8 * fs, (255, 255, 255), lw, cv2.LINE_AA)

    if res["mm_per_px"]:
        bar_mm = 10 if 10 / res["mm_per_px"] < w / 3 else 5
        bar = int(bar_mm / res["mm_per_px"])
        x0, y0 = int(20 * fs) + 10, h - int(30 * fs) - 10
        cv2.rectangle(img, (x0, y0 - lw * 3), (x0 + bar, y0), (255, 255, 255), -1)
        cv2.rectangle(img, (x0, y0 - lw * 3), (x0 + bar, y0), (0, 0, 0), 1)
        cv2.putText(img, f"{bar_mm} mm", (x0, y0 - lw * 3 - 8), cv2.FONT_HERSHEY_SIMPLEX, 0.7 * fs,
                    (255, 255, 255), lw, cv2.LINE_AA)
    return img


def write_report(res, photo, out_prefix):
    widths = res["widths_mm"] if res["widths_mm"] is not None else res["widths_px"]
    unit = "mm" if res["widths_mm"] is not None else "px"
    s = summarise(widths)

    with open(out_prefix + "_widths.csv", "w") as f:
        f.write("x_px,y_px,width_px" + (",width_mm\n" if unit == "mm" else "\n"))
        for (y, x), wp, wv in zip(res["points"], res["widths_px"], widths):
            f.write(f"{x:.2f},{y:.2f},{wp:.3f}" + (f",{wv:.4f}\n" if unit == "mm" else "\n"))

    summary = {"photo": os.path.basename(photo), "method": res["method"], "unit": unit,
               "scale_source": res["scale_source"], "mm_per_px": res["mm_per_px"],
               "measured_on": "perspective corrected image" if res["H"] is not None else "original photo",
               "upsample": res["upsample"], **{k: v for k, v in s.items()}}
    if unit == "mm" and s["n_points"]:
        summary["limits"] = [{"code": c, "case": case, "limit_mm": lim, "max_exceeds": ex}
                             for c, case, lim, ex in limits.check(s["max"])]
    with open(out_prefix + "_report.json", "w") as f:
        json.dump(summary, f, indent=2)

    md = [f"# Crack width: {os.path.basename(photo)}", ""]
    if not s["n_points"]:
        md.append("No crack found. Try a tighter --roi, lower --k-high, or a SAM 3 method.")
    else:
        md.append(f"Segmentation: {res['method']}. Scale: {res['scale_source'] or 'none, widths in pixels'}"
                  + (f", {res['mm_per_px']:.4f} mm/px." if res["mm_per_px"] else "."))
        md.append("")
        md.append(f"| | width ({unit}) |\n|---|---|")
        for key in ["max", "p95", "mean", "median"]:
            md.append(f"| {key} | {s[key]:.3f} |")
        md.append(f"\n{s['n_points']} points along the crack skeleton.")
        if unit == "mm":
            md.append("\n## Against code limits (max width)\n")
            md.append("| code | case | limit (mm) | max measured |\n|---|---|---|---|")
            for c, case, lim, ex in limits.check(s["max"]):
                md.append(f"| {c} | {case} | {lim:.2f} | {'exceeds' if ex else 'within'} |")
            md.append("\nSources: " + "; ".join(limits.SOURCES.values()) + ".")
            md.append("These are design limits on a calculated width under a given load combination, so this is "
                      "a flag for inspection, not a code check. The measured max is the widest point on the "
                      "visible surface; p95 is less sensitive to one bad pixel at a spall or junction.")
    with open(out_prefix + "_report.md", "w") as f:
        f.write("\n".join(md) + "\n")
    return summary


def main():
    ap = argparse.ArgumentParser(description="Crack width in mm from one photo")
    ap.add_argument("photo")
    ap.add_argument("--marker-mm", type=float, help="printed side length of the ArUco marker (black square edge to edge)")
    ap.add_argument("--marker-id", type=int)
    ap.add_argument("--no-rectify", action="store_true", help="use the marker for scale only, no perspective correction")
    ap.add_argument("--ruler", type=float, nargs=5, metavar=("X1", "Y1", "X2", "Y2", "MM"),
                    help="two pixel points on a ruler and the distance between them in mm")
    ap.add_argument("--mm-per-px", type=float)
    ap.add_argument("--method", default="classical", choices=["classical", "sam3-text", "sam3-points"])
    ap.add_argument("--prompt", default="crack")
    ap.add_argument("--points", type=float, nargs="+", help="x y x y ... clicks on the crack, original photo pixels")
    ap.add_argument("--sam-tile", type=int, help="run SAM 3 on tiles of this size (px) for big photos")
    ap.add_argument("--roi", type=float, nargs=4, metavar=("X0", "Y0", "X1", "Y1"), help="only look here (original photo pixels)")
    ap.add_argument("--max-crack-mm", type=float, default=3.0, help="widest crack you expect, sets the background kernel")
    ap.add_argument("--k-high", type=float, default=6.0)
    ap.add_argument("--k-low", type=float, default=3.0)
    ap.add_argument("--upsample", type=int)
    ap.add_argument("--out", help="output prefix, default outputs/<photo name>")
    a = ap.parse_args()

    image = cv2.imread(a.photo, cv2.IMREAD_COLOR)
    if image is None:
        raise SystemExit(f"could not read {a.photo}")
    points = np.array(a.points).reshape(-1, 2) if a.points else None
    if a.method == "sam3-points" and points is None:
        raise SystemExit("--method sam3-points needs --points")

    res = measure(image, marker_mm=a.marker_mm, marker_id=a.marker_id, mm_per_px=a.mm_per_px, ruler=a.ruler,
                  rectify_photo=not a.no_rectify, method=a.method, prompt=a.prompt, points=points, roi=a.roi,
                  max_crack_mm=a.max_crack_mm, upsample=a.upsample, sam_tile=a.sam_tile,
                  k_high=a.k_high, k_low=a.k_low)

    out = a.out or os.path.join("outputs", os.path.splitext(os.path.basename(a.photo))[0])
    os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
    cv2.imwrite(out + "_annotated.png", annotate(res))
    s = write_report(res, a.photo, out)
    if s["n_points"]:
        print(f"max {s['max']:.3f}  p95 {s['p95']:.3f}  mean {s['mean']:.3f} {s['unit']}  ({s['n_points']} points)")
    else:
        print("no crack found")
    print("wrote", out + "_annotated.png", out + "_report.md")


if __name__ == "__main__":
    main()
