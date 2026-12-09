import os

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, DeclarativeBase

from app.config import PROJECT_ROOT, settings


def resolve_database_url(url: str) -> str:
    """Return *url* with a relative SQLite file path made absolute.

    ``sqlite:///./barbar_smart.db`` becomes ``sqlite:///D:/progect/barbar_smart.db``.
    Non-SQLite URLs, in-memory databases and absolute paths are returned unchanged.
    """
    prefix = "sqlite:///"
    if not url.startswith(prefix):
        return url
    path = url[len(prefix):]
    if path == ":memory:" or os.path.isabs(path):
        return url
    absolute = os.path.abspath(os.path.join(PROJECT_ROOT, path))
    return prefix + absolute.replace(os.sep, "/")


DATABASE_URL = resolve_database_url(settings.DATABASE_URL)

engine = create_engine(
    DATABASE_URL,
    connect_args={"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {},
    echo=False,
)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

class Base(DeclarativeBase):
    pass

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
