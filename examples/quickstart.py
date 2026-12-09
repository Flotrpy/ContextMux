"""Run: uv run python examples/quickstart.py"""

from contextmux import Keeper

keeper = Keeper(":memory:", speaker="Sam")

for text in [
    "Help me plan my todo app. Let's use SQLite.",
    "My friend Zayd is building a todo app too; Zayd's app uses Postgres.",
    "Separately, plan a trip to Montreal in March.",
    "What database does Zayd's todo app use?",
]:
    ctx = keeper.add_user_message(text)
    print(f"T{ctx.active.id} ({ctx.active.owner}) <- {text}")
    keeper.add_assistant_message("(model reply here)")

print()
print(ctx.system_text())
print()
print("Messages to send to any OpenAI-compatible model:", len(ctx.to_openai_messages()))
