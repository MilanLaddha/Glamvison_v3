"""Real-face check using scikit-image's bundled public-domain NASA astronaut portrait (skipped if not installed)."""
import cv2, numpy as np, pytest
pytest.importorskip("skimage")
from skimage import data
from ai.makeup import engine as mk


def test_real_face_detect_and_apply():
    img = cv2.cvtColor(data.astronaut(), cv2.COLOR_RGB2BGR)
    pts = mk.landmarks(img)
    assert pts.shape[0] >= 468
    sel = {c: {"shade": next(iter(mk.SHADES[c].values())), "intensity": 0.7} for c in mk.CATEGORIES}
    out = mk.apply(img, sel, pts)
    assert np.array_equal(out[-120:], img[-120:])                    # suit/background untouched
    lips = pts[mk.LIPS_OUTER].astype(int)
    m = np.zeros(img.shape[:2], np.uint8); cv2.fillPoly(m, [lips], 255); m = m > 0
    assert (out[m].astype(int) - img[m]).any() and abs(out[m].astype(float) - img[m]).mean() > 6   # lips visibly changed
    assert out[m][:, 2].mean() > img[m][:, 2].mean() - 5             # shade applied, texture-preserving blend
