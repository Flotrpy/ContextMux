import pytest

from contextmux import Keeper, Settings


@pytest.fixture(autouse=True)
def isolated_home(tmp_path, monkeypatch):
    """Keep every test away from the real ~/.contextmux."""
    monkeypatch.setenv("CONTEXTMUX_HOME", str(tmp_path / "home"))
    for var in (
        "CONTEXTMUX_DB",
        "CONTEXTMUX_SPACE",
        "CONTEXTMUX_CONVERSATION",
        "CONTEXTMUX_HELPER_BASE_URL",
        "CLAUDE_PROJECT_DIR",
    ):
        monkeypatch.delenv(var, raising=False)
    return tmp_path


@pytest.fixture
def keeper():
    k = Keeper(":memory:", speaker="Sam", settings=Settings())
    yield k
    k.close()


@pytest.fixture(autouse=True)
def no_auto_model(monkeypatch):
    """Tests use the built-in hashing embedder even if the `neural` extra is installed."""
    import contextmux.embed

    monkeypatch.setattr(contextmux.embed, "resolve_auto", lambda: "")
