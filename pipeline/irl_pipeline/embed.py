"""Title embeddings for duplicate merging (P5, Q8 default: pgvector). 768 numbers per title.

- ``LocalEmbedder``: free, no key. Hashes words and character 3-grams of the normalised title.
  It catches the same title written slightly differently; it does not understand meaning.
- ``OpenAIEmbedder`` / ``GeminiEmbedder``: hosted embedding models, asked for 768 dimensions.
"""

from __future__ import annotations

import math
import re
import zlib
from typing import Protocol

import httpx

DIMS = 768
STOP = {"the", "a", "an", "at", "in", "on", "of", "and", "with", "ft", "feat", "featuring", "live", "presents",
        "x", "by", "for", "to", "night", "event", "bengaluru", "bangalore", "blr"}  # fmt: skip


class Embedder(Protocol):
    name: str

    def embed(self, texts: list[str]) -> list[list[float]]: ...


def normalise_title(title: str) -> str:
    t = re.sub(r"[^a-z0-9 ]", " ", title.lower())
    return " ".join(w for w in t.split() if w not in STOP)


def cosine(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b, strict=True))
    na, nb = math.sqrt(sum(x * x for x in a)), math.sqrt(sum(y * y for y in b))
    return dot / (na * nb) if na and nb else 0.0


class LocalEmbedder:
    name = "local"

    def embed(self, texts: list[str]) -> list[list[float]]:
        return [self._one(t) for t in texts]

    def _one(self, title: str) -> list[float]:
        v = [0.0] * DIMS
        norm = normalise_title(title)
        feats = [("w:" + w, 2.0) for w in norm.split()]
        padded = f" {norm} "
        feats += [("c:" + padded[i : i + 3], 1.0) for i in range(max(len(padded) - 2, 0))]
        for f, weight in feats:
            h = zlib.crc32(f.encode())
            v[h % DIMS] += weight if (h >> 16) & 1 else -weight
        n = math.sqrt(sum(x * x for x in v)) or 1.0
        return [x / n for x in v]


class OpenAIEmbedder:
    URL = "https://api.openai.com/v1/embeddings"

    def __init__(self, model: str, api_key: str, transport: httpx.BaseTransport | None = None):
        if not model or not api_key:
            raise ValueError("Set EMBEDDER_MODEL (e.g. text-embedding-3-small) and OPENAI_API_KEY")
        self.model, self.api_key, self.transport = model, api_key, transport
        self.name = f"openai:{model}"

    def embed(self, texts: list[str]) -> list[list[float]]:
        with httpx.Client(timeout=15, transport=self.transport) as c:
            r = c.post(
                self.URL,
                json={"model": self.model, "input": texts, "dimensions": DIMS},
                headers={"Authorization": f"Bearer {self.api_key}"},
            )
        r.raise_for_status()
        return [d["embedding"] for d in sorted(r.json()["data"], key=lambda d: d["index"])]


class GeminiEmbedder:
    URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:batchEmbedContents"

    def __init__(self, model: str, api_key: str, transport: httpx.BaseTransport | None = None):
        if not model or not api_key:
            raise ValueError("Set EMBEDDER_MODEL and GEMINI_API_KEY")
        self.model, self.api_key, self.transport = model, api_key, transport
        self.name = f"gemini:{model}"

    def embed(self, texts: list[str]) -> list[list[float]]:
        body = {
            "requests": [
                {"model": f"models/{self.model}", "content": {"parts": [{"text": t}]}, "outputDimensionality": DIMS}
                for t in texts
            ]
        }
        with httpx.Client(timeout=15, transport=self.transport) as c:
            r = c.post(self.URL.format(model=self.model), json=body, headers={"x-goog-api-key": self.api_key})
        r.raise_for_status()
        return [e["values"] for e in r.json()["embeddings"]]


def make_embedder(kind: str = "", model: str = "", settings=None) -> Embedder:
    from .config import get_pipeline_settings

    s = settings or get_pipeline_settings()
    kind = kind or s.embedder
    model = model or s.embedder_model
    if kind == "local":
        return LocalEmbedder()
    if kind == "openai":
        return OpenAIEmbedder(model, s.openai_api_key)
    if kind == "gemini":
        return GeminiEmbedder(model, s.gemini_api_key)
    raise ValueError(f"Unknown embedder {kind!r}: use local, openai or gemini")


def to_pgvector(v: list[float]) -> str:
    return "[" + ",".join(f"{x:.6f}" for x in v) + "]"
