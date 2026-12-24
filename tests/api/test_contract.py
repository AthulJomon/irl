"""Contract tests (spec T2): every endpoint's success and error responses are checked against the
OpenAPI file the backend publishes (spec B10), using live responses from the real app.

The last test checks that every operation in the OpenAPI file was exercised here, so a new
endpoint without a contract test fails the suite.
"""

import json
from datetime import timedelta
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator
from referencing import Registry, Resource
from referencing.jsonschema import DRAFT202012

from irl_api.auth import sms
from irl_api.services import extractor
from irl_api.services.extractor import ExtractedDraft

from .conftest import ADMIN_HEADERS, CITY_BBOX, NOW

OPENAPI_FILE = Path(__file__).parents[2] / "backend" / "openapi.json"
SPEC = json.loads(OPENAPI_FILE.read_text())
DOC_URI = "urn:irl:openapi"
REGISTRY = Registry().with_resource(DOC_URI, Resource.from_contents(SPEC, default_specification=DRAFT202012))

CHECKED: set[tuple[str, str, str]] = set()  # (method, path, status) seen in this module


def _pointer(*parts: str) -> str:
    return "/".join(p.replace("~", "~0").replace("/", "~1") for p in parts)


def check(response, method: str, path: str):
    """Assert the response's status is documented for this operation and its body matches."""
    method = method.lower()
    status = str(response.status_code)
    op = SPEC["paths"][path][method]
    assert status in op["responses"], f"{method.upper()} {path} returned undocumented {status}: {response.text}"
    CHECKED.add((method, path, status))
    content = op["responses"][status].get("content", {}).get("application/json")
    body = response.json()
    if content and "schema" in content:
        ref = f"{DOC_URI}#/" + _pointer(
            "paths", path, method, "responses", status, "content", "application/json", "schema"
        )
        Draft202012Validator({"$ref": ref}, registry=REGISTRY).validate(body)
    if response.status_code >= 400:
        # Contract, Errors: every error is { "error": "machine_code", "message": "plain text" }
        assert isinstance(body.get("error"), str) and body["error"], body
        assert isinstance(body.get("message"), str) and body["message"], body
    return body


# --- the published file itself -------------------------------------------------------------------

SPEC_CONTRACT = [
    ("post", "/v1/auth/otp/request"),
    ("post", "/v1/auth/otp/verify"),
    ("post", "/v1/auth/google"),
    ("get", "/v1/me"),
    ("get", "/v1/events"),
    ("get", "/v1/events/{id}"),
    ("put", "/v1/events/{id}/signals/{type}"),
    ("delete", "/v1/events/{id}/signals/{type}"),
    ("post", "/v1/events/{id}/flags"),
    ("get", "/v1/me/saved"),
    ("get", "/v1/venues/search"),
    ("post", "/v1/drops/preview"),
    ("post", "/v1/drops"),
    ("get", "/v1/health"),
]


@pytest.mark.parametrize(("method", "path"), SPEC_CONTRACT)
def test_every_endpoint_in_the_spec_is_published(method, path):
    assert method in SPEC["paths"].get(path, {}), f"{method.upper()} {path} is in the spec but not in openapi.json"


def test_the_served_file_matches_the_committed_file(api):
    r = api.get("/v1/openapi.json")
    assert r.status_code == 200
    assert r.json() == SPEC


def test_the_file_is_valid_openapi():
    from openapi_spec_validator import validate

    validate(SPEC)


# --- each operation ------------------------------------------------------------------------------


@pytest.fixture
def inbox():
    sent = []

    class Box:
        def send(self, phone, message):
            sent.append(message)

    sms.set_sender(Box())
    return sent


def test_health(api):
    check(api.get("/v1/health"), "get", "/v1/health")


def test_auth_otp(api, inbox):
    phone = "+919876543210"
    check(api.post("/v1/auth/otp/request", json={"phone": phone}), "post", "/v1/auth/otp/request")
    check(api.post("/v1/auth/otp/request", json={"phone": "123"}), "post", "/v1/auth/otp/request")
    code = inbox[-1].split()[0]
    check(
        api.post("/v1/auth/otp/verify", json={"phone": phone, "code": "000000" if code != "000000" else "111111"}),
        "post",
        "/v1/auth/otp/verify",
    )
    check(api.post("/v1/auth/otp/verify", json={"phone": phone, "code": code}), "post", "/v1/auth/otp/verify")
    for _ in range(3):
        api.post("/v1/auth/otp/request", json={"phone": "+919812345678"})
    check(api.post("/v1/auth/otp/request", json={"phone": "+919812345678"}), "post", "/v1/auth/otp/request")  # 429


def test_auth_otp_without_sms_provider(api):
    sms.set_sender(None)
    check(api.post("/v1/auth/otp/request", json={"phone": "+919876543210"}), "post", "/v1/auth/otp/request")  # 503


def test_auth_google(api):
    from irl_api.auth import google

    google.set_verifier(type("G", (), {"verify": lambda self, t: google.GoogleIdentity("sub-1", "Asha")})())
    check(api.post("/v1/auth/google", json={"id_token": "x" * 40}), "post", "/v1/auth/google")
    check(api.post("/v1/auth/google", json={}), "post", "/v1/auth/google")  # 400


def test_me(api, seed):
    check(api.get("/v1/me", headers=seed.user().headers), "get", "/v1/me")
    check(api.get("/v1/me"), "get", "/v1/me")  # 401


def test_events_list(api, seed, world):
    check(api.get("/v1/events", params={"bbox": CITY_BBOX, "when": "any"}), "get", "/v1/events")
    signed_in = check(
        api.get("/v1/events", params={"bbox": CITY_BBOX, "near": "77.6,12.97"}, headers=seed.user().headers),
        "get",
        "/v1/events",
    )
    assert signed_in["events"], "the list should not be empty for this check to mean anything"
    check(api.get("/v1/events", params={"bbox": "nope"}), "get", "/v1/events")  # 400


def test_event_detail(api, seed, world):
    check(api.get(f"/v1/events/{world.events['indie_gig']}"), "get", "/v1/events/{id}")
    check(
        api.get(f"/v1/events/{world.events['indie_gig']}", params={"near": "77.6,12.97"}, headers=seed.user().headers),
        "get",
        "/v1/events/{id}",
    )
    check(api.get(f"/v1/events/{world.events['pending_drop']}"), "get", "/v1/events/{id}")  # 404
    check(api.get(f"/v1/events/{world.events['indie_gig']}", params={"near": "x"}), "get", "/v1/events/{id}")  # 400


def test_signals(api, seed, world):
    asha = seed.user()
    path = "/v1/events/{id}/signals/{type}"
    gig, drop = world.events["indie_gig"], world.events["pending_drop"]
    check(api.put(f"/v1/events/{gig}/signals/going", headers=asha.headers), "put", path)
    check(api.put(f"/v1/events/{gig}/signals/going"), "put", path)  # 401
    check(api.put(f"/v1/events/{drop}/signals/going", headers=asha.headers), "put", path)  # 404
    check(api.put(f"/v1/events/{gig}/signals/confirm", headers=asha.headers), "put", path)  # 409
    check(api.put(f"/v1/events/{gig}/signals/meh", headers=asha.headers), "put", path)  # 400
    check(api.delete(f"/v1/events/{gig}/signals/going", headers=asha.headers), "delete", path)
    check(api.delete(f"/v1/events/{gig}/signals/confirm", headers=asha.headers), "delete", path)  # 400
    check(api.delete(f"/v1/events/{gig}/signals/saved"), "delete", path)  # 401
    check(api.delete(f"/v1/events/{drop}/signals/saved", headers=asha.headers), "delete", path)  # 404


def test_flags(api, seed, world):
    asha = seed.user()
    path = "/v1/events/{id}/flags"
    gig = world.events["indie_gig"]
    check(api.post(f"/v1/events/{gig}/flags", json={"reason": "unsafe"}, headers=asha.headers), "post", path)
    check(api.post(f"/v1/events/{gig}/flags", json={"reason": "unsafe"}, headers=asha.headers), "post", path)  # 409
    check(api.post(f"/v1/events/{gig}/flags", json={"reason": "meh"}, headers=asha.headers), "post", path)  # 400
    check(api.post(f"/v1/events/{gig}/flags", json={"reason": "unsafe"}), "post", path)  # 401
    check(
        api.post(f"/v1/events/{world.events['pending_drop']}/flags", json={"reason": "unsafe"}, headers=asha.headers),
        "post",
        path,
    )  # 404


def test_saved(api, seed, world):
    asha = seed.user()
    api.put(f"/v1/events/{world.events['indie_gig']}/signals/saved", headers=asha.headers)
    body = check(api.get("/v1/me/saved", headers=asha.headers), "get", "/v1/me/saved")
    assert len(body["events"]) == 1
    check(api.get("/v1/me/saved"), "get", "/v1/me/saved")  # 401


def test_venue_search(api, world):
    check(api.get("/v1/venues/search", params={"q": "toit", "near": "77.6,12.97"}), "get", "/v1/venues/search")
    check(api.get("/v1/venues/search", params={"q": "t"}), "get", "/v1/venues/search")  # 400


def test_drop_preview(api, seed, world):
    asha = seed.user()
    path = "/v1/drops/preview"
    extractor.set_extractor(
        type("R", (), {"extract_url": lambda self, u: ExtractedDraft(True, "Gig", "Music", NOW + timedelta(hours=2))})()
    )
    check(api.post(path, json={"url": "https://instagram.com/p/new"}, headers=asha.headers), "post", path)
    check(api.post(path, json={"url": "https://instagram.com/p/fixture-indie-gig"}, headers=asha.headers), "post", path)
    extractor.set_extractor(None)
    check(api.post(path, json={"url": "https://example.com/unreadable"}, headers=asha.headers), "post", path)  # 422
    check(api.post(path, json={"url": "not a link"}, headers=asha.headers), "post", path)  # 400
    check(api.post(path, json={"url": "https://example.com"}), "post", path)  # 401


def test_drop_create(api, seed, world):
    asha = seed.user()
    body = {
        "title": "Poetry night",
        "category": "Art",
        "starts_at": (NOW + timedelta(hours=3)).isoformat(),
        "venue_id": world.venues["toit"],
        "source_url": "https://instagram.com/p/poetry",
    }
    created = check(api.post("/v1/drops", json=body, headers=asha.headers), "post", "/v1/drops")  # 201
    assert created["status"] == "pending"
    check(api.post("/v1/drops", json=body, headers=asha.headers), "post", "/v1/drops")  # 200, same link
    check(api.post("/v1/drops", json={**body, "category": "Sport"}, headers=asha.headers), "post", "/v1/drops")
    check(api.post("/v1/drops", json=body), "post", "/v1/drops")  # 401


def test_admin(api, world):
    drop = world.events["pending_drop"]
    v, a, r = "/v1/admin/events/{id}/verify", "/v1/admin/events/{id}/approve", "/v1/admin/events/{id}/reject"
    check(api.get("/v1/admin/events", headers=ADMIN_HEADERS), "get", "/v1/admin/events")
    check(api.get("/v1/admin/events"), "get", "/v1/admin/events")  # 401
    check(api.post(f"/v1/admin/events/{drop}/verify", json={"by": "host"}, headers=ADMIN_HEADERS), "post", v)
    check(api.post("/v1/admin/events/evt_nope/verify", json={"by": "host"}, headers=ADMIN_HEADERS), "post", v)  # 404
    check(api.post(f"/v1/admin/events/{drop}/approve", headers=ADMIN_HEADERS), "post", a)  # 409, already live
    check(api.post(f"/v1/admin/events/{drop}/reject", headers=ADMIN_HEADERS), "post", r)  # live to flagged
    check(api.post(f"/v1/admin/events/{drop}/reject", headers=ADMIN_HEADERS), "post", r)  # 409
    check(api.post(f"/v1/admin/events/{drop}/approve", headers=ADMIN_HEADERS), "post", a)  # flagged to live
    check(api.post("/v1/admin/events/evt_nope/approve", headers=ADMIN_HEADERS), "post", a)  # 404


# --- coverage of the file ------------------------------------------------------------------------


def test_zz_every_operation_has_a_success_response_checked():
    """Runs last in this file: each operation in openapi.json had at least one 2xx checked."""
    missing = []
    for path, ops in SPEC["paths"].items():
        for method in ops:
            if not any(m == method and p == path and s.startswith("2") for m, p, s in CHECKED):
                missing.append(f"{method.upper()} {path}")
    assert not missing, f"No success response checked for: {missing}"


def test_zz_every_operation_has_an_error_response_checked():
    missing = []
    for path, ops in SPEC["paths"].items():
        for method in ops:
            if path == "/v1/health":
                continue  # a 503 needs the database to be down
            if not any(m == method and p == path and s[0] in "45" for m, p, s in CHECKED):
                missing.append(f"{method.upper()} {path}")
    assert not missing, f"No error response checked for: {missing}"
