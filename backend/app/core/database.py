import os
from collections.abc import Generator

from sqlalchemy import create_engine
from sqlalchemy.engine import URL, make_url
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker
from sqlalchemy.pool import NullPool

from app.core.config import settings


def normalize_psycopg_url(raw_url: str) -> URL:
    """Normalize standard postgres:// or postgresql:// URLs to use psycopg3."""
    parsed = make_url(raw_url)
    if parsed.drivername in ("postgres", "postgresql"):
        parsed = parsed.set(drivername="postgresql+psycopg")
    return parsed


if settings.DATABASE_URL:
    DATABASE_URL = normalize_psycopg_url(settings.DATABASE_URL)
else:
    DATABASE_URL = URL.create(
        drivername="postgresql+psycopg",
        username=settings.DB_USER,
        password=settings.DB_PASSWORD.get_secret_value(),
        host=settings.DB_HOST,
        port=settings.DB_PORT,
        database=settings.DB_NAME,
    )

_IS_VERCEL = os.getenv("VERCEL") == "1"
_connect_args: dict[str, object] = {"connect_timeout": 10 if _IS_VERCEL else 3}
if (
    DATABASE_URL.host
    and DATABASE_URL.host not in ("localhost", "127.0.0.1", "::1")
    and "sslmode" not in DATABASE_URL.query
):
    _connect_args["sslmode"] = "require"

if _IS_VERCEL:
    engine = create_engine(
        DATABASE_URL,
        poolclass=NullPool,
        pool_pre_ping=True,
        connect_args=_connect_args,
    )
else:
    engine = create_engine(
        DATABASE_URL,
        pool_size=5,
        max_overflow=0,
        pool_pre_ping=True,
        connect_args=_connect_args,
    )

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


class Base(DeclarativeBase):
    pass


def get_db() -> Generator[Session]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
