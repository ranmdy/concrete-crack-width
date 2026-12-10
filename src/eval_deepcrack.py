"""Segmentation accuracy on the DeepCrack test split (237 images).

    python src/eval_deepcrack.py                 # classical only
    python src/eval_deepcrack.py --sam3          # also SAM 3 text prompt "crack" (needs HF access)

Classical parameters are picked on a slice of the train split, never on test.
Besides the usual pixel scores I compare the median crack width (px) from the
predicted mask with the one from the ground truth mask, since width is what
this project is about.
"""
import argparse
import glob
import itertools
import os
import time

import cv2
import numpy as np
import pandas as pd

import segment as seg
from width import crack_widths, upsample_mask

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data", "deepcrack")
OUT = os.path.join(ROOT, "outputs", "deepcrack")


def pairs(split):
    imgs = sorted(glob.glob(os.path.join(DATA, f"{split}_img", "*.jpg")))
    out = []
    for p in imgs:
        lab = os.path.join(DATA, f"{split}_lab", os.path.splitext(os.path.basename(p))[0] + ".png")
        if os.path.exists(lab):
            out.append((p, lab))
    return out


def scores(pred, gt, tol=2):
    pred, gt = pred.astype(bool), gt.astype(bool)
    tp = np.sum(pred & gt)
    fp = np.sum(pred & ~gt)
    fn = np.sum(~pred & gt)
    # with a tolerance: a predicted pixel counts if it is within tol px of a
    # labelled one and vice versa. Hand labels of thin cracks are rarely
    # better than a pixel or two, and DeepCrack papers usually report this way.
    se = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * tol + 1, 2 * tol + 1))
    gt_near = cv2.dilate(gt.astype(np.uint8), se) > 0
    pred_near = cv2.dilate(pred.astype(np.uint8), se) > 0
    p_tol = np.sum(pred & gt_near) / max(pred.sum(), 1)
    r_tol = np.sum(gt & pred_near) / max(gt.sum(), 1)
    return dict(tp=int(tp), fp=int(fp), fn=int(fn),
                iou=tp / max(tp + fp + fn, 1),
                f1=2 * tp / max(2 * tp + fp + fn, 1),
                f1_tol=2 * p_tol * r_tol / max(p_tol + r_tol, 1e-9))


def median_width_px(mask, k=4):
    if mask.sum() < 20:
        return np.nan
    _, w = crack_widths(upsample_mask(mask, k), scale=1 / k)
    return float(np.median(w)) if len(w) else np.nan


def classical(img, kernel, k_high, min_len, refine=True):
    gray = seg.to_gray(img)
    region = seg.detect_classical(gray, kernel_px=kernel, k_high=k_high, k_low=k_high / 2, min_len_px=min_len)
    if not refine:
        return region
    return seg.refine_edges(gray, region, kernel, upsample=1)


def tune(train, n=80):
    rng = np.random.default_rng(0)
    pick = [train[i] for i in rng.choice(len(train), size=min(n, len(train)), replace=False)]
    loaded = [(cv2.imread(a), cv2.imread(b, 0) > 127) for a, b in pick]
    grid = list(itertools.product([15, 21, 31, 41], [4.0, 6.0, 8.0, 10.0], [20, 40]))
    rows = []
    for kernel, k_high, min_len in grid:
        tp = fp = fn = 0
        for img, gt in loaded:
            s = scores(classical(img, kernel, k_high, min_len), gt)
            tp, fp, fn = tp + s["tp"], fp + s["fp"], fn + s["fn"]
        rows.append(dict(kernel=kernel, k_high=k_high, min_len=min_len, f1=2 * tp / max(2 * tp + fp + fn, 1)))
    df = pd.DataFrame(rows).sort_values("f1", ascending=False)
    return df


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sam3", action="store_true")
    ap.add_argument("--sam-threshold", type=float, default=0.3)
    ap.add_argument("--limit", type=int, help="only the first N test images (quick check)")
    a = ap.parse_args()
    os.makedirs(OUT, exist_ok=True)

    train, test = pairs("train"), pairs("test")
    print(f"{len(train)} train, {len(test)} test pairs")
    if a.limit:
        test = test[:a.limit]

    t0 = time.time()
    grid = tune(train)
    grid.to_csv(os.path.join(OUT, "classical_tuning_train.csv"), index=False, float_format="%.4f")
    best = grid.iloc[0]
    kernel, k_high, min_len = int(best.kernel), float(best.k_high), int(best.min_len)
    print(f"tuned on train in {time.time() - t0:.0f}s: kernel {kernel}, k_high {k_high}, min_len {min_len}, train F1 {best.f1:.3f}")

    methods = {
        "classical (detect only)": lambda img: classical(img, kernel, k_high, min_len, refine=False),
        "classical (detect + half-depth edges)": lambda img: classical(img, kernel, k_high, min_len, refine=True),
    }
    sam_note = None
    if a.sam3:
        try:
            seg._load_sam("text")
            methods["SAM 3 text 'crack'"] = lambda img: seg.detect_sam3_text(img, "crack", threshold=a.sam_threshold)
            methods["SAM 3 text 'crack' + half-depth edges"] = lambda img: seg.refine_edges(
                seg.to_gray(img), seg.detect_sam3_text(img, "crack", threshold=a.sam_threshold), kernel, upsample=1)
        except Exception as e:  # gated weights, no token, MPS trouble...
            sam_note = str(e).splitlines()[0]
            print("SAM 3 not run:", sam_note)

    rows = []
    for img_path, lab_path in test:
        img = cv2.imread(img_path)
        gt = cv2.imread(lab_path, 0) > 127
        gt_w = median_width_px(gt)
        for name, fn in methods.items():
            t = time.time()
            pred = fn(img)
            dt = time.time() - t
            s = scores(pred, gt)
            rows.append(dict(image=os.path.basename(img_path), method=name, seconds=dt, gt_width_px=gt_w,
                             pred_width_px=median_width_px(pred), **s))
    df = pd.DataFrame(rows)
    df.to_csv(os.path.join(OUT, "per_image.csv"), index=False, float_format="%.4f")

    summary = []
    for name, g in df.groupby("method", sort=False):
        tp, fp, fn = g.tp.sum(), g.fp.sum(), g.fn.sum()
        both = g.dropna(subset=["gt_width_px", "pred_width_px"])
        summary.append({
            "method": name,
            "images": len(g),
            "precision": tp / max(tp + fp, 1),
            "recall": tp / max(tp + fn, 1),
            "F1 (pooled)": 2 * tp / max(2 * tp + fp + fn, 1),
            "IoU (pooled)": tp / max(tp + fp + fn, 1),
            "mean F1 per image": g.f1.mean(),
            "mean F1 @2px": g.f1_tol.mean(),
            "width bias px (pred - gt, median)": float(np.median(both.pred_width_px - both.gt_width_px)) if len(both) else np.nan,
            "width MAE px": float(np.mean(np.abs(both.pred_width_px - both.gt_width_px))) if len(both) else np.nan,
            "s per image": g.seconds.mean(),
        })
    sm = pd.DataFrame(summary)
    sm.to_csv(os.path.join(OUT, "summary.csv"), index=False, float_format="%.4f")
    with open(os.path.join(OUT, "summary.md"), "w") as f:
        f.write(f"DeepCrack test split, {len(test)} images. Classical params from train: kernel {kernel} px, "
                f"k_high {k_high}, k_low {k_high / 2}, min length {min_len} px.\n\n")
        f.write(sm.to_markdown(index=False, floatfmt=".3f") + "\n")
        if sam_note:
            f.write(f"\nSAM 3 not run: {sam_note}\n")
    print(sm.round(3).to_string(index=False))


if __name__ == "__main__":
    main()
