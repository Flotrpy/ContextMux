from contextmux import CardPatch, Keeper, Settings


def test_close_thread_writes_notes_with_owner(keeper):
    keeper.add_user_message("My friend Zayd is building a todo app. Let's use Postgres for it.")
    tid = keeper.last_thread_id
    ids = keeper.close_thread(tid)
    assert ids
    notes = keeper.store.notes(keeper.space)
    assert {n.owner for n in notes} == {"Zayd"}
    assert any(n.kind == "decision" and "Postgres" in n.text for n in notes)
    assert keeper.thread(tid).status == "done"


def test_recall_filters_by_owner(tmp_path):
    db = tmp_path / "m.db"
    s = Settings()
    with Keeper(db, conversation="s1", speaker="Sam", settings=s) as k:
        k.add_user_message("I'm building a todo app. Let's use SQLite for my todo app.")
        k.add_user_message(
            "My friend Zayd is building a todo app. We decided Zayd's todo app will use Postgres."
        )
        k.archive_conversation()
    with Keeper(db, conversation="s2", speaker="Sam", settings=s) as k:
        zayd = k.recall("Zayd's todo app database")
        assert zayd and all(n.owner == "Zayd" for n, _ in zayd)
        assert any("Postgres" in n.text for n, _ in zayd)
        mine = k.recall("todo app database", owner="Sam")
        assert mine and all(n.owner == "Sam" for n, _ in mine)
        # Notes from an earlier session reach the context of a new one.
        ctx = k.add_user_message("What database did we pick for my todo app?")
        assert any("SQLite" in n.text for n in ctx.notes)
        assert not any("Postgres" in n.text for n in ctx.notes)


def test_idle_threads_are_archived(keeper):
    keeper.add_user_message("Plan my garden: let's use drip irrigation.", created=1000.0)
    keeper.add_user_message(
        "Separately, my essay is about a bakery job.", created=1000.0 + 3 * 3600
    )
    garden = keeper.store.threads(conversation=keeper.conversation)[-1]
    assert garden.status == "paused" and garden.archived_at is not None
    assert any("drip irrigation" in n.text for n in keeper.store.notes(keeper.space))


def test_update_thread_and_remember(keeper):
    keeper.add_user_message("Help me plan my robot arm.")
    card = keeper.update_thread(None, CardPatch(title="Robot arm", add_decisions=["Use ESP32"]))
    assert card.title == "Robot arm" and "Use ESP32" in card.decisions
    nid = keeper.remember("Servos need a separate 6V supply", kind="fact")
    assert keeper.store.note(nid).text.startswith("Servos")
    assert keeper.recall("servo power supply")


def test_graph_links_entities(keeper):
    keeper.add_user_message("My robot arm uses an ESP32 and MicroPython. Let's use MicroPython.")
    keeper.close_thread()
    g = keeper.store.graph(keeper.space)
    assert "MicroPython" in g.get("ESP32", []) or "ESP32" in g.get("MicroPython", [])


def test_pins_project_wide(tmp_path):
    db = tmp_path / "m.db"
    with Keeper(db, conversation="a", settings=Settings()) as k:
        k.pin("Always use uv, never pip", project_wide=True)
        k.pin("Only for this session")
    with Keeper(db, conversation="b", settings=Settings(), pin_first_message=False) as k:
        texts = [t for _, t, _ in k.pins()]
        assert texts == ["Always use uv, never pip"]


def test_export_and_reset(keeper):
    keeper.add_user_message("Help me plan my todo app with SQLite.")
    data = keeper.export()
    assert data["threads"] and data["pins"]
    keeper.reset()
    assert keeper.threads() == []


def test_switching_embedder_reembeds(tmp_path):
    from contextmux.embed import HashEmbedder

    db = tmp_path / "m.db"
    with Keeper(db, settings=Settings(), embedder=HashEmbedder(512)) as k:
        k.add_user_message("Help me plan my todo app. Let's use SQLite.")
        k.close_thread()
    with Keeper(db, settings=Settings(), embedder=HashEmbedder(256)) as k:
        assert k.store.get_meta("embedder") == "hash-256"
        assert len(k.store.thread_centroid(1)) == 256
        assert all(len(v) == 256 for _, v in k.store.note_vectors(k.space))
        assert k.recall("todo app database")


def test_model2vec_embedder_if_installed():
    import pytest

    pytest.importorskip("model2vec")
    import os

    if os.environ.get("CONTEXTMUX_TEST_DOWNLOADS") != "1":
        pytest.skip("set CONTEXTMUX_TEST_DOWNLOADS=1 to test models from Hugging Face")
    from contextmux.embed import cosine, make_embedder

    e = make_embedder("hybrid")
    a, b, c = e.embed(
        [
            "My todo app stores data in SQLite.",
            "Which database does the task app use?",
            "We take the train to Montreal.",
        ]
    )
    assert cosine(a, b) > cosine(a, c)


def test_search_embedder_vectors_are_computed_lazily_in_batches(tmp_path):
    from contextmux import Keeper, Settings
    from contextmux.embed import HashEmbedder

    calls: list[int] = []

    class Counting(HashEmbedder):
        def embed(self, texts):
            calls.append(len(texts))
            return super().embed(texts)

    k = Keeper(tmp_path / "lazy.db", settings=Settings(), retrieval_embedder=Counting(256))
    for i in range(30):
        k.ingest(f"Garden note {i}: the tomatoes in bed {i} need water.")
    assert calls == []  # nothing embedded with the search embedder while storing
    ctx = k.peek("Which bed of tomatoes needs water?", budget=600)
    assert ctx.message_ids()
    assert max(calls) >= 30  # one batch for the stored keys
    n = k.store.db.execute("SELECT COUNT(*) FROM messages WHERE kvec IS NULL").fetchone()[0]
    assert n == 0
    k.close()


def test_import_memory_validates_input_and_counts(keeper):
    import pytest

    with pytest.raises(ValueError):
        keeper.import_memory([])  # type: ignore[arg-type]
    data = {"notes": [{"text": "a fact", "kind": "fact", "owner": "Sam", "created": 5.0}]}
    assert keeper.import_memory(data, dry_run=True)["notes_added"] == 1
    assert keeper.store.notes(keeper.space) == []
    assert keeper.import_memory(data)["notes_added"] == 1
    (note,) = keeper.store.notes(keeper.space)
    assert (note.kind, note.owner, note.created) == ("fact", "Sam", 5.0)
    assert keeper.import_memory(data)["notes_duplicate"] == 1
