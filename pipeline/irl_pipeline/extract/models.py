"""AI model extractors, behind one interface (Q4: the model is not chosen; Athul picks after the bake-off).

Every extractor takes a ``PostInput`` and returns an ``ExtractResult``: the checked draft (or None),
whether the reply was valid JSON for the schema, token counts for cost, and how long it took.

- ``AnthropicExtractor``: Claude through the official ``anthropic`` SDK, with structured outputs.
- ``OpenAIExtractor`` / ``GeminiExtractor``: plain HTTPS calls, so the bake-off can compare
  providers without extra SDKs. Model ids are set in config, not hard-coded.
- ``RulesExtractor`` (in ``rules.py``): no model, free, used as a baseline and in tests.

A reply that fails the schema check is retried once; after that the post is marked failed rather
than saving a guess. That is how the pipeline keeps "valid JSON for 100% of calls" true for what
it stores, and the bake-off reports the raw rate before the retry too.
"""

from __future__ import annotations

import base64
import json
import time
from dataclasses import dataclass
from typing import Protocol

import httpx
from irl_api.services.extractor import ExtractedDraft

from .prompt import SYSTEM, PostInput, user_text
from .schema import DRAFT_SCHEMA, InvalidDraft, parse_draft


@dataclass
class ExtractResult:
    draft: ExtractedDraft | None
    valid_first_try: bool
    valid: bool
    input_tokens: int = 0
    output_tokens: int = 0
    seconds: float = 0.0
    error: str | None = None
    calls: int = 1
    transient: bool = False  # the call itself failed (network, auth, rate limit): worth retrying


class PostExtractor(Protocol):
    name: str
    reads_images: bool

    def extract(self, post: PostInput) -> ExtractResult: ...


def _json_from_text(text: str):
    text = text.strip()
    if text.startswith("```"):
        text = text.strip("`")
        text = text[text.find("\n") + 1 :] if "\n" in text else text
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end == -1:
        raise InvalidDraft("no JSON object in reply")
    try:
        return json.loads(text[start : end + 1])
    except json.JSONDecodeError as e:
        raise InvalidDraft(f"not JSON: {e}") from e


class _ModelExtractor:
    """Shared retry-once logic. Subclasses implement ``_call`` -> (reply text, in tokens, out tokens)."""

    name = "model"
    reads_images = True
    max_attempts = 2

    def _call(self, post: PostInput) -> tuple[str, int, int]:  # pragma: no cover - interface
        raise NotImplementedError

    def extract(self, post: PostInput) -> ExtractResult:
        t0 = time.perf_counter()
        tin = tout = 0
        first_ok = False
        last_error = None
        for attempt in range(self.max_attempts):
            try:
                text, i, o = self._call(post)
            except Exception as e:  # network, auth, rate limit: not a schema problem
                return ExtractResult(
                    None,
                    False,
                    False,
                    tin,
                    tout,
                    time.perf_counter() - t0,
                    f"{type(e).__name__}: {e}",
                    attempt + 1,
                    transient=True,
                )
            tin += i
            tout += o
            try:
                draft = parse_draft(_json_from_text(text))
            except InvalidDraft as e:
                last_error = str(e)
                continue
            if attempt == 0:
                first_ok = True
            return ExtractResult(draft, first_ok, True, tin, tout, time.perf_counter() - t0, None, attempt + 1)
        return ExtractResult(None, False, False, tin, tout, time.perf_counter() - t0, last_error, self.max_attempts)


class AnthropicExtractor(_ModelExtractor):
    """Claude via the Messages API with structured outputs (output_config.format)."""

    def __init__(self, model: str, client=None, max_tokens: int = 2000, effort: str | None = "low"):
        if not model:
            raise ValueError("Set EXTRACTOR_MODEL, e.g. claude-haiku-5-5")
        self.model = model
        self.name = f"anthropic:{model}"
        self.max_tokens = max_tokens
        self.effort = effort
        if client is None:
            import anthropic

            client = anthropic.Anthropic()  # ANTHROPIC_API_KEY, or an `ant auth login` profile
        self.client = client

    def _call(self, post: PostInput) -> tuple[str, int, int]:
        content: list[dict] = [
            {
                "type": "image",
                "source": {"type": "base64", "media_type": img.media_type, "data": base64.b64encode(img.data).decode()},
            }
            for img in post.images
        ]
        content.append({"type": "text", "text": user_text(post)})
        output_config: dict = {"format": {"type": "json_schema", "schema": DRAFT_SCHEMA}}
        if self.effort:
            output_config["effort"] = self.effort
        resp = self.client.messages.create(
            model=self.model,
            max_tokens=self.max_tokens,
            system=SYSTEM,
            messages=[{"role": "user", "content": content}],
            output_config=output_config,
        )
        usage = resp.usage
        if resp.stop_reason != "end_turn":  # max_tokens, refusal, schema_enforcement_failed: unusable
            return "", usage.input_tokens, usage.output_tokens
        text = next((b.text for b in reversed(resp.content) if b.type == "text"), "")
        return text, usage.input_tokens, usage.output_tokens


class OpenAIExtractor(_ModelExtractor):
    """OpenAI Chat Completions with a strict JSON schema."""

    URL = "https://api.openai.com/v1/chat/completions"

    def __init__(self, model: str, api_key: str, timeout: float = 30.0, transport: httpx.BaseTransport | None = None):
        if not model or not api_key:
            raise ValueError("Set EXTRACTOR_MODEL and OPENAI_API_KEY")
        self.model, self.api_key, self.timeout, self.transport = model, api_key, timeout, transport
        self.name = f"openai:{model}"

    def _call(self, post: PostInput) -> tuple[str, int, int]:
        parts: list[dict] = [
            {
                "type": "image_url",
                "image_url": {"url": f"data:{img.media_type};base64,{base64.b64encode(img.data).decode()}"},
            }
            for img in post.images
        ]
        parts.append({"type": "text", "text": user_text(post)})
        body = {
            "model": self.model,
            "messages": [{"role": "system", "content": SYSTEM}, {"role": "user", "content": parts}],
            "response_format": {
                "type": "json_schema",
                "json_schema": {"name": "event_draft", "strict": True, "schema": DRAFT_SCHEMA},
            },
        }
        with httpx.Client(timeout=self.timeout, transport=self.transport) as c:
            r = c.post(self.URL, json=body, headers={"Authorization": f"Bearer {self.api_key}"})
        r.raise_for_status()
        j = r.json()
        usage = j.get("usage", {})
        text = j["choices"][0]["message"].get("content") or ""
        return text, usage.get("prompt_tokens", 0), usage.get("completion_tokens", 0)


class GeminiExtractor(_ModelExtractor):
    """Google Gemini generateContent with JSON output. The schema is checked on our side."""

    URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"

    def __init__(self, model: str, api_key: str, timeout: float = 30.0, transport: httpx.BaseTransport | None = None):
        if not model or not api_key:
            raise ValueError("Set EXTRACTOR_MODEL and GEMINI_API_KEY")
        self.model, self.api_key, self.timeout, self.transport = model, api_key, timeout, transport
        self.name = f"gemini:{model}"

    def _call(self, post: PostInput) -> tuple[str, int, int]:
        parts: list[dict] = [
            {"inline_data": {"mime_type": img.media_type, "data": base64.b64encode(img.data).decode()}}
            for img in post.images
        ]
        schema_hint = "Reply with one JSON object with exactly these keys: " + json.dumps(DRAFT_SCHEMA["properties"])
        parts.append({"text": user_text(post) + "\n\n" + schema_hint})
        body = {
            "system_instruction": {"parts": [{"text": SYSTEM}]},
            "contents": [{"role": "user", "parts": parts}],
            "generationConfig": {"responseMimeType": "application/json"},
        }
        with httpx.Client(timeout=self.timeout, transport=self.transport) as c:
            r = c.post(self.URL.format(model=self.model), json=body, headers={"x-goog-api-key": self.api_key})
        r.raise_for_status()
        j = r.json()
        usage = j.get("usageMetadata", {})
        cand = (j.get("candidates") or [{}])[0]
        text = "".join(p.get("text", "") for p in (cand.get("content") or {}).get("parts", []))
        return text, usage.get("promptTokenCount", 0), usage.get("candidatesTokenCount", 0)


def make_extractor(kind: str, model: str = "", settings=None) -> PostExtractor:
    """Build the extractor named in config. Nothing is picked by default but the free baseline."""
    from ..config import get_pipeline_settings
    from .rules import RulesExtractor

    s = settings or get_pipeline_settings()
    if kind == "rules":
        return RulesExtractor()
    if kind == "anthropic":
        client = None
        if s.anthropic_api_key:
            import anthropic

            client = anthropic.Anthropic(api_key=s.anthropic_api_key)
        return AnthropicExtractor(model, client=client)
    if kind == "openai":
        return OpenAIExtractor(model, s.openai_api_key, s.extract_timeout_seconds)
    if kind == "gemini":
        return GeminiExtractor(model, s.gemini_api_key, s.extract_timeout_seconds)
    raise ValueError(f"Unknown extractor {kind!r}: use rules, anthropic, openai or gemini")
