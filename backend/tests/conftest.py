import io, os, tempfile
_tmp = tempfile.mkdtemp()
os.environ.update(DATABASE_URL=os.environ.get("TEST_DATABASE_URL") or f"sqlite:///{_tmp}/t.db", STORAGE_DIR=f"{_tmp}/store", SECRET_KEY="test-secret-test-secret-test-secret")
import pytest
from fastapi.testclient import TestClient
from PIL import Image
from app.main import app
from app.db import SessionLocal
from app.models import User
from app.security import hash_password


@pytest.fixture(scope="session")
def _shared_client():
    return TestClient(app)


@pytest.fixture
def client(_shared_client):
    _shared_client.cookies.clear()  # no cookie ever leaks between tests
    yield _shared_client
    _shared_client.cookies.clear()


def jpg(color=(200, 30, 30), size=(300, 300)) -> bytes:
    b = io.BytesIO()
    Image.new("RGB", size, color).save(b, "JPEG")
    return b.getvalue()


_n = [0]


def make_user(client, admin=False):
    from app import security
    security._hits.clear()  # test helper creates many users from one IP
    _n[0] += 1
    email = f"user{_n[0]}@example.com"
    pw = "correct-horse-battery"
    if admin:
        with SessionLocal() as db:
            db.add(User(email=email, password_hash=hash_password(pw), role="ADMIN"))
            db.commit()
        r = client.post("/api/v1/auth/login", json={"email": email, "password": pw})
    else:
        r = client.post("/api/v1/auth/register", json={"email": email, "password": pw})
    token = r.cookies.get("gv_session")
    client.cookies.clear()  # keep the shared test client anonymous; each test passes its own credentials
    assert token and "token" not in r.json()
    return {"Authorization": "Bearer " + token}, r.json()["user"]


def add_item(client, h, color=(200, 30, 30)):
    """Store one private image through the public API (the job may fail for lack of a face; the upload is kept)."""
    r = client.post("/api/v1/makeup/jobs", headers=h, files={"file": ("a.jpg", jpg(color), "image/jpeg")},
                    data={"selections": '{"lips": {}, "blush": {"intensity": 0.5}}'})
    assert r.status_code == 202, r.text
    return {"image_url": r.json()["source_url"]}


def tee_jpg() -> bytes:
    """Flat-lay striped t-shirt on a white background (stands in for a product photo)."""
    from PIL import ImageDraw
    im = Image.new("RGB", (600, 600), (250, 250, 250)); d = ImageDraw.Draw(im)
    poly = [(200, 90), (260, 70), (300, 95), (340, 70), (400, 90), (520, 190), (465, 245), (415, 205), (415, 520), (185, 520), (185, 205), (135, 245), (80, 190)]
    d.polygon(poly, fill=(30, 50, 110))
    for y in range(120, 520, 26):
        d.line([(150, y), (450, y)], fill=(235, 235, 240), width=7)
    b = io.BytesIO(); im.save(b, "JPEG"); return b.getvalue()


def astronaut_jpg() -> bytes:
    import pytest
    pytest.importorskip("skimage")
    from skimage import data
    b = io.BytesIO(); Image.fromarray(data.astronaut()).save(b, "JPEG", quality=95); return b.getvalue()
