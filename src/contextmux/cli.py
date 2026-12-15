"""Command line interface: `contextmux --help`."""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path

from . import __version__
from .config import Settings
from .keeper import Keeper
from .session import current_conversation, current_space, project_root


def _keeper(args: argparse.Namespace, fallback_conv: str = "cli") -> Keeper:
    s = Settings.from_env(db_path=args.db)
    space = args.space or current_space()
    conv = args.conversation or current_conversation(space, fallback_conv)
    return Keeper(space=space, conversation=conv, settings=s)


# ----------------------------------------------------------------- commands
def cmd_threads(args: argparse.Namespace) -> None:
    with _keeper(args) as k:
        cards = k.threads(all_conversations=args.all)
        if not cards:
            print(f"No threads in {k.space} (session {k.conversation}).")
            return
        active = k.last_thread_id
        for c in cards:
            print(("* " if c.id == active else "  ") + c.one_line())


def cmd_show(args: argparse.Namespace) -> None:
    with _keeper(args) as k:
        card = k.thread(args.thread_id)
        if card is None:
            sys.exit(f"thread {args.thread_id} not found")
        print(card.full())
        print()
        for m in k.thread_messages(card.id, limit=args.messages):
            print(f"[{m.mid}] {m.speaker}: {m.text}")


def cmd_recall(args: argparse.Namespace) -> None:
    with _keeper(args) as k:
        hits = k.recall(" ".join(args.query), owner=args.owner, limit=args.limit)
        if not hits:
            print("Nothing relevant.")
        for n, score in hits:
            who = f" / {n.owner}" if n.owner else ""
            print(f"{score:.4f}  [{n.kind}{who}] {n.text}")


def cmd_remember(args: argparse.Namespace) -> None:
    with _keeper(args) as k:
        nid = k.remember(" ".join(args.text), kind=args.kind, owner=args.owner)
        print(f"Saved note {nid}.")


def cmd_pin(args: argparse.Namespace) -> None:
    with _keeper(args) as k:
        pid = k.pin(" ".join(args.text) or None, mid=args.message, project_wide=args.project)
        print(f"Pinned as P{pid}.")


def cmd_pins(args: argparse.Namespace) -> None:
    with _keeper(args) as k:
        for i, t, src in k.pins():
            print(f"P{i}: {t}" + (f"  (from {src})" if src else ""))


def cmd_unpin(args: argparse.Namespace) -> None:
    with _keeper(args) as k:
        print("Removed." if k.unpin(args.pin_id) else "No such pin.")


def cmd_close(args: argparse.Namespace) -> None:
    with _keeper(args) as k:
        ids = k.close_thread(args.thread_id)
        print(f"Archived into {len(ids)} notes." if ids else "Nothing to close.")


def cmd_export(args: argparse.Namespace) -> None:
    with _keeper(args) as k:
        text = json.dumps(k.export(), indent=2, default=str)
    if args.output:
        Path(args.output).write_text(text)
        print(f"Wrote {args.output}")
    else:
        print(text)


def cmd_import(args: argparse.Namespace) -> None:
    try:
        text = sys.stdin.read() if args.file == "-" else Path(args.file).read_text()
        data = json.loads(text)
    except (OSError, json.JSONDecodeError) as e:
        sys.exit(f"cannot read {args.file}: {e}")
    with _keeper(args) as k:
        try:
            c = k.import_memory(data, dry_run=args.dry_run)
        except ValueError as e:
            sys.exit(str(e))
        verb = "Would add" if args.dry_run else "Added"
        print(
            f"{verb} {c['notes_added']} notes and {c['pins_added']} pins to space {k.space}; "
            f"skipped {c['notes_duplicate'] + c['pins_duplicate']} duplicates"
            f" and {c['notes_invalid'] + c['pins_invalid']} invalid entries."
        )


def cmd_reset(args: argparse.Namespace) -> None:
    if not args.yes:
        sys.exit("This deletes stored memory. Re-run with --yes to confirm.")
    with _keeper(args) as k:
        k.reset(everything=args.everything)
        print("Deleted all memory." if args.everything else f"Deleted memory for {k.space}.")


def cmd_status(args: argparse.Namespace) -> None:
    with _keeper(args) as k:
        print(f"contextmux {__version__}")
        print(f"database: {k.store.path}")
        print(f"space:    {k.space}")
        print(f"session:  {k.conversation}")
        print(f"embedder: {k.embedder.name}")
        print(k.summary_line())


def cmd_hook(args: argparse.Namespace) -> None:
    raw = sys.stdin.read()
    from . import worker

    if worker.wanted(Settings.from_env()):
        out = worker.call(args.event, raw)
        if out is not None:
            if out:
                sys.stdout.write(out)
            return
        worker.spawn()
        # The worker downloads models; a hook running on its own never waits for that.
        from . import embed

        embed.ALLOW_DOWNLOAD = False
    from .claude.hooks import run

    out = run(args.event, raw)
    if out:
        sys.stdout.write(out)


def cmd_worker(args: argparse.Namespace) -> None:
    from .worker import serve

    serve(args.idle_minutes)


def cmd_mcp(args: argparse.Namespace) -> None:
    from .mcp_server import main

    main()


def cmd_serve(args: argparse.Namespace) -> None:
    try:
        import uvicorn

        from .server import create_app
    except ImportError:
        sys.exit("The proxy needs extra packages: pip install 'contextmux[server]'")
    s = Settings.from_env(
        db_path=args.db, upstream_base_url=args.upstream, upstream_model=args.model
    )
    uvicorn.run(create_app(s, space=args.space or "proxy"), host=args.host, port=args.port)


def cmd_chat(args: argparse.Namespace) -> None:
    from .llm import OpenAICompatLLM

    s = Settings.from_env(
        db_path=args.db, upstream_base_url=args.base_url, upstream_model=args.model
    )
    conv = args.conversation or "chat-" + datetime.now().strftime("%Y%m%d-%H%M%S")
    k = Keeper(space=args.space or "chat", conversation=conv, settings=s, speaker=args.speaker)
    llm = OpenAICompatLLM(s.upstream_base_url, s.upstream_model, timeout=300)
    print(f"ContextMux chat with {s.upstream_model} at {s.upstream_base_url}")
    print("Commands: /threads  /recall <q>  /pin <text>  /close  /quit")
    with k:
        while True:
            try:
                text = input("\nyou> ").strip()
            except (EOFError, KeyboardInterrupt):
                print()
                break
            if not text:
                continue
            if text in ("/quit", "/exit"):
                break
            if text == "/threads":
                for c in k.threads():
                    print("  " + c.one_line())
                continue
            if text.startswith("/recall "):
                for n, _ in k.recall(text[8:]):
                    print(f"  [{n.kind}] {n.text}")
                continue
            if text.startswith("/pin "):
                print(f"  pinned P{k.pin(text[5:])}")
                continue
            if text == "/close":
                print(f"  archived into {len(k.close_thread())} notes")
                continue
            ctx = k.add_user_message(text)
            print(f"  (thread T{ctx.active.id}: {ctx.active.title})")
            print("ai> ", end="", flush=True)
            reply = []
            try:
                for chunk in llm.stream(ctx.to_openai_messages()):
                    print(chunk, end="", flush=True)
                    reply.append(chunk)
            except OSError as e:
                print(f"\n[could not reach {s.upstream_base_url}: {e}]")
                continue
            print()
            k.add_assistant_message("".join(reply))


def cmd_claude(args: argparse.Namespace) -> None:
    from .claude import install as inst

    project = Path(project_root())
    path = inst.settings_path(args.scope, project)
    mcp_scope = (
        "user" if args.scope == "user" else ("project" if args.scope == "project" else "local")
    )
    if args.action == "install":
        inst.install_hooks(path)
        print(f"hooks written to {path}")
        print(inst.install_mcp(mcp_scope, project))
        print("Restart Claude Code (or run /hooks) to load them.")
    elif args.action == "uninstall":
        print("hooks removed" if inst.uninstall_hooks(path) else "no ContextMux hooks found")
        print(inst.uninstall_mcp(mcp_scope, project))
    else:
        print(
            json.dumps(
                {"settings": str(path), "exists": path.exists(), "mcp_command": inst.mcp_command()},
                indent=2,
            )
        )


# ------------------------------------------------------------------ parser
def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="contextmux",
        description="Sorted topic threads and lasting local notes for long AI chats.",
    )
    p.add_argument("--version", action="version", version=f"contextmux {__version__}")
    p.add_argument("--db", help="SQLite file (default ~/.contextmux/memory.db)")
    p.add_argument("--space", help="memory space (default: the current git project)")
    p.add_argument("--conversation", help="conversation/session id (default: latest session)")
    sub = p.add_subparsers(dest="command", required=True)

    sp = sub.add_parser("chat", help="chat with any OpenAI-compatible model (Ollama default)")
    sp.add_argument("--base-url", help="default http://localhost:11434/v1")
    sp.add_argument("--model", help="default qwen2.5:3b")
    sp.add_argument("--speaker", default=None, help="your name, used as thread owner")
    sp.set_defaults(func=cmd_chat)

    sp = sub.add_parser("serve", help="run the OpenAI-compatible proxy (needs [server] extra)")
    sp.add_argument("--host", default="127.0.0.1")
    sp.add_argument("--port", type=int, default=8787)
    sp.add_argument("--upstream", help="upstream base URL (default Ollama)")
    sp.add_argument("--model", help="upstream model if the client does not name one")
    sp.set_defaults(func=cmd_serve)

    sub.add_parser("mcp", help="run the MCP server on stdio").set_defaults(func=cmd_mcp)

    sp = sub.add_parser("hook", help="Claude Code hook handler (reads JSON on stdin)")
    sp.add_argument(
        "event", choices=["session-start", "user-prompt", "stop", "pre-compact", "session-end"]
    )
    sp.set_defaults(func=cmd_hook)

    sp = sub.add_parser("worker", help="keep models loaded for fast Claude Code hooks")
    sp.add_argument("--idle-minutes", type=float, default=None)
    sp.set_defaults(func=cmd_worker)

    sp = sub.add_parser("claude", help="install ContextMux into Claude Code without the plugin")
    sp.add_argument("action", choices=["install", "uninstall", "status"])
    sp.add_argument("--scope", choices=["user", "project", "local"], default="user")
    sp.set_defaults(func=cmd_claude)

    sp = sub.add_parser("threads", help="list threads")
    sp.add_argument("--all", action="store_true", help="include earlier sessions")
    sp.set_defaults(func=cmd_threads)

    sp = sub.add_parser("show", help="show one thread")
    sp.add_argument("thread_id", type=int)
    sp.add_argument("--messages", type=int, default=20)
    sp.set_defaults(func=cmd_show)

    sp = sub.add_parser("recall", help="search long-term notes")
    sp.add_argument("query", nargs="+")
    sp.add_argument("--owner")
    sp.add_argument("--limit", type=int, default=8)
    sp.set_defaults(func=cmd_recall)

    sp = sub.add_parser("remember", help="save a long-term note")
    sp.add_argument("text", nargs="+")
    sp.add_argument("--kind", choices=["decision", "fact", "note"], default="note")
    sp.add_argument("--owner")
    sp.set_defaults(func=cmd_remember)

    sp = sub.add_parser("pin", help="pin text or a message so it is never dropped")
    sp.add_argument("text", nargs="*")
    sp.add_argument("--message", help="message id such as M-0001")
    sp.add_argument("--project", action="store_true", help="pin for every session")
    sp.set_defaults(func=cmd_pin)

    sub.add_parser("pins", help="list pins").set_defaults(func=cmd_pins)
    sp = sub.add_parser("unpin", help="remove a pin")
    sp.add_argument("pin_id", type=int)
    sp.set_defaults(func=cmd_unpin)

    sp = sub.add_parser("close", help="close a thread and archive it into notes")
    sp.add_argument("thread_id", type=int, nargs="?")
    sp.set_defaults(func=cmd_close)

    sp = sub.add_parser(
        "import", help="restore notes and pins from an export (threads and messages are not)"
    )
    sp.add_argument("file", help="JSON file written by `contextmux export`, or - for stdin")
    sp.add_argument("--dry-run", action="store_true", help="count what would change, write nothing")
    sp.set_defaults(func=cmd_import)

    sp = sub.add_parser("export", help="export memory as JSON")
    sp.add_argument("-o", "--output")
    sp.set_defaults(func=cmd_export)

    sp = sub.add_parser("reset", help="delete stored memory")
    sp.add_argument("--yes", action="store_true")
    sp.add_argument("--everything", action="store_true", help="all spaces, not just this one")
    sp.set_defaults(func=cmd_reset)

    sub.add_parser("status", help="show database, space and session").set_defaults(func=cmd_status)
    return p


def main(argv: list[str] | None = None) -> None:
    args = build_parser().parse_args(argv)
    args.func(args)


if __name__ == "__main__":
    main()
