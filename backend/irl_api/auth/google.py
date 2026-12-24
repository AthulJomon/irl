"""Google sign-in: verify the ID token the app gets from Google against Google's public keys."""

from dataclasses import dataclass
from typing import Protocol

from ..config import get_settings


@dataclass
class GoogleIdentity:
    sub: str
    name: str | None


class GoogleVerifier(Protocol):
    def verify(self, id_token: str) -> GoogleIdentity | None: ...


class RealGoogleVerifier:
    def verify(self, id_token: str) -> GoogleIdentity | None:
        from google.auth.transport import requests as g_requests
        from google.oauth2 import id_token as g_id_token

        audiences = get_settings().google_client_id_list
        if not audiences:
            return None
        try:
            claims = g_id_token.verify_oauth2_token(id_token, g_requests.Request(), audience=audiences)
        except ValueError:
            return None
        if claims.get("iss") not in ("accounts.google.com", "https://accounts.google.com"):
            return None
        return GoogleIdentity(sub=claims["sub"], name=claims.get("given_name") or claims.get("name"))


_override: GoogleVerifier | None = None


def set_verifier(v: GoogleVerifier | None) -> None:
    global _override
    _override = v


def get_verifier() -> GoogleVerifier:
    return _override or RealGoogleVerifier()
