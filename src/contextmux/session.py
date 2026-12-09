"""Finding the current project ("space") and session, shared by hooks, MCP server and CLI.

Claude Code hooks know the session id; the MCP server does not. Hooks therefore write a small
state file per project, and the MCP server and CLI read it to act on the same session.
"""

from __future__ import annotations

import hashlib
import json
import os
import time
from pathlib import Path

from .config import default_home


def project_root(start: str | Path | None = None) -> str:
    """The git root above `start` (or the directory itself), as an absolute path string."""
    p = Path(start or os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd()).expanduser()
    try:
        p = p.resolve()
    except OSError:
        p = p.absolute()
    for cand in (p, *p.parents):
        if (cand / ".git").exists():
            return str(cand)
    return str(p)


def current_space(start: str | Path | None = None) -> str:
    return os.environ.get("CONTEXTMUX_SPACE") or project_root(start)


def _state_path(space: str) -> Path:
    key = hashlib.sha1(space.encode("utf-8")).hexdigest()[:16]
    return default_home() / "state" / f"{key}.json"


def write_state(space: str, session_id: str, **extra: object) -> None:
    path = _state_path(space)
    path.parent.mkdir(parents=True, exist_ok=True)
    data = {"space": space, "session_id": session_id, "updated": time.time(), **extra}
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data))
    tmp.replace(path)


def read_state(space: str) -> dict[str, object]:
    try:
        return dict(json.loads(_state_path(space).read_text()))
    except (OSError, ValueError):
        return {}


def current_conversation(space: str, fallback: str = "default") -> str:
    """The latest Claude Code session in this project, else `fallback`."""
    if os.environ.get("CONTEXTMUX_CONVERSATION"):
        return os.environ["CONTEXTMUX_CONVERSATION"]
    sid = read_state(space).get("session_id")
    return str(sid) if sid else fallback
