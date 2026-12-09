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
