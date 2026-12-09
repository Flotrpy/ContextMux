"""OpenAI-compatible proxy. Point any chat app's base URL at it; ContextMux sorts the chat
into threads and forwards a budgeted, sorted context to the real model.

    contextmux serve --upstream http://localhost:11434/v1
    # then use http://127.0.0.1:8787/v1 as the base URL in your chat app

Send the header `X-ContextMux-Conversation: <id>` to keep separate chats apart.
"""

from __future__ import annotations

import json
from collections.abc import AsyncIterator
from typing import Any

import httpx
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse, StreamingResponse

from .config import Settings
from .keeper import Keeper


def _text(content: Any) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return " ".join(str(p.get("text", "")) for p in content if isinstance(p, dict))
    return ""


def create_app(
    settings: Settings, *, space: str = "proxy", transport: httpx.AsyncBaseTransport | None = None
) -> FastAPI:
    app = FastAPI(title="ContextMux proxy")
    upstream = settings.upstream_base_url.rstrip("/")

    def keeper(conv: str) -> Keeper:
        return Keeper(space=space, conversation=conv, settings=settings)

    @app.get("/threads")
    def threads(conversation: str = "default") -> list[dict[str, Any]]:
        with keeper(conversation) as k:
            return [c.model_dump() for c in k.threads()]

    @app.get("/threads/{thread_id}")
    def thread(thread_id: int, conversation: str = "default") -> dict[str, Any]:
        with keeper(conversation) as k:
            card = k.thread(thread_id)
            if card is None:
                raise HTTPException(404, "thread not found")
            msgs = [m.model_dump() for m in k.thread_messages(thread_id)]
            return {"card": card.model_dump(), "messages": msgs}

    @app.get("/v1/models")
    async def models() -> Any:
        async with httpx.AsyncClient(transport=transport, timeout=30) as client:
            r = await client.get(upstream + "/models")
            return JSONResponse(r.json(), status_code=r.status_code)

    @app.post("/v1/chat/completions")
    async def chat(request: Request) -> Any:
        body = await request.json()
        conv = request.headers.get("x-contextmux-conversation", "default")
        msgs = body.get("messages") or []
        users = [m for m in msgs if m.get("role") == "user"]
        if not users:
            raise HTTPException(400, "no user message")
        system = "\n".join(_text(m.get("content")) for m in msgs if m.get("role") == "system")
        with keeper(conv) as k:
            ctx = k.add_user_message(_text(users[-1].get("content")))
            thread_id = ctx.active.id
            body["messages"] = ctx.to_openai_messages(system_prompt=system or None)
        body.setdefault("model", settings.upstream_model)
        headers = {"Content-Type": "application/json"}
        if request.headers.get("authorization"):
            headers["Authorization"] = request.headers["authorization"]

        if body.get("stream"):

            async def gen() -> AsyncIterator[bytes]:
                parts: list[str] = []
                async with (
                    httpx.AsyncClient(transport=transport, timeout=None) as client,
                    client.stream(
                        "POST", upstream + "/chat/completions", json=body, headers=headers
                    ) as r,
                ):
                    async for line in r.aiter_lines():
                        if line.startswith("data:") and "[DONE]" not in line:
                            try:
                                delta = json.loads(line[5:])["choices"][0].get("delta", {})
                                parts.append(delta.get("content") or "")
                            except (ValueError, KeyError, IndexError):
                                pass
                        yield (line + "\n").encode()
                with keeper(conv) as k2:
                    k2.add_assistant_message("".join(parts), thread_id=thread_id)

            return StreamingResponse(gen(), media_type="text/event-stream")

        async with httpx.AsyncClient(transport=transport, timeout=None) as client:
            r = await client.post(upstream + "/chat/completions", json=body, headers=headers)
        data = r.json()
        try:
            reply = data["choices"][0]["message"]["content"] or ""
        except (KeyError, IndexError, TypeError):
            reply = ""
        if reply:
            with keeper(conv) as k:
                k.add_assistant_message(reply, thread_id=thread_id)
        return JSONResponse(data, status_code=r.status_code)

    return app
