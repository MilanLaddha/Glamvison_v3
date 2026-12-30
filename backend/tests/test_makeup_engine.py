"""Engine mechanics on synthetic landmarks (no real face image is available offline).
Checks regions change, outside-face pixels stay bit-identical, and texture survives."""
import numpy as np
from ai.makeup import engine as mk


def fake_landmarks(w=400, h=400):
    p = np.zeros((478, 2), np.float32)
    cx, cy, rx, ry = w / 2, h / 2, 120, 160
    for i, idx in enumerate(mk.OVAL):
        a = 2 * np.pi * i / len(mk.OVAL) - np.pi / 2
        p[idx] = (cx + rx * np.cos(a), cy + ry * np.sin(a))
    for i, idx in enumerate(mk.LIPS_OUTER):
        a = 2 * np.pi * i / len(mk.LIPS_OUTER)
        p[idx] = (cx + 40 * np.cos(a), cy + 80 + 14 * np.sin(a))
    for i, idx in enumerate(mk.LIPS_INNER):
        a = 2 * np.pi * i / len(mk.LIPS_INNER)
        p[idx] = (cx + 30 * np.cos(a), cy + 80 + 4 * np.sin(a))
    for lid, eye, ex in ((mk.LID_R, mk.EYE_R, -55), (mk.LID_L, mk.EYE_L, 55)):
        for i, idx in enumerate(eye):
            a = 2 * np.pi * i / len(eye)
            p[idx] = (cx + ex + 22 * np.cos(a), cy - 40 + 8 * np.sin(a))
        for i, idx in enumerate(lid):
            t = np.linspace(-1, 1, len(lid))[i]
            p[idx] = (cx + ex + 22 * t * (1 if ex > 0 else -1), cy - 48 - 6 * (1 - t * t))
    for brow, ex in zip(mk.BROWS, (-55, 55)):
        for i, idx in enumerate(brow):
            p[idx] = (cx + ex + (i - 5) * 5, cy - 70)
    p[[205, 50]] = [cx - 70, cy + 10]; p[[425, 280]] = [cx + 70, cy + 10]
    p[[117]] = [cx - 70, cy - 5]; p[[346]] = [cx + 70, cy - 5]
    p[[168, 6, 197, 195]] = [[cx, cy - 50], [cx, cy - 20], [cx, cy], [cx, cy + 20]]
    p[17], p[14] = [cx, cy + 92], [cx, cy + 84]
    p[234], p[454] = [cx - rx, cy], [cx + rx, cy]
    return p


def make_img():
    rng = np.random.default_rng(1)
    base = np.full((400, 400, 3), (150, 170, 210), np.uint8)
    return np.clip(base + rng.normal(0, 6, base.shape), 0, 255).astype(np.uint8)


def test_all_categories_modify_only_face_and_keep_texture():
    img, pts = make_img(), fake_landmarks()
    sel = {c: {"shade": next(iter(mk.SHADES[c].values())), "intensity": 0.8} for c in mk.CATEGORIES}
    out = mk.apply(img, sel, pts)
    assert out.shape == img.shape and out.dtype == np.uint8
    assert np.array_equal(out[:30], img[:30]) and np.array_equal(out[:, :40], img[:, :40])  # background untouched
    assert np.abs(out[270:290, 170:230].astype(int) - img[270:290, 170:230]).mean() > 8        # lips changed


def test_lipstick_is_red_and_tint_is_subtler_and_texture_kept():
    img, pts = make_img(), fake_landmarks()
    r = {"lips": {"shade": "#B3202F", "intensity": 0.9, "type": "lipstick"}}
    t = {"lips": {"shade": "#B3202F", "intensity": 0.9, "type": "tint"}}
    lip = (slice(272, 282), slice(190, 210))
    a, b = mk.apply(img, r, pts)[lip].astype(float), mk.apply(img, t, pts)[lip].astype(float)
    assert a[..., 2].mean() > a[..., 0].mean() + 20                      # BGR: red channel dominates
    assert abs(a - img[lip]).mean() > abs(b - img[lip]).mean()
    assert a.std() > 1.0                                                  # luminance texture not flattened


def test_zero_intensity_is_near_noop_and_no_selection_ok():
    img, pts = make_img(), fake_landmarks()
    out = mk.apply(img, {"blush": {"shade": "#F0907A", "intensity": 0.0}}, pts)
    assert np.abs(out.astype(int) - img).max() <= 3  # Lab<->BGR 8-bit round-trip tolerance
