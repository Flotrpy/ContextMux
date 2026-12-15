"""The public entry point: `Keeper` ties the router, cards, context builder, archiver and
retriever together."""

from __future__ import annotations

import re
import time
from pathlib import Path
from typing import Any, get_args

from .archive import archive_thread
from .cards import apply_patch, heuristic_patch, llm_patch, new_card_fields
from .config import Settings
from .context import ContextPackage, pack
from .embed import Embedder, Vector, cosine, embed_query, make_embedder
from .llm import LLM, OpenAICompatLLM
from .models import CardPatch, Message, Note, NoteKind, RouteResult, ThreadCard
from .retrieve import Retriever, rrf
from .router import Router
from .store import Store
from .text import asks_decision, content_tokens, explicit_owner, first_sentence, is_decision


class Keeper:
    """Sorts a conversation into topic threads and keeps lasting notes.

    >>> keeper = Keeper(":memory:")
    >>> ctx = keeper.add_user_message("Help me plan my SQLite todo app", speaker="Sam")
    >>> messages = ctx.to_openai_messages()       # send these to any chat model
    >>> _ = keeper.add_assistant_message("Sure. Start with the schema.")
    """

    def __init__(
        self,
        path: str | Path | None = None,
        *,
        space: str = "default",
        conversation: str = "default",
        speaker: str | None = None,
        settings: Settings | None = None,
        embedder: Embedder | None = None,
        helper: LLM | None = None,
        pin_first_message: bool = True,
        retrieval_embedder: Embedder | None = None,
        reranker: Any = None,
    ) -> None:
        self.s = settings or Settings.from_env()
        self.store = Store(path if path is not None else self.s.db_path)
        self.space = space
        self.conversation = conversation
        self.speaker = speaker or self.s.speaker
        self.embedder: Embedder = embedder or make_embedder(self.s.embedder)
        if retrieval_embedder is None and self.s.retrieval_embedder:
            from .embed import resolve_spec

            spec = resolve_spec(self.s.retrieval_embedder)
            if spec and spec != self.embedder.name and spec != self.s.embedder:
                retrieval_embedder = make_embedder(spec)
        self.rembedder: Embedder = retrieval_embedder or self.embedder
        if self.rembedder is not self.embedder:
            # Key vectors from a model-backed embedder are computed lazily, in batches.
            self.store.kvec_fn = self.rembedder.embed
        self.reranker = reranker
        if self.reranker is None and self.s.reranker:
            from .rerank import get_reranker

            self.reranker = get_reranker(self.s.reranker)
        if helper is None and self.s.helper_base_url:
            helper = OpenAICompatLLM(
                self.s.helper_base_url, self.s.helper_model, timeout=self.s.helper_timeout
            )
        self.helper = helper
        self.router = Router(self.store, self.s, helper)
        self.retriever = Retriever(self.store)
        self.pin_first_message = pin_first_message
        self.last_route: RouteResult | None = None
        self._check_embedder()

    def _check_embedder(self) -> None:
        """Vectors from different embedders cannot be compared. If this database was built
        with another embedder, re-embed everything once."""
        name = self.embedder.name
        if self.rembedder is not self.embedder:
            name += "|" + self.rembedder.name
        stored = self.store.get_meta("embedder")
        if stored == name:
            return
        if stored is not None:
            self.reembed()
        self.store.set_meta("embedder", name)

    def reembed(self, batch: int = 256) -> int:
        """Recompute every stored vector with the current embedder. Returns rows updated."""
        from .embed import mean, to_blob

        db = self.store.db
        rows = db.execute(
            "SELECT m.id, m.text, COALESCE(k.key, m.text) AS key FROM messages m "
            "LEFT JOIN message_keys k ON k.rowid = m.id"
        ).fetchall()
        for i in range(0, len(rows), batch):
            chunk = rows[i : i + batch]
            vecs = self.embedder.embed([r["text"] for r in chunk])
            kvecs = self.rembedder.embed([r["key"] for r in chunk])
            db.executemany(
                "UPDATE messages SET vec=?, kvec=? WHERE id=?",
                [
                    (to_blob(v), to_blob(kv), r["id"])
                    for r, v, kv in zip(chunk, vecs, kvecs, strict=True)
                ],
            )
        notes = db.execute("SELECT id, text FROM notes").fetchall()
        for i in range(0, len(notes), batch):
            chunk = notes[i : i + batch]
            vecs = self.embedder.embed([r["text"] for r in chunk])
            db.executemany(
                "UPDATE notes SET vec=? WHERE id=?",
                [(to_blob(v), r["id"]) for r, v in zip(chunk, vecs, strict=True)],
            )
        db.commit()
        self.store._kvec_cache.clear()
        for card in self.store.threads():
            self.store.set_thread_centroid(card.id, mean(self.store.thread_vectors(card.id, 50)))
        return len(rows) + len(notes)

    def close(self) -> None:
        self.store.close()

    def __enter__(self) -> Keeper:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    # ----------------------------------------------------------------- core
    def _embed(self, text: str) -> Vector:
        return self.embedder.embed([text])[0]

    @property
    def last_thread_id(self) -> int | None:
        row = self.store.db.execute(
            "SELECT thread_id FROM messages WHERE conversation=? AND thread_id IS NOT NULL "
            "ORDER BY id DESC LIMIT 1",
            (self.conversation,),
        ).fetchone()
        return int(row["thread_id"]) if row else None

    def route(
        self, text: str, vec: Vector | None = None, speaker: str | None = None
    ) -> RouteResult:
        """Decide where `text` would go without storing anything."""
        vec = vec if vec is not None else self._embed(text)
        result, _ = self.router.route(
            text,
            vec,
            conversation=self.conversation,
            last_thread=self.last_thread_id,
            speaker=speaker or self.speaker,
        )
        return result

    def add_user_message(
        self,
        text: str,
        speaker: str | None = None,
        *,
        budget: int | None = None,
        created: float | None = None,
    ) -> ContextPackage:
        """Store a user message in the right thread and return the context to send."""
        msg, card, vec = self._ingest_user(text, speaker, created)
        reason = self.last_route.reason if self.last_route else ""
        return self.build_context(card, text, vec, current=msg, budget=budget, reason=reason)

    def ingest(
        self,
        text: str,
        *,
        role: str = "user",
        speaker: str | None = None,
        created: float | None = None,
    ) -> Message:
        """Store a message without building context (for importing an existing chat)."""
        if role == "user":
            return self._ingest_user(text, speaker, created)[0]
        return self.add_assistant_message(text, created=created)

    def _ingest_user(
        self, text: str, speaker: str | None, created: float | None
    ) -> tuple[Message, ThreadCard, Vector]:
        speaker = speaker or self.speaker
        now = created if created is not None else time.time()
        self.archive_idle(now=now)
        vec = self._embed(text)
        first = not self.store.messages(self.conversation, limit=1)
        result = self.route(text, vec, speaker)
        if result.created:
            fields = new_card_fields(text, speaker)
            card = self.store.create_thread(
                conversation=self.conversation, space=self.space, created=now, **fields
            )
            result = result.model_copy(update={"thread_id": card.id})
        self.last_route = result
        key, kvec = self._key(result.thread_id, speaker, text, vec)
        msg = self.store.add_message(
            conversation=self.conversation,
            space=self.space,
            role="user",
            speaker=speaker,
            text=text,
            vec=vec,
            thread_id=result.thread_id,
            created=now,
            key=key,
            kvec=kvec,
            defer_kvec=kvec is None,
        )
        if first and self.pin_first_message:
            self.store.add_pin(
                self.space,
                f"First request ({msg.mid}): {text.strip()}",
                conversation=self.conversation,
                source_mid=msg.mid,
            )
        card = self._touch(result.thread_id, msg)
        self.router.update_centroid(card.id)
        return msg, card, vec

    def _key(
        self, thread_id: int | None, speaker: str, text: str, vec: Vector
    ) -> tuple[str, Vector | None]:
        """Contextual key for indexing: the message plus its thread title and owner, so a
        line like "It uses Postgres" is findable as part of "Zayd's todo app". The key
        vector is None when a separate search embedder will compute it later."""
        card = self.store.thread(thread_id) if thread_id is not None else None
        key = text
        if card is not None and self.s.contextual_keys:
            key = f"{card.title} (owner {card.owner}) | {speaker}: {text}"
        if self.rembedder is not self.embedder:
            return key, None
        return key, vec if key == text else self._embed(key)

    def add_assistant_message(
        self, text: str, *, thread_id: int | None = None, created: float | None = None
    ) -> Message:
        """Store the model's reply in the thread of the last user message."""
        tid = thread_id if thread_id is not None else self.last_thread_id
        vec = self._embed(text)
        key, kvec = self._key(tid, "assistant", text, vec)
        msg = self.store.add_message(
            conversation=self.conversation,
            space=self.space,
            role="assistant",
            speaker="assistant",
            text=text,
            vec=vec,
            thread_id=tid,
            created=created,
            key=key,
            kvec=kvec,
            defer_kvec=kvec is None,
        )
        if tid is not None:
            self._touch(tid, msg)
        return msg

    def peek(self, text: str, *, budget: int | None = None) -> ContextPackage:
        """Context that `text` would get, without storing it (for questions and previews)."""
        vec = self._embed(text)
        result = self.route(text, vec)
        if result.created:
            f = new_card_fields(text, self.speaker)
            card = ThreadCard(
                id=0,
                conversation=self.conversation,
                space=self.space,
                title=f["title"],
                owner=f["owner"],
                goal=f["goal"],
            )
        else:
            card = self.store.thread(result.thread_id)  # type: ignore[assignment]
            assert card is not None
        tmp = Message(
            id=-1,
            mid="(new)",
            conversation=self.conversation,
            space=self.space,
            thread_id=card.id,
            role="user",
            speaker=self.speaker,
            text=text,
            created=time.time(),
        )
        return self.build_context(card, text, vec, current=tmp, budget=budget, reason=result.reason)

    def _touch(self, thread_id: int, msg: Message) -> ThreadCard:
        card = self.store.thread(thread_id)
        assert card is not None, f"thread {thread_id} not found"
        card = apply_patch(card, heuristic_patch(msg))
        card.last_active = msg.created
        card.last_mid = msg.mid
        card.n_messages += 1
        if card.status == "paused":
            card.status = "open"
        self.store.save_card(card)
        if self.helper and msg.role == "user":
            n = self.store.card_counter(thread_id) + 1
            self.store.set_card_counter(thread_id, n)
            if n % self.s.card_update_every == 0:
                patch = llm_patch(self.helper, card, self.store.thread_messages(thread_id, limit=8))
                if patch is not None:
                    card = apply_patch(card, patch)
                    self.store.save_card(card)
        return card

    def build_context(
        self,
        card: ThreadCard,
        text: str,
        vec: Vector,
        *,
        current: Message | None,
        budget: int | None = None,
        reason: str = "",
    ) -> ContextPackage:
        budget = budget or self.s.budget_tokens
        others = [c for c in self.store.threads(conversation=self.conversation) if c.id != card.id]
        pins = self.store.pins(self.space, self.conversation)
        thread_msgs = self.store.thread_messages(card.id) if card.id else []
        named = explicit_owner(text)
        rvec = vec if self.rembedder is self.embedder else embed_query(self.rembedder, text)
        mixed: list[tuple[Message, str | None]] | None = None
        if self.s.unified:
            mixed = self._search_unified(text, rvec, card.id, thread_msgs, named)
            if not self.s.cross_thread:
                mixed = [(m, lab) for m, lab in mixed if lab is None]
            older, cross = [], []
        else:
            older = (
                self._search_thread(text, rvec, card.id, thread_msgs, k=self.s.thread_k)
                if card.id
                else []
            )
            cross = self._search_cross(text, rvec, card.id, named) if self.s.cross_thread else []
        owner = named or card.owner
        notes = [
            n
            for n, _ in self.retriever.search(text, vec, space=self.space, owner=owner)
            if n.thread_id != card.id
        ]
        pkg = pack(
            active=card,
            others=others,
            pinned=[p for _, p, _ in pins],
            thread_msgs=thread_msgs,
            older_candidates=older,
            notes=notes,
            current=current,
            budget=budget,
            map_max=self.s.map_max_threads,
            cross=cross,
            cross_max=self.s.cross_k,
            recent_share=self.s.recent_share,
            older_share=self.s.older_share,
            mixed=mixed,
            short_below=self.s.short_below,
        )
        pkg.route_reason = reason
        pkg.extra["pinned_mids"] = [m for _, _, m in pins if m]
        return pkg

    def _search_thread(
        self,
        text: str,
        vec: Vector,
        thread_id: int,
        msgs: list[Message] | None = None,
        k: int = 6,
    ) -> list[Message]:
        kw = self.store.search_keys(text, thread_id=thread_id, limit=20)
        vecs = self.store.key_vectors(thread_id=thread_id)
        vs = sorted(((cosine(vec, v), mid) for mid, v in vecs.items()), reverse=True)
        lists = [kw, [mid for s, mid in vs[:20] if s > 0.1]]
        if msgs and asks_decision(text):
            lists.append(_decision_ranking(text, msgs))
        fused = rrf(lists)
        top = [i for i, _ in sorted(fused.items(), key=lambda x: -x[1])[:k]]
        by_id = self.store.messages_by_ids(top)
        return [by_id[i] for i in top if i in by_id]

    def _search_unified(
        self,
        text: str,
        vec: Vector,
        thread_id: int,
        thread_msgs: list[Message],
        named: str | None,
    ) -> list[tuple[Message, str | None]]:
        """One ranked list over the whole space: keyword and vector rankings over contextual
        keys, plus the same rankings inside the active thread (weighted by `thread_weight`),
        plus decision messages when the query asks about a decision. Active-thread messages
        get label None; others get a thread/owner label. A named owner filters other
        threads."""
        n = self.s.pool_k
        lists: list[tuple[list[int], float]] = []
        kw = self.store.search_keys(text, space=self.space, limit=n)
        vecs = self.store.key_vectors(space=self.space, limit=self.s.cross_scan)
        vs = sorted(((cosine(vec, v), mid) for mid, v in vecs.items()), reverse=True)
        lists += [(kw, 1.0), ([mid for s, mid in vs[:n] if s > self.s.cross_min_score], 1.0)]
        if thread_id and self.s.thread_weight > 0:
            tset = {m.id for m in thread_msgs}
            lists += [
                ([i for i in kw if i in tset], self.s.thread_weight),
                (
                    [mid for s, mid in vs if mid in tset][: self.s.thread_k * 2],
                    self.s.thread_weight,
                ),
            ]
            if asks_decision(text):
                lists.append((_decision_ranking(text, thread_msgs), self.s.thread_weight))
        scores: dict[int, float] = {}
        for ranking, w in lists:
            for r, i in enumerate(ranking):
                scores[i] = scores.get(i, 0.0) + w / (60 + r + 1)
        if self.s.neighbor_weight > 0 and scores:
            spread: dict[int, float] = {}
            w = self.s.neighbor_weight
            for i, sc in scores.items():
                for d in range(1, self.s.neighbor_window + 1):
                    for j in (i - d, i + d):
                        spread[j] = max(spread.get(j, 0.0), sc * w**d)
            near = self.store.messages_by_ids(list(spread))
            for j, sc in spread.items():
                if j in near and near[j].space == self.space:
                    scores[j] = scores.get(j, 0.0) + sc
        about = self._named_speaker(text)
        if about and self.s.speaker_boost > 0:
            pre = self.store.messages_by_ids(list(scores))
            for i, pm in pre.items():
                if pm.speaker.lower() == about:
                    scores[i] *= 1.0 + self.s.speaker_boost
        ranked = [i for i, _ in sorted(scores.items(), key=lambda x: -x[1])][: n * 2]
        msgs = self.store.messages_by_ids(ranked)
        if self.reranker is not None and ranked:
            ranked = self._rerank(text, ranked, msgs)
        owners = {c.id: c.owner for c in self.store.threads(space=self.space)}
        out: list[tuple[Message, str | None]] = []
        for i in ranked:
            m = msgs.get(i)
            if m is None:
                continue
            if m.thread_id == thread_id and thread_id:
                out.append((m, None))
                continue
            if m.thread_id is None:
                continue
            owner = owners.get(m.thread_id, "?")
            if named and owner.lower() != named.lower():
                continue
            label = f"T{m.thread_id}, owner {owner}"
            if m.conversation != self.conversation:
                label += ", earlier session"
            out.append((m, label))
        return out

    def _named_speaker(self, text: str) -> str | None:
        """The one speaker of this space (other than the default names) that the query
        names, lowercased, or None."""
        low = text.lower()
        hits = [
            sp.lower()
            for sp in self.store.speakers(self.space)
            if sp.lower() not in ("user", "assistant")
            and re.search(rf"\b{re.escape(sp.lower())}\b", low)
        ]
        return hits[0] if len(hits) == 1 else None

    def _rerank(self, text: str, ranked: list[int], msgs: dict[int, Message]) -> list[int]:
        assert self.reranker is not None
        k = self.s.rerank_k
        head = [i for i in ranked[:k] if i in msgs]
        docs = [(i, f"{msgs[i].speaker}: {msgs[i].text}") for i in head]
        sc = self.reranker.scores(text, docs)
        by_rr = sorted(head, key=lambda i: -sc[i])
        if self.s.rerank_mode == "replace":
            new_head = by_rr
        else:
            fused = rrf([head, by_rr])
            new_head = sorted(head, key=lambda i: -fused[i])
        return new_head + ranked[k:]

    def _search_cross(
        self, text: str, vec: Vector, thread_id: int, named: str | None
    ) -> list[tuple[Message, str]]:
        """Messages from other threads and earlier sessions of this space that match the
        query (hybrid keyword + vector over contextual keys). If the query names an owner,
        only that owner's threads are searched."""
        k = self.s.cross_k
        exclude = thread_id or None
        kw = self.store.search_keys(text, space=self.space, exclude_thread=exclude, limit=30)
        vecs = self.store.key_vectors(
            space=self.space, exclude_thread=exclude, limit=self.s.cross_scan
        )
        vs = sorted(((cosine(vec, v), mid) for mid, v in vecs.items()), reverse=True)
        fused = rrf([kw, [mid for s, mid in vs[:30] if s > self.s.cross_min_score]])
        ranked = [i for i, _ in sorted(fused.items(), key=lambda x: -x[1])]
        msgs = self.store.messages_by_ids(ranked[: k * 4])
        owners = {c.id: c.owner for c in self.store.threads(space=self.space)}
        out: list[tuple[Message, str]] = []
        for i in ranked[: k * 4]:
            m = msgs.get(i)
            if m is None or m.thread_id is None:
                continue
            owner = owners.get(m.thread_id, "?")
            if named and owner.lower() != named.lower():
                continue
            label = f"T{m.thread_id}, owner {owner}"
            if m.conversation != self.conversation:
                label += ", earlier session"
            out.append((m, label))
            if len(out) >= k:
                break
        return out

    # -------------------------------------------------------------- threads
    def threads(
        self, include_done: bool = True, all_conversations: bool = False
    ) -> list[ThreadCard]:
        if all_conversations:
            return self.store.threads(space=self.space, include_done=include_done)
        return self.store.threads(conversation=self.conversation, include_done=include_done)

    def thread(self, thread_id: int) -> ThreadCard | None:
        return self.store.thread(thread_id)

    def thread_messages(self, thread_id: int, limit: int | None = None) -> list[Message]:
        return self.store.thread_messages(thread_id, limit=limit)

    def update_thread(self, thread_id: int | None, patch: CardPatch) -> ThreadCard:
        tid = thread_id if thread_id is not None else self.last_thread_id
        if tid is None:
            raise ValueError("no thread yet")
        card = self.store.thread(tid)
        if card is None:
            raise ValueError(f"thread {tid} not found")
        card = apply_patch(card, patch)
        self.store.save_card(card)
        if card.status == "done":
            archive_thread(self.store, self.embedder, card)
        return card

    def close_thread(self, thread_id: int | None = None) -> list[int]:
        """Mark a thread done and archive it into long-term notes."""
        tid = thread_id if thread_id is not None else self.last_thread_id
        if tid is None:
            return []
        card = self.store.thread(tid)
        if card is None:
            return []
        card.status = "done"
        self.store.save_card(card)
        return archive_thread(self.store, self.embedder, card)

    def archive_idle(self, now: float | None = None) -> int:
        """Pause and archive threads that have been quiet for `idle_minutes`."""
        now = now if now is not None else time.time()
        n = 0
        for card in self.store.threads(conversation=self.conversation, include_done=False):
            if now - card.last_active < self.s.idle_minutes * 60:
                continue
            if card.archived_at is not None and card.archived_at >= card.last_active:
                continue
            card.status = "paused"
            self.store.save_card(card)
            archive_thread(self.store, self.embedder, card)
            n += 1
        return n

    def archive_conversation(self, conversation: str | None = None) -> int:
        """Archive every thread of a conversation that changed since its last archive."""
        n = 0
        for card in self.store.threads(conversation=conversation or self.conversation):
            if card.archived_at is not None and card.archived_at >= card.last_active:
                continue
            archive_thread(self.store, self.embedder, card)
            n += 1
        return n

    def archive_stale_conversations(self) -> int:
        """Archive threads from other conversations in this space (e.g. ended sessions)."""
        n = 0
        for card in self.store.threads(space=self.space):
            if card.conversation == self.conversation:
                continue
            if card.archived_at is not None and card.archived_at >= card.last_active:
                continue
            archive_thread(self.store, self.embedder, card)
            n += 1
        return n

    # --------------------------------------------------------------- memory
    def recall(
        self, query: str, *, owner: str | None = None, limit: int = 8
    ) -> list[tuple[Note, float]]:
        return self.retriever.search(
            query, self._embed(query), space=self.space, owner=owner, limit=limit
        )

    def remember(
        self,
        text: str,
        *,
        kind: str = "note",
        owner: str | None = None,
        thread_id: int | None = None,
        entities: list[str] | None = None,
    ) -> int:
        """Write a long-term note directly (and add decisions to the thread card)."""
        from .text import extract_entities

        tid = thread_id if thread_id is not None else self.last_thread_id
        card = self.store.thread(tid) if tid is not None else None
        if card is not None and kind == "decision":
            card = apply_patch(card, CardPatch(add_decisions=[text]))
            self.store.save_card(card)
        return self.store.add_note(
            space=self.space,
            owner=owner or (card.owner if card else self.speaker),
            kind=kind,
            text=text,
            vec=self._embed(text),
            entities=entities or extract_entities(text),
            thread_id=None,
            conversation=self.conversation,
        )

    def pin(
        self, text: str | None = None, *, mid: str | None = None, project_wide: bool = False
    ) -> int:
        """Pin text (or an existing message by id) so it is never dropped from context."""
        source = None
        if mid:
            m = self.store.message_by_mid(self.conversation, mid)
            if m is None:
                raise ValueError(f"message {mid} not found")
            self.store.set_pinned(m.id)
            text, source = (text or m.text), m.mid
        if not text:
            raise ValueError("nothing to pin")
        conv = None if project_wide else self.conversation
        return self.store.add_pin(self.space, text.strip(), conversation=conv, source_mid=source)

    def pins(self) -> list[tuple[int, str, str | None]]:
        return self.store.pins(self.space, self.conversation)

    def unpin(self, pin_id: int) -> bool:
        return self.store.remove_pin(pin_id)

    # ---------------------------------------------------------------- admin
    def export(self) -> dict[str, Any]:
        return {
            "space": self.space,
            "conversation": self.conversation,
            "threads": [c.model_dump() for c in self.store.threads(space=self.space)],
            "notes": [n.model_dump() for n in self.store.notes(self.space)],
            "pins": [{"id": i, "text": t, "source": s} for i, t, s in self.pins()],
            "graph": self.store.graph(self.space),
        }

    def import_memory(self, data: dict[str, Any], *, dry_run: bool = False) -> dict[str, int]:
        """Restore the notes and pins of an `export()` into the current space.

        Threads and raw messages are not restored: the export holds only thread cards, and a
        card without its messages cannot be searched. Notes and pins that are already in the
        space (same kind and text, or same pin text) are skipped, so importing twice is safe.
        Pins come back project-wide. Returns counts of what was (or, with `dry_run`, would be)
        added, skipped as duplicates, or skipped as invalid.
        """
        if not isinstance(data, dict):
            raise ValueError("not a ContextMux export: expected a JSON object")
        counts = {
            "notes_added": 0,
            "notes_duplicate": 0,
            "notes_invalid": 0,
            "pins_added": 0,
            "pins_duplicate": 0,
            "pins_invalid": 0,
        }
        kinds = set(get_args(NoteKind))
        have_notes: set[tuple[str, str]] = {
            (n.kind, n.text.strip()) for n in self.store.notes(self.space)
        }
        for raw in data.get("notes") or []:
            text = raw.get("text") if isinstance(raw, dict) else None
            kind = str(raw.get("kind", "note")) if isinstance(raw, dict) else ""
            if not isinstance(text, str) or not text.strip() or kind not in kinds:
                counts["notes_invalid"] += 1
                continue
            if (kind, text.strip()) in have_notes:
                counts["notes_duplicate"] += 1
                continue
            have_notes.add((kind, text.strip()))
            counts["notes_added"] += 1
            if dry_run:
                continue
            owner = raw.get("owner")
            created = raw.get("created")
            entities = raw.get("entities")
            self.store.add_note(
                space=self.space,
                owner=owner if isinstance(owner, str) else None,
                kind=kind,
                text=text,
                vec=self._embed(text),
                entities=[e for e in entities if isinstance(e, str)]
                if isinstance(entities, list)
                else [],
                conversation=self.conversation,
                created=float(created) if isinstance(created, int | float) else None,
            )
        have_pins = {t.strip() for _, t, _ in self.store.pins(self.space, self.conversation)}
        for raw in data.get("pins") or []:
            text = raw.get("text") if isinstance(raw, dict) else None
            if not isinstance(text, str) or not text.strip():
                counts["pins_invalid"] += 1
                continue
            if text.strip() in have_pins:
                counts["pins_duplicate"] += 1
                continue
            have_pins.add(text.strip())
            counts["pins_added"] += 1
            if not dry_run:
                self.store.add_pin(self.space, text.strip(), conversation=None)
        return counts

    def reset(self, everything: bool = False) -> None:
        self.store.reset(None if everything else self.space)

    def summary_line(self) -> str:
        cards = self.threads(include_done=False)
        notes = len(self.store.notes(self.space))
        return f"{len(cards)} open threads, {notes} notes in space {first_sentence(self.space, 60)}"


def _decision_ranking(query: str, msgs: list[Message]) -> list[int]:
    """Messages that state a decision, best word overlap with the query first, then newest."""
    q = set(content_tokens(query))
    scored = [(len(q & set(content_tokens(m.text))), m.id) for m in msgs if is_decision(m.text)]
    return [i for _, i in sorted(scored, key=lambda x: (-x[0], -x[1]))]
