import cv2
import numpy as np

# 4x4 markers have the biggest cells for a given printed size, which helps when
# the marker is small in the frame.
MARKER_DICT = cv2.aruco.DICT_4X4_50


def find_marker(image, marker_id=None):
    gray = image if image.ndim == 2 else cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    params = cv2.aruco.DetectorParameters()
    params.cornerRefinementMethod = cv2.aruco.CORNER_REFINE_SUBPIX
    detector = cv2.aruco.ArucoDetector(cv2.aruco.getPredefinedDictionary(MARKER_DICT), params)
    corners, ids, _ = detector.detectMarkers(gray)
    if ids is None or len(ids) == 0:
        return None, None
    ids = ids.ravel()
    if marker_id is not None:
        hits = np.where(ids == marker_id)[0]
        if len(hits) == 0:
            return None, None
        i = hits[0]
    else:
        # biggest marker in the frame if there are several
        areas = [cv2.contourArea(c.reshape(4, 2)) for c in corners]
        i = int(np.argmax(areas))
    return corners[i].reshape(4, 2).astype(np.float32), int(ids[i])


def side_lengths(corners):
    return np.linalg.norm(np.roll(corners, -1, axis=0) - corners, axis=1)


def mm_per_px_from_marker(corners, side_mm):
    return float(side_mm / side_lengths(corners).mean())


def mm_per_px_from_ruler(p1, p2, length_mm):
    return length_mm / float(np.hypot(p2[0] - p1[0], p2[1] - p1[1]))


def rectify(image, corners, side_mm, px_per_mm=None, max_pixels=40e6):
    """Warp the photo so the marker's plane is seen square-on.

    Only valid for whatever lies in the same plane as the marker, which is the
    whole point of sticking the marker flat on the concrete next to the crack.
    Returns the warped image, its mm per pixel and the homography used.
    """
    if px_per_mm is None:
        px_per_mm = float(side_lengths(corners).mean() / side_mm)

    h, w = image.shape[:2]
    frame = np.float32([[0, 0], [w, 0], [w, h], [0, h]]).reshape(-1, 1, 2)

    while True:
        s = side_mm * px_per_mm
        square = np.float32([[0, 0], [s, 0], [s, s], [0, s]])
        H = cv2.getPerspectiveTransform(corners.astype(np.float32), square)
        warped = cv2.perspectiveTransform(frame, H).reshape(-1, 2)
        x0, y0 = warped.min(axis=0)
        x1, y1 = warped.max(axis=0)
        out_w, out_h = int(np.ceil(x1 - x0)), int(np.ceil(y1 - y0))
        # at steep angles the far side of the photo blows up, so shrink until it fits
        if out_w * out_h <= max_pixels:
            break
        px_per_mm *= 0.8

    shift = np.array([[1, 0, -x0], [0, 1, -y0], [0, 0, 1]])
    H = shift @ H
    out = cv2.warpPerspective(image, H, (out_w, out_h), flags=cv2.INTER_CUBIC,
                              borderMode=cv2.BORDER_REPLICATE)
    return out, 1.0 / px_per_mm, H


def marker_keepout(shape, corners, grow=0.25):
    # The marker is a high contrast black and white pattern and the classical
    # detector happily calls its edges cracks, so blank it out (plus a margin).
    centre = corners.mean(axis=0)
    poly = centre + (corners - centre) * (1 + 2 * grow)
    keep = np.ones(shape[:2], np.uint8)
    cv2.fillPoly(keep, [poly.astype(np.int32)], 0)
    return keep.astype(bool)
