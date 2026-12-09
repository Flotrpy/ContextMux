def _route(k, text):
    k.add_user_message(text)
    return k.last_route


def test_interleaved_topics_return_to_old_thread(keeper):
    a = _route(keeper, "Help me plan my todo app. It uses SQLite and FastAPI.")
    b = _route(keeper, "Separately, I want to plan a trip to Montreal in March.")
    assert b.created and b.thread_id != a.thread_id
    c = _route(keeper, "For the trip, we will take the train to Montreal.")
    assert c.thread_id == b.thread_id
    d = _route(keeper, "Back to my todo app: how should the SQLite tables look?")
    assert d.thread_id == a.thread_id and not d.created


def test_similar_projects_with_different_owners_stay_apart(keeper):
    mine = _route(keeper, "I'm building a todo app for school clubs with SQLite.")
    zayd = _route(keeper, "My friend Zayd is building a todo app too, with Postgres.")
    assert zayd.created and zayd.thread_id != mine.thread_id
    assert keeper.thread(zayd.thread_id).owner == "Zayd"
    assert keeper.thread(mine.thread_id).owner == "Affan"
    assert _route(keeper, "What auth should Zayd's todo app use?").thread_id == zayd.thread_id
    assert _route(keeper, "For my todo app, let's use Alembic.").thread_id == mine.thread_id


def test_short_follow_up_stays_in_last_thread(keeper):
    _route(keeper, "Help me plan my todo app with SQLite.")
    trip = _route(keeper, "Separately, plan a trip to Montreal in March.")
    assert _route(keeper, "yes, do that").thread_id == trip.thread_id


def test_helper_tie_break(keeper):
    from contextmux.llm import FakeLLM

    _route(keeper, "Help me plan my todo app with SQLite.")
    keeper.router.helper = FakeLLM(['{"thread": "new"}'])
    keeper.s.join_threshold = 5.0  # force the grey zone
    keeper.s.new_threshold = -5.0
    r = _route(keeper, "What about the todo app tags?")
    assert r.created and r.reason == "helper model chose a new thread"
