"""Embedders. The default is a fast hashing embedder that needs no model download."""

from __future__ import annotations

import math
import zlib
from array import array
from typing import Protocol

from .text import content_tokens

Vector = list[float]


class Embedder(Protocol):
    name: str
    dim: int

    def embed(self, texts: list[str]) -> list[Vector]: ...


def cosine(a: Vector, b: Vector) -> float:
    """Cosine similarity. Vectors from the embedders here are already unit length."""
    if not a or not b:
        return 0.0
    return sum(x * y for x, y in zip(a, b, strict=False))


def normalize(v: Vector) -> Vector:
    n = math.sqrt(sum(x * x for x in v))
    return [x / n for x in v] if n > 0 else v


def to_blob(v: Vector) -> bytes:
    return array("f", v).tobytes()


def from_blob(b: bytes | None) -> Vector:
    if not b:
        return []
    a = array("f")
    a.frombytes(b)
    return a.tolist()


def mean(vectors: list[Vector]) -> Vector:
    vs = [v for v in vectors if v]
    if not vs:
        return []
    dim = len(vs[0])
    out = [0.0] * dim
    for v in vs:
        for i, x in enumerate(v):
            out[i] += x
    return normalize(out)


def _h(s: str) -> int:
    return zlib.crc32(s.encode("utf-8"))


class HashEmbedder:
    """Signed feature hashing over stemmed words, word pairs and character trigrams.

    Deterministic across runs and machines, instant, and good enough to separate topics
    that use different vocabulary. Swap in a neural embedder for paraphrase-heavy chats.
    """

    def __init__(self, dim: int = 512) -> None:
        self.dim = dim
        self.name = f"hash-{dim}"

    def _one(self, text: str) -> Vector:
        v = [0.0] * self.dim
        toks = content_tokens(text)
        feats: list[tuple[str, float]] = []
        for t in toks:
            feats.append(("w:" + t, 1.0))
            padded = f"#{t}#"
            for i in range(len(padded) - 2):
                feats.append(("c:" + padded[i : i + 3], 0.25))
        for a, b in zip(toks, toks[1:], strict=False):
            feats.append((f"b:{a}_{b}", 0.5))
        counts: dict[str, float] = {}
        for f, w in feats:
            counts[f] = counts.get(f, 0.0) + w
        for f, c in counts.items():
            h = _h(f)
            idx = h % self.dim
            sign = 1.0 if (h >> 31) & 1 else -1.0
            v[idx] += sign * (1.0 + math.log(c)) if c >= 1 else sign * c
        return normalize(v)

    def embed(self, texts: list[str]) -> list[Vector]:
        return [self._one(t) for t in texts]


class SentenceTransformerEmbedder:
    """Neural embeddings via sentence-transformers (install the `embed` extra)."""

    def __init__(self, model: str = "BAAI/bge-small-en-v1.5", device: str = "cpu") -> None:
        from sentence_transformers import SentenceTransformer

        self._model = SentenceTransformer(model, device=device)
        self.dim = int(self._model.get_sentence_embedding_dimension() or 384)
        self.name = f"st:{model}"

    def embed(self, texts: list[str]) -> list[Vector]:
        vecs = self._model.encode(texts, normalize_embeddings=True, show_progress_bar=False)
        return [list(map(float, v)) for v in vecs]


def make_embedder(spec: str) -> Embedder:
    """`hash` (default), `hash:1024`, or `st:<model name>`."""
    if spec.startswith("st:"):
        return SentenceTransformerEmbedder(spec[3:])
    if spec.startswith("hash"):
        _, _, dim = spec.partition(":")
        return HashEmbedder(int(dim) if dim else 512)
    raise ValueError(f"unknown embedder {spec!r}; use 'hash' or 'st:<model>'")
