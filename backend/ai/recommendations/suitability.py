"""Suitability advice from user-stated profile + garment/shade colour. Transparent rules; an optional trained model
(FIT_MODEL_PATH, see train.py) replaces the clothing verdict. Guidance only, not measurement."""
import colorsys, os
import cv2, numpy as np

SIZES = ["XS", "S", "M", "L", "XL", "XXL"]
CHOICES = {"undertone": ["warm", "cool", "neutral"], "skin_depth": ["fair", "medium", "tan", "deep"],
           "body_shape": ["hourglass", "pear", "apple", "rectangle", "inverted-triangle"], "size": SIZES,
           "garment_size": SIZES, "silhouette": ["fitted", "regular", "oversized", "structured"]}
SHAPE = {"hourglass": {"fitted": 1, "regular": .7, "structured": .7, "oversized": .3},
         "pear": {"structured": 1, "regular": .7, "oversized": .6, "fitted": .5},
         "apple": {"regular": 1, "structured": .8, "oversized": .6, "fitted": .3},
         "rectangle": {"structured": 1, "oversized": .7, "fitted": .6, "regular": .6},
         "inverted-triangle": {"regular": 1, "fitted": .7, "oversized": .5, "structured": .3}}
LIGHTNESS = {"fair": .8, "medium": .62, "tan": .48, "deep": .3}

def parse(p: dict) -> dict:
    bad = [k for k, v in p.items() if k not in CHOICES or v not in CHOICES[k]]
    if bad:
        raise ValueError("Invalid profile field: " + ", ".join(bad))
    return p

def dominant_hex(data: bytes) -> str:
    img = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
    h, w = img.shape[:2]
    px = cv2.resize(img[h//5:4*h//5, w//5:4*w//5], (64, 64)).reshape(-1, 3).astype(np.float32)
    kept = px[~(px > 238).all(axis=1)]  # ignore white backdrop
    px = kept if len(kept) > 200 else px
    _, lab, cen = cv2.kmeans(px, 3, None, (cv2.TERM_CRITERIA_MAX_ITER, 20, 1), 3, cv2.KMEANS_PP_CENTERS)
    b, g, r = cen[np.bincount(lab.ravel()).argmax()]
    return "#%02X%02X%02X" % (int(r), int(g), int(b))

def colour(hx: str, undertone: str, depth: str) -> tuple[float, str]:
    h, l, s = colorsys.rgb_to_hls(*(int(hx[i:i+2], 16) / 255 for i in (1, 3, 5)))
    warm = h * 360 < 75 or h * 360 >= 345
    if s < .18 or undertone == "neutral":
        score, why = .85, "this colour is easy to wear with your undertone"
    elif warm == (undertone == "warm"):
        score, why = 1, f"its {'warm' if warm else 'cool'} tone agrees with your {undertone} undertone"
    else:
        score, why = .4, f"its {'warm' if warm else 'cool'} tone may compete with your {undertone} undertone"
    if abs(l - LIGHTNESS[depth]) < .1:
        score, why = score - .25, why + "; it is close to your skin depth, so it may look flat"
    return score, why

def verdict(score: float) -> str:
    return "Suits you" if score >= .75 else "Could work" if score >= .55 else "May not suit you"

def features(p: dict, hx: str) -> list[float]:
    gap = SIZES.index(p["garment_size"]) - SIZES.index(p["size"])
    return [colour(hx, p["undertone"], p["skin_depth"])[0], SHAPE[p["body_shape"]][p["silhouette"]], gap]

def clothing(p: dict, garment: bytes) -> dict | None:
    if set(CHOICES) - set(p):
        return None
    hx = dominant_hex(garment)
    c, why = colour(hx, p["undertone"], p["skin_depth"])
    shape, size_score, gap = SHAPE[p["body_shape"]][p["silhouette"]], 0, features(p, hx)[2]
    size_score = 1 if gap == 0 else .6 if abs(gap) == 1 else .2
    if gap == 1 and p["silhouette"] == "oversized":
        size_score = 1
    score = (c + shape + size_score) / 3
    result = "May not suit you" if size_score == .2 else verdict(score)
    source = "style rules"
    path = os.getenv("FIT_MODEL_PATH")
    if path:
        import joblib  # only load model files you trained yourself
        result, source = str(joblib.load(path).predict([features(p, hx)])[0]), "trained model"
    reasons = [f"Colour {hx}: {why}.",
               f"A {p['silhouette']} cut is {'a good' if shape >= .7 else 'a weaker'} match for a {p['body_shape']} shape.",
               f"Size {p['garment_size']} against your {p['size']}: " + ("matches." if gap == 0 else f"{'larger' if gap > 0 else 'smaller'} by {abs(int(gap))}.")]
    tips = [t for ok, t in ((c >= .75, "Try a colour closer to your undertone."), (shape >= .7, "Try a regular or structured cut."),
                            (size_score >= .6, f"Choose size {p['size']}.")) if not ok]
    return {"verdict": result, "reasons": reasons, "tips": tips, "note": f"Estimate from {source} and the details you entered."}

def makeup(p: dict, selections: dict) -> dict | None:
    if not {"undertone", "skin_depth"} <= set(p):
        return None
    rows = {k: colour(v["shade"], p["undertone"], "medium" if k != "foundation" else p["skin_depth"]) for k, v in selections.items()
            if k in ("lips", "blush", "eyeshadow", "foundation")}
    if not rows:
        return None
    score = sum(s for s, _ in rows.values()) / len(rows)
    return {"verdict": verdict(score), "reasons": [f"{k.title()}: {w.split(';')[0]}." for k, (s, w) in rows.items() if k != "foundation"],
            "tips": [f"Try another {k} shade." for k, (s, _) in rows.items() if s < .55 and k != "foundation"],
            "note": "Colour guidance only. Check foundation matches in daylight."}
