"""Covers the branches the main suites do not reach: CLI, GPU-service adapter, recommender rules, error paths."""
import io, os, subprocess, sys, tempfile
import cv2, httpx, numpy as np, pytest
from PIL import Image
from conftest import jpg, make_user, add_item, tee_jpg, astronaut_jpg
from app.config import settings


def run_cli(*args, env=None):
    e = {**os.environ, "PYTHONPATH": ".", **(env or {})}
    return subprocess.run([sys.executable, "-m", "app.cli", *args], env=e, capture_output=True, text=True)


def test_cli_gen_keys_and_create_admin():
    r = run_cli("gen-keys"); assert r.returncode == 0
    keys = dict(l.split("=", 1) for l in r.stdout.strip().splitlines())
    from cryptography.fernet import Fernet; Fernet(keys["ENCRYPTION_KEYS"].encode())  # valid Fernet key
    assert len(keys["SECRET_KEY"]) >= 48
    db = f"sqlite:///{tempfile.mkdtemp()}/cli.db"
    ok = run_cli("create-admin", "Boss@Example.com", env={"DATABASE_URL": db, "ADMIN_PASSWORD": "a-very-strong-admin-pw"}); assert ok.returncode == 0 and "Admin ready" in ok.stdout
    again = run_cli("create-admin", "boss@example.com", env={"DATABASE_URL": db, "ADMIN_PASSWORD": "another-strong-admin-pw"}); assert again.returncode == 0  # idempotent upsert
    assert run_cli("create-admin", "x@example.com", env={"DATABASE_URL": db, "ADMIN_PASSWORD": "short"}).returncode != 0
    assert run_cli("nonsense").returncode != 0


def test_production_boots_with_proper_keys():
    k = dict(l.split("=", 1) for l in run_cli("gen-keys").stdout.strip().splitlines())
    r = subprocess.run([sys.executable, "-c", "import app.config as c; print(c.settings.env)"], env={**os.environ, "PYTHONPATH": ".", "ENV": "production", **k}, capture_output=True, text=True)
    assert r.returncode == 0 and "production" in r.stdout


class FakeResp:
    def __init__(self, code=200, content=b"", headers=None, text=""): self.status_code, self.content, self.headers, self.text = code, content, headers or {}, text


def test_idm_adapter_paths(monkeypatch):
    from ai.vton.adapter import adapter, VTONUnavailable
    monkeypatch.setattr(settings, "vton_engine", "idm"); monkeypatch.setattr(settings, "vton_service_url", "")
    assert adapter.available()[0] is False and "VTON_SERVICE_URL" in adapter.available()[1]
    with pytest.raises(VTONUnavailable): adapter.run(b"p", b"g", "upper")
    monkeypatch.setattr(settings, "vton_service_url", "https://gpu.example"); monkeypatch.setattr(settings, "vton_service_token", "tok")
    seen = {}
    monkeypatch.setattr(httpx, "get", lambda url, headers=None, timeout=None: (seen.update(h=headers), FakeResp(200))[1])
    monkeypatch.setattr(httpx, "post", lambda url, headers=None, timeout=None, files=None, data=None: (seen.update(d=data), FakeResp(200, b"JPEGBYTES", {"X-Model-Version": "idm-test"}))[1])
    assert adapter.available() == (True, "ok") and seen["h"]["Authorization"] == "Bearer tok"
    assert adapter.run(b"p", b"g", "upper", "a red shirt") == (b"JPEGBYTES", "idm-test") and seen["d"]["description"] == "a red shirt"
    monkeypatch.setattr(httpx, "get", lambda *a, **k: FakeResp(503)); ok, msg = adapter.available(); assert not ok and "503" in msg
    def boom(*a, **k): raise httpx.ConnectError("down")
    monkeypatch.setattr(httpx, "get", boom); assert "unreachable" in adapter.available()[1]
    monkeypatch.setattr(httpx, "get", lambda *a, **k: FakeResp(200)); monkeypatch.setattr(httpx, "post", lambda *a, **k: FakeResp(502, text="bad gateway"))
    with pytest.raises(VTONUnavailable, match="502"): adapter.run(b"p", b"g", "upper")


def test_full_tryon_job_through_gpu_service_path(client, monkeypatch):
    monkeypatch.setattr(settings, "vton_service_url", "https://gpu.example"); monkeypatch.setattr(settings, "vton_engine", "auto")
    out = io.BytesIO(); Image.new("RGB", (64, 64), (1, 2, 3)).save(out, "JPEG")
    monkeypatch.setattr(httpx, "get", lambda *a, **k: FakeResp(200)); monkeypatch.setattr(httpx, "post", lambda *a, **k: FakeResp(200, out.getvalue(), {"X-Model-Version": "idm-stub"}))
    h, _ = make_user(client)
    assert client.get("/api/v1/vton/status", headers=h).json()["engine"] == "idm"
    r = client.post("/api/v1/vton/jobs", headers=h, files={"person": ("p.jpg", jpg(), "image/jpeg"), "garment": ("g.jpg", jpg(), "image/jpeg")}, data={"category": "upper", "description": "x" * 50}).json()
    j = client.get(f"/api/v1/jobs/{r['id']}", headers=h).json()
    assert j["status"] == "done" and j["model_version"] == "idm-stub" and client.get(j["result_url"]).status_code == 200
    assert client.post("/api/v1/vton/jobs", headers=h, files={"person": ("p.jpg", jpg(), "image/jpeg"), "garment": ("g.jpg", jpg(), "image/jpeg")}, data={"category": "upper", "description": "x" * 500}).status_code == 422


def _item(i, cat, color, style="casual", season="all", occ=(), price=None, hexv=""):
    return {"id": i, "name": i, "category": cat, "color": color, "color_hex": hexv, "pattern": "solid", "fabric": "", "season": season, "style": style, "brand": "", "occasions": list(occ), "price": price}








def test_storage_edges(client):
    from app import storage
    from app.models import Image
    from app.db import SessionLocal
    h, u = make_user(client); add_item(client, h)
    with SessionLocal() as db: img = db.query(Image).filter(Image.user_id == u["id"]).first()
    p = os.path.join(settings.storage_dir, img.key)
    storage.delete_file(Image(key="does/not/exist.bin"))                      # missing file: no error
    raw = open(p, "rb").read(); open(p, "wb").write(raw[:-5] + b"XXXXX")     # tamper with ciphertext
    from cryptography.fernet import InvalidToken
    with pytest.raises(InvalidToken): storage.read_image(img)               # tampering is detected, never decrypted silently


def test_lite_engine_failure_modes_and_dress_free_paths():
    from ai.vton import lite
    from ai.vton.errors import GarmentError, NoPersonError
    noisy = cv2.cvtColor(np.random.default_rng(0).integers(0, 255, (300, 300, 3), dtype=np.uint8), cv2.COLOR_BGR2RGB)
    with pytest.raises(GarmentError, match="plain"): lite.garment_cutout(noisy)
    with pytest.raises(GarmentError): lite.garment_cutout(np.full((300, 300, 3), 255, np.uint8))                      # blank: nothing to find
    tiny = np.full((300, 300, 3), 250, np.uint8); cv2.circle(tiny, (150, 150), 4, (10, 10, 10), -1)
    with pytest.raises(GarmentError): lite.garment_cutout(tiny)
    with pytest.raises(NoPersonError): lite.fit(np.full((300, 300, 3), 128, np.uint8), cv2.imdecode(np.frombuffer(tee_jpg(), np.uint8), 1))
    face = cv2.imdecode(np.frombuffer(astronaut_jpg(), np.uint8), 1); small = cv2.resize(face, (90, 90))
    try:  # a very low-resolution photo either works or fails with a clear user message, never a crash
        assert lite.fit(small, cv2.imdecode(np.frombuffer(tee_jpg(), np.uint8), 1)).shape == small.shape
    except (NoPersonError, GarmentError):
        pass


def test_makeup_every_lip_type_and_extremes():
    from ai.makeup import engine as mk
    img = cv2.imdecode(np.frombuffer(astronaut_jpg(), np.uint8), 1); pts = mk.landmarks(img)
    for t in mk.LIP_TYPES:
        for inten in (0.0, 1.0):
            out = mk.apply(img, {"lips": {"shade": "#B3202F", "intensity": inten, "type": t}}, pts); assert out.shape == img.shape
    allc = {c: {"shade": "#336699", "intensity": 1.0} for c in mk.CATEGORIES}; assert mk.apply(img, allc, pts).dtype == np.uint8
    assert mk.apply(img, {}, pts).shape == img.shape


def test_suitability_advice():
    from ai.recommendations import suitability as s
    p = {"undertone": "warm", "skin_depth": "medium", "body_shape": "pear", "size": "M", "garment_size": "M", "silhouette": "structured"}
    assert s.clothing(p, jpg((150, 80, 40)))["verdict"] == "Suits you"
    assert s.clothing({**p, "garment_size": "XS"}, jpg((150, 80, 40)))["verdict"] == "May not suit you"
    assert s.clothing({}, b"") is None


def test_extractor_never_guesses_when_unconfigured(monkeypatch):
    from ai.vton.adapter import adapter, VTONUnavailable
    monkeypatch.delenv("GARMENT_EXTRACT_URL", raising=False)
    with pytest.raises(VTONUnavailable):
        adapter.extract(b"x")
