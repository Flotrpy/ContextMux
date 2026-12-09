"""Minimal OpenAI-compatible chat client (stdlib only). Works with Ollama, llama.cpp,
LM Studio, vLLM and hosted endpoints alike."""

from __future__ import annotations

import json
import os
import re
import urllib.request
from collections.abc import Iterator
from typing import Any, Protocol


class LLM(Protocol):
    def complete(self, messages: list[dict[str, str]], *, json_mode: bool = False) -> str: ...


class OpenAICompatLLM:
    def __init__(
        self, base_url: str, model: str, timeout: float = 60.0, api_key: str | None = None
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.timeout = timeout
        # Local servers ignore the key; it is only sent if you set one for a hosted endpoint.
        self.api_key = api_key or os.environ.get("CONTEXTMUX_API_KEY")

    def _request(self, payload: dict[str, Any]) -> urllib.request.Request:
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        return urllib.request.Request(
            self.base_url + "/chat/completions",
            data=json.dumps(payload).encode(),
            headers=headers,
            method="POST",
        )

    def complete(self, messages: list[dict[str, str]], *, json_mode: bool = False) -> str:
        payload: dict[str, Any] = {"model": self.model, "messages": messages, "temperature": 0}
        if json_mode:
            payload["response_format"] = {"type": "json_object"}
        with urllib.request.urlopen(self._request(payload), timeout=self.timeout) as r:
            data = json.loads(r.read())
        return str(data["choices"][0]["message"]["content"] or "")

    def stream(self, messages: list[dict[str, str]]) -> Iterator[str]:
        payload = {"model": self.model, "messages": messages, "stream": True}
        with urllib.request.urlopen(self._request(payload), timeout=self.timeout) as r:
            for raw in r:
                line = raw.decode("utf-8", "replace").strip()
                if not line.startswith("data:"):
                    continue
                body = line[5:].strip()
                if body == "[DONE]":
                    break
                try:
                    delta = json.loads(body)["choices"][0].get("delta", {})
                except (ValueError, KeyError, IndexError):
                    continue
                if delta.get("content"):
                    yield str(delta["content"])


class FakeLLM:
    """Deterministic stand-in for tests: returns queued replies in order."""

    def __init__(self, replies: list[str] | None = None) -> None:
        self.replies = list(replies or [])
        self.calls: list[list[dict[str, str]]] = []

    def complete(self, messages: list[dict[str, str]], *, json_mode: bool = False) -> str:
        self.calls.append(messages)
        return self.replies.pop(0) if self.replies else "{}"


def extract_json(text: str) -> dict[str, Any]:
    """Pull the first JSON object out of a model reply (tolerates code fences and chatter)."""
    m = re.search(r"\{.*\}", text, re.DOTALL)
    if not m:
        return {}
    try:
        val = json.loads(m.group(0))
    except ValueError:
        return {}
    return val if isinstance(val, dict) else {}
