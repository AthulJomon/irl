"""Database access: SQLAlchemy Core over psycopg 3, one transaction per request."""

from collections.abc import Iterator
from functools import lru_cache

from sqlalchemy import Connection, Engine, create_engine

from . import cache
from .config import get_settings


@lru_cache
def get_engine() -> Engine:
    return create_engine(get_settings().database_url, pool_pre_ping=True, pool_size=10, max_overflow=10)


def get_db() -> Iterator[Connection]:
    """FastAPI dependency: a connection whose work is committed when the request succeeds."""
    with get_engine().connect() as conn:
        try:
            yield conn
        except BaseException:
            conn.rollback()
            cache.forget_changes(conn)
            raise
        else:
            conn.commit()
            cache.after_commit(conn)
