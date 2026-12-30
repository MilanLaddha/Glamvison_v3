# Third-party services, APIs, models and licenses (answer to "did you use any free API?")

## Short answer
**No external API is used.** The app has no API keys for any third-party service, no calls to cloud AI (no OpenAI/Google/etc.), no analytics, no CDN, no web fonts (system fonts only), no payment, email or maps service. A code search confirms the backend's only outbound HTTP call is to **your own** optional GPU try-on service. So there are no free-tier limits, rate limits, or API terms of service to worry about.
All AI that runs by default (face landmarks, body pose, garment cut-out, makeup blending) runs **on your own server's CPU**, using libraries whose models are bundled inside the pip packages.

## What can actually cause problems
1. **IDM-VTON (optional GPU try-on) is licensed CC BY-NC-SA 4.0: non-commercial.** Fine for a college project, research, or a free demo. You may not use it in a paid/commercial product without the authors' permission or a different model. The built-in "lite" try-on engine is my own code and has no such restriction.
2. **Face photos are personal data.** If real people upload photos you must have a privacy policy, consent, retention/deletion, and follow the laws that apply to you (for example India's DPDP Act 2023, or GDPR if you have EU users). The app provides deletion, encryption, consent flag and no third-party sharing, but the legal duties are yours. I am not a lawyer.
3. **Hosting costs and GPU rental** are the real ongoing costs (see README section 9).
4. **Hugging Face downloads (GPU machine only):** the IDM-VTON weights are fetched from Hugging Face by the official demo, subject to that repo's terms.

## Components
| Component | Used for | License | Commercial use OK? |
|---|---|---|---|
| MediaPipe 0.10.21 (face mesh + pose, models bundled) | face landmarks, body pose | Apache-2.0 | Yes |
| OpenCV (headless) | image processing, GrabCut | Apache-2.0 (wheels also bundle FFmpeg under LGPL) | Yes |
| NumPy, Pillow | arrays, image decode | BSD / MIT-CMU | Yes |
| FastAPI, Starlette, Uvicorn, Pydantic, SQLAlchemy, HTTPX | backend | MIT / BSD | Yes |
| argon2-cffi, PyJWT, cryptography | passwords, tokens, encryption | MIT / MIT / Apache-2.0 or BSD | Yes |
| psycopg2-binary | PostgreSQL driver | LGPL | Yes (used unmodified as a library) |
| protobuf 4.25.9 | MediaPipe dependency | BSD-3 | Yes (one open security advisory, see DATA_AND_SECURITY.md) |
| Next.js 16, React 19, Tailwind | frontend | MIT | Yes |
| sharp-libvips (Next's optional image optimizer, not used by this app) | n/a | LGPL-3.0 | Yes for hosted use; check if you redistribute |
| caniuse-lite (build-time browser data) | n/a | CC-BY-4.0 | Yes with attribution |
| PostgreSQL, Caddy, Docker images | database, HTTPS proxy | PostgreSQL License / Apache-2.0 | Yes |
| IDM-VTON code + weights (optional) | GPU try-on | **CC BY-NC-SA 4.0** | **No (non-commercial)** |
Testing-only tools (not part of your app): pytest, bandit, pip-audit, detect-secrets, schemathesis, **sqlmap (GPL-2.0)**, puppeteer + @sparticuz/chromium.
Nothing third-party is bundled in the repository: no fonts, images, datasets or model files. The test suite uses NASA's public-domain astronaut portrait through the `scikit-image` package; it is not shipped.
Your own project has no license yet (`"license": "UNLICENSED"` in frontend/package.json). Choose one if you publish it.
