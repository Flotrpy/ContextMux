# Examples

- `quickstart.py`: the Python API in 20 lines (`uv run python examples/quickstart.py`).
- `claude_desktop_config.json`: MCP config for Claude Desktop or any MCP client.
- `proxy_client.py`: call a model through the OpenAI-compatible proxy.

Clients without hooks (Claude Desktop, most MCP clients) should call `route_message` with
each user message before answering and `record_reply` with the answer. The MCP server's
instructions ask the model to do this; you can also add it to a system prompt:

> Before answering, call the contextmux `route_message` tool with my message and use the
> thread map it returns. After answering, call `record_reply` with your answer.
