"""Garment extraction service: photo of a dressed person -> the garment laid flat (Any2anyTryon).
Runs on the GPU machine in the Any2anyTryon conda env (separate from IDM-VTON). UNTESTED on a GPU.
  pip install fastapi uvicorn python-multipart
  ANY2ANY_DIR=/path/Any2anyTryon VTON_SERVICE_TOKEN=... PYTHONPATH=/path/glamvision/backend \
  uvicorn ai.vton.service.extractor:app --port 9001"""
import hmac, io, os, sys, tempfile, threading
from fastapi import FastAPI, File, Header, HTTPException, UploadFile
from fastapi.responses import Response
from PIL import Image

sys.path.insert(0, os.environ["ANY2ANY_DIR"])
from infer import generate_image, load_models  # noqa: E402  (official repository code)

PROMPT = "<MODEL> a person with fashion garment. <TARGET> the same garment laid flat."
TOKEN = os.environ.get("VTON_SERVICE_TOKEN", "")
pipe = load_models("black-forest-labs/FLUX.1-dev", lora_name="dev_lora_any2any_alltasks.safetensors",
                   group_offloading=os.getenv("OFFLOAD") == "1")
lock = threading.Lock()
app = FastAPI(title="GlamVision garment extractor")

@app.post("/extract")
def extract(person: UploadFile = File(...), authorization: str | None = Header(None)):
    if TOKEN and not hmac.compare_digest(authorization or "", f"Bearer {TOKEN}"):
        raise HTTPException(401, "Bad token")
    with tempfile.TemporaryDirectory() as d, lock:
        path = os.path.join(d, "in.png")
        Image.open(io.BytesIO(person.file.read())).convert("RGB").save(path)
        out = generate_image(pipe, path, None, prompt=PROMPT, height=512, width=384, seed=42)
    buf = io.BytesIO()
    out.crop((0, 0, min(384, out.width), out.height)).convert("RGB").save(buf, "JPEG", quality=95)
    return Response(buf.getvalue(), media_type="image/jpeg")
