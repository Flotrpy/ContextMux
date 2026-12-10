from contextmux.text import estimate_tokens


def test_first_message_is_pinned_and_never_dropped(keeper):
    keeper.add_user_message("Always answer in under 100 words. Help me with my essay.")
    for i in range(80):
        keeper.add_user_message(
            f"Paragraph {i} of my essay talks about the bakery job "
            f"and the early morning shifts number {i}."
        )
    ctx = keeper.add_user_message("What was my first request?", budget=300)
    assert any("Always answer in under 100 words" in p for p in ctx.pinned)
    assert "M-0001" in ctx.message_ids()
    assert "Always answer in under 100 words" in ctx.to_openai_messages()[0]["content"]


def test_budget_is_respected_apart_from_pins(keeper):
    for i in range(60):
        keeper.add_user_message(f"Robot arm note {i}: the servo on joint {i % 4} jitters.")
    ctx = keeper.add_user_message("How do I stop the robot arm servo jitter?", budget=600)
    assert ctx.tokens() <= 600 + 60  # small slack for per-message role markers
    assert ctx.dropped > 0


def test_thread_map_lists_other_threads(keeper):
    keeper.add_user_message("Help me plan my todo app with SQLite.")
    keeper.add_user_message("Separately, plan a trip to Montreal in March.")
    ctx = keeper.add_user_message("Which hotel area in Montreal is best?")
    text = ctx.system_text()
    assert "ACTIVE" in text and "todo app" in text.lower()
    msgs = ctx.to_openai_messages(system_prompt="You are helpful.")
    assert msgs[0]["content"].startswith("You are helpful.")
    assert msgs[-1] == {"role": "user", "content": "Which hotel area in Montreal is best?"}
    assert all(estimate_tokens(m["content"]) > 0 for m in msgs)


def test_peek_does_not_store(keeper):
    keeper.add_user_message("Help me plan my todo app with SQLite.")
    n = len(keeper.store.messages(keeper.conversation))
    keeper.peek("What database does my todo app use?")
    assert len(keeper.store.messages(keeper.conversation)) == n


def test_cross_thread_messages_fill_spare_budget(keeper):
    keeper.add_user_message("My friend Zayd is building a game. Zayd's game uses Godot.")
    keeper.add_user_message("Separately, I'm making a game too. My game uses Pygame.")
    keeper.add_user_message("For my game, how many levels should there be?")
    ctx = keeper.peek("Whose game uses Godot?", budget=1500)
    assert any("Godot" in m.text for m, _ in ctx.cross) or any(
        "Godot" in m.text for m in ctx.recent
    )
    assert "owner Zayd" in ctx.system_text()


def test_cross_thread_respects_named_owner(keeper):
    keeper.add_user_message("My friend Zayd is building a todo app. Zayd's app uses Postgres.")
    keeper.add_user_message("Separately, my todo app uses SQLite.")
    keeper.add_user_message("Separately, plan a trip to Montreal.")
    ctx = keeper.peek("What database does Zayd's todo app use?", budget=1500)
    assert all("owner Zayd" in label for _, label in ctx.cross)


def test_decision_question_finds_decision_without_shared_words(keeper):
    keeper.add_user_message("I'm planning a trip to Boston and need help with the details.")
    keeper.add_user_message("We agreed to cap my trip at 400 dollars.")
    for i in range(40):
        keeper.add_user_message(f"Trip detail {i}: compare museum tickets and day {i} plans.")
    ctx = keeper.peek("What did we decide about the budget for my trip?", budget=400)
    assert "M-0002" in ctx.message_ids()


def test_packed_context_stays_within_budget(keeper):
    keeper.add_user_message("Help me plan my todo app with SQLite.")
    for i in range(50):
        keeper.add_user_message(f"Todo app note {i}: the sync job number {i} runs nightly.")
    keeper.add_user_message("Separately, plan a trip to Montreal in March.")
    for i in range(50):
        keeper.add_user_message(f"Montreal note {i}: hotel option {i} near the old port.")
    for budget in (300, 800, 2000):
        ctx = keeper.peek("Which sync job runs nightly for the todo app?", budget=budget)
        assert ctx.tokens() <= budget + 40  # role markers are not counted exactly


def test_neighbors_of_a_hit_are_included(tmp_path):
    from contextmux import Keeper, Settings

    k = Keeper(tmp_path / "n.db", settings=Settings(neighbor_weight=0.6, recent_share=0.0))
    k.ingest("Caroline: what did you do on Saturday?", speaker="Mel")
    k.ingest("I went hiking near the lake with my sister.", speaker="Caroline")
    for i in range(60):
        k.ingest(f"Unrelated chat line {i} about recipes and soup number {i}.", speaker="Mel")
    ctx = k.peek("What did Caroline do on Saturday?", budget=300)
    assert "M-0002" in ctx.message_ids()


def test_named_speaker_is_detected(tmp_path):
    from contextmux import Keeper

    k = Keeper(tmp_path / "s.db")
    k.ingest("I love painting sunsets.", speaker="Melanie")
    k.ingest("I joined a support group.", speaker="Caroline")
    assert k._named_speaker("When did Melanie paint a sunrise?") == "melanie"
    assert k._named_speaker("What do Melanie and Caroline share?") is None
