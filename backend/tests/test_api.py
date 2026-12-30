import io, time
from conftest import jpg, make_user, add_item
from app import security
from app.config import settings
from app.db import SessionLocal
from app.models import Image


def test_auth_roles_and_blocking(client):
    h, u = make_user(client)
    assert u["role"] == "USER" and u["training_consent"] is False
    ha, a = make_user(client, admin=True)
    assert a["role"] == "ADMIN"
    assert client.get("/api/v1/users/me").status_code == 401
    assert client.get("/api/v1/admin/overview", headers=h).status_code == 403  # role from DB, not client
    assert client.get("/api/v1/admin/overview", headers=ha).status_code == 200
    bad = client.post("/api/v1/auth/login", json={"email": u["email"], "password": "wrong-password-x"})
    assert bad.status_code == 401
    assert client.post(f"/api/v1/admin/users/{u['id']}/block", headers=ha).status_code == 200
    assert client.get("/api/v1/users/me", headers=h).status_code == 403
    assert client.post("/api/v1/auth/login", json={"email": u["email"], "password": "correct-horse-battery"}).status_code == 403
    client.post(f"/api/v1/admin/users/{u['id']}/unblock", headers=ha)
    assert client.get("/api/v1/users/me", headers=h).status_code == 200
    log = client.get("/api/v1/admin/audit", headers=ha).json()
    assert {"user_blocked", "user_unblocked"} <= {x["action"] for x in log}
    assert client.post(f"/api/v1/admin/users/{a['id']}/block", headers=ha).status_code == 400


def test_weak_password_and_duplicate(client):
    assert client.post("/api/v1/auth/register", json={"email": "x@y.com", "password": "short"}).status_code == 422
    h, u = make_user(client)
    assert client.post("/api/v1/auth/register", json={"email": u["email"], "password": "another-long-password"}).status_code == 409






def test_signed_urls_expire_and_are_owner_bound(client):
    ha, a = make_user(client)
    hb, b = make_user(client)
    item = add_item(client, ha)
    url = item["image_url"]
    assert client.get(url).status_code == 200
    assert client.get(url[:-3] + "abc").status_code == 404                      # tampered
    assert client.get(url.split("?")[0] + "?t=garbage").status_code == 404
    iid = url.split("/files/")[1].split("?")[0]
    forged = security.sign_image(b["id"], iid)                                   # another user's token
    assert client.get(f"/api/v1/gallery/files/{iid}?t={forged}").status_code == 404
    settings.signed_url_seconds = -5
    expired = security.sign_image(a["id"], iid)
    settings.signed_url_seconds = 300
    assert client.get(f"/api/v1/gallery/files/{iid}?t={expired}").status_code == 404
    assert client.get(f"/api/v1/gallery/files/{iid}").status_code == 422        # no token




def test_makeup_no_face_fails_honestly(client):
    h, _ = make_user(client)
    sel = '{"lips": {"shade": "#B3202F", "intensity": 0.8, "type": "lipstick"}}'
    r = client.post("/api/v1/makeup/preview", headers=h, files={"file": ("a.jpg", jpg((120, 120, 120)), "image/jpeg")}, data={"selections": sel})
    assert r.status_code == 422 and "No face" in r.json()["detail"]
    r = client.post("/api/v1/makeup/jobs", headers=h, files={"file": ("a.jpg", jpg((120, 120, 120)), "image/jpeg")}, data={"selections": sel})
    assert r.status_code == 202
    j = client.get(f"/api/v1/jobs/{r.json()['id']}", headers=h).json()
    assert j["status"] == "failed" and "No face" in j["error"] and j["result_url"] is None
    assert client.post("/api/v1/makeup/jobs", headers=h, files={"file": ("a.jpg", jpg(), "image/jpeg")}, data={"selections": "{}"}).status_code == 422
    assert client.post("/api/v1/makeup/jobs", headers=h, files={"file": ("a.jpg", jpg(), "image/jpeg")}, data={"selections": '{"hair": {}}'}).status_code == 422


def test_vton_default_engine_fails_honestly_without_a_person(client):
    h, _ = make_user(client)
    st = client.get("/api/v1/vton/status", headers=h).json()
    assert st["engine"] == "lite" and st["available"] is True
    f = {"person": ("p.jpg", jpg((120, 120, 120)), "image/jpeg"), "garment": ("g.jpg", jpg(), "image/jpeg")}
    r = client.post("/api/v1/vton/jobs", headers=h, files=f, data={"category": "upper"})
    j = client.get(f"/api/v1/jobs/{r.json()['id']}", headers=h).json()
    assert j["status"] == "failed" and "No person" in j["error"] and j["result_url"] is None
    assert client.post("/api/v1/vton/jobs", headers=h, files=f, data={"category": "lower"}).status_code == 422




def test_consent_and_account_deletion(client):
    h, u = make_user(client)
    assert client.put("/api/v1/users/me/consent", headers=h, json={"enabled": True}).json()["training_consent"] is True
    assert client.put("/api/v1/users/me/consent", headers=h, json={"enabled": False}).json()["training_consent"] is False
    add_item(client, h)
    with SessionLocal() as db:
        keys = [i.key for i in db.query(Image).filter(Image.user_id == u["id"])]
    import os
    assert keys and all(os.path.exists(os.path.join(settings.storage_dir, k)) for k in keys)
    assert client.post("/api/v1/users/me/delete", headers=h, json={"password": "wrong-password-x"}).status_code == 403
    assert client.post("/api/v1/users/me/delete", headers=h, json={"password": "correct-horse-battery"}).status_code == 204
    assert not any(os.path.exists(os.path.join(settings.storage_dir, k)) for k in keys)
    with SessionLocal() as db:
        assert db.query(Image).filter(Image.user_id == u["id"]).count() == 0
    assert client.get("/api/v1/users/me", headers=h).status_code == 401


def test_analytics_aggregate(client):
    ha, _ = make_user(client, admin=True)
    client.post("/api/v1/analytics/track", json={"path": "/", "session_id": "session-123456"})
    t = client.get("/api/v1/admin/overview", headers=ha).json()["traffic"]["daily"]
    assert t["visitors"] >= 1 and t["page_views"] >= 1
