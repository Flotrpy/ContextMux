"""Data models shared across the package."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

Status = Literal["open", "paused", "done"]
Role = Literal["user", "assistant", "system"]


class Message(BaseModel):
    id: int
    mid: str  # stable, human-readable id such as M-0042 (unique within a conversation)
    conversation: str
    space: str
    thread_id: int | None
    role: Role
    speaker: str
    text: str
    created: float
    pinned: bool = False


class ThreadCard(BaseModel):
    """The cover sheet of one topic thread."""

    id: int
    conversation: str
    space: str
    title: str
    owner: str
    goal: str = ""
    status: Status = "open"
    decisions: list[str] = Field(default_factory=list)
    open_questions: list[str] = Field(default_factory=list)
    entities: list[str] = Field(default_factory=list)
    last_active: float = 0.0
    last_mid: str | None = None
    n_messages: int = 0
    archived_at: float | None = None

    def one_line(self, short: bool = False) -> str:
        bits = [f"T{self.id} {self.title!r}", f"owner {self.owner}", self.status]
        if self.decisions and not short:
            bits.append(f"latest decision: {self.decisions[-1]}")
        return " | ".join(bits)

    def full(self, short: bool = False) -> str:
        lines = [
            f"T{self.id}: {self.title}",
            f"  owner: {self.owner}",
            f"  status: {self.status}",
        ]
        if self.goal:
            lines.append(f"  goal: {self.goal}")
        if self.decisions:
            lines.append("  decisions: " + "; ".join(self.decisions[-3 if short else -6 :]))
        if self.open_questions and not short:
            lines.append("  open questions: " + "; ".join(self.open_questions[-4:]))
        if self.entities:
            lines.append("  mentions: " + ", ".join(self.entities[: 5 if short else 10]))
        return "\n".join(lines)


class CardPatch(BaseModel):
    """Fields a helper model (or the chat model itself, through MCP) may change on a card."""

    title: str | None = None
    owner: str | None = None
    goal: str | None = None
    status: Status | None = None
    add_decisions: list[str] = Field(default_factory=list)
    add_open_questions: list[str] = Field(default_factory=list)
    resolve_questions: list[str] = Field(default_factory=list)
    add_entities: list[str] = Field(default_factory=list)


NoteKind = Literal["summary", "decision", "question", "fact", "note"]


class Note(BaseModel):
    """A long-term note, written when a thread is archived or when asked to remember."""

    id: int
    space: str
    owner: str | None
    kind: NoteKind
    text: str
    thread_id: int | None = None
    conversation: str | None = None
    entities: list[str] = Field(default_factory=list)
    source_mids: list[str] = Field(default_factory=list)
    created: float = 0.0


class RouteResult(BaseModel):
    thread_id: int
    created: bool
    score: float
    reason: str
    candidates: list[tuple[int, float]] = Field(default_factory=list)
