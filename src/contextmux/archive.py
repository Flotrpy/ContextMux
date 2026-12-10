"""Archiver: turns a finished or idle thread into long-term notes linked by entities."""

from __future__ import annotations

import time

from .embed import Embedder
from .models import ThreadCard
from .store import Store
from .text import decision_sentences, extract_entities


def archive_thread(store: Store, embedder: Embedder, card: ThreadCard) -> list[int]:
    """Write notes for a thread (replacing any earlier notes for it). Returns note ids."""
    store.delete_thread_notes(card.id)
    msgs = store.thread_messages(card.id)
    if not msgs:
        return []
    text_all = "\n".join(m.text for m in msgs)
    ents = list(dict.fromkeys(card.entities + extract_entities(text_all, limit=10)))[:16]

    items: list[tuple[str, str, list[str]]] = []  # (kind, text, source mids)

    def _s(text: str) -> str:
        return text.strip().rstrip(".!?;: ")

    summary = f"Thread '{_s(card.title)}' (owner {card.owner}, {card.status})."
    if card.goal:
        summary += f" Goal: {_s(card.goal)}."
    if card.decisions:
        summary += " Decided: " + "; ".join(_s(d) for d in card.decisions[-4:]) + "."
    items.append(("summary", summary, []))  # a summary does not carry any whole message

    # Each decision becomes its own note, with the message ids it came from.
    for d in card.decisions:
        src = [m.mid for m in msgs if d[:40].lower() in m.text.lower()][:3]
        items.append(("decision", d, src))
    # Facts stated by the user in this thread that read like decisions but missed the card.
    for m in msgs:
        if m.role != "user":
            continue
        for d in decision_sentences(m.text):
            if not any(d.lower() == x.lower() for x in card.decisions):
                items.append(("fact", d, [m.mid]))
    for q in card.open_questions:
        items.append(("question", q, []))

    vecs = embedder.embed([t for _, t, _ in items])
    ids = []
    for (kind, text, src), vec in zip(items, vecs, strict=True):
        note_ents = [e for e in ents if e.lower() in text.lower()] or ents[:4]
        ids.append(
            store.add_note(
                space=card.space,
                owner=card.owner,
                kind=kind,
                text=text,
                vec=vec,
                entities=note_ents,
                thread_id=card.id,
                conversation=card.conversation,
                source_mids=src,
            )
        )
    card.archived_at = time.time()
    store.save_card(card)
    return ids
