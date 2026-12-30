"""VTON engine selection. `auto` = IDM-VTON GPU service when VTON_SERVICE_URL is set, otherwise the built-in CPU
'lite' engine. Results are always labelled with the engine that produced them. Nothing is ever simulated."""
import os
import httpx
from app.config import settings
from .errors import VTONError, VTONUnavailable  # noqa: F401  (re-exported)


class VTONAdapter:
    name = "idm-vton"

    def engine(self) -> str:
        e = settings.vton_engine
        if e == "auto":
            return "idm" if settings.vton_service_url else "lite"
        return e

    def _hdr(self):
        return {"Authorization": f"Bearer {settings.vton_service_token}"} if settings.vton_service_token else {}

    def available(self) -> tuple[bool, str]:
        if self.engine() == "lite":
            return True, "Built-in quick preview engine (CPU, 2D fitting). Connect the IDM-VTON GPU service for photorealistic results."
        if not settings.vton_service_url:
            return False, "VTON_SERVICE_URL is not set. IDM-VTON requires a CUDA GPU; start the GPU service and set VTON_SERVICE_URL."
        try:
            r = httpx.get(settings.vton_service_url.rstrip("/") + "/health", headers=self._hdr(), timeout=5)
            return (r.status_code == 200, "ok" if r.status_code == 200 else f"GPU service returned {r.status_code} (is the IDM-VTON demo still loading?)")
        except httpx.HTTPError as e:
            return False, f"GPU service unreachable: {e.__class__.__name__}"

    def extractor_url(self) -> str:
        return os.getenv("GARMENT_EXTRACT_URL", "").rstrip("/")

    def extract(self, photo: bytes) -> bytes:
        """Turn a photo of someone wearing a garment into a flat garment image."""
        if not self.extractor_url():
            raise VTONUnavailable("GARMENT_EXTRACT_URL is not set")
        try:
            r = httpx.post(self.extractor_url() + "/extract", headers=self._hdr(), timeout=600,
                           files={"person": ("w.jpg", photo, "image/jpeg")})
        except httpx.HTTPError as e:
            raise VTONUnavailable(f"Garment extractor unreachable: {e.__class__.__name__}")
        if r.status_code != 200:
            raise VTONUnavailable(f"Garment extractor error {r.status_code}")
        return r.content

    def run(self, person: bytes, garment: bytes, category: str, description: str = "a garment") -> tuple[bytes, str]:
        if self.engine() == "lite":
            from . import lite
            return lite.run(person, garment)
        ok, msg = self.available()
        if not ok:
            raise VTONUnavailable(msg)
        r = httpx.post(settings.vton_service_url.rstrip("/") + "/tryon", headers=self._hdr(), timeout=600,
                       files={"person": ("p.jpg", person, "image/jpeg"), "garment": ("g.jpg", garment, "image/jpeg")},
                       data={"category": category, "description": description})
        if r.status_code != 200:
            raise VTONUnavailable(f"GPU service error {r.status_code}: {r.text[:200]}")
        return r.content, r.headers.get("X-Model-Version", "idm-vton")


adapter = VTONAdapter()
