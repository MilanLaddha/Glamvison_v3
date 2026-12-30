"""Independent makeup pipeline (does NOT touch the VTON pipeline).
MediaPipe FaceMesh landmarks -> region masks -> feathered Lab-space blending that keeps the original
luminance texture (pores, lip lines) and only shifts colour. Foundation keeps high-frequency detail."""
import threading
import cv2
import numpy as np

LIPS_OUTER = [61, 146, 91, 181, 84, 17, 314, 405, 321, 375, 291, 409, 270, 269, 267, 0, 37, 39, 40, 185]
LIPS_INNER = [78, 95, 88, 178, 87, 14, 317, 402, 318, 324, 308, 415, 310, 311, 312, 13, 82, 81, 80, 191]
EYE_R = [33, 7, 163, 144, 145, 153, 154, 155, 133, 173, 157, 158, 159, 160, 161, 246]
EYE_L = [362, 382, 381, 380, 374, 373, 390, 249, 263, 466, 388, 387, 386, 385, 384, 398]
LID_R = [33, 246, 161, 160, 159, 158, 157, 173, 133]
LID_L = [362, 398, 384, 385, 386, 387, 388, 466, 263]
OVAL = [10, 338, 297, 332, 284, 251, 389, 356, 454, 323, 361, 288, 397, 365, 379, 378, 400, 377, 152, 148,
        176, 149, 150, 136, 172, 58, 132, 93, 234, 127, 162, 21, 54, 103, 67, 109]
BROWS = [[70, 63, 105, 66, 107, 55, 65, 52, 53, 46], [300, 293, 334, 296, 336, 285, 295, 282, 283, 276]]

CATEGORIES = ["lips", "foundation", "blush", "contour", "highlight", "eyeshadow", "eyeliner"]
LIP_TYPES = {"lipstick": 0.85, "tint": 0.45, "gloss": 0.5}
SHADES = {
    "lips": {"Classic Red": "#B3202F", "Rose": "#C25B6E", "Nude": "#B77B6A", "Berry": "#7D2346", "Coral": "#E2654F"},
    "foundation": {"Fair": "#F1CFB5", "Light": "#E3B791", "Medium": "#C99568", "Tan": "#A87348", "Deep": "#6F4529"},
    "blush": {"Peach": "#F0907A", "Rose": "#D9708A", "Berry": "#B24B6A"},
    "contour": {"Soft": "#8A5A44", "Deep": "#5E3A2C"},
    "highlight": {"Champagne": "#F7E3C6", "Pearl": "#FFF1E6"},
    "eyeshadow": {"Taupe": "#8B6B5C", "Bronze": "#9C6B3F", "Plum": "#6B3A5B", "Smoky": "#3D3A40"},
    "eyeliner": {"Black": "#111111", "Brown": "#3B2417", "Navy": "#16213E"},
}

_mesh = None
_lock = threading.Lock()


class NoFaceError(Exception):
    pass


def _get_mesh():
    global _mesh
    if _mesh is None:  # loaded once per worker process
        import mediapipe as mp
        _mesh = mp.solutions.face_mesh.FaceMesh(static_image_mode=True, refine_landmarks=True, max_num_faces=1,
                                                min_detection_confidence=0.5)
    return _mesh


def landmarks(bgr: np.ndarray) -> np.ndarray:
    h, w = bgr.shape[:2]
    with _lock:
        res = _get_mesh().process(cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB))
    if not res.multi_face_landmarks:
        raise NoFaceError("No face detected. Use a clear, front-facing, well-lit photo.")
    lm = res.multi_face_landmarks[0].landmark
    return np.array([[p.x * w, p.y * h] for p in lm], dtype=np.float32)


def hex_to_bgr(h: str) -> tuple:
    h = h.lstrip("#")
    return (int(h[4:6], 16), int(h[2:4], 16), int(h[0:2], 16))


def _poly(shape, pts, blur):
    m = np.zeros(shape[:2], np.uint8)
    cv2.fillPoly(m, [np.round(pts).astype(np.int32)], 255)
    return _soft(m, blur)


def _soft(m, blur):
    k = int(blur) | 1
    return cv2.GaussianBlur(m, (k, k), 0).astype(np.float32) / 255.0


def _gauss(shape, c, sx, sy, angle=0):
    """Smooth elliptical gaussian falloff (peak 1.0): no visible edge, unlike a blurred disc."""
    h, w = shape[:2]
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    t = np.deg2rad(angle)
    dx, dy = xx - c[0], yy - c[1]
    u, v = dx * np.cos(t) + dy * np.sin(t), -dx * np.sin(t) + dy * np.cos(t)
    return np.exp(-0.5 * ((u / sx) ** 2 + (v / sy) ** 2)).astype(np.float32)


def _blob(shape, c, rx, ry, angle=0):
    m = np.zeros(shape[:2], np.uint8)
    cv2.ellipse(m, (int(c[0]), int(c[1])), (max(int(rx), 1), max(int(ry), 1)), angle, 0, 360, 255, -1)
    return _soft(m, rx * 0.9)


def _tint(lab, alpha, target_bgr, opacity, l_mix=0.5):
    """Shift colour toward target inside alpha, keep relative luminance texture."""
    t = cv2.cvtColor(np.uint8([[target_bgr]]), cv2.COLOR_BGR2LAB)[0, 0].astype(np.float32)
    a = (alpha * opacity)[..., None]
    w = alpha > 0.3
    mean_l = float(lab[..., 0][w].mean()) if w.any() else float(t[0])
    out = lab.copy()
    out[..., 0] = lab[..., 0] + (t[0] - mean_l) * l_mix * a[..., 0]
    out[..., 1:] = lab[..., 1:] * (1 - a) + t[1:] * a
    return out


def apply(bgr: np.ndarray, selections: dict, pts: np.ndarray | None = None) -> np.ndarray:
    """selections: {category: {"shade": "#hex", "intensity": 0..1, "type": optional}}"""
    if pts is None:
        pts = landmarks(bgr)
    h, w = bgr.shape[:2]
    face_w = float(np.linalg.norm(pts[454] - pts[234]))
    lab = cv2.cvtColor(bgr, cv2.COLOR_BGR2LAB).astype(np.float32)
    sel = {k: v for k, v in selections.items() if k in CATEGORIES and v}
    blur = max(3, face_w * 0.012)

    face = _poly(bgr.shape, pts[OVAL], blur * 2)
    exclude = np.zeros((h, w), np.float32)
    for idx in (EYE_R, EYE_L):
        c = pts[idx].mean(0)
        exclude = np.maximum(exclude, _poly(bgr.shape, (pts[idx] - c) * 1.5 + c, blur))
    for b in BROWS:
        exclude = np.maximum(exclude, _poly(bgr.shape, pts[b], blur))
    exclude_brow = np.zeros((h, w), np.float32)
    for b in BROWS:
        exclude_brow = np.maximum(exclude_brow, _poly(bgr.shape, pts[b], blur))
    lips_full = _poly(bgr.shape, pts[LIPS_OUTER], blur)
    exclude = np.maximum(exclude, cv2.dilate(lips_full, np.ones((5, 5)), iterations=2))
    skin = np.clip(face - exclude, 0, 1)

    # Foundation: tone match + smooth base, high-frequency detail preserved
    if "foundation" in sel:
        s = sel["foundation"]
        op = float(s.get("intensity", 0.5))
        base = cv2.bilateralFilter(bgr, 9, 40, 9)
        detail = bgr.astype(np.float32) - cv2.GaussianBlur(base, (0, 0), 3).astype(np.float32)
        smooth = (cv2.GaussianBlur(base, (0, 0), 1.5).astype(np.float32) + detail * 0.6)
        smooth_lab = cv2.cvtColor(np.clip(smooth, 0, 255).astype(np.uint8), cv2.COLOR_BGR2LAB).astype(np.float32)
        lab = lab * (1 - skin[..., None] * op * 0.5) + smooth_lab * (skin[..., None] * op * 0.5)
        lab = _tint(lab, skin, hex_to_bgr(s.get("shade", "#E3B791")), op * 0.55, l_mix=0.35)

    if "contour" in sel:
        s = sel["contour"]
        a_ = np.zeros((h, w), np.float32)
        for edge, cheek in ((234, 205), (454, 425)):  # soft elongated shadow from the face edge toward the cheek hollow
            p0, p1 = pts[edge] * 0.72 + pts[cheek] * 0.28 + [0, face_w * 0.03], pts[cheek] * 0.8 + pts[edge] * 0.2 + [0, face_w * 0.07]
            d = p1 - p0
            ang = np.degrees(np.arctan2(d[1], d[0]))
            a_ = np.maximum(a_, _gauss(bgr.shape, (p0 + p1) / 2, np.linalg.norm(d) * 0.55, face_w * 0.032, ang))
        lab = _tint(lab, a_ * skin, hex_to_bgr(s.get("shade", "#8A5A44")), float(s.get("intensity", 0.4)) * 0.55, l_mix=0.8)

    if "blush" in sel:
        s = sel["blush"]
        centers = [(pts[205] * 0.45 + pts[50] * 0.2 + pts[234] * 0.35 + [0, -face_w * 0.02], -20),
                   (pts[425] * 0.45 + pts[280] * 0.2 + pts[454] * 0.35 + [0, -face_w * 0.02], 20)]
        a = np.maximum(*[_gauss(bgr.shape, c, face_w * 0.085, face_w * 0.06, ang) for c, ang in centers]) * skin
        lab = _tint(lab, a, hex_to_bgr(s.get("shade", "#F0907A")), float(s.get("intensity", 0.4)) * 0.5, l_mix=0.15)

    if "highlight" in sel:
        s = sel["highlight"]
        m = np.zeros((h, w), np.uint8)
        cv2.polylines(m, [pts[[168, 6, 197, 195]].astype(np.int32)], False, 255, max(int(face_w * 0.03), 2))
        a = _soft(m, face_w * 0.03)
        a = np.maximum(a, np.maximum(_blob(bgr.shape, pts[117] * 0.5 + pts[50] * 0.5 + [0, -face_w * 0.03], face_w * 0.07, face_w * 0.03, -20),
                                     _blob(bgr.shape, pts[346] * 0.5 + pts[280] * 0.5 + [0, -face_w * 0.03], face_w * 0.07, face_w * 0.03, 20)))
        lab = _tint(lab, a * skin, hex_to_bgr(s.get("shade", "#F7E3C6")), float(s.get("intensity", 0.4)) * 0.6, l_mix=1.0)

    if "eyeshadow" in sel:
        s = sel["eyeshadow"]
        a = np.zeros((h, w), np.float32)
        for lid, eye in ((LID_R, EYE_R), (LID_L, EYE_L)):
            up = pts[lid]
            ew = np.linalg.norm(pts[eye][0] - pts[eye][8])
            region = np.vstack([up, (up + [0, -ew * 0.38])[::-1]])
            m = _poly(bgr.shape, region, max(ew * 0.35, 3))  # wide feather: strongest at the lash line, fading upward
            a = np.maximum(a, np.clip(m * 1.6, 0, 1) * (1 - _poly(bgr.shape, pts[eye], blur)))
        lab = _tint(lab, a * (1 - np.clip(exclude_brow, 0, 1)), hex_to_bgr(s.get("shade", "#8B6B5C")), float(s.get("intensity", 0.5)) * 1.0, l_mix=0.6)

    if "lips" in sel:
        s = sel["lips"]
        typ = s.get("type", "lipstick")
        inner = _poly(bgr.shape, pts[LIPS_INNER], blur * 0.6)
        a = np.clip(lips_full - inner, 0, 1)
        op = LIP_TYPES.get(typ, 0.85) * float(s.get("intensity", 0.8))
        lab = _tint(lab, a, hex_to_bgr(s.get("shade", "#B3202F")), min(op, 0.95), l_mix=0.5 if typ != "tint" else 0.25)
        if typ == "gloss":  # soft specular highlight on lower-lip centre
            c = (pts[17] * 0.5 + pts[14] * 0.5)
            spec = _blob(bgr.shape, c, face_w * 0.07, face_w * 0.018) * a
            lab[..., 0] += spec * 55 * float(s.get("intensity", 0.8))

    if "eyeliner" in sel:
        s = sel["eyeliner"]
        m = np.zeros((h, w), np.uint8)
        for lid, outer in ((LID_R, 0), (LID_L, -1)):
            line = pts[lid].copy()
            end = line[outer]
            wing = end + (end - line[len(line) // 2]) * 0.18 + [0, -face_w * 0.012]
            line = np.vstack([line, wing]) if outer == -1 else np.vstack([wing, line])
            cv2.polylines(m, [line.astype(np.int32)], False, 255, max(int(face_w * 0.012 * (0.6 + float(s.get("intensity", 0.7)))), 1))
        a = _soft(m, max(face_w * 0.004, 1))
        lab = _tint(lab, a, hex_to_bgr(s.get("shade", "#111111")), 0.9 * float(s.get("intensity", 0.7)), l_mix=1.0)

    out = cv2.cvtColor(np.clip(lab, 0, 255).astype(np.uint8), cv2.COLOR_LAB2BGR)
    # keep everything outside the face/lip/eye area bit-identical to the original
    keep = np.clip(face + lips_full, 0, 1)[..., None]
    keep = np.maximum(keep, _soft(cv2.dilate((exclude > 0.05).astype(np.uint8) * 255, np.ones((9, 9))), 5)[..., None])
    return np.clip(bgr * (1 - keep) + out * keep, 0, 255).astype(np.uint8)
