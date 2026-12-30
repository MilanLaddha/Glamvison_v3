"""GlamVision Lite: a CPU-only 2D garment-fitting engine (NOT a generative model).
Pipeline: MediaPipe Pose (body keypoints + person mask) -> garment cut-out (GrabCut from background colour)
-> similarity transform fitted to shoulders/torso -> protect head and forearms -> lighting transfer -> feathered composite.
It overlays the garment; it does not re-render folds, remove the original clothing, or inpaint. Use IDM-VTON for realism."""
import threading
import cv2
import numpy as np
from .errors import NoPersonError, GarmentError

VERSION = "glamvision-lite-2d-fit-v1"
_pose = None
_lock = threading.Lock()


def _get_pose():
    global _pose
    if _pose is None:  # load once per worker
        import mediapipe as mp
        _pose = mp.solutions.pose.Pose(static_image_mode=True, model_complexity=1, enable_segmentation=True,
                                       min_detection_confidence=0.5)
    return _pose


def detect_person(bgr: np.ndarray):
    with _lock:
        res = _get_pose().process(cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB))
    if not res.pose_landmarks:
        raise NoPersonError("No person detected. Use a clear photo showing your head and shoulders (half or full body).")
    h, w = bgr.shape[:2]
    lm = res.pose_landmarks.landmark
    pts = np.array([[p.x * w, p.y * h] for p in lm], np.float32)
    vis = np.array([p.visibility for p in lm], np.float32)
    if min(vis[11], vis[12]) < 0.5:
        raise NoPersonError("Shoulders are not clearly visible. Face the camera with both shoulders in frame.")
    seg = res.segmentation_mask if res.segmentation_mask is not None else np.ones((h, w), np.float32)
    return pts, vis, seg.astype(np.float32)


def garment_cutout(bgr: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Return (garment_bgr_cropped, alpha_cropped) using GrabCut seeded by the border colour (plain-background photos)."""
    h, w = bgr.shape[:2]
    s = 480 / max(h, w)
    small = cv2.resize(bgr, None, fx=s, fy=s, interpolation=cv2.INTER_AREA) if s < 1 else bgr.copy()
    sh, sw = small.shape[:2]
    lab = cv2.cvtColor(small, cv2.COLOR_BGR2LAB).astype(np.float32)
    b = max(3, int(min(sh, sw) * 0.03))
    border = np.concatenate([lab[:b].reshape(-1, 3), lab[-b:].reshape(-1, 3), lab[:, :b].reshape(-1, 3), lab[:, -b:].reshape(-1, 3)])
    bg = np.median(border, axis=0)
    if np.std(border, axis=0).max() > 18:
        raise GarmentError("The garment photo needs a plain, evenly lit background (e.g. flat-lay on white).")
    dist = np.linalg.norm(lab - bg, axis=2)
    mask = np.full((sh, sw), cv2.GC_PR_BGD, np.uint8)
    mask[dist > 14] = cv2.GC_PR_FGD
    mask[dist > 40] = cv2.GC_FGD
    mask[:b], mask[-b:], mask[:, :b], mask[:, -b:] = cv2.GC_BGD, cv2.GC_BGD, cv2.GC_BGD, cv2.GC_BGD
    if (mask == cv2.GC_FGD).sum() < 50:
        raise GarmentError("Could not separate the garment from the background. Try a clearer photo on a plain background.")
    cv2.grabCut(small, mask, None, np.zeros((1, 65), np.float64), np.zeros((1, 65), np.float64), 4, cv2.GC_INIT_WITH_MASK)
    fg = ((mask == cv2.GC_FGD) | (mask == cv2.GC_PR_FGD)).astype(np.uint8)
    fg = cv2.morphologyEx(fg, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
    k = max(5, int(0.035 * max(sh, sw))) | 1  # close gaps from light stripes/patterns that resemble the backdrop
    fg = cv2.morphologyEx(fg, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k, k)))
    n, lbl, stats, _ = cv2.connectedComponentsWithStats(fg)
    if n < 2:
        raise GarmentError("No garment found in the photo.")
    fg = (lbl == 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))).astype(np.uint8)
    frac = fg.mean()
    if frac < 0.04 or frac > 0.92:
        raise GarmentError("Could not isolate the garment. Use a flat-lay photo on a plain background.")
    cnts, _ = cv2.findContours(fg, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    fg = np.zeros_like(fg); cv2.drawContours(fg, cnts, -1, 1, -1)  # fill holes
    alpha = cv2.resize(fg.astype(np.float32), (w, h), interpolation=cv2.INTER_LINEAR)
    alpha = cv2.GaussianBlur(alpha, (0, 0), 1.2)
    ys, xs = np.where(alpha > 0.5)
    y0, y1, x0, x1 = ys.min(), ys.max() + 1, xs.min(), xs.max() + 1
    return bgr[y0:y1, x0:x1], alpha[y0:y1, x0:x1]


def _body_width(alpha: np.ndarray) -> float:
    """Garment torso width: median row width over the lower 55-80% of the garment (sleeves excluded)."""
    h = alpha.shape[0]
    widths = (alpha[int(h * 0.55):int(h * 0.8)] > 0.5).sum(axis=1)
    return float(np.median(widths[widths > 0])) if (widths > 0).any() else float(alpha.shape[1])


def fit(person_bgr: np.ndarray, garment_bgr: np.ndarray) -> np.ndarray:
    pts, vis, seg = detect_person(person_bgr)
    g, ga = garment_cutout(garment_bgr)
    h, w = person_bgr.shape[:2]
    ls, rs = pts[11], pts[12]
    sw = float(np.linalg.norm(ls - rs))
    if sw < 20:
        raise NoPersonError("Person is too small or turned sideways. Use a front-facing photo.")
    mid = (ls + rs) / 2
    angle = float(np.degrees(np.arctan2(rs[1] - ls[1], rs[0] - ls[0])))
    if angle > 90: angle -= 180
    if angle < -90: angle += 180
    gh, gw = ga.shape
    scale = (sw * 1.12) / _body_width(ga)  # garment torso slightly wider than the shoulder span
    torso_len = float(np.linalg.norm((pts[23] + pts[24]) / 2 - mid)) if min(vis[23], vis[24]) > 0.5 else sw * 1.5
    scale = min(scale, torso_len * 1.6 / gh)  # never longer than ~1.6 torsos
    anchor_src = np.array([gw / 2, gh * 0.04], np.float32)
    anchor_dst = mid + np.array([0, sw * 0.03], np.float32)
    M = cv2.getRotationMatrix2D((float(anchor_src[0]), float(anchor_src[1])), -angle, scale)
    M[:, 2] += anchor_dst - anchor_src
    g_img = cv2.warpAffine(g, M, (w, h), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_CONSTANT)
    alpha = cv2.warpAffine(ga, M, (w, h), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT)

    person_mask = cv2.GaussianBlur(seg, (0, 0), 2)
    alpha = alpha * np.clip(cv2.dilate((person_mask > 0.3).astype(np.float32), np.ones((9, 9))), 0, 1)

    prot = np.zeros((h, w), np.uint8)  # head, neck and forearms stay in front of the garment
    cv2.circle(prot, tuple(pts[0].astype(int)), int(max(np.linalg.norm(pts[7] - pts[8]) * 0.95, sw * 0.32)), 255, -1)
    cv2.rectangle(prot, (0, 0), (w, int(max(min(ls[1], rs[1]) - sw * 0.10, 0))), 255, -1)
    for a, b in ((13, 15), (14, 16)):
        if min(vis[a], vis[b]) > 0.5:
            cv2.line(prot, tuple(pts[a].astype(int)), tuple(pts[b].astype(int)), 255, int(sw * 0.30))
    alpha *= 1 - cv2.GaussianBlur(prot, (0, 0), 3).astype(np.float32) / 255

    # lighting transfer: modulate garment luminance by the blurred luminance of the person's torso
    p_l = cv2.cvtColor(person_bgr, cv2.COLOR_BGR2LAB)[..., 0].astype(np.float32)
    torso = (alpha > 0.5) & (person_mask > 0.3)
    if torso.sum() > 100:
        low = cv2.GaussianBlur(p_l, (0, 0), sw * 0.12)
        shade = np.clip(1 + 0.6 * (low / max(low[torso].mean(), 1) - 1), 0.75, 1.2)
        glab = cv2.cvtColor(g_img, cv2.COLOR_BGR2LAB).astype(np.float32)
        glab[..., 0] = np.clip(glab[..., 0] * shade, 0, 255)
        g_img = cv2.cvtColor(glab.astype(np.uint8), cv2.COLOR_LAB2BGR)

    a3 = np.clip(cv2.GaussianBlur(alpha, (0, 0), 1.0), 0, 1)[..., None]
    out = person_bgr.astype(np.float32) * (1 - a3) + g_img.astype(np.float32) * a3
    return np.clip(out, 0, 255).astype(np.uint8)


def run(person_jpg: bytes, garment_jpg: bytes) -> tuple[bytes, str]:
    p = cv2.imdecode(np.frombuffer(person_jpg, np.uint8), cv2.IMREAD_COLOR)
    g = cv2.imdecode(np.frombuffer(garment_jpg, np.uint8), cv2.IMREAD_COLOR)
    out = fit(p, g)
    return cv2.imencode(".jpg", out, [cv2.IMWRITE_JPEG_QUALITY, 93])[1].tobytes(), VERSION
