"""Optional cross-encoder reranking of search candidates (install the `neural` extra).

A cross-encoder reads the query and one candidate together and scores how well the
candidate answers it. It is slower than vector search, so it only reorders the best
`rerank_k` candidates of the first-stage ranking. Runs on CPU with ONNX Runtime via
fastembed; the model is downloaded once."""

from __future__ import annotations

from collections import OrderedDict


class Reranker:
    def __init__(self, model: str = "Xenova/ms-marco-MiniLM-L-6-v2", cache: int = 512) -> None:
        from fastembed.rerank.cross_encoder import TextCrossEncoder

        from .embed import models_dir

        self._model = TextCrossEncoder(model_name=model, cache_dir=str(models_dir()))
        self.name = model
        self._cache: OrderedDict[tuple[str, int], float] = OrderedDict()
        self._max = cache * 64

    def scores(self, query: str, docs: list[tuple[int, str]]) -> dict[int, float]:
        """Relevance score per document id (higher is better)."""
        out: dict[int, float] = {}
        todo = [(i, d) for i, d in docs if (query, i) not in self._cache]
        if todo:
            vals = list(self._model.rerank(query, [d for _, d in todo]))
            for (i, _), v in zip(todo, vals, strict=True):
                self._cache[(query, i)] = float(v)
            while len(self._cache) > self._max:
                self._cache.popitem(last=False)
        for i, _ in docs:
            out[i] = self._cache[(query, i)]
        return out


_RERANKERS: dict[str, Reranker] = {}


def get_reranker(model: str) -> Reranker:
    """One reranker per model and process."""
    if model not in _RERANKERS:
        _RERANKERS[model] = Reranker(model)
    return _RERANKERS[model]
