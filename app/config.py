import os

# Vercel sets VERCEL, Render sets RENDER
IS_ONLINE = bool(os.environ.get("VERCEL") or os.environ.get("RENDER"))

SECRET_KEY = os.environ.get("SECRET_KEY")
if not SECRET_KEY:
    if IS_ONLINE:
        raise RuntimeError("SECRET_KEY must be set online.")
    SECRET_KEY = "dev-only-change-me"

db_url = os.environ.get("DATABASE_URL", "sqlite:///attendx.db")
# Some providers give "postgres://", but SQLAlchemy needs "postgresql://"
if db_url.startswith("postgres://"):
    db_url = "postgresql://" + db_url[len("postgres://"):]
# Force the psycopg2 driver (newer SQLAlchemy picks a different one by default)
if db_url.startswith("postgresql://"):
    db_url = "postgresql+psycopg2://" + db_url[len("postgresql://"):]


class Config:
    SECRET_KEY = SECRET_KEY
    SQLALCHEMY_DATABASE_URI = db_url
    # Serverless connections get dropped often, so test each one before use
    SQLALCHEMY_ENGINE_OPTIONS = {"pool_pre_ping": True, "pool_recycle": 300}
    SESSION_COOKIE_SECURE = IS_ONLINE   # cookies only over HTTPS when online
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"