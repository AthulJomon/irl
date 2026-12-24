"""Poster text readers (OCR), behind one interface. Not chosen yet (Q4): the bake-off compares them.

- ``NoOcr``: caption only.
- ``RapidOcr``: free and local (ONNX models, no key). Install with ``pip install -e .[ocr]``.
- ``GoogleVisionOcr``: Cloud Vision TEXT_DETECTION, paid per image, needs GOOGLE_VISION_API_KEY.
- "model": no separate reader; the extractor model is sent the poster image and reads it itself.
"""

from __future__ import annotations

import base64
import time
from typing import Protocol

import httpx


class OcrReader(Protocol):
    name: str

    def read(self, image: bytes) -> str: ...


class NoOcr:
    name = "none"

    def read(self, image: bytes) -> str:
        return ""


class RapidOcr:
    name = "rapidocr"

    def __init__(self):
        from rapidocr_onnxruntime import RapidOCR  # optional dependency

        self._engine = RapidOCR()

    def read(self, image: bytes) -> str:
        result, _ = self._engine(image)
        if not result:
            return ""
        # Each item is [box, text, score]; keep reading order (top to bottom, then left to right).
        items = sorted(result, key=lambda r: (round(float(r[0][0][1]) / 12), float(r[0][0][0])))
        return "\n".join(r[1] for r in items if float(r[2]) >= 0.5)


class GoogleVisionOcr:
    name = "google_vision"
    URL = "https://vision.googleapis.com/v1/images:annotate"

    def __init__(self, api_key: str, timeout: float = 15.0, transport: httpx.BaseTransport | None = None):
        if not api_key:
            raise ValueError("Set GOOGLE_VISION_API_KEY")
        self.api_key, self.timeout, self.transport = api_key, timeout, transport

    def read(self, image: bytes) -> str:
        body = {
            "requests": [
                {"image": {"content": base64.b64encode(image).decode()}, "features": [{"type": "TEXT_DETECTION"}]}
            ]
        }
        with httpx.Client(timeout=self.timeout, transport=self.transport) as c:
            r = c.post(self.URL, json=body, headers={"x-goog-api-key": self.api_key})
        r.raise_for_status()
        resp = (r.json().get("responses") or [{}])[0]
        return (resp.get("fullTextAnnotation") or {}).get("text", "")


def make_ocr(kind: str, settings=None) -> OcrReader | None:
    """Return a reader, or None for "model" (the extractor reads images itself)."""
    from ..config import get_pipeline_settings

    s = settings or get_pipeline_settings()
    if kind == "none":
        return NoOcr()
    if kind == "rapidocr":
        return RapidOcr()
    if kind == "google_vision":
        return GoogleVisionOcr(s.google_vision_api_key, s.http_timeout_seconds)
    if kind == "model":
        return None
    raise ValueError(f"Unknown OCR {kind!r}: use none, rapidocr, google_vision or model")


def timed_read(reader: OcrReader, images: list[bytes]) -> tuple[str, float]:
    t0 = time.perf_counter()
    text = "\n".join(t for t in (reader.read(i) for i in images) if t)
    return text, time.perf_counter() - t0
