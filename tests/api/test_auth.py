"""Sign-in: phone codes and Google (spec B3, A2; contract section "Auth").

Codes expire in 5 minutes, allow 5 tries, and a phone can ask for 3 codes per 10 minutes.
The SMS provider (Q5) is not chosen, so a stand-in captures the text the user would get.
"""

import re
from datetime import timedelta

import pytest

from irl_api.auth import google, sms
from irl_api.auth.google import GoogleIdentity

from .conftest import NOW

PHONE = "+919876543210"


class Inbox:
    """Stands in for the SMS provider and keeps every text sent."""

    def __init__(self):
        self.sent: list[tuple[str, str]] = []

    def send(self, phone, message):
        self.sent.append((phone, message))

    def last_code(self) -> str:
        return re.search(r"\b(\d{6})\b", self.sent[-1][1]).group(1)


@pytest.fixture
def inbox():
    box = Inbox()
    sms.set_sender(box)
    return box


def request_code(api, phone=PHONE):
    return api.post("/v1/auth/otp/request", json={"phone": phone})


def verify(api, code, phone=PHONE):
    return api.post("/v1/auth/otp/verify", json={"phone": phone, "code": code})


class TestPhoneCodes:
    def test_sign_in_with_a_code(self, api, inbox):
        assert request_code(api).status_code == 202
        r = verify(api, inbox.last_code())
        assert r.status_code == 200
        body = r.json()
        assert body["token"]
        assert body["user"]["id"].startswith("usr_")
        assert body["user"]["scout_points"] == 0
        me = api.get("/v1/me", headers={"Authorization": f"Bearer {body['token']}"})
        assert me.status_code == 200
        assert me.json()["id"] == body["user"]["id"]

    def test_the_same_phone_is_the_same_person(self, api, inbox):
        request_code(api)
        first = verify(api, inbox.last_code()).json()["user"]["id"]
        request_code(api)
        assert verify(api, inbox.last_code()).json()["user"]["id"] == first

    def test_spaces_and_dashes_in_the_number_are_fine(self, api, inbox):
        assert request_code(api, "+91 98765-43210").status_code == 202
        assert verify(api, inbox.last_code()).status_code == 200

    @pytest.mark.parametrize("phone", ["9876543210", "+15551234567", "+91123", "+915876543210"])
    def test_only_indian_mobile_numbers(self, api, inbox, phone):
        r = request_code(api, phone)
        assert r.status_code == 400
        assert r.json()["error"] == "invalid_phone"

    def test_a_code_works_once(self, api, inbox):
        request_code(api)
        code = inbox.last_code()
        assert verify(api, code).status_code == 200
        assert verify(api, code).status_code == 400

    def test_codes_expire_after_five_minutes(self, api, inbox, freeze):
        request_code(api)
        freeze(NOW + timedelta(minutes=5, seconds=1))
        r = verify(api, inbox.last_code())
        assert r.status_code == 400
        assert r.json()["error"] == "code_expired"

    def test_a_code_still_works_just_before_five_minutes(self, api, inbox, freeze):
        request_code(api)
        freeze(NOW + timedelta(minutes=4, seconds=59))
        assert verify(api, inbox.last_code()).status_code == 200

    def test_five_wrong_tries_then_locked(self, api, inbox):
        request_code(api)
        right = inbox.last_code()
        wrong = "000000" if right != "000000" else "111111"
        for _ in range(5):
            r = verify(api, wrong)
            assert r.status_code == 400
            assert r.json()["error"] == "invalid_code"
        r = verify(api, right)
        assert r.status_code == 429
        assert r.json()["error"] == "too_many_attempts"

    def test_three_codes_per_ten_minutes(self, api, inbox, freeze):
        for _ in range(3):
            assert request_code(api).status_code == 202
        r = request_code(api)
        assert r.status_code == 429
        assert r.json()["error"] == "rate_limited"
        freeze(NOW + timedelta(minutes=10, seconds=1))
        assert request_code(api).status_code == 202

    def test_the_limit_is_per_phone(self, api, inbox):
        for _ in range(3):
            request_code(api)
        assert request_code(api, "+919812345678").status_code == 202

    def test_codes_are_not_stored_in_plain_text(self, api, inbox, seed):
        request_code(api)
        code = inbox.last_code()
        stored = seed.scalar("SELECT code_hash FROM otp_codes")
        assert code not in stored

    def test_no_sms_provider_is_a_clear_error(self, api):
        sms.set_sender(None)  # test environment: no provider configured
        r = request_code(api)
        assert r.status_code == 503
        assert r.json()["error"] == "sms_unavailable"


class TestGoogle:
    class FakeGoogle:
        def verify(self, id_token):
            return GoogleIdentity(sub="google-123", name="Asha") if id_token == "good-google-token" else None

    def test_a_valid_google_token_signs_in(self, api):
        google.set_verifier(self.FakeGoogle())
        r = api.post("/v1/auth/google", json={"id_token": "good-google-token"})
        assert r.status_code == 200
        assert r.json()["user"]["display_name"] == "Asha"
        again = api.post("/v1/auth/google", json={"id_token": "good-google-token"})
        assert again.json()["user"]["id"] == r.json()["user"]["id"]

    def test_a_bad_google_token_is_refused(self, api):
        google.set_verifier(self.FakeGoogle())
        r = api.post("/v1/auth/google", json={"id_token": "forged-google-token"})
        assert r.status_code == 401

    def test_without_client_ids_nothing_is_accepted(self, api):
        # The real verifier with no GOOGLE_CLIENT_IDS configured refuses every token.
        assert api.post("/v1/auth/google", json={"id_token": "anything-at-all-123"}).status_code == 401


class TestTokens:
    def test_me_needs_a_token(self, api):
        r = api.get("/v1/me")
        assert r.status_code == 401
        assert r.json()["error"] == "not_signed_in"

    @pytest.mark.parametrize("header", ["Bearer nope", "Token abc", "Bearer", "Basic dXNlcjpwYXNz"])
    def test_bad_tokens_are_refused(self, api, header):
        assert api.get("/v1/me", headers={"Authorization": header}).status_code == 401

    def test_a_token_for_a_deleted_user_is_refused(self, api, seed):
        asha = seed.user()
        seed.scalar("DELETE FROM users WHERE id = :id RETURNING 1", id=asha.uuid)
        assert api.get("/v1/me", headers=asha.headers).status_code == 401
