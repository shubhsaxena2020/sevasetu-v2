import os

from sqlalchemy import MetaData, create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker

EMBED_DIM = 384  # ONNX small embedding model (bge-small / e5-small class)

# Stable constraint names so Alembic diffs stay clean.
NAMING = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING)


def database_url() -> str:
    url = os.environ.get("DATABASE_URL")
    if not url:
        raise RuntimeError("DATABASE_URL is not set (postgresql+psycopg://sevasetu:<pw>@127.0.0.1:5432/sevasetu)")
    return url


def make_session(url: str | None = None):
    engine = create_engine(url or database_url(), pool_pre_ping=True)
    return engine, sessionmaker(engine, expire_on_commit=False)
