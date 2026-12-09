import json

import httpx
from fastapi.testclient import TestClient

from contextmux import Settings
from contextmux.server import create_app


def test_proxy_sorts_context_and_records_reply(tmp_path):
    seen = {}

    def upstream(request: httpx.Request) -> httpx.Response:
        seen["body"] = json.loads(request.content)
        return httpx.Response(
            200,
            json={"choices": [{"message": {"role": "assistant", "content": "Use a tasks table."}}]},
        )

    s = Settings(db_path=tmp_path / "p.db", upstream_base_url="http://upstream/v1")
    app = create_app(s, transport=httpx.MockTransport(upstream))
    client = TestClient(app)
    r = client.post(
        "/v1/chat/completions",
        json={
            "model": "m",
            "messages": [
                {"role": "system", "content": "Be brief."},
                {"role": "user", "content": "Help me plan my todo app."},
            ],
        },
    )
    assert r.status_code == 200
    sent = seen["body"]["messages"]
    assert sent[0]["role"] == "system" and sent[0]["content"].startswith("Be brief.")
    assert "THREAD MAP" in sent[0]["content"]
    threads = client.get("/threads").json()
    assert threads and threads[0]["n_messages"] == 2
    detail = client.get(f"/threads/{threads[0]['id']}").json()
    assert detail["messages"][-1]["text"] == "Use a tasks table."
