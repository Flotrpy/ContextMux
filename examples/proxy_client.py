"""Talk to a model through the ContextMux proxy with plain HTTP (stdlib only).

contextmux serve --upstream http://localhost:11434/v1
uv run python examples/proxy_client.py
"""

import json
import urllib.request

URL = "http://127.0.0.1:8787/v1/chat/completions"


def ask(text: str, conversation: str = "demo") -> str:
    body = {"model": "qwen2.5:3b", "messages": [{"role": "user", "content": text}]}
    req = urllib.request.Request(
        URL,
        data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json", "X-ContextMux-Conversation": conversation},
    )
    with urllib.request.urlopen(req, timeout=300) as r:
        return json.loads(r.read())["choices"][0]["message"]["content"]


if __name__ == "__main__":
    print(ask("Help me plan my todo app. Let's use SQLite."))
    print(ask("Separately, plan a trip to Montreal in March."))
    print(ask("Back to my todo app: which database did we pick?"))
