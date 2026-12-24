"""B3: phone OTP and Google sign-in.

Codes are 6 digits, stored only as an HMAC, expire after 5 minutes, allow 5 tries, and a phone
can ask for 3 codes per 10 minutes. All limits come from config.
"""

import hashlib
import hmac
import logging
import re
import secrets
from datetime import timedelta

from fastapi import APIRouter, Depends
from sqlalchemy import Connection, text

from .. import clock, ids
from ..config import get_settings
from ..db import get_db
from ..errors import ApiError, bad_input, rate_limited
from ..schemas import ErrorOut, GoogleIn, OtpRequestIn, OtpRequestOut, OtpVerifyIn, TokenOut, UserOut
from . import google, sms, tokens

log = logging.getLogger(__name__)
router = APIRouter(prefix="/v1/auth", tags=["auth"])

PHONE_RE = re.compile(r"^\+91[6-9]\d{9}$")
ERRORS = {400: {"model": ErrorOut}, 401: {"model": ErrorOut}, 429: {"model": ErrorOut}, 503: {"model": ErrorOut}}


def _normalise_phone(phone: str) -> str:
    p = re.sub(r"[\s-]", "", phone)
    if not PHONE_RE.match(p):
        raise bad_input("Enter an Indian mobile number as +91 followed by 10 digits.", "invalid_phone")
    return p


def _hash(phone: str, code: str) -> str:
    key = get_settings().otp_pepper.encode()
    return hmac.new(key, f"{phone}:{code}".encode(), hashlib.sha256).hexdigest()


def _token_out(conn: Connection, user_id) -> TokenOut:
    row = conn.execute(text("SELECT id, display_name, scout_points FROM users WHERE id = :id"), {"id": user_id}).one()
    return TokenOut(
        token=tokens.issue(row.id),
        user=UserOut(id=ids.encode("user", row.id), display_name=row.display_name, scout_points=row.scout_points),
    )


@router.post("/otp/request", status_code=202, response_model=OtpRequestOut, responses=ERRORS)
def otp_request(body: OtpRequestIn, conn: Connection = Depends(get_db)):
    s = get_settings()
    phone = _normalise_phone(body.phone)
    now = clock.now()
    sent = conn.execute(
        text("SELECT count(*) FROM otp_codes WHERE phone = :p AND created_at > :since"),
        {"p": phone, "since": now - timedelta(seconds=s.otp_send_window_seconds)},
    ).scalar_one()
    if sent >= s.otp_max_sends:
        raise rate_limited("Too many codes asked for. Try again in a few minutes.")
    code = f"{secrets.randbelow(1_000_000):06d}"
    conn.execute(
        text("INSERT INTO otp_codes (phone, code_hash, expires_at, created_at) VALUES (:p, :h, :e, :c)"),
        {"p": phone, "h": _hash(phone, code), "e": now + timedelta(seconds=s.otp_ttl_seconds), "c": now},
    )
    try:
        sms.get_sender().send(phone, f"{code} is your irl. sign-in code. It expires in 5 minutes.")
    except Exception as e:
        log.error("sending a sign-in code failed: %s", e)
        raise ApiError(503, "sms_unavailable", "We couldn't send a code just now. Try again soon.") from e
    return OtpRequestOut(expires_in=s.otp_ttl_seconds)


@router.post("/otp/verify", response_model=TokenOut, responses=ERRORS)
def otp_verify(body: OtpVerifyIn, conn: Connection = Depends(get_db)):
    s = get_settings()
    phone = _normalise_phone(body.phone)
    now = clock.now()
    row = conn.execute(
        text(
            "SELECT id, code_hash, attempts FROM otp_codes WHERE phone = :p AND expires_at > :now "
            "ORDER BY created_at DESC, id DESC LIMIT 1 FOR UPDATE"
        ),
        {"p": phone, "now": now},
    ).first()
    if row is None:
        raise bad_input("That code has expired. Ask for a new one.", "code_expired")
    if row.attempts >= s.otp_max_attempts:
        raise rate_limited("Too many wrong tries. Ask for a new code.", "too_many_attempts")
    if not hmac.compare_digest(row.code_hash, _hash(phone, body.code.strip())):
        conn.execute(text("UPDATE otp_codes SET attempts = attempts + 1 WHERE id = :id"), {"id": row.id})
        # commit the failed try even though we raise
        conn.commit()
        raise bad_input("That code is not right.", "invalid_code")
    conn.execute(text("DELETE FROM otp_codes WHERE phone = :p"), {"p": phone})
    user_id = conn.execute(text("SELECT id FROM users WHERE phone = :p"), {"p": phone}).scalar()
    if user_id is None:
        user_id = ids.new_uuid()
        conn.execute(text("INSERT INTO users (id, phone) VALUES (:id, :p)"), {"id": user_id, "p": phone})
    return _token_out(conn, user_id)


@router.post("/google", response_model=TokenOut, responses=ERRORS)
def google_sign_in(body: GoogleIn, conn: Connection = Depends(get_db)):
    identity = google.get_verifier().verify(body.id_token)
    if identity is None:
        raise ApiError(401, "invalid_google_token", "Google sign-in could not be checked. Try again.")
    user_id = conn.execute(text("SELECT id FROM users WHERE google_sub = :s"), {"s": identity.sub}).scalar()
    if user_id is None:
        user_id = ids.new_uuid()
        conn.execute(
            text("INSERT INTO users (id, google_sub, display_name) VALUES (:id, :s, :n)"),
            {"id": user_id, "s": identity.sub, "n": identity.name},
        )
    return _token_out(conn, user_id)
