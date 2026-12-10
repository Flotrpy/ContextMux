"""Embedders. The default is a fast hashing embedder that needs no model download."""

from __future__ import annotations

import math
import zlib
from array import array
from pathlib import Path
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


class Model2VecEmbedder:
    """Static embeddings via model2vec (install the `fast` extra). potion-base-8M is a 30 MB
    model distilled from bge-base-en-v1.5: no PyTorch, about 0.35 s to load on a laptop CPU,
    and it matches meaning ("task app database" ~ "todo app stores data in SQLite") where the
    hashing embedder only matches shared words. Downloaded once from Hugging Face."""

    def __init__(self, model: str = "minishlab/potion-base-8M") -> None:
        from model2vec import StaticModel

        self._model = StaticModel.from_pretrained(_local_snapshot(model) or model)
        self.dim = int(self._model.dim)
        self.name = f"m2v:{model}"

    def embed(self, texts: list[str]) -> list[Vector]:
        vecs = self._model.encode(texts)
        return [normalize([float(x) for x in v]) for v in vecs]


def models_dir() -> Path:
    """Downloaded ONNX models live here (not in the system temp folder, which is cleared)."""
    from .config import default_home

    return default_home() / "models"


# Default search model when the `neural` extra is installed (CONTEXTMUX_RETRIEVAL_EMBEDDER=auto).
AUTO_MODEL = "BAAI/bge-base-en-v1.5"
ALLOW_DOWNLOAD = True  # hooks running in their own process set this to False


def resolve_auto() -> str:
    """`fe:<AUTO_MODEL>` if fastembed is installed and the model is available (or may be
    downloaded now); otherwise "" (search uses the routing embedder)."""
    try:
        import fastembed  # noqa: F401
    except ImportError:
        return ""
    spec = f"fe:{AUTO_MODEL}"
    if spec in _CACHE:
        return spec
    try:
        if ALLOW_DOWNLOAD:
            _CACHE[spec] = FastEmbedEmbedder(AUTO_MODEL)
        else:
            with _quiet_fastembed():
                _CACHE[spec] = FastEmbedEmbedder(AUTO_MODEL, local_only=True)
    except Exception:
        return ""
    return spec


class _quiet_fastembed:
    """fastembed logs an error when a model is not cached yet; checking the cache is not an
    error for us, so silence its logger for the duration."""

    def __enter__(self) -> None:
        try:
            from loguru import logger

            logger.disable("fastembed")
        except ImportError:
            pass

    def __exit__(self, *exc: object) -> None:
        try:
            from loguru import logger

            logger.enable("fastembed")
        except ImportError:
            pass


def resolve_spec(spec: str) -> str:
    """Turn "auto" into a concrete embedder spec ("" means: use the routing embedder)."""
    return resolve_auto() if spec == "auto" else spec


def neural_available() -> bool:
    import importlib.util

    return importlib.util.find_spec("fastembed") is not None


# Query instructions published on the model cards; passages are embedded without them.
QUERY_PREFIXES = {
    "BAAI/bge-": "Represent this sentence for searching relevant passages: ",
    "snowflake-arctic-embed": "Represent this sentence for searching relevant passages: ",
}


class FastEmbedEmbedder:
    """Transformer embeddings run with ONNX Runtime via fastembed (install the `neural`
    extra): no PyTorch, CPU only, model downloaded once. `BAAI/bge-small-en-v1.5` is
    67 MB and stronger than the static models, but slower to load and to embed."""

    def __init__(self, model: str = "BAAI/bge-small-en-v1.5", local_only: bool = False) -> None:
        from fastembed import TextEmbedding

        self._model = TextEmbedding(
            model_name=model, cache_dir=str(models_dir()), local_files_only=local_only
        )
        self.name = f"fe:{model}"
        self.query_prefix = next((p for key, p in QUERY_PREFIXES.items() if key in model), "")
        self.dim = len(next(iter(self._model.embed(["x"]))))

    def embed(self, texts: list[str]) -> list[Vector]:
        return [normalize([float(x) for x in v]) for v in self._model.embed(texts)]

    def embed_query(self, text: str) -> Vector:
        """Embed a search query with the model's published query instruction, if any."""
        return self.embed([self.query_prefix + text])[0]


def embed_query(emb: Embedder, text: str) -> Vector:
    fn = getattr(emb, "embed_query", None)
    return fn(text) if fn is not None else emb.embed([text])[0]


def _local_snapshot(repo: str) -> str | None:
    """Path of an already downloaded model, so loading needs no network round trip."""
    try:
        from huggingface_hub import snapshot_download

        return str(snapshot_download(repo, local_files_only=True))
    except Exception:
        return None


class HybridEmbedder:
    """Concatenates a word-hashing vector and a semantic vector (weights a and b, unit
    length overall), so cosine = a^2 * word overlap + b^2 * meaning. Names, numbers and
    identifiers still match exactly while paraphrases match too."""

    def __init__(
        self, semantic: Embedder, word: Embedder | None = None, semantic_weight: float = 0.75
    ) -> None:
        self.word = word or HashEmbedder()
        self.semantic = semantic
        self.b = math.sqrt(semantic_weight)
        self.a = math.sqrt(1.0 - semantic_weight)
        self.dim = self.word.dim + self.semantic.dim
        self.name = f"hybrid({self.word.name}+{self.semantic.name},{semantic_weight})"

    def embed(self, texts: list[str]) -> list[Vector]:
        ws = self.word.embed(texts)
        ss = self.semantic.embed(texts)
        return [
            [self.a * x for x in w] + [self.b * y for y in v] for w, v in zip(ws, ss, strict=True)
        ]


_CACHE: dict[str, Embedder] = {}


def make_embedder(spec: str) -> Embedder:
    """`hash` (default), `hash:1024`, `m2v[:<model>]`, `hybrid[:<model>]` (hash + model2vec),
    `fe[:<model>]` (fastembed / ONNX) or `st:<sentence-transformers model>`. Model-backed
    embedders are loaded once per process and reused."""
    if spec.startswith("hash"):
        return _make(spec)
    if spec not in _CACHE:
        _CACHE[spec] = _make(spec)
    return _CACHE[spec]


def _make(spec: str) -> Embedder:
    if spec == "fe" or spec.startswith("fe:"):
        return FastEmbedEmbedder(spec[3:] or "BAAI/bge-small-en-v1.5")
    if spec.startswith("st:"):
        return SentenceTransformerEmbedder(spec[3:])
    if spec.startswith("m2v"):
        _, _, model = spec.partition(":")
        return Model2VecEmbedder(model or "minishlab/potion-base-8M")
    if spec.startswith("hybrid"):
        spec, _, weight = spec.partition("@")
        _, _, model = spec.partition(":")
        return HybridEmbedder(
            Model2VecEmbedder(model or "minishlab/potion-base-8M"),
            semantic_weight=float(weight) if weight else 0.75,
        )
    if spec.startswith("hash"):
        _, _, dim = spec.partition(":")
        return HashEmbedder(int(dim) if dim else 512)
    raise ValueError(f"unknown embedder {spec!r}; use hash, m2v, hybrid, fe or st:<model>")
