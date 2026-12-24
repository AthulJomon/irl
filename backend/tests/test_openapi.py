import json
from pathlib import Path

from openapi_spec_validator import validate

from irl_api.export_openapi import render

COMMITTED = Path(__file__).parent.parent / "openapi.json"

CONTRACT = {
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
}


def test_served_openapi_validates(client):
    r = client.get("/v1/openapi.json")
    assert r.status_code == 200
    validate(r.json())


def test_every_contract_endpoint_is_documented(client):
    spec = client.get("/v1/openapi.json").json()
    ops = {(m, p) for p, item in spec["paths"].items() for m in item}
    assert CONTRACT <= ops


def test_committed_file_is_current():
    """Run `python -m irl_api.export_openapi` after changing the API."""
    assert json.loads(COMMITTED.read_text()) == json.loads(render())
