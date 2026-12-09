"""Hybrid retrieval over long-term notes: keywords + vectors + a short graph walk, merged
with reciprocal rank fusion and filtered by owner."""

from __future__ import annotations

from .embed import Vector, cosine
from .models import Note
from .store import Store
from .text import content_tokens, explicit_owner, extract_entities

RRF_K = 60


def rrf(rankings: list[list[int]], k: int = RRF_K) -> dict[int, float]:
    scores: dict[int, float] = {}
    for ranking in rankings:
        for rank, item in enumerate(ranking):
            scores[item] = scores.get(item, 0.0) + 1.0 / (k + rank + 1)
    return scores


class Retriever:
    def __init__(self, store: Store) -> None:
        self.store = store

    def _graph_ranking(self, query: str, space: str, seed_notes: list[int]) -> list[int]:
        keys = self.store.entity_keys(space)
        if not keys:
            return []
        q_ents = {e.lower() for e in extract_entities(query)}
        q_toks = set(content_tokens(query))
        hit = [eid for key, eid in keys.items() if key in q_ents or key in q_toks]
        one_hop = self.store.notes_for_entities(hit)
        # Second hop: entities that co-occur with the best keyword/vector hits.
        two_hop_ents = self.store.entities_for_notes(seed_notes[:3]) - set(hit)
        two_hop = self.store.notes_for_entities(two_hop_ents)
        scores: dict[int, float] = {}
        for nid, c in one_hop.items():
            scores[nid] = scores.get(nid, 0.0) + 1.0 * c
        for nid, c in two_hop.items():
            scores[nid] = scores.get(nid, 0.0) + 0.3 * c
        return [nid for nid, _ in sorted(scores.items(), key=lambda x: -x[1])]

    def search(
        self,
        query: str,
        vec: Vector,
        *,
        space: str,
        owner: str | None = None,
        limit: int = 8,
        min_vector_score: float = 0.12,
    ) -> list[tuple[Note, float]]:
        """Return the best notes for a query. If `owner` is None, an owner named in the
        query ("Zayd's app") is used as the filter, so one person's notes never answer for
        another's."""
        owner = owner or explicit_owner(query)
        kw = [nid for nid, _ in self.store.search_notes(query, space, limit=30)]
        vecs = self.store.note_vectors(space)
        vs = sorted(((cosine(vec, v), nid) for nid, v in vecs if v), reverse=True)
        vec_rank = [nid for s, nid in vs[:30] if s >= min_vector_score]
        graph = self._graph_ranking(query, space, kw + vec_rank)
        fused = rrf([kw, vec_rank, graph])
        out: list[tuple[Note, float]] = []
        for nid, score in sorted(fused.items(), key=lambda x: -x[1]):
            note = self.store.note(nid)
            if note is None:
                continue
            if owner and note.owner and note.owner.lower() != owner.lower():
                continue
            out.append((note, score))
            if len(out) >= limit:
                break
        return out
