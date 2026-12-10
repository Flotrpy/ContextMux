import json
import threading
import time

from contextmux import worker


def test_wanted_only_for_model_backed_settings(monkeypatch):
    import contextmux.embed
    from contextmux import Settings

    monkeypatch.setattr(contextmux.embed, "neural_available", lambda: False)
    assert not worker.wanted(Settings())
    assert not worker.wanted(Settings(retrieval_embedder=""))
    monkeypatch.setattr(contextmux.embed, "neural_available", lambda: True)
    assert worker.wanted(Settings())
    assert worker.wanted(Settings(retrieval_embedder="m2v"))
    assert worker.wanted(Settings(worker="on"))
    assert not worker.wanted(Settings(retrieval_embedder="m2v", worker="off"))


def test_call_without_worker_returns_none():
    assert worker.call("user-prompt", "{}") is None


def test_worker_serves_hooks(tmp_path):
    t = threading.Thread(target=worker.serve, kwargs={"idle_minutes": 0.2}, daemon=True)
    t.start()
    for _ in range(100):
        if worker.info_path().exists():
            break
        time.sleep(0.05)
    payload = {
        "session_id": "s1",
        "cwd": str(tmp_path),
        "hook_event_name": "UserPromptSubmit",
        "prompt": "Help me plan my todo app with SQLite.",
    }
    assert worker.call("user-prompt", json.dumps(payload)) is not None
    payload["prompt"] = "Separately, plan a trip to Montreal in March."
    out = worker.call("user-prompt", json.dumps(payload))
    assert out and "Montreal" in out
    # A wrong token is refused, and the client falls back.
    info = json.loads(worker.info_path().read_text())
    info["token"] = "wrong"
    worker.info_path().write_text(json.dumps(info))
    assert worker.call("user-prompt", json.dumps(payload)) is None
