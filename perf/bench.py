"""Performance benchmark against a RUNNING server.  python perf/bench.py http://localhost:8000
Reports latency percentiles and throughput. Numbers depend on the machine this runs on."""
import concurrent.futures as cf, io, statistics as st, sys, threading, time, uuid
import cv2, httpx, numpy as np
from PIL import Image
from skimage import data

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8000"
buf = io.BytesIO(); Image.fromarray(data.astronaut()).save(buf, "JPEG", quality=92); FACE = buf.getvalue()
b2 = io.BytesIO(); Image.open(io.BytesIO(FACE)).resize((2048, 2048)).save(b2, "JPEG", quality=92); BIGFACE = b2.getvalue()
sys.path.insert(0, "backend")
c = httpx.Client(base_url=BASE, timeout=120)
e = f"bench{uuid.uuid4().hex[:8]}@example.com"
tok = c.post("/api/v1/auth/register", json={"email": e, "password": "Bench-mark-pass-1"}).json()["token"]
H = {"Authorization": "Bearer " + tok}
pct = lambda xs, p: sorted(xs)[min(len(xs) - 1, int(len(xs) * p))]
rows = []


def report(name, xs, unit="ms", note=""):
    rows.append((name, len(xs), st.median(xs), pct(xs, 0.95), max(xs), note))
    print(f"{name:52s} n={len(xs):3d} p50={st.median(xs):8.1f}{unit} p95={pct(xs, 0.95):8.1f}{unit} max={max(xs):8.1f}{unit} {note}")


def timed(fn, n):
    out = []
    for _ in range(n):
        t = time.perf_counter(); fn(); out.append((time.perf_counter() - t) * 1000)
    return out


# --- CPU primitives
from argon2 import PasswordHasher
ph = PasswordHasher(); hh = ph.hash("x"); report("argon2id verify (login cost)", timed(lambda: ph.verify(hh, "x"), 5))
sel = '{"lips":{"shade":"Berry","intensity":0.8},"blush":{"shade":"Rose","intensity":0.5},"eyeshadow":{"shade":"Plum","intensity":0.6},"eyeliner":{"shade":"Black","intensity":0.7},"foundation":{"shade":"Light","intensity":0.5}}'
mk = lambda img: c.post("/api/v1/makeup/preview", headers=H, files={"file": ("a.jpg", img, "image/jpeg")}, data={"selections": sel})
mk(FACE)  # warm-up (loads model once)
report("makeup preview, 512px photo (5 categories)", timed(lambda: mk(FACE), 8))
report("makeup preview, 2048px photo (downscaled to 480)", timed(lambda: mk(BIGFACE), 5))
def full():
    j = c.post("/api/v1/makeup/jobs", headers=H, files={"file": ("a.jpg", BIGFACE, "image/jpeg")}, data={"selections": sel}).json()
    while True:
        j = c.get(f"/api/v1/jobs/{j['id']}", headers=H).json()
        if j["status"] in ("done", "failed"): return j
        time.sleep(0.05)
report("makeup FULL job, 2048px (queue->saved result)", timed(full, 3))
sys.path.insert(0, "/home/claude/glamvision/backend")
import ai.vton.lite as lite
tee = io.BytesIO(); Image.new("RGB", (600, 600), (250, 250, 250)).save(tee, "JPEG")
from PIL import ImageDraw
im = Image.new("RGB", (600, 600), (250, 250, 250)); d = ImageDraw.Draw(im); d.polygon([(200, 90), (400, 90), (520, 190), (465, 245), (415, 205), (415, 520), (185, 520), (185, 205), (135, 245), (80, 190)], fill=(30, 50, 110)); tb = io.BytesIO(); im.save(tb, "JPEG")
vt = lambda: c.post("/api/v1/vton/jobs", headers=H, files={"person": ("p.jpg", FACE, "image/jpeg"), "garment": ("g.jpg", tb.getvalue(), "image/jpeg")}, data={"category": "upper"}).json()
def vjob():
    j = vt()
    while True:
        j = c.get(f"/api/v1/jobs/{j['id']}", headers=H).json()
        if j["status"] in ("done", "failed"): assert j["status"] == "done", j["error"]; return
        time.sleep(0.05)
vjob(); report("VTON lite job, 512px person (queue->saved result)", timed(vjob, 5))
report("wardrobe upload (1 image, colour detect, encrypt)", timed(lambda: c.post("/api/v1/wardrobe", headers=H, files={"file": ("a.jpg", tb.getvalue(), "image/jpeg")}, data={"name": "t", "category": "upper"}), 10))

# --- recommender scaling (pure compute through the API, cache bypassed by changing the request)
for n in (30, 120):
    while len(c.get("/api/v1/wardrobe", headers=H).json()) < n:
        cat = ["upper", "lower", "footwear", "accessory"][len(c.get("/api/v1/wardrobe", headers=H).json()) % 4]
        c.post("/api/v1/wardrobe", headers=H, files={"file": ("a.jpg", tb.getvalue(), "image/jpeg")}, data={"name": "w", "category": cat})
    k = [0]
    def rec(): k[0] += 1; return c.post("/api/v1/recommendations", headers=H, json={"occasion": "office", "budget": 1000 + k[0]})
    report(f"recommendations, wardrobe={n} items (uncached)", timed(rec, 5))
report("recommendations, cached", timed(lambda: c.post("/api/v1/recommendations", headers=H, json={"occasion": "office", "budget": 1001}), 10))

# --- concurrency: throughput of a light endpoint, and event-loop blocking during heavy work
def load(path, users=20, secs=6):
    lat, stop = [], time.time() + secs
    def worker():
        cl = httpx.Client(base_url=BASE, timeout=60)
        while time.time() < stop:
            t = time.perf_counter(); r = cl.get(path, headers=H); lat.append((time.perf_counter() - t) * 1000); assert r.status_code == 200
    with cf.ThreadPoolExecutor(users) as ex: list(ex.map(lambda _: worker(), range(users)))
    return lat
lat = load("/api/v1/users/me"); report("GET /users/me, 20 concurrent users", lat, note=f"throughput={len(lat) / 6:.0f} req/s")
lat = load("/api/v1/wardrobe"); report("GET /wardrobe (list+sign), 20 concurrent users", lat, note=f"throughput={len(lat) / 6:.0f} req/s")
probe, stop = [], threading.Event()
def poll():
    cl = httpx.Client(base_url=BASE, timeout=60)
    while not stop.is_set():
        t = time.perf_counter(); cl.get("/health"); probe.append((time.perf_counter() - t) * 1000); time.sleep(0.02)
th = threading.Thread(target=poll); th.start()
with cf.ThreadPoolExecutor(6) as ex: list(ex.map(lambda _: mk(FACE), range(12)))
stop.set(); th.join()
report("/health latency WHILE 6 users render makeup previews", probe, note="(event-loop blocking probe)")
print("\nDONE")
