import cv2
import numpy as np
from skimage.morphology import skeletonize

NEIGHBOURS = [(-1, -1), (-1, 0), (-1, 1), (0, -1), (0, 1), (1, -1), (1, 0), (1, 1)]


def neighbour_count(skel):
    k = np.ones((3, 3), np.float32)
    k[1, 1] = 0
    n = cv2.filter2D(skel.astype(np.float32), -1, k, borderType=cv2.BORDER_CONSTANT)
    return np.rint(n).astype(int) * skel


def prune_spurs(skel, min_len):
    """Cut skeleton branches shorter than min_len that end in a free tip.

    Skeletons of real masks grow little whiskers off every bump on the edge,
    and the distance transform along a whisker is meaningless.
    """
    skel = skel.copy().astype(bool)
    h, w = skel.shape
    for _ in range(3):  # a second pass catches whiskers exposed by the first
        nb = neighbour_count(skel)
        removed = 0
        for r, c in np.argwhere(nb == 1):
            path = [(r, c)]
            seen = {(r, c)}
            cur = (r, c)
            while len(path) <= min_len:
                nxt = [(cur[0] + dr, cur[1] + dc) for dr, dc in NEIGHBOURS]
                nxt = [p for p in nxt if 0 <= p[0] < h and 0 <= p[1] < w and skel[p] and p not in seen]
                if not nxt:
                    break
                if len(nxt) > 1:
                    # two candidates next to each other is just a staircase step, take the 4-connected one
                    straight = [p for p in nxt if p[0] == cur[0] or p[1] == cur[1]]
                    if len(nxt) == 2 and max(abs(nxt[0][0] - nxt[1][0]), abs(nxt[0][1] - nxt[1][1])) == 1 and straight:
                        nxt = straight[:1]
                    else:
                        break
                cur = nxt[0]
                if nb[cur] >= 3:
                    break
                path.append(cur)
                seen.add(cur)
            # a short piece that runs from tip to tip is a whole tiny segment, which is noise as well
            if len(path) < min_len:
                for p in path:
                    skel[p] = False
                removed += 1
        if removed == 0:
            break
    return skel


def crack_widths(mask, scale=1.0, min_branch=None, trim_ends=True):
    """Width along the crack from skeleton + distance transform.

    mask   boolean crack mask (can be on an upsampled grid)
    scale  length of one mask pixel in whatever unit you want out (mm, or 1/upsample for px)

    Returns (points, widths): skeleton pixel coordinates (row, col) on the mask
    grid and the full width at each one, in scale units.

    The distance transform gives the distance d from a crack pixel centre to the
    nearest background pixel centre. 2d - 1 is exact when the crack is an odd
    number of pixels wide and one pixel short when it is even (the skeleton
    can't sit between two pixels), so I use 2d - 0.5, which is right on average
    and never more than half a grid pixel out. That is why the masks get
    measured on an upsampled grid: at 4x the error is an eighth of a photo
    pixel. Checked on analytic bands at 0, 20 and 45 degrees, see notes/errors.md.
    """
    mask = mask.astype(bool)
    if not mask.any():
        return np.empty((0, 2), int), np.empty(0)
    dist = cv2.distanceTransform(mask.astype(np.uint8), cv2.DIST_L2, cv2.DIST_MASK_PRECISE)
    skel = skeletonize(mask)

    if min_branch is None:
        # whiskers are about as long as the crack is wide
        min_branch = max(5, int(np.percentile(2 * dist[skel], 90)) if skel.any() else 5)
    skel = prune_spurs(skel, min_branch)

    pts = np.argwhere(skel)
    d = dist[skel]

    if trim_ends:
        # Near a free tip the skeleton runs into the rounded end of the mask and
        # the width tapers to nothing. That's real at a crack tip, but at a
        # skeleton end caused by a gap in the mask it drags the mean down.
        nb = neighbour_count(skel)
        tips = np.argwhere(nb == 1)
        if len(tips) and len(pts) > 2 * len(tips):
            tip_mask = np.zeros(mask.shape, np.uint8)
            tip_mask[tips[:, 0], tips[:, 1]] = 1
            to_tip = cv2.distanceTransform(1 - tip_mask, cv2.DIST_L2, 3)
            far = to_tip[skel] > d
            pts, d = pts[far], d[far]

    widths = (2 * d - 0.5) * scale
    return pts, widths


def summarise(widths):
    if len(widths) == 0:
        return {"n_points": 0}
    return {
        "n_points": int(len(widths)),
        "max": float(np.max(widths)),
        "p95": float(np.percentile(widths, 95)),
        "mean": float(np.mean(widths)),
        "median": float(np.median(widths)),
        "min": float(np.min(widths)),
    }


def upsample_mask(mask, k):
    # Linear interpolation of a 0/1 mask crosses 0.5 exactly halfway between a
    # crack pixel and a background pixel, which is where the edge really is.
    if k <= 1:
        return mask.astype(bool)
    return cv2.resize(mask.astype(np.float32), None, fx=k, fy=k, interpolation=cv2.INTER_LINEAR) >= 0.5


def pick_upsample(shape, budget=40e6, most=4):
    return int(max(1, min(most, np.floor(np.sqrt(budget / (shape[0] * shape[1]))))))
