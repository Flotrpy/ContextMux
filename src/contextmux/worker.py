"""A warm background worker for Claude Code hooks.

Each hook is a new process. With a neural search model, loading it on every prompt costs
about a second. The worker is a small local process that keeps the models loaded: hooks send
it their JSON and print what it returns. If the worker is not running, is from another
version or settings, or fails, the hook runs in its own process as before and starts a
worker for next time. The worker listens on 127.0.0.1 only, checks a random token that is
stored in a file only the user can read, handles one request at a time, and exits after
`worker_idle_minutes` without requests.
"""

from __future__ import annotations

import contextlib
import hashlib
import json
import os
import secrets
import socket
import socketserver
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Any

from . import __version__
from .config import Settings, default_home

MAX_REQUEST = 4 * 1024 * 1024


def info_path() -> Path:
    return default_home() / "worker.json"


def env_signature() -> str:
    """Settings come from CONTEXTMUX_* variables; a worker only serves hooks whose
    variables match its own."""
    items = sorted((k, v) for k, v in os.environ.items() if k.startswith("CONTEXTMUX_"))
    return hashlib.sha1(json.dumps(items).encode()).hexdigest()[:16]


def wanted(settings: Settings) -> bool:
    """Use a worker only when loading models is slow (neither embedder is `hash`)."""
    if settings.worker == "on":
        return True
    if settings.worker == "off":
        return False
    from .embed import neural_available

    if settings.reranker or not settings.embedder.startswith("hash"):
        return True
    r = settings.retrieval_embedder
    if r == "auto":
        return neural_available()
    return bool(r) and not r.startswith("hash")


# ------------------------------------------------------------------ client
def call(event: str, raw: str, timeout: float = 25.0) -> str | None:
    """Send one hook to a running worker. Returns its output, or None to run locally."""
    try:
        info = json.loads(info_path().read_text())
    except (OSError, ValueError):
        return None
    if info.get("version") != __version__ or info.get("env") != env_signature():
        return None
    req = json.dumps({"token": info.get("token"), "event": event, "raw": raw}).encode()
    try:
        with socket.create_connection(("127.0.0.1", int(info["port"])), timeout=0.5) as s:
            s.settimeout(timeout)
            s.sendall(req + b"\n")
            buf = b""
            while not buf.endswith(b"\n"):
                chunk = s.recv(65536)
                if not chunk:
                    break
                buf += chunk
        resp = json.loads(buf.decode())
    except (OSError, ValueError, KeyError):
        return None
    if not resp.get("ok"):
        return None
    return str(resp.get("out", ""))


def spawn() -> None:
    """Start a worker in the background (detached), if none is starting already."""
    home = default_home()
    home.mkdir(parents=True, exist_ok=True)
    lock = home / "worker.starting"
    try:
        if lock.exists() and time.time() - lock.stat().st_mtime < 60:
            return
        lock.write_text(str(os.getpid()))
    except OSError:
        return
    kwargs: dict[str, Any] = {
        "stdin": subprocess.DEVNULL,
        "stdout": subprocess.DEVNULL,
        "stderr": subprocess.DEVNULL,
        "close_fds": True,
    }
    if os.name == "nt":
        kwargs["creationflags"] = 0x00000008 | 0x00000200  # DETACHED | NEW_PROCESS_GROUP
    else:
        kwargs["start_new_session"] = True
    with contextlib.suppress(OSError):
        subprocess.Popen([sys.executable, "-m", "contextmux", "worker"], **kwargs)


# ------------------------------------------------------------------ server
class _Handler(socketserver.StreamRequestHandler):
    def handle(self) -> None:
        server: _Server = self.server  # type: ignore[assignment]
        line = self.rfile.readline(MAX_REQUEST)
        try:
            req = json.loads(line.decode())
            if not secrets.compare_digest(str(req.get("token")), server.token):
                raise PermissionError("bad token")
            from .claude.hooks import HANDLERS, run

            event = str(req["event"])
            if event not in HANDLERS:
                raise ValueError(event)
            out = run(event, str(req.get("raw", "")))
            resp = {"ok": True, "out": out}
        except Exception as exc:  # the client falls back to running the hook itself
            resp = {"ok": False, "error": type(exc).__name__}
        server.last = time.time()
        self.wfile.write(json.dumps(resp).encode() + b"\n")


class _Server(socketserver.TCPServer):
    allow_reuse_address = True
    token = ""
    last = 0.0


def serve(idle_minutes: float | None = None) -> None:
    settings = Settings.from_env()
    idle = (idle_minutes if idle_minutes is not None else settings.worker_idle_minutes) * 60
    srv = _Server(("127.0.0.1", 0), _Handler)
    srv.token = secrets.token_hex(16)
    srv.last = time.time()
    # Load the models once, before announcing the worker.
    from .embed import make_embedder, resolve_spec

    make_embedder(settings.embedder)
    spec = resolve_spec(settings.retrieval_embedder)
    if spec:
        make_embedder(spec)
    if settings.reranker:
        from .rerank import get_reranker

        get_reranker(settings.reranker)
    path = info_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(
        json.dumps(
            {
                "port": srv.server_address[1],
                "token": srv.token,
                "pid": os.getpid(),
                "version": __version__,
                "env": env_signature(),
            }
        )
    )
    with contextlib.suppress(OSError):
        os.chmod(tmp, 0o600)
    os.replace(tmp, path)
    with contextlib.suppress(OSError):
        (path.parent / "worker.starting").unlink()

    def watchdog() -> None:
        while True:
            time.sleep(5)
            if time.time() - srv.last > idle:
                srv.shutdown()
                return

    threading.Thread(target=watchdog, daemon=True).start()
    try:
        srv.serve_forever(poll_interval=0.5)
    finally:
        srv.server_close()
        try:
            if json.loads(path.read_text()).get("pid") == os.getpid():
                path.unlink()
        except (OSError, ValueError):
            pass
