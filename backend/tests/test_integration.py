"""End-to-end flows through the real HTTP API with real pipelines (MediaPipe face/pose, OpenCV) and a real portrait."""
import io
from PIL import Image
from conftest import make_user, add_item, tee_jpg, astronaut_jpg


def _wait(client, h, job):
    j = job
    for _ in range(60):
        j = client.get(f"/api/v1/jobs/{job['id']}", headers=h).json()
        if j["status"] in ("done", "failed"):
            return j
    raise AssertionError("job never finished")




def test_vton_lite_rejects_bad_inputs_with_clear_messages(client):
    h, _ = make_user(client)
    face = astronaut_jpg()
    busy = Image.effect_noise((400, 400), 80).convert("RGB"); b = io.BytesIO(); busy.save(b, "JPEG")
    r = client.post("/api/v1/vton/jobs", headers=h, files={"person": ("p.jpg", face, "image/jpeg"), "garment": ("g.jpg", b.getvalue(), "image/jpeg")}, data={"category": "upper"}).json()
    j = _wait(client, h, r)
    assert j["status"] == "failed" and "background" in j["error"].lower()
