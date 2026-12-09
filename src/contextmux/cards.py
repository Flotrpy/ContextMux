"""Thread cards: a short structured record per thread, kept up to date as messages arrive."""

from __future__ import annotations

import json
import re

from pydantic import ValidationError

from .llm import LLM, extract_json
from .models import CardPatch, Message, ThreadCard
from .text import (
    decision_sentences,
    explicit_owner,
    extract_entities,
    first_sentence,
    goal_sentence,
    question_sentences,
)

MAX_DECISIONS = 12
MAX_QUESTIONS = 6
MAX_ENTITIES = 16


_FILLER = re.compile(
    r"^(?:(?:separately|also|ok(?:ay)?|so|btw|by the way|on another note|anyway|hey|hi|"
    r"switching gears|new topic|unrelated)[,:;.!\s-]+)+",
    re.IGNORECASE,
)


def new_card_fields(text: str, speaker: str) -> dict[str, str]:
    """Title, owner and goal for a thread started by `text`."""
    title = _FILLER.sub("", text.strip()) or text.strip()
    title = title[:1].upper() + title[1:]
    return {
        "title": first_sentence(title, 60),
        "owner": explicit_owner(text) or speaker,
        "goal": goal_sentence(title) if title else "",
    }


def _add_unique(items: list[str], new: list[str], cap: int) -> list[str]:
    seen = {i.lower() for i in items}
    for n in new:
        n = n.strip()
        if n and n.lower() not in seen:
            items.append(n)
            seen.add(n.lower())
    return items[-cap:]


def apply_patch(card: ThreadCard, patch: CardPatch) -> ThreadCard:
    c = card.model_copy(deep=True)
    if patch.title:
        c.title = patch.title.strip()[:80]
    if patch.owner:
        c.owner = patch.owner.strip()
    if patch.goal:
        c.goal = patch.goal.strip()[:200]
    if patch.status:
        c.status = patch.status
    c.decisions = _add_unique(c.decisions, patch.add_decisions, MAX_DECISIONS)
    resolved = {q.lower().strip() for q in patch.resolve_questions}
    c.open_questions = [q for q in c.open_questions if q.lower().strip() not in resolved]
    c.open_questions = _add_unique(c.open_questions, patch.add_open_questions, MAX_QUESTIONS)
    c.entities = _add_unique(c.entities, patch.add_entities, MAX_ENTITIES)
    return c


def heuristic_patch(msg: Message) -> CardPatch:
    """Cheap, model-free card update from one message."""
    patch = CardPatch(
        add_decisions=decision_sentences(msg.text) if msg.role == "user" else [],
        add_entities=extract_entities(msg.text, limit=6),
    )
    if msg.role == "user":
        patch.add_open_questions = question_sentences(msg.text)[:2]
    return patch


CARD_PROMPT = """You maintain a short record (a "thread card") for one topic in a chat.
Current card (JSON):
{card}

Newest messages in this thread:
{messages}

Return JSON only, with any of these keys you want to change:
{{"title": str, "owner": str, "goal": str, "status": "open"|"paused"|"done",
"add_decisions": [str], "add_open_questions": [str], "resolve_questions": [str],
"add_entities": [str]}}
Keep every string under 20 words. Only record decisions that were actually made."""


def llm_patch(helper: LLM, card: ThreadCard, recent: list[Message]) -> CardPatch | None:
    """Ask a small helper model for a card update; returns None if the reply is unusable."""
    card_json = json.dumps(
        card.model_dump(
            include={"title", "owner", "goal", "status", "decisions", "open_questions", "entities"}
        ),
        ensure_ascii=False,
    )
    lines = "\n".join(f"[{m.mid}] {m.speaker}: {m.text[:500]}" for m in recent)
    prompt = CARD_PROMPT.format(card=card_json, messages=lines)
    try:
        reply = helper.complete([{"role": "user", "content": prompt}], json_mode=True)
        return CardPatch.model_validate(extract_json(reply))
    except (ValidationError, Exception):
        return None
