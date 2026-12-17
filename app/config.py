import os

IS_RENDER = bool(os.environ.get("RENDER"))  # Render sets this automatically

SECRET_KEY = os.environ.get("SECRET_KEY")
if not SECRET_KEY:
    if IS_RENDER:
        raise RuntimeError("SECRET_KEY must be set on Render.")
    SECRET_KEY = "dev-only-change-me"


class Config:
    SECRET_KEY = SECRET_KEY
    SQLALCHEMY_DATABASE_URI = os.environ.get("DATABASE_URL", "sqlite:///attendx.db")
    SESSION_COOKIE_SECURE = IS_RENDER   # cookies only over HTTPS when online
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"