"""Settings, read from CONTEXTMUX_* environment variables with sensible local defaults."""

from __future__ import annotations

import os
from pathlib import Path

from pydantic import BaseModel, Field


def default_home() -> Path:
    return Path(os.environ.get("CONTEXTMUX_HOME", Path.home() / ".contextmux"))


class Settings(BaseModel):
    db_path: Path = Field(default_factory=lambda: default_home() / "memory.db")
    embedder: str = "hash"
    # Embedder for search keys. "auto": a local ONNX model (bge-base-en-v1.5) when the
    # `neural` extra is installed, else the same as `embedder`. "" = same as `embedder`.
    retrieval_embedder: str = "auto"
    reranker: str = ""  # cross-encoder model for reranking (`neural` extra); empty = off
    rerank_k: int = 40  # candidates the reranker reorders
    rerank_mode: str = "fuse"  # "fuse" (RRF with first stage) or "replace"
    speaker: str = "user"
    worker: str = "auto"  # warm hook worker: auto (only with neural models), on, off
    worker_idle_minutes: float = 30.0

    # Router
    join_threshold: float = 0.30
    new_threshold: float = 0.26
    tie_margin: float = 0.04
    recent_window: int = 6
    owner_bonus: float = 0.10
    owner_penalty: float = 0.35
    entity_bonus: float = 0.06
    shift_penalty: float = 0.12
    recency_bonus: float = 0.05
    stick_margin: float = 0.20

    # Thread cards
    card_update_every: int = 4
    idle_minutes: float = 120.0

    # Context building
    budget_tokens: int = 4000
    hook_budget_tokens: int = 900
    map_max_threads: int = 5
    short_below: int = 1500  # budgets under this get a shorter map and card
    # Retrieval (contextual keys: Anthropic "contextual retrieval"; LongMemEval key expansion)
    contextual_keys: bool = True
    cross_thread: bool = True
    cross_k: int = 400
    recent_share: float = 0.2
    unified: bool = True  # rank thread and cross-thread hits in one list
    thread_weight: float = 0.0  # extra weight of active-thread rankings in that list
    speaker_boost: float = 0.5  # extra weight for messages by the one speaker a query names
    neighbor_weight: float = 0.6  # share of a hit's score given to the turns around it
    neighbor_window: int = 1  # how many turns on each side (weight decays per step)
    pool_k: int = 400  # candidates per ranking in the unified search
    thread_k: int = 12  # older messages of the active thread found by search
    older_share: float = 1.0  # most of the remaining budget one older message may take
    cross_min_score: float = 0.15
    cross_scan: int = 3000  # newest messages scanned by vector; keywords search all

    # Optional helper LLM (any OpenAI-compatible endpoint; Ollama by default). Off unless set.
    helper_base_url: str | None = None
    helper_model: str = "qwen2.5:3b"
    helper_timeout: float = 20.0

    # Upstream chat model for `contextmux chat` and `contextmux serve`.
    upstream_base_url: str = "http://localhost:11434/v1"
    upstream_model: str = "qwen2.5:3b"

    @classmethod
    def from_env(cls, **overrides: object) -> Settings:
        data: dict[str, object] = {}
        for name, field in cls.model_fields.items():
            raw = os.environ.get("CONTEXTMUX_" + name.upper())
            if raw is None:
                continue
            ann = field.annotation
            if ann in (int,):
                data[name] = int(raw)
            elif ann in (float,):
                data[name] = float(raw)
            else:
                data[name] = raw
        if "CONTEXTMUX_DB" in os.environ:
            data["db_path"] = os.environ["CONTEXTMUX_DB"]
        data.update({k: v for k, v in overrides.items() if v is not None})
        return cls.model_validate(data)
