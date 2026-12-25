import os

import cv2
import numpy as np
from skimage.filters import apply_hysteresis_threshold
from skimage.morphology import skeletonize

SAM3_ID = "facebook/sam3"


def to_gray(image):
    return image if image.ndim == 2 else cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)


def depth_map(gray, kernel_px):
    """How much darker each pixel is than its surroundings (black-hat).

    The closing fills in anything dark that is narrower than the kernel, so the
    kernel has to be wider than the widest crack you care about. Big kernels
    are slow at full res, so the background is estimated on a smaller copy;
    the background is smooth anyway.
    """
    gray = gray.astype(np.float32)
    shrink = max(1, int(kernel_px // 31))
    if shrink > 1:
        small = cv2.resize(gray, None, fx=1 / shrink, fy=1 / shrink, interpolation=cv2.INTER_AREA)
        k = int(kernel_px / shrink) | 1
        se = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k, k))
        bg = cv2.morphologyEx(small, cv2.MORPH_CLOSE, se)
        bg = cv2.resize(bg, (gray.shape[1], gray.shape[0]), interpolation=cv2.INTER_LINEAR)
        # the upsampled background can dip below the real pixel value on bright specks
        bg = np.maximum(bg, gray)
    else:
        k = int(kernel_px) | 1
        se = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k, k))
        bg = cv2.morphologyEx(gray, cv2.MORPH_CLOSE, se)
    return bg - gray


def drop_blobs(mask, min_len_px, max_width_ratio=0.5):
    # Keep things that look like cracks: long enough, and much longer than they
    # are wide. Pores, stains and aggregate edges mostly fail one of the two.
    n, labels, stats, _ = cv2.connectedComponentsWithStats(mask.astype(np.uint8), connectivity=8)
    if n <= 1:
        return mask.astype(bool)
    skel = skeletonize(mask.astype(bool))
    length = np.bincount(labels[skel], minlength=n).astype(float)
    area = stats[:, cv2.CC_STAT_AREA].astype(float)
    mean_width = area / np.maximum(length, 1)
    keep = (length >= min_len_px) & (mean_width <= max_width_ratio * length)
    keep[0] = False
    return keep[labels]


def detect_classical(gray, kernel_px=31, k_high=6.0, k_low=3.0, min_len_px=30,
                     keep=None, blur=1.0):
    """Rough crack mask: black-hat + hysteresis threshold + shape filter.

    Thresholds are in units of the median absolute deviation of the depth map, so the
    same numbers work on dull and contrasty photos.
    """
    gray = to_gray(gray)
    g = cv2.GaussianBlur(gray, (0, 0), blur) if blur > 0 else gray
    depth = depth_map(g, kernel_px)
    # noise level from the pixels we are actually searching. Zeroing the excluded
    # area first and then taking the MAD makes the threshold collapse to nothing
    # whenever the ROI is small.
    sample = depth[keep] if keep is not None and keep.any() else depth
    med = np.median(sample)
    mad = 1.4826 * np.median(np.abs(sample - med)) + 1e-3
    if keep is not None:
        depth[~keep] = 0
    mask = apply_hysteresis_threshold(depth, med + k_low * mad, med + k_high * mad)
    mask = cv2.morphologyEx(mask.astype(np.uint8), cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8)).astype(bool)
    return drop_blobs(mask, min_len_px)


def refine_edges(gray, region, kernel_px, upsample=2, keep=None):
    """Redraw the crack edges at half depth, at a finer grid than the photo.

    A blurred crack has no sharp edge, so I put the edge where the pixel is half
    as dark (relative to the background) as the darkest point across the crack.
    For a crack that is wide compared with the blur this lands on the real edge.
    The ratio map is upsampled before thresholding so the edge can fall between
    pixels, which matters when a crack is only 3 to 5 px wide.
    Returns the mask on the upsampled grid.
    """
    gray = to_gray(gray)
    depth = depth_map(cv2.GaussianBlur(gray, (0, 0), 0.5), kernel_px)
    if keep is not None:
        depth[~keep] = 0
    region = region.astype(np.uint8)
    grow = max(3, int(kernel_px // 6))
    near = cv2.dilate(region, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * grow + 1, 2 * grow + 1)))

    reach = max(3, int(kernel_px // 2)) | 1
    peak = cv2.dilate(depth * region, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (reach, reach)))
    ratio = np.where(near > 0, depth / np.maximum(peak, 1e-3), 0).astype(np.float32)
    ratio[peak < 2.0] = 0  # less than 2 grey levels deep is not something I'd trust

    if upsample > 1:
        ratio = cv2.resize(ratio, None, fx=upsample, fy=upsample, interpolation=cv2.INTER_LINEAR)
        region = cv2.resize(region, None, fx=upsample, fy=upsample, interpolation=cv2.INTER_NEAREST)
    mask = ratio >= 0.5

    # A very dark spot inside a wide crack (debris, a void the crack runs
    # through) raises the local peak, and the crack floor around it drops
    # below half depth and punches a hole. The skeleton then goes round both
    # sides of the hole and reports two thin cracks. Fill holes up to about
    # the size of the widest crack expected; real islands between crack
    # branches are much bigger than that.
    biggest = (kernel_px * upsample / 2.5) ** 2
    n, labels, stats, _ = cv2.connectedComponentsWithStats((~mask).astype(np.uint8), connectivity=4)
    hh, ww = mask.shape
    x, y, bw, bh, area = stats.T
    hole = (area < biggest) & (x > 0) & (y > 0) & (x + bw < ww) & (y + bh < hh)
    hole[0] = False
    mask |= hole[labels]

    # only keep pieces that overlap the original detection
    n, labels = cv2.connectedComponents(mask.astype(np.uint8), connectivity=8)
    hit = np.zeros(n, bool)
    hit[np.unique(labels[(region > 0) & mask])] = True
    hit[0] = False
    return hit[labels]


_sam_cache = {}


def _sam_device():
    import torch
    os.environ.setdefault("PYTORCH_ENABLE_MPS_FALLBACK", "1")
    if torch.cuda.is_available():
        return "cuda"
    if torch.backends.mps.is_available():
        return "mps"
    return "cpu"


def _load_sam(kind):
    if kind in _sam_cache:
        return _sam_cache[kind]
    from transformers import Sam3Model, Sam3Processor, Sam3TrackerModel, Sam3TrackerProcessor
    device = _sam_device()
    try:
        if kind == "text":
            model, proc = Sam3Model.from_pretrained(SAM3_ID), Sam3Processor.from_pretrained(SAM3_ID)
        else:
            model, proc = Sam3TrackerModel.from_pretrained(SAM3_ID), Sam3TrackerProcessor.from_pretrained(SAM3_ID)
    except OSError as e:
        raise RuntimeError(
            "Could not load facebook/sam3. The checkpoint is gated on Hugging Face: request "
            "access on the model page, then run `hf auth login` on this machine.\n" + str(e)
        ) from e
    model = model.to(device).eval()
    _sam_cache[kind] = (model, proc, device)
    return _sam_cache[kind]


def _sam_text_tile(tile_bgr, prompt, threshold, mask_threshold):
    import torch
    from PIL import Image
    model, proc, device = _load_sam("text")
    img = Image.fromarray(cv2.cvtColor(tile_bgr, cv2.COLOR_BGR2RGB))
    inputs = proc(images=img, text=prompt, return_tensors="pt").to(device)
    with torch.no_grad():
        out = model(**inputs)
    res = proc.post_process_instance_segmentation(
        out, threshold=threshold, mask_threshold=mask_threshold,
        target_sizes=inputs.get("original_sizes").tolist())[0]
    if len(res["masks"]) == 0:
        return np.zeros(tile_bgr.shape[:2], bool)
    return res["masks"].bool().any(dim=0).cpu().numpy()


def detect_sam3_text(image_bgr, prompt="crack", threshold=0.3, mask_threshold=0.5, tile=None, overlap=128):
    """Crack mask from a SAM 3 text prompt.

    SAM 3 resizes everything to about 1000 px, so a hairline crack in a 12 MP
    photo shrinks to nothing. Passing tile=1000 or so runs it on overlapping
    crops at full resolution and ORs the results.
    """
    h, w = image_bgr.shape[:2]
    if not tile or max(h, w) <= tile:
        return _sam_text_tile(image_bgr, prompt, threshold, mask_threshold)
    mask = np.zeros((h, w), bool)
    step = tile - overlap
    for y in range(0, max(h - overlap, 1), step):
        for x in range(0, max(w - overlap, 1), step):
            crop = image_bgr[y:y + tile, x:x + tile]
            mask[y:y + tile, x:x + tile] |= _sam_text_tile(crop, prompt, threshold, mask_threshold)
    return mask


def detect_sam3_points(image_bgr, points, negatives=()):
    """Crack mask from clicked points (x, y). All positive points are one object."""
    import torch
    from PIL import Image
    model, proc, device = _load_sam("points")
    pts = [list(map(float, p)) for p in points] + [list(map(float, p)) for p in negatives]
    labels = [1] * len(points) + [0] * len(negatives)
    img = Image.fromarray(cv2.cvtColor(image_bgr, cv2.COLOR_BGR2RGB))
    inputs = proc(images=img, input_points=[[pts]], input_labels=[[labels]], return_tensors="pt").to(device)
    with torch.no_grad():
        out = model(**inputs, multimask_output=False)
    masks = proc.post_process_masks(out.pred_masks.cpu(), inputs["original_sizes"])[0]
    return masks[0, 0].numpy().astype(bool)
