"""Context builder: packs the right thread, a map of the others, matching notes and pinned
items into a token budget."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

from .models import Message, Note, ThreadCard
from .text import estimate_tokens

PREAMBLE = (
    "This conversation is sorted into topic threads by ContextMux. Answer about the ACTIVE "
    "thread. Facts, decisions and owners from other threads belong to those threads: do not "
    "mix them up. Pinned items are always relevant."
)


OLDER_HEADER = "EARLIER IN THIS THREAD (found by search):"
CROSS_HEADER = "RELATED MESSAGES FROM OTHER THREADS (check the owner before using them):"


@dataclass
class ContextPackage:
    active: ThreadCard
    others: list[ThreadCard]
    pinned: list[str]
    recent: list[Message]
    older: list[Message]
    notes: list[Note]
    current: Message | None
    budget: int
    cross: list[tuple[Message, str]] = field(default_factory=list)
    dropped: int = 0
    short: bool = False  # compact map and card for small budgets
    route_reason: str = ""
    extra: dict[str, object] = field(default_factory=dict)

    # ------------------------------------------------------------ renderers
    def thread_map(self, short: bool | None = None) -> str:
        short = self.short if short is None else short
        lines = [f"ACTIVE  {self.active.one_line()}"]
        lines += [f"other   {c.one_line(short)}" for c in self.others]
        return "\n".join(lines)

    def system_text(self, *, include_preamble: bool = True) -> str:
        parts = []
        if include_preamble:
            parts.append(PREAMBLE)
        if self.pinned:
            parts.append("PINNED (never dropped):\n" + "\n".join(f"- {p}" for p in self.pinned))
        parts.append("THREAD MAP:\n" + self.thread_map())
        parts.append("ACTIVE THREAD CARD:\n" + self.active.full(self.short))
        if self.older:
            parts.append("\n".join([OLDER_HEADER, *_dated_lines(self.older)]))
        if self.notes:
            parts.append(
                "LONG-TERM NOTES (from earlier threads):\n"
                + "\n".join(_note_line(n) for n in self.notes)
            )
        if self.cross:
            lines = [CROSS_HEADER]
            group: list[Message] = []
            last = None
            for m, label in self.cross:
                if label != last:
                    lines += _dated_lines(group)
                    group = []
                    lines.append(f"{label}:")
                    last = label
                group.append(m)
            lines += _dated_lines(group)
            parts.append("\n".join(lines))
        return "\n\n".join(parts)

    def to_openai_messages(self, system_prompt: str | None = None) -> list[dict[str, str]]:
        """Messages ready for any OpenAI-compatible chat endpoint."""
        system = self.system_text()
        if system_prompt:
            system = system_prompt.rstrip() + "\n\n" + system
        out = [{"role": "system", "content": system}]
        for m in self.recent:
            out.append({"role": m.role, "content": m.text})
        if self.current is not None:
            out.append({"role": self.current.role, "content": self.current.text})
        return out

    def to_hook_text(self, *, include_pins: bool = False) -> str:
        """Compact text for agents that already hold the transcript (e.g. Claude Code):
        the map, the active card and recalled notes, without repeating recent messages."""
        parts = []
        if include_pins and self.pinned:
            parts.append("Pinned:\n" + "\n".join(f"- {p}" for p in self.pinned))
        # Hooks add no messages, so the map keeps each thread's latest decision.
        parts.append(f"Thread map ({self.route_reason}):\n{self.thread_map(short=False)}")
        if self.active.decisions or self.active.open_questions or self.active.goal:
            parts.append("Active card:\n" + self.active.full())
        if self.older:
            parts.append(
                "Earlier in this thread:\n"
                + "\n".join(f"[{m.mid}] {_clip(m.text, 300)}" for m in self.older)
            )
        if self.notes:
            parts.append("Recalled notes:\n" + "\n".join(_note_line(n) for n in self.notes))
        # The agent already holds this session's transcript, so only messages from
        # earlier sessions are new to it.
        earlier = [
            (m, label) for m, label in self.cross if m.conversation != self.active.conversation
        ]
        if earlier:
            parts.append(
                "Related messages from earlier sessions (check the owner):\n"
                + "\n".join(f"[{m.mid}, {label}] {_clip(m.text, 300)}" for m, label in earlier)
            )
        return "\n\n".join(parts)

    def tokens(self) -> int:
        return sum(estimate_tokens(m["content"]) for m in self.to_openai_messages())

    def message_ids(self) -> set[str]:
        """Every message id whose text reaches the model (used by the benchmark)."""
        ids = {m.mid for m in self.recent} | {m.mid for m in self.older}
        ids |= {m.mid for m, _ in self.cross}
        for n in self.notes:
            ids.update(n.source_mids)
        pinned_mids = self.extra.get("pinned_mids", [])
        if isinstance(pinned_mids, list):
            ids.update(str(x) for x in pinned_mids)
        return ids


def _clip(text: str, n: int) -> str:
    text = " ".join(text.split())
    return text if len(text) <= n else text[: n - 1] + "…"


def _date(m: Message) -> str:
    return datetime.fromtimestamp(m.created).strftime("%Y-%m-%d")


def _msg_line(m: Message) -> str:
    return f"[{m.mid}] {m.speaker}: {m.text}"


def _dated_lines(msgs: list[Message]) -> list[str]:
    """Message lines with a date line wherever the date changes."""
    out: list[str] = []
    last = None
    for m in msgs:
        d = _date(m)
        if d != last:
            out.append(f"({d})")
            last = d
        out.append(_msg_line(m))
    return out


def _cost(text: str) -> int:
    return estimate_tokens(text) + 1


def _note_line(n: Note) -> str:
    who = f" (owner {n.owner})" if n.owner else ""
    return f"- [{n.kind}{who}] {n.text}"


def pack(
    *,
    active: ThreadCard,
    others: list[ThreadCard],
    pinned: list[str],
    thread_msgs: list[Message],
    older_candidates: list[Message],
    notes: list[Note],
    current: Message | None,
    budget: int,
    map_max: int = 12,
    cross: list[tuple[Message, str]] | None = None,
    cross_max: int = 40,
    recent_share: float = 0.5,
    older_share: float = 0.6,
    mixed: list[tuple[Message, str | None]] | None = None,
    short_below: int = 0,
) -> ContextPackage:
    """Fill the budget in priority order: pinned items, map and card, the newest messages of
    the active thread (`recent_share` of what is left when there is more to add), search hits
    from older parts of the thread, long-term notes, then related messages from other threads
    and earlier sessions. Pinned items are never dropped, even past the budget."""
    short = budget < short_below
    if short:
        map_max = min(map_max, max(2, budget // 300))
    others = others[:map_max]
    cross = cross or []
    pkg = ContextPackage(
        active=active,
        others=others,
        pinned=pinned,
        recent=[],
        older=[],
        notes=[],
        current=current,
        budget=budget,
        short=short,
    )
    used = estimate_tokens(pkg.system_text()) + (estimate_tokens(current.text) if current else 0)
    left = max(0, budget - used)

    more = bool(older_candidates or notes or cross or mixed)
    recent_budget = int(left * recent_share) if more else left
    recent: list[Message] = []
    cur_id = current.id if current else None
    for m in reversed(thread_msgs):
        if m.id == cur_id:
            continue
        t = estimate_tokens(m.text) + 4
        if t > recent_budget:
            break
        recent.append(m)
        recent_budget -= t
        left -= t
    recent.reverse()
    seen = {m.id for m in recent}
    dropped = sum(1 for m in thread_msgs if m.id not in seen and m.id != cur_id)
    if cur_id is not None:
        seen.add(cur_id)

    older: list[Message] = []
    kept_cross: list[tuple[Message, str]] = []
    labels_used: set[str] = set()
    dates_used: set[tuple[str | None, str]] = set()
    for m, mlabel in mixed or []:
        if m.id in seen:
            continue
        t = _cost(_msg_line(m))
        dkey = (mlabel, _date(m))
        t += 0 if dkey in dates_used else _cost(f"({dkey[1]})")
        if mlabel is None:
            t += 0 if older else _cost(OLDER_HEADER) + 1
        else:
            if len(kept_cross) >= cross_max:
                continue
            t += 0 if kept_cross else _cost(CROSS_HEADER) + 1
            t += 0 if mlabel in labels_used else _cost(mlabel + ":")
        if t > left:
            continue
        if mlabel is None:
            older.append(m)
        else:
            kept_cross.append((m, mlabel))
            labels_used.add(mlabel)
        dates_used.add(dkey)
        seen.add(m.id)
        left -= t
    for m in older_candidates:
        if m.id in seen:
            continue
        t = estimate_tokens(m.text) + 12
        if t > left * older_share:
            continue
        older.append(m)
        seen.add(m.id)
        left -= t
    older.sort(key=lambda m: m.id)

    kept_notes: list[Note] = []
    for n in notes:
        t = estimate_tokens(n.text) + 8
        if t > left:
            continue
        kept_notes.append(n)
        left -= t

    for m, label in cross:
        if len(kept_cross) >= cross_max:
            break
        if m.id in seen:
            continue
        t = _cost(_msg_line(m)) + _cost(f"({_date(m)})")
        t += 0 if kept_cross else _cost(CROSS_HEADER) + 1
        t += 0 if label in labels_used else _cost(label + ":")
        if t > left:
            continue
        kept_cross.append((m, label))
        labels_used.add(label)
        seen.add(m.id)
        left -= t
    kept_cross.sort(key=lambda x: (x[0].thread_id or 0, x[0].id))

    pkg.recent, pkg.older, pkg.notes, pkg.cross = recent, older, kept_notes, kept_cross
    pkg.dropped = dropped - len(older)
    return pkg
