"""Router: decides which topic thread a new message belongs to, or starts a new one."""

from __future__ import annotations

import time

from .config import Settings
from .embed import Vector, cosine, mean
from .llm import LLM, extract_json
from .models import RouteResult, ThreadCard
from .store import Store
from .text import (
    content_tokens,
    explicit_owner,
    extract_entities,
    is_low_content,
    message_owner,
    topic_return,
    topic_shift,
)


class Router:
    def __init__(self, store: Store, settings: Settings, helper: LLM | None = None) -> None:
        self.store = store
        self.s = settings
        self.helper = helper

    def score(self, text: str, vec: Vector, card: ThreadCard, speaker: str = "user") -> float:
        """Similarity of a message to a thread: centroid, recent messages, entities, owner."""
        centroid = self.store.thread_centroid(card.id)
        recent = self.store.thread_vectors(card.id, self.s.recent_window)
        c = cosine(vec, centroid) if centroid else 0.0
        r = max((cosine(vec, v) for v in recent), default=0.0)
        score = 0.5 * c + 0.5 * r

        ents = {e.lower() for e in extract_entities(text)}
        card_ents = {e.lower() for e in card.entities}
        title_toks = set(content_tokens(card.title))
        shared = len(ents & card_ents) + len(set(content_tokens(text)) & title_toks) * 0.5
        score += min(2.0, shared) * self.s.entity_bonus

        named = explicit_owner(text)
        owner = message_owner(text, speaker)
        if owner is not None:
            if owner.lower() != card.owner.lower():
                score -= self.s.owner_penalty
            elif named is not None:
                # Only a named person earns a bonus; "my" alone is too common to mean much.
                score += self.s.owner_bonus
        return score

    def route(
        self,
        text: str,
        vec: Vector,
        *,
        conversation: str,
        last_thread: int | None,
        speaker: str = "user",
        now: float | None = None,
    ) -> tuple[RouteResult, list[ThreadCard]]:
        now = now if now is not None else time.time()
        cards = [c for c in self.store.threads(conversation=conversation) if c.status != "done"]
        if not cards:
            return RouteResult(thread_id=-1, created=True, score=0.0, reason="first message"), []

        shift = topic_shift(text) and not topic_return(text)
        if (
            last_thread is not None
            and is_low_content(text)
            and not shift
            and any(c.id == last_thread for c in cards)
        ):
            return RouteResult(
                thread_id=last_thread,
                created=False,
                score=1.0,
                reason="short follow-up continues the last thread",
            ), cards

        penalty = self.s.shift_penalty if shift else 0.0

        def total(c: ThreadCard) -> float:
            s = self.score(text, vec, c, speaker) - penalty
            return s + (self.s.recency_bonus if c.id == last_thread and not shift else 0.0)

        named = explicit_owner(text)
        if named is not None and not any(c.owner.lower() == named.lower() for c in cards):
            return RouteResult(
                thread_id=-1, created=True, score=0.0, reason=f"new person named ({named})"
            ), cards

        scored = sorted(((total(c), c) for c in cards), key=lambda x: -x[0])
        candidates = [(c.id, round(s, 4)) for s, c in scored[:5]]
        best_s, best = scored[0]
        second_s = scored[1][0] if len(scored) > 1 else -1.0

        # Conversations are sticky: if the last thread is nearly as good as the best and
        # nothing names an owner or signals a new topic, stay where we are.
        last = next(((s, c) for s, c in scored if c.id == last_thread), None)
        who = message_owner(text, speaker)
        if (
            last is not None
            and last[1].id != best.id
            and not shift
            and (who is None or who.lower() == last[1].owner.lower())
            and best_s - last[0] < self.s.stick_margin
            and last[0] >= self.s.new_threshold
        ):
            return RouteResult(
                thread_id=last[1].id,
                created=False,
                score=last[0],
                reason="close to the best match; staying in the last thread",
                candidates=candidates,
            ), cards

        close = best_s - second_s < self.s.tie_margin
        if best_s >= self.s.join_threshold and not close:
            return RouteResult(
                thread_id=best.id,
                created=False,
                score=best_s,
                reason="clear match",
                candidates=candidates,
            ), cards
        if best_s < self.s.new_threshold:
            return RouteResult(
                thread_id=-1,
                created=True,
                score=best_s,
                reason="no thread is similar enough",
                candidates=candidates,
            ), cards

        if shift and not self.helper:
            return RouteResult(
                thread_id=-1,
                created=True,
                score=best_s,
                reason="topic change signalled, weak match",
                candidates=candidates,
            ), cards
        pick = self._tie_break(text, [c for _, c in scored[:2]]) if self.helper else None
        if pick == "new":
            return RouteResult(
                thread_id=-1,
                created=True,
                score=best_s,
                reason="helper model chose a new thread",
                candidates=candidates,
            ), cards
        if isinstance(pick, int):
            chosen = next(c for c in cards if c.id == pick)
            s = next(s for s, c in scored if c.id == pick)
            return RouteResult(
                thread_id=chosen.id,
                created=False,
                score=s,
                reason="helper model tie-break",
                candidates=candidates,
            ), cards
        return RouteResult(
            thread_id=best.id,
            created=False,
            score=best_s,
            reason="best candidate in the grey zone",
            candidates=candidates,
        ), cards

    def _tie_break(self, text: str, options: list[ThreadCard]) -> int | str | None:
        assert self.helper is not None
        listing = "\n".join(c.full() for c in options)
        prompt = (
            "A new chat message must be filed under one topic thread.\n"
            f"Threads:\n{listing}\n\nMessage: {text!r}\n\n"
            'Answer with JSON only: {"thread": <thread number>} or {"thread": "new"}.'
        )
        try:
            reply = self.helper.complete([{"role": "user", "content": prompt}], json_mode=True)
        except Exception:
            return None
        val = extract_json(reply).get("thread")
        if val == "new":
            return "new"
        try:
            tid = int(str(val).lstrip("Tt"))
        except (TypeError, ValueError):
            return None
        return tid if any(c.id == tid for c in options) else None

    def update_centroid(self, thread_id: int) -> None:
        vecs = self.store.thread_vectors(thread_id, 50)
        self.store.set_thread_centroid(thread_id, mean(vecs))
