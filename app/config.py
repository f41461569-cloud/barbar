import os
from pydantic_settings import BaseSettings

# Project root (the folder that holds app/). Relative defaults are resolved
# against it, so the paths do not change with the folder the server is
# started from.
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def absolute_path(path: str) -> str:
    """Return *path* as an absolute path, relative to the project root."""
    if os.path.isabs(path):
        return os.path.abspath(path)
    return os.path.abspath(os.path.join(PROJECT_ROOT, path))


class Settings(BaseSettings):
    DATABASE_URL: str = os.getenv(
        "DATABASE_URL", "sqlite:///./barbar_smart.db"
    )
    SECRET_KEY: str = os.getenv("SECRET_KEY", "dev-secret-key-change-me")
    ALGORITHM: str = "HS256"
    UPLOAD_DIR: str = absolute_path(os.getenv("UPLOAD_DIR", "./uploads"))
    # Deployment-level code for admin registration/login (ADR 007). Empty means
    # admin endpoints are disabled; there is deliberately no default secret.
    ADMIN_CODE: str = os.getenv("ADMIN_CODE", "ADMIN123")
    # Public, non-sensitive release label shown in the admin footer (ADR 011).
    APP_VERSION: str = os.getenv("APP_VERSION", "0.1.0")

settings = Settings()
