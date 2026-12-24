from datetime import timedelta

from irl_api import clock
from irl_api.auth import google, sms

from .conftest import NOW


class Inbox:
    def __init__(self):
        self.sent = []

    def send(self, phone, message):
        self.sent.append((phone, message))

    @property
    def last_code(self):
        return self.sent[-1][1][:6]


def test_otp_sign_in(client):
    inbox = Inbox()
    sms.set_sender(inbox)
    r = client.post("/v1/auth/otp/request", json={"phone": "+91 98765 43210"})
    assert r.status_code == 202 and r.json() == {"expires_in": 300}
    assert inbox.sent[0][0] == "+919876543210"
    r = client.post("/v1/auth/otp/verify", json={"phone": "+919876543210", "code": inbox.last_code})
    assert r.status_code == 200
    body = r.json()
    assert body["user"]["id"].startswith("usr_") and body["user"]["scout_points"] == 0
    me = client.get("/v1/me", headers={"Authorization": f"Bearer {body['token']}"})
    assert me.json() == body["user"]
    # the code is single use, and signing in again finds the same user
    assert (
        client.post("/v1/auth/otp/verify", json={"phone": "+919876543210", "code": inbox.last_code}).json()["error"]
        == "code_expired"
    )
    client.post("/v1/auth/otp/request", json={"phone": "+919876543210"})
    again = client.post("/v1/auth/otp/verify", json={"phone": "+919876543210", "code": inbox.last_code}).json()
    assert again["user"]["id"] == body["user"]["id"]


def test_codes_stored_hashed(client, db):
    from sqlalchemy import text

    inbox = Inbox()
    sms.set_sender(inbox)
    client.post("/v1/auth/otp/request", json={"phone": "+919876543210"})
    stored = db.execute(text("SELECT code_hash FROM otp_codes")).scalar()
    assert inbox.last_code not in stored and len(stored) == 64


def test_bad_phone(client):
    for phone in ("98765", "+14155550100", "+91123456789"):
        r = client.post("/v1/auth/otp/request", json={"phone": phone})
        assert r.status_code == 400 and r.json()["error"] == "invalid_phone"


def test_three_sends_per_ten_minutes(client):
    sms.set_sender(Inbox())
    for _ in range(3):
        assert client.post("/v1/auth/otp/request", json={"phone": "+919876543210"}).status_code == 202
    r = client.post("/v1/auth/otp/request", json={"phone": "+919876543210"})
    assert r.status_code == 429
    clock.freeze(NOW + timedelta(minutes=11))
    assert client.post("/v1/auth/otp/request", json={"phone": "+919876543210"}).status_code == 202


def test_code_expires_after_five_minutes(client):
    inbox = Inbox()
    sms.set_sender(inbox)
    client.post("/v1/auth/otp/request", json={"phone": "+919876543210"})
    clock.freeze(NOW + timedelta(minutes=5, seconds=1))
    r = client.post("/v1/auth/otp/verify", json={"phone": "+919876543210", "code": inbox.last_code})
    assert r.status_code == 400 and r.json()["error"] == "code_expired"


def test_five_tries(client):
    inbox = Inbox()
    sms.set_sender(inbox)
    client.post("/v1/auth/otp/request", json={"phone": "+919876543210"})
    wrong = "000000" if inbox.last_code != "000000" else "111111"
    for _ in range(5):
        r = client.post("/v1/auth/otp/verify", json={"phone": "+919876543210", "code": wrong})
        assert r.json()["error"] == "invalid_code"
    r = client.post("/v1/auth/otp/verify", json={"phone": "+919876543210", "code": inbox.last_code})
    assert r.status_code == 429 and r.json()["error"] == "too_many_attempts"


def test_no_sms_provider_outside_dev(client, db):
    from sqlalchemy import text

    # ENV is "test", so the console sender is not used and nothing is sent
    r = client.post("/v1/auth/otp/request", json={"phone": "+919876543210"})
    assert r.status_code == 503 and r.json()["error"] == "sms_unavailable"
    assert db.execute(text("SELECT count(*) FROM otp_codes")).scalar() == 0


class FakeGoogle:
    def verify(self, id_token):
        return google.GoogleIdentity(sub="g-123", name="Asha") if id_token == "good-token-xyz" else None


def test_google_sign_in(client):
    google.set_verifier(FakeGoogle())
    r = client.post("/v1/auth/google", json={"id_token": "good-token-xyz"})
    assert r.status_code == 200 and r.json()["user"]["display_name"] == "Asha"
    again = client.post("/v1/auth/google", json={"id_token": "good-token-xyz"}).json()
    assert again["user"]["id"] == r.json()["user"]["id"]
    bad = client.post("/v1/auth/google", json={"id_token": "forged-token-xyz"})
    assert bad.status_code == 401 and bad.json()["error"] == "invalid_google_token"


def test_real_google_verifier_refuses_without_client_ids():
    assert google.RealGoogleVerifier().verify("x" * 20) is None
