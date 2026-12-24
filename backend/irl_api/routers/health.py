"""GET /v1/health: liveness for deploys and tests."""

from fastapi import APIRouter, Response
from sqlalchemy import text

from .. import cache
from ..db import get_engine
from ..schemas import Health

router = APIRouter(tags=["health"])


@router.get("/v1/health", response_model=Health, responses={503: {"model": Health}})
def health(response: Response):
    try:
        with get_engine().connect() as conn:
            conn.execute(text("SELECT 1"))
        db = "ok"
    except Exception:
        db = "down"
    c = cache.client()
    if c is None:
        redis_state = "off"
    else:
        try:
            c.ping()
            redis_state = "ok"
        except Exception:
            redis_state = "down"
    if db != "ok":
        response.status_code = 503
    return Health(status="ok" if db == "ok" else "down", database=db, redis=redis_state)
