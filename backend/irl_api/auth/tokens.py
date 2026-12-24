"""Sign-in tokens: HS256 JWTs carrying the user's id. Signed-in calls send Authorization: Bearer <token>."""

import uuid
from dataclasses import dataclass
from datetime import timedelta

import jwt
from fastapi import Depends, Header
from sqlalchemy import Connection, text

from .. import clock
from ..config import get_settings
from ..db import get_db
from ..errors import ApiError, not_signed_in


@dataclass
class CurrentUser:
    id: uuid.UUID
    display_name: str | None
    scout_points: int


def issue(user_id: uuid.UUID) -> str:
    s = get_settings()
    now = clock.now()
    payload = {
        "sub": str(user_id),
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(days=s.jwt_ttl_days)).timestamp()),
    }
    return jwt.encode(payload, s.jwt_secret, algorithm="HS256")


def _decode(token: str) -> uuid.UUID:
    try:
        payload = jwt.decode(token, get_settings().jwt_secret, algorithms=["HS256"])
        return uuid.UUID(payload["sub"])
    except (jwt.PyJWTError, KeyError, ValueError) as e:
        raise ApiError(401, "invalid_token", "Your sign-in has expired. Sign in again.") from e


def _load(conn: Connection, user_id: uuid.UUID) -> CurrentUser | None:
    row = conn.execute(text("SELECT id, display_name, scout_points FROM users WHERE id = :id"), {"id": user_id}).first()
    return CurrentUser(row.id, row.display_name, row.scout_points) if row else None


def optional_user(
    authorization: str | None = Header(default=None, include_in_schema=False),
    conn: Connection = Depends(get_db),
) -> CurrentUser | None:
    if not authorization:
        return None
    scheme, _, token = authorization.partition(" ")
    if scheme.lower() != "bearer" or not token:
        raise ApiError(401, "invalid_token", "Send Authorization: Bearer <token>.")
    user = _load(conn, _decode(token))
    if user is None:
        raise ApiError(401, "invalid_token", "Your sign-in has expired. Sign in again.")
    return user


def required_user(user: CurrentUser | None = Depends(optional_user)) -> CurrentUser:
    if user is None:
        raise not_signed_in()
    return user
