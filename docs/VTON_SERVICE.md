# Making virtual try-on work (IDM-VTON)

## Read first: license
The official repo states its code **and checkpoints are CC BY-NC-SA 4.0** (non-commercial, share-alike).
You may use it for research, learning and a personal/demo project. You may NOT build a paid or commercial product on it
without separate permission from the authors, or switching to a commercially licensed model. Decide this before launch.

## Architecture
```
Browser -> Next.js -> FastAPI backend --(HTTPS + bearer token)--> GPU service (this repo: backend/ai/vton/service)
                                                                      |  gradio_client, localhost only
                                                                      v
                                                    OFFICIAL IDM-VTON demo (gradio_demo/app.py, unmodified)
```
The official demo is used as-is, so nothing about the model is re-implemented here. The service only forwards
requests to the demo's `tryon` endpoint and adds auth + one-job-at-a-time queueing.

## Scope of the public demo pipeline
It is built for **upper-body garments** (shirts, tops, jackets). Lower-body and dresses exist in the repo only via the
DressCode dataset inference scripts, which need prepared data (densepose, captions), so the app rejects them for now.

## Setup on the GPU machine (needs an NVIDIA GPU; Linux recommended)
Steps 1-3 follow the official README (https://github.com/yisol/IDM-VTON); check it for changes.
1. `git clone https://github.com/yisol/IDM-VTON.git && cd IDM-VTON`
2. `conda env create -f environment.yaml && conda activate idm`
3. Download the human-parsing checkpoints from the Hugging Face space `yisol/IDM-VTON` (folder `ckpt`) and place them as:
   `ckpt/densepose/model_final_162be9.pkl`, `ckpt/humanparsing/parsing_atr.onnx`, `ckpt/humanparsing/parsing_lip.onnx`,
   `ckpt/openpose/ckpts/body_pose_model.pth`.
4. `python gradio_demo/app.py`. On first run it downloads the main weights from Hugging Face (`yisol/IDM-VTON`), which is
   several GB, so wait for it to say it is running (default http://127.0.0.1:7860). Keep it bound to localhost.
5. In another terminal on the same machine, copy `backend/ai/vton/service/` over, then:
   ```bash
   pip install -r requirements.txt
   VTON_SERVICE_TOKEN='long-random-token' IDM_GRADIO_URL=http://127.0.0.1:7860 \
     uvicorn server:app --host 0.0.0.0 --port 9000
   ```
   (From the repo root use `uvicorn ai.vton.service.server:app` instead.)
6. **Test the service alone before touching the app:**
   ```bash
   curl localhost:9000/health -H "Authorization: Bearer long-random-token"
   curl -X POST localhost:9000/tryon -H "Authorization: Bearer long-random-token" \
     -F person=@me.jpg -F garment=@shirt.jpg -F category=upper -F "description=a blue shirt" -o out.jpg
   ```
   Open `out.jpg`. If this works, the app will work.
7. In `backend/.env`: `VTON_SERVICE_URL=https://your-gpu-host:9000` and `VTON_SERVICE_TOKEN=long-random-token`.
   Restart the backend. The Try-On page banner disappears and jobs complete.

## Security for the GPU box
Only the service port should be reachable (firewall to your backend's IP), over HTTPS (reverse proxy such as Caddy/nginx),
with the token. Never expose port 7860. Photos transit to this machine, so host it somewhere you trust and disclose it in your privacy policy.

## What was and was not verified (be honest with yourself)
Verified in this project: backend -> service -> a stand-in Gradio app with the same endpoint signature
(`start_tryon(dict, garm_img, garment_des, is_checked, is_checked_crop, denoise_steps, seed)`, `api_name="tryon"`),
including token auth, argument passing, result storage and error paths.
NOT verified: the real model (no GPU here). Things that may need a small fix on your machine: the demo's Gradio version
vs `gradio_client`, and the ImageEditor input format. If step 6 errors, the error text is returned by the service (HTTP 502).
GPU memory: not documented in the repo; it is an SDXL-based fp16 pipeline, so start with a 24 GB-class GPU and measure.
Also expect tens of seconds per image, and quality limits (garment details, unusual poses).
