"""Install ContextMux into Claude Code without the plugin system (for pip/uv installs).

Writes the hooks into a Claude Code settings file and registers the MCP server. Every entry
it writes contains "contextmux hook" or the server name, so `uninstall` can find them again.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

EVENTS = {
    "SessionStart": ("session-start", 120),
    "UserPromptSubmit": ("user-prompt", 30),
    "Stop": ("stop", 30),
    "PreCompact": ("pre-compact", 30),
    "SessionEnd": ("session-end", 30),
}


def _base_command() -> str:
    exe = shutil.which("contextmux")
    if exe:
        return f'"{exe}"'
    return f'"{sys.executable}" -m contextmux'


def settings_path(scope: str, project: Path) -> Path:
    if scope == "user":
        return Path.home() / ".claude" / "settings.json"
    if scope == "local":
        return project / ".claude" / "settings.local.json"
    return project / ".claude" / "settings.json"


def _is_ours(entry: dict[str, Any]) -> bool:
    return any(
        "contextmux" in str(h.get("command", "")) and " hook " in str(h.get("command", ""))
        for h in entry.get("hooks", [])
    )


def install_hooks(path: Path, base: str | None = None) -> dict[str, Any]:
    base = base or _base_command()
    data: dict[str, Any] = json.loads(path.read_text()) if path.exists() else {}
    hooks = data.setdefault("hooks", {})
    for event, (name, timeout) in EVENTS.items():
        entries = [e for e in hooks.get(event, []) if not _is_ours(e)]
        entries.append(
            {"hooks": [{"type": "command", "command": f"{base} hook {name}", "timeout": timeout}]}
        )
        hooks[event] = entries
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2) + "\n")
    return data


def uninstall_hooks(path: Path) -> bool:
    if not path.exists():
        return False
    data = json.loads(path.read_text())
    hooks = data.get("hooks", {})
    changed = False
    for event in list(hooks):
        kept = [e for e in hooks[event] if not _is_ours(e)]
        changed |= len(kept) != len(hooks[event])
        if kept:
            hooks[event] = kept
        else:
            del hooks[event]
    if not hooks:
        data.pop("hooks", None)
    path.write_text(json.dumps(data, indent=2) + "\n")
    return changed


def mcp_command() -> tuple[str, list[str]]:
    exe = shutil.which("contextmux")
    return (exe, ["mcp"]) if exe else (sys.executable, ["-m", "contextmux", "mcp"])


def install_mcp(scope: str, project: Path) -> str:
    cmd, args = mcp_command()
    if scope == "project":
        path = project / ".mcp.json"
        data: dict[str, Any] = json.loads(path.read_text()) if path.exists() else {}
        data.setdefault("mcpServers", {})["contextmux"] = {"command": cmd, "args": args}
        path.write_text(json.dumps(data, indent=2) + "\n")
        return f"registered MCP server in {path}"
    claude = shutil.which("claude")
    argv = ["claude", "mcp", "add", "--scope", scope, "contextmux", "--", cmd, *args]
    if claude is None:
        return "Claude Code CLI not found; register the MCP server with:\n  " + " ".join(argv)
    res = subprocess.run(argv, capture_output=True, text=True)
    if res.returncode != 0:
        return f"`{' '.join(argv)}` failed: {res.stderr.strip() or res.stdout.strip()}"
    return f"registered MCP server with scope {scope}"


def uninstall_mcp(scope: str, project: Path) -> str:
    if scope == "project":
        path = project / ".mcp.json"
        if path.exists():
            data = json.loads(path.read_text())
            data.get("mcpServers", {}).pop("contextmux", None)
            path.write_text(json.dumps(data, indent=2) + "\n")
        return f"removed MCP server from {path}"
    if shutil.which("claude"):
        subprocess.run(
            ["claude", "mcp", "remove", "--scope", scope, "contextmux"],
            capture_output=True,
            text=True,
        )
        return f"removed MCP server (scope {scope})"
    return "Claude Code CLI not found; run: claude mcp remove contextmux"
