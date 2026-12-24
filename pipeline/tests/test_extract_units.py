import json
from datetime import datetime, timedelta
from types import SimpleNamespace

import httpx
import pytest
from irl_api.clock import IST

from irl_pipeline.extract.models import AnthropicExtractor, GeminiExtractor, OpenAIExtractor
from irl_pipeline.extract.prompt import Image, PostInput, user_text
from irl_pipeline.extract.rules import extract_rules, find_date, find_price, find_time
from irl_pipeline.extract.schema import InvalidDraft, parse_draft

from .conftest import NOW, draft_json

THU = NOW  # Thursday 24 Dec 2026


def test_parse_draft_accepts_a_full_reply():
    d = parse_draft(draft_json())
    assert d.is_event and d.title.startswith("Indie") and d.price_inr == 500
    assert d.starts_at.tzinfo is not None


@pytest.mark.parametrize(
    "change",
    [
        {"category": "Sports"},
        {"price_inr": -5},
        {"price_inr": 9.5},
        {"is_event": "yes"},
        {"starts_at": "next saturday"},
        {"extra": 1},
        {"confidence": "high"},
    ],
)
def test_parse_draft_rejects_bad_replies(change):
    with pytest.raises(InvalidDraft):
        parse_draft({**draft_json(), **change})


def test_parse_draft_rejects_missing_fields():
    d = draft_json()
    del d["vibe"]
    with pytest.raises(InvalidDraft):
        parse_draft(d)


def test_naive_times_are_read_as_bengaluru_time():
    d = parse_draft({**draft_json(), "starts_at": "2026-12-26T19:30:00"})
    assert d.starts_at == datetime(2026, 12, 26, 19, 30, tzinfo=IST)


@pytest.mark.parametrize(
    "text,expected",
    [
        ("Gig tonight!", (2026, 12, 24)),
        ("see you tomorrow", (2026, 12, 25)),
        ("this Saturday at the park", (2026, 12, 26)),
        ("next Saturday", (2027, 1, 2)),
        ("on Thursday", (2026, 12, 24)),
        ("27th Dec", (2026, 12, 27)),
        ("Jan 3", (2027, 1, 3)),
        ("31/12", (2026, 12, 31)),
    ],
)
def test_dates_resolve_against_the_post_time(text, expected):
    d, _ = find_date(text, THU)
    assert (d.year, d.month, d.day) == expected


@pytest.mark.parametrize(
    "text,expected", [("7 PM", (19, 0)), ("7:30pm", (19, 30)), ("doors 19:00", (19, 0)), ("6-9pm", (18, 0))]
)
def test_times(text, expected):
    assert find_time(text) == expected


def test_prices():
    assert find_price("Entry ₹499, ₹799 at the door") == 499
    assert find_price("Free entry for all") == 0
    assert find_price("Rs. 1,200 cover") == 1200
    assert find_price("no price here") is None


def test_rules_extractor_reads_a_typical_post():
    post = PostInput(
        "Live gig this Saturday at The Lumen Room, Indiranagar. 8 PM. Tickets ₹500 #bangalore",
        posted_at=THU,
        platform="instagram",
    )
    d = extract_rules(post)
    assert d.is_event and d.category == "Music" and d.locality == "Indiranagar" and d.price_inr == 500
    assert d.starts_at == datetime(2026, 12, 26, 20, 0, tzinfo=IST)
    assert d.venue_name == "The Lumen Room"


def test_rules_extractor_skips_recaps_and_questions():
    for text in ("What a gig last night, thank you for coming!", "Anyone know good brunch spots in HSR?"):
        assert not extract_rules(PostInput(text, posted_at=THU)).is_event


def test_prompt_states_the_publish_day():
    t = user_text(PostInput("hello", posted_at=THU, platform="reddit", poster_text="SAT 26 DEC"))
    assert "Thursday" in t and "POSTER TEXT" in t and "reddit" in t


class FakeAnthropic:
    """Stands in for anthropic.Anthropic(): returns queued replies and records requests."""

    def __init__(self, replies):
        self.replies = list(replies)
        self.requests = []
        self.messages = self

    def create(self, **kw):
        self.requests.append(kw)
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        stop, text_ = reply
        return SimpleNamespace(
            stop_reason=stop,
            content=[SimpleNamespace(type="text", text=text_)],
            usage=SimpleNamespace(input_tokens=900, output_tokens=120),
        )


def test_anthropic_extractor_uses_structured_output_and_images():
    fake = FakeAnthropic([("end_turn", json.dumps(draft_json()))])
    ex = AnthropicExtractor("claude-haiku-5-5", client=fake)
    r = ex.extract(PostInput("x", posted_at=THU, images=[Image(b"png", "image/png")]))
    assert r.valid and r.valid_first_try and r.input_tokens == 900
    req = fake.requests[0]
    assert req["model"] == "claude-haiku-5-5"
    assert req["output_config"]["format"]["type"] == "json_schema"
    assert req["messages"][0]["content"][0]["type"] == "image"


def test_anthropic_extractor_retries_once_on_a_bad_reply_then_gives_up():
    fake = FakeAnthropic([("end_turn", "not json"), ("end_turn", json.dumps(draft_json()))])
    r = AnthropicExtractor("m", client=fake).extract(PostInput("x", posted_at=THU))
    assert r.valid and not r.valid_first_try and r.calls == 2 and r.input_tokens == 1800

    fake = FakeAnthropic([("schema_enforcement_failed", ""), ("max_tokens", "{")])
    r = AnthropicExtractor("m", client=fake).extract(PostInput("x", posted_at=THU))
    assert not r.valid and r.draft is None and not r.transient


def test_a_failed_call_is_transient():
    r = AnthropicExtractor("m", client=FakeAnthropic([RuntimeError("overloaded")])).extract(
        PostInput("x", posted_at=THU)
    )
    assert r.transient and not r.valid


def test_openai_and_gemini_extractors_parse_their_replies():
    def openai(req: httpx.Request):
        body = json.loads(req.content)
        assert body["response_format"]["json_schema"]["strict"] is True
        assert req.headers["authorization"] == "Bearer k"
        return httpx.Response(
            200,
            json={
                "choices": [{"message": {"content": json.dumps(draft_json())}}],
                "usage": {"prompt_tokens": 10, "completion_tokens": 5},
            },
        )

    r = OpenAIExtractor("some-model", "k", transport=httpx.MockTransport(openai)).extract(PostInput("x", posted_at=THU))
    assert r.valid and r.output_tokens == 5

    def gemini(req: httpx.Request):
        assert req.headers["x-goog-api-key"] == "k"
        return httpx.Response(
            200,
            json={
                "candidates": [{"content": {"parts": [{"text": "```json\n" + json.dumps(draft_json()) + "\n```"}]}}],
                "usageMetadata": {"promptTokenCount": 7, "candidatesTokenCount": 3},
            },
        )

    r = GeminiExtractor("some-model", "k", transport=httpx.MockTransport(gemini)).extract(PostInput("x", posted_at=THU))
    assert r.valid and r.input_tokens == 7


def test_models_need_a_model_id():
    with pytest.raises(ValueError):
        AnthropicExtractor("", client=object())
    assert (THU + timedelta(days=2)).strftime("%A") == "Saturday"
