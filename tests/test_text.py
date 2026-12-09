from contextmux.text import (
    decision_sentences,
    explicit_owner,
    extract_entities,
    fts_query,
    is_low_content,
    message_owner,
    topic_shift,
)


def test_explicit_owner_patterns():
    assert explicit_owner("Zayd's app uses Postgres") == "Zayd"
    assert explicit_owner("Python's GIL is slow, ask for Python help") is None
    assert explicit_owner("my friend Priya is building a robot") == "Priya"
    assert explicit_owner("Omar is training a classifier") == "Omar"
    assert explicit_owner("Let's use SQLite") is None
    assert explicit_owner("It's fine, that's done") is None


def test_message_owner_prefers_named_person():
    assert message_owner("my friend Zayd's app", "Affan") == "Zayd"
    assert message_owner("my app needs auth", "Affan") == "Affan"
    assert message_owner("the app needs auth", "Affan") is None


def test_low_content_follow_ups():
    for t in ["yes do that", "ok, what next?", "can you give an example?", "wait, why?"]:
        assert is_low_content(t), t
    for t in ["How much sun does the garden need?", "use Postgres", "Zayd's turn"]:
        assert not is_low_content(t), t


def test_decisions_and_entities():
    assert decision_sentences("Hmm. Let's use SQLite for storage. Ok?") == [
        "Let's use SQLite for storage."
    ]
    ents = extract_entities("We moved router.py to FastAPI and asked Zayd about `uv`.")
    assert {"router.py", "FastAPI", "Zayd", "uv"} <= set(ents)


def test_topic_shift():
    assert topic_shift("Separately, I need a trip plan")
    assert not topic_shift("Back to the trip plan")


def test_fts_query_is_safe():
    q = fts_query('what "about" Zayd\'s DROP TABLE; app?')
    assert '"zayd"*' in q and ";" not in q
    assert fts_query("the a of") == ""
