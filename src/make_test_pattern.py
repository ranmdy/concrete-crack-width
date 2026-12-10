"""Test pattern of known crack widths, plus fake photos of it.

The pattern is defined analytically in mm on a flat sheet, so every pixel of a
rendered "photo" can be traced back to an exact ground truth width. Each crack
is a gentle arc (cracks are never ruler straight) at 0 or +-12 degrees.

    python src/make_test_pattern.py --print   # A4 PNG at 600 dpi to print and photograph
"""
import argparse
import os

import cv2
import numpy as np

WIDTHS_MM = [0.10, 0.15, 0.20, 0.30, 0.40, 0.50, 0.70, 1.00, 1.50, 2.00]
MARKER_MM = 30.0
MARKER_ID = 7
MARKER_XY = (10.0, 15.0)   # top left corner of the marker on the sheet, mm
LINE_LEN = 40.0
SPACING = 12.0
FIRST_X = 55.0
LINE_Y = 35.0              # centre height of the cracks
SHEET = (175.0, 70.0)      # mm


def lines():
    out = []
    for i, w in enumerate(WIDTHS_MM):
        angle = [0.0, 12.0, 0.0, -12.0][i % 4]
        radius = 200.0 if i % 2 else -200.0
        out.append(dict(i=i, w=w, cx=FIRST_X + i * SPACING, cy=LINE_Y, angle=angle, radius=radius))
    return out


def _local(X, Y, ln):
    a = np.deg2rad(ln["angle"])
    dx, dy = X - ln["cx"], Y - ln["cy"]
    along = dx * np.sin(a) + dy * np.cos(a)    # along the crack (vertical when angle is 0)
    across = dx * np.cos(a) - dy * np.sin(a)
    return along, across


def distance_to_centreline(X, Y, ln):
    """Perpendicular distance (mm) to the crack centreline, and position along it."""
    along, across = _local(X, Y, ln)
    R = ln["radius"]
    # arc = part of a circle of radius |R| centred at across = R, through the origin
    d = np.abs(np.hypot(across - R, along) - abs(R))
    return d, along


def marker_bits():
    img = cv2.aruco.generateImageMarker(cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_4X4_50), MARKER_ID, 6, borderBits=1)
    return img == 0   # True = black cell


def ink(X, Y, marker_border_mm=0.0):
    """1 where the sheet is printed black, 0 where it is blank."""
    out = np.zeros(X.shape, np.float32)
    bits = marker_bits()
    mx, my = MARKER_XY
    u = (X - mx) / MARKER_MM * 6
    v = (Y - my) / MARKER_MM * 6
    inside = (u >= 0) & (u < 6) & (v >= 0) & (v < 6)
    out[inside] = bits[v[inside].astype(int), u[inside].astype(int)]
    for ln in lines():
        d, along = distance_to_centreline(X, Y, ln)
        out[(d <= ln["w"] / 2) & (np.abs(along) <= LINE_LEN / 2)] = 1
    return out


def marker_zone(X, Y, margin=4.0):
    mx, my = MARKER_XY
    return (X > mx - margin) & (X < mx + MARKER_MM + margin) & (Y > my - margin) & (Y < my + MARKER_MM + margin)


def camera_homography(px_per_mm, tilt_deg, focal_px=3000.0, margin_px=60):
    """Sheet (mm) -> image (px) for a pinhole camera looking at the sheet centre.

    focal_px ~3000 is about what a phone main camera has at 4000 px wide, so
    px_per_mm sets the distance: D = f / px_per_mm (10 px/mm is about 30 cm).
    tilt rotates the sheet about its horizontal axis, top edge away from the camera.
    """
    D = focal_px / px_per_mm
    t = np.deg2rad(tilt_deg)
    xc, yc = SHEET[0] / 2, SHEET[1] / 2
    Hc = np.array([[focal_px, 0, 0],
                   [0, focal_px * np.cos(t), 0],
                   [0, np.sin(t), D]]) @ np.array([[1, 0, -xc], [0, 1, -yc], [0, 0, 1]])
    corners = np.float32([[0, 0], [SHEET[0], 0], [SHEET[0], SHEET[1]], [0, SHEET[1]]]).reshape(-1, 1, 2)
    img = cv2.perspectiveTransform(corners, Hc).reshape(-1, 2)
    x0, y0 = img.min(axis=0) - margin_px
    x1, y1 = img.max(axis=0) + margin_px
    H = np.array([[1, 0, -x0], [0, 1, -y0], [0, 0, 1]]) @ Hc
    return H, (int(np.ceil(x1 - x0)), int(np.ceil(y1 - y0)))


def render(H, size, supersample=4, fn=None, rows=128):
    """Average of fn over sub-pixel samples, mapped back onto the sheet.

    Done in strips of rows; doing the whole frame at once ran the laptop out of
    memory on the 600 dpi sheet.
    """
    fn = fn or ink
    w, h = size
    Hinv = np.linalg.inv(H)
    out = np.zeros((h, w), np.float32)
    offs = (np.arange(supersample) + 0.5) / supersample - 0.5
    for r0 in range(0, h, rows):
        r1 = min(h, r0 + rows)
        uu, vv = np.meshgrid(np.arange(w, dtype=np.float64), np.arange(r0, r1, dtype=np.float64))
        acc = np.zeros(uu.shape, np.float32)
        for a in offs:
            for b in offs:
                p = Hinv @ np.stack([(uu + a).ravel(), (vv + b).ravel(), np.ones(uu.size)])
                X = (p[0] / p[2]).reshape(uu.shape)
                Y = (p[1] / p[2]).reshape(uu.shape)
                acc += fn(X, Y)
        out[r0:r1] = acc / supersample ** 2
    return out


def concrete_texture(shape, rng, px_per_mm):
    h, w = shape
    fine = cv2.GaussianBlur(rng.normal(0, 1, (h, w)).astype(np.float32), (0, 0), 1.2)
    blotch = cv2.GaussianBlur(rng.normal(0, 1, (h, w)).astype(np.float32), (0, 0), 4 * px_per_mm)
    tex = 150 + 9 * fine / (fine.std() + 1e-6) + 10 * blotch / (blotch.std() + 1e-6)
    # air voids: small dark pits, the classic false positive for crack detectors
    n = int(h * w / (px_per_mm ** 2) / 40)
    for _ in range(n):
        r = rng.uniform(0.15, 0.7) * px_per_mm
        cv2.circle(tex, (int(rng.uniform(0, w)), int(rng.uniform(0, h))), max(1, int(r)),
                   float(rng.uniform(70, 110)), -1, cv2.LINE_AA)
    return tex


def fake_photo(px_per_mm=12.0, tilt_deg=0.0, surface="paper", blur_px=0.8, noise=2.5, jpeg=90, seed=0):
    rng = np.random.default_rng(seed)
    H, size = camera_homography(px_per_mm, tilt_deg)
    w, h = size
    cover = render(H, size)
    uu, vv = np.meshgrid(np.linspace(0, 1, w), np.linspace(0, 1, h))
    light = 1.0 - 0.12 * uu - 0.06 * vv   # uneven lighting, brighter top left

    if surface == "paper":
        img = 205 * (1 - cover) + 35 * cover
    else:
        # concrete with the marker as a white sticker on it
        zone = render(H, size, supersample=1, fn=lambda X, Y: marker_zone(X, Y).astype(np.float32)) > 0.5
        bg = concrete_texture((h, w), rng, px_per_mm)
        bg[zone] = 215
        crack_floor = np.where(zone, 30.0, bg - 85)
        img = bg * (1 - cover) + crack_floor * cover
    img = img * light
    if blur_px > 0:
        img = cv2.GaussianBlur(img.astype(np.float32), (0, 0), blur_px)
    img = img + rng.normal(0, noise, img.shape)
    img = np.clip(img, 0, 255).astype(np.uint8)
    ok, buf = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, jpeg])
    img = cv2.imdecode(buf, cv2.IMREAD_GRAYSCALE)
    return cv2.cvtColor(img, cv2.COLOR_GRAY2BGR), H


def printable(dpi=600):
    ppmm = dpi / 25.4
    a4 = (210.0, 297.0)
    ox, oy = (a4[0] - SHEET[0]) / 2, 30.0
    w, h = int(a4[0] * ppmm), int(a4[1] * ppmm)
    H = np.array([[ppmm, 0, 0], [0, ppmm, 0], [0, 0, 1]])
    strip = render(H, (int(SHEET[0] * ppmm), int(SHEET[1] * ppmm)), supersample=3)
    img = np.full((h, w), 255, np.uint8)
    x0, y0 = int(round(ox * ppmm)), int(round(oy * ppmm))
    img[y0:y0 + strip.shape[0], x0:x0 + strip.shape[1]] = (255 * (1 - strip)).astype(np.uint8)
    img = cv2.cvtColor(img, cv2.COLOR_GRAY2BGR)

    def at(x, y):
        return int((x + ox) * ppmm), int((y + oy) * ppmm)

    for ln in lines():
        cv2.putText(img, f"{ln['w']:.2f}", at(ln["cx"] - 4, LINE_Y + LINE_LEN / 2 + 8),
                    cv2.FONT_HERSHEY_SIMPLEX, 1.6, (0, 0, 0), 3, cv2.LINE_AA)
    cv2.putText(img, "widths in mm. Print at 100% / actual size, no fit-to-page.",
                at(0, SHEET[1] + 15), cv2.FONT_HERSHEY_SIMPLEX, 1.6, (0, 0, 0), 3, cv2.LINE_AA)
    cv2.putText(img, f"Marker: ArUco 4x4_50 id {MARKER_ID}, {MARKER_MM:.0f} mm. Check the 100 mm bar with a ruler before trusting a print.",
                at(0, SHEET[1] + 25), cv2.FONT_HERSHEY_SIMPLEX, 1.2, (0, 0, 0), 2, cv2.LINE_AA)
    # 100 mm check bar
    cv2.rectangle(img, at(0, SHEET[1] + 35), at(100, SHEET[1] + 37), (0, 0, 0), -1)
    cv2.putText(img, "100 mm", at(102, SHEET[1] + 37), cv2.FONT_HERSHEY_SIMPLEX, 1.6, (0, 0, 0), 3, cv2.LINE_AA)
    return img


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--print", action="store_true", help="write the A4 600 dpi sheet")
    ap.add_argument("--examples", action="store_true", help="write a few fake photos")
    ap.add_argument("--out", default=os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "test_pattern"))
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    if a.print:
        from PIL import Image
        img = Image.fromarray(cv2.cvtColor(printable(), cv2.COLOR_BGR2RGB)).convert("L")
        # without the dpi tag most print dialogs pick their own scale
        path = os.path.join(a.out, "crack_width_pattern_A4_600dpi.png")
        img.save(path, dpi=(600, 600))
        img.save(path.replace(".png", ".pdf"), resolution=600)
        print("wrote", path, "and the pdf", img.size)
    if a.examples:
        for ppmm, tilt, surf in [(12, 0, "paper"), (12, 30, "paper"), (12, 20, "concrete")]:
            img, _ = fake_photo(ppmm, tilt, surf)
            path = os.path.join(a.out, f"fake_{surf}_{ppmm}pxmm_tilt{tilt}.jpg")
            cv2.imwrite(path, img)
            print("wrote", path, img.shape)
