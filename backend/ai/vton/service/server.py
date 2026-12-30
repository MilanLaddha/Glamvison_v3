"""GPU-side service. Runs on the GPU machine next to the OFFICIAL IDM-VTON demo (gradio_demo/app.py, unmodified).
It exposes the contract in docs/VTON_SERVICE.md and forwards each request to the demo's `tryon` endpoint.
    IDM_GRADIO_URL=http://127.0.0.1:7860 VTON_SERVICE_TOKEN=... uvicorn ai.vton.service.server:app --port 9000
"""
import asyncio, hmac, io, os, tempfile
from fastapi import FastAPI, File, Form, Header, HTTPException, UploadFile
from fastapi.responses import Response
from gradio_client import Client, handle_file
from PIL import Image

GRADIO_URL = os.environ.get("IDM_GRADIO_URL", "http://127.0.0.1:7860")
TOKEN = os.environ.get("VTON_SERVICE_TOKEN", "")
STEPS = int(os.environ.get("VTON_STEPS", "30"))
app = FastAPI(title="GlamVision VTON service")
_client: Client | None = None
_gpu = asyncio.Semaphore(1)  # one generation at a time per GPU


def client() -> Client:
    global _client
    if _client is None:
        _client = Client(GRADIO_URL, verbose=False)
    return _client


def _auth(authorization: str | None):
    if TOKEN and not hmac.compare_digest(authorization or "", f"Bearer {TOKEN}"):
        raise HTTPException(401, "Bad token")


def predict(person_path: str, garment_path: str, description: str, seed: int) -> str:
    """Positional args mirror the official demo's start_tryon(dict, garm_img, garment_des, is_checked,
    is_checked_crop, denoise_steps, seed): auto-mask on, auto-crop off. Returns (result_path, masked_path)."""
    out = client().predict({"background": handle_file(person_path), "layers": [], "composite": None},
                           handle_file(garment_path), description, True, False, STEPS, seed, api_name="/tryon")
    return out[0]


@app.get("/health")
def health(authorization: str | None = Header(None)):
    _auth(authorization)
    try:
        client()
    except Exception as e:  # demo not up / still loading weights
        raise HTTPException(503, f"IDM-VTON demo not reachable at {GRADIO_URL}: {e.__class__.__name__}")
    return {"status": "ok"}


@app.post("/tryon")
async def tryon(person: UploadFile = File(...), garment: UploadFile = File(...), category: str = Form("upper"),
                description: str = Form("a garment"), seed: int = Form(42), authorization: str | None = Header(None)):
    _auth(authorization)
    if category != "upper":
        raise HTTPException(422, "The official IDM-VTON demo pipeline supports upper-body garments only.")
    with tempfile.TemporaryDirectory() as d:
        paths = []
        for name, f in (("person", person), ("garment", garment)):
            p = os.path.join(d, name + ".jpg")
            Image.open(io.BytesIO(await f.read())).convert("RGB").save(p, "JPEG", quality=95)
            paths.append(p)
        async with _gpu:
            try:
                res = await asyncio.to_thread(predict, paths[0], paths[1], description[:120], seed)
            except Exception as e:
                raise HTTPException(502, f"Try-on failed: {e.__class__.__name__}: {str(e)[:150]}")
        buf = io.BytesIO()
        Image.open(res).convert("RGB").save(buf, "JPEG", quality=95)
    return Response(buf.getvalue(), media_type="image/jpeg", headers={"X-Model-Version": "yisol/IDM-VTON (official gradio demo)"})
