from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")
    env: str = "development"
    secret_key: str = "dev-only-change-me-dev-only-change-me"
    database_url: str = "sqlite:///./data/app.db"
    storage_dir: str = "./data/private_storage"
    encryption_keys: str = ""  # comma-separated Fernet keys; first one encrypts, all can decrypt (key rotation)
    max_pixels: int = 40_000_000
    frontend_url: str = "http://localhost:3000"
    access_token_minutes: int = 60
    signed_url_seconds: int = 300
    max_upload_mb: int = 10
    max_image_side: int = 2048
    jobs_per_hour: int = 30
    register_limit: int = 10  # per IP per hour
    vton_engine: str = "auto"  # auto | lite | idm
    vton_service_url: str = ""  # GPU inference service running IDM-VTON (see docs)
    vton_service_token: str = ""
    makeup_model_version: str = "mediapipe-facemesh-0.10.21+opencv-lab-blend-v1"


settings = Settings()
if settings.env == "production":
    if settings.secret_key.startswith("dev-only") or len(settings.secret_key) < 32:
        raise RuntimeError("Set a strong SECRET_KEY (32+ chars) for production")
    if not settings.encryption_keys:
        raise RuntimeError("Set ENCRYPTION_KEYS (generate with: python -m app.cli gen-keys) for production")
