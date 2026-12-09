# Contributing

Thanks for helping. Issues, questions and pull requests are welcome.

## Set up

```bash
git clone https://github.com/Flotrpy/ContextMux && cd ContextMux
uv sync
```

## Before you open a pull request

```bash
uv run pytest
uv run ruff check . && uv run ruff format --check .
uv run mypy
```

- Tests must run offline: no model downloads, no network. Use the built-in hashing embedder
  and `contextmux.llm.FakeLLM`.
- Keep functions small and typed; public functions get a docstring.
- One focused change per pull request.
- Every number in the README or docs must come from a script in this repository. If you
  change routing or context building, re-run the benchmark and update the tables:

```bash
uv run python -m bench.tanglebench.run --seeds 0 1 2 3 4 5 6 7 8 9
uv run python -m bench.tanglebench.report
```

Tune on seeds 100-104, report on seeds 0-9.

## Testing the Claude Code plugin locally

```bash
claude plugin validate .
claude plugin marketplace add ./
claude plugin install contextmux@contextmux
```

Hook errors are written to `~/.contextmux/hook.log`.

## Good first issues

- More owner phrasings in `text.explicit_owner`
- A `VectorStore` backend using sqlite-vec
- Adapters for LangChain and LlamaIndex memory interfaces
- More topic kinds in the TangleBench generator
