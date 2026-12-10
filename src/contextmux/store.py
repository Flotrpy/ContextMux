"""One local SQLite file holds everything: messages, threads, notes and the entity graph."""

from __future__ import annotations

import json
import sqlite3
import time
from collections.abc import Callable, Iterable
from pathlib import Path

from .embed import Vector, from_blob, to_blob
from .models import Message, Note, ThreadCard
from .text import fts_query

SCHEMA = """
PRAGMA journal_mode=WAL;
PRAGMA foreign_keys=ON;

CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT);

CREATE TABLE IF NOT EXISTS messages (
  id INTEGER PRIMARY KEY,
  mid TEXT NOT NULL,
  conversation TEXT NOT NULL,
  space TEXT NOT NULL,
  thread_id INTEGER,
  role TEXT NOT NULL,
  speaker TEXT NOT NULL,
  text TEXT NOT NULL,
  created REAL NOT NULL,
  pinned INTEGER NOT NULL DEFAULT 0,
  vec BLOB
);
CREATE INDEX IF NOT EXISTS ix_messages_conv ON messages(conversation, id);
CREATE INDEX IF NOT EXISTS ix_messages_thread ON messages(thread_id, id);
CREATE VIRTUAL TABLE IF NOT EXISTS messages_fts USING fts5(
  text, content='messages', content_rowid='id', tokenize='porter unicode61'
);
CREATE TRIGGER IF NOT EXISTS messages_ai AFTER INSERT ON messages BEGIN
  INSERT INTO messages_fts(rowid, text) VALUES (new.id, new.text);
END;
CREATE TRIGGER IF NOT EXISTS messages_ad AFTER DELETE ON messages BEGIN
  INSERT INTO messages_fts(messages_fts, rowid, text) VALUES ('delete', old.id, old.text);
END;

-- Contextual keys: each message indexed together with its thread title, owner and speaker
-- (contextual retrieval / key expansion). rowid = messages.id.
CREATE VIRTUAL TABLE IF NOT EXISTS message_keys USING fts5(key, tokenize='porter unicode61');

CREATE TABLE IF NOT EXISTS pins (
  id INTEGER PRIMARY KEY,
  space TEXT NOT NULL,
  conversation TEXT,
  text TEXT NOT NULL,
  source_mid TEXT,
  created REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS threads (
  id INTEGER PRIMARY KEY,
  conversation TEXT NOT NULL,
  space TEXT NOT NULL,
  title TEXT NOT NULL,
  owner TEXT NOT NULL,
  goal TEXT NOT NULL DEFAULT '',
  status TEXT NOT NULL DEFAULT 'open',
  decisions TEXT NOT NULL DEFAULT '[]',
  open_questions TEXT NOT NULL DEFAULT '[]',
  entities TEXT NOT NULL DEFAULT '[]',
  last_active REAL NOT NULL,
  last_mid TEXT,
  n_messages INTEGER NOT NULL DEFAULT 0,
  card_n INTEGER NOT NULL DEFAULT 0,
  centroid BLOB,
  archived_at REAL
);
CREATE INDEX IF NOT EXISTS ix_threads_conv ON threads(conversation);

CREATE TABLE IF NOT EXISTS notes (
  id INTEGER PRIMARY KEY,
  space TEXT NOT NULL,
  owner TEXT,
  kind TEXT NOT NULL,
  text TEXT NOT NULL,
  thread_id INTEGER,
  conversation TEXT,
  entities TEXT NOT NULL DEFAULT '[]',
  source_mids TEXT NOT NULL DEFAULT '[]',
  created REAL NOT NULL,
  vec BLOB
);
CREATE INDEX IF NOT EXISTS ix_notes_space ON notes(space);
CREATE VIRTUAL TABLE IF NOT EXISTS notes_fts USING fts5(
  text, content='notes', content_rowid='id', tokenize='porter unicode61'
);
CREATE TRIGGER IF NOT EXISTS notes_ai AFTER INSERT ON notes BEGIN
  INSERT INTO notes_fts(rowid, text) VALUES (new.id, new.text);
END;
CREATE TRIGGER IF NOT EXISTS notes_ad AFTER DELETE ON notes BEGIN
  INSERT INTO notes_fts(notes_fts, rowid, text) VALUES ('delete', old.id, old.text);
END;

CREATE TABLE IF NOT EXISTS entities (
  id INTEGER PRIMARY KEY,
  space TEXT NOT NULL,
  name TEXT NOT NULL,
  key TEXT NOT NULL,
  UNIQUE(space, key)
);
CREATE TABLE IF NOT EXISTS note_entities (
  note_id INTEGER NOT NULL REFERENCES notes(id) ON DELETE CASCADE,
  entity_id INTEGER NOT NULL REFERENCES entities(id) ON DELETE CASCADE,
  PRIMARY KEY (note_id, entity_id)
);
"""


def _loads(s: str | None) -> list[str]:
    return list(json.loads(s)) if s else []


class Store:
    def __init__(self, path: str | Path) -> None:
        self.path = str(path)
        if self.path != ":memory:":
            Path(self.path).expanduser().parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(self.path, timeout=10)
        self.db.row_factory = sqlite3.Row
        self.db.executescript(SCHEMA)
        cols = {r["name"] for r in self.db.execute("PRAGMA table_info(messages)")}
        if "kvec" not in cols:
            self.db.execute("ALTER TABLE messages ADD COLUMN kvec BLOB")
        # Older databases: index messages that have no contextual key yet by their text.
        self.db.execute(
            "INSERT INTO message_keys(rowid, key) SELECT id, text FROM messages "
            "WHERE id NOT IN (SELECT rowid FROM message_keys)"
        )
        self.db.commit()
        self._kvec_cache: dict[int, Vector] = {}
        # Computes key vectors for messages stored with `defer_kvec` (set by Keeper).
        self.kvec_fn: Callable[[list[str]], list[Vector]] | None = None

    def close(self) -> None:
        self.db.close()

    # ---------------------------------------------------------------- meta
    def get_meta(self, key: str) -> str | None:
        row = self.db.execute("SELECT value FROM meta WHERE key=?", (key,)).fetchone()
        return row["value"] if row else None

    def set_meta(self, key: str, value: str) -> None:
        self.db.execute(
            "INSERT INTO meta(key, value) VALUES(?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            (key, value),
        )
        self.db.commit()

    # ------------------------------------------------------------ messages
    def next_mid(self, conversation: str) -> str:
        row = self.db.execute(
            "SELECT COUNT(*) AS n FROM messages WHERE conversation=?", (conversation,)
        ).fetchone()
        return f"M-{int(row['n']) + 1:04d}"

    def add_message(
        self,
        *,
        conversation: str,
        space: str,
        role: str,
        speaker: str,
        text: str,
        vec: Vector,
        thread_id: int | None,
        created: float | None = None,
        key: str | None = None,
        kvec: Vector | None = None,
        defer_kvec: bool = False,
    ) -> Message:
        """Store a message. With `defer_kvec`, its key vector is computed later, in a batch,
        by `kvec_fn` the first time a search needs it."""
        mid = self.next_mid(conversation)
        ts = created if created is not None else time.time()
        kv = kvec if kvec is not None else vec
        cur = self.db.execute(
            "INSERT INTO messages(mid, conversation, space, thread_id, role, speaker, text, "
            "created, vec, kvec) VALUES(?,?,?,?,?,?,?,?,?,?)",
            (
                mid,
                conversation,
                space,
                thread_id,
                role,
                speaker,
                text,
                ts,
                to_blob(vec),
                None if defer_kvec else to_blob(kv),
            ),
        )
        mid_id = int(cur.lastrowid or 0)
        self.db.execute("INSERT INTO message_keys(rowid, key) VALUES(?, ?)", (mid_id, key or text))
        if not defer_kvec:
            self._kvec_cache[mid_id] = kv
        self.db.commit()
        return self.message(int(cur.lastrowid or 0))  # type: ignore[return-value]

    @staticmethod
    def _msg(row: sqlite3.Row) -> Message:
        return Message(
            id=row["id"],
            mid=row["mid"],
            conversation=row["conversation"],
            space=row["space"],
            thread_id=row["thread_id"],
            role=row["role"],
            speaker=row["speaker"],
            text=row["text"],
            created=row["created"],
            pinned=bool(row["pinned"]),
        )

    def message(self, id_: int) -> Message | None:
        row = self.db.execute("SELECT * FROM messages WHERE id=?", (id_,)).fetchone()
        return self._msg(row) if row else None

    def message_by_mid(self, conversation: str, mid: str) -> Message | None:
        row = self.db.execute(
            "SELECT * FROM messages WHERE conversation=? AND mid=?", (conversation, mid)
        ).fetchone()
        return self._msg(row) if row else None

    def messages(self, conversation: str, limit: int | None = None) -> list[Message]:
        sql = "SELECT * FROM messages WHERE conversation=? ORDER BY id"
        rows = self.db.execute(sql, (conversation,)).fetchall()
        msgs = [self._msg(r) for r in rows]
        return msgs[-limit:] if limit else msgs

    def thread_messages(self, thread_id: int, limit: int | None = None) -> list[Message]:
        if limit:
            rows = self.db.execute(
                "SELECT * FROM (SELECT * FROM messages WHERE thread_id=? ORDER BY id DESC "
                "LIMIT ?) ORDER BY id",
                (thread_id, limit),
            ).fetchall()
        else:
            rows = self.db.execute(
                "SELECT * FROM messages WHERE thread_id=? ORDER BY id", (thread_id,)
            ).fetchall()
        return [self._msg(r) for r in rows]

    def thread_vectors(self, thread_id: int, limit: int) -> list[Vector]:
        rows = self.db.execute(
            "SELECT vec FROM messages WHERE thread_id=? AND role='user' ORDER BY id DESC LIMIT ?",
            (thread_id, limit),
        ).fetchall()
        return [from_blob(r["vec"]) for r in rows]

    def message_vectors(self, ids: Iterable[int]) -> dict[int, Vector]:
        ids = list(ids)
        if not ids:
            return {}
        q = ",".join("?" * len(ids))
        rows = self.db.execute(f"SELECT id, vec FROM messages WHERE id IN ({q})", ids).fetchall()
        return {r["id"]: from_blob(r["vec"]) for r in rows}

    def search_messages(
        self,
        query: str,
        *,
        conversation: str | None = None,
        thread_id: int | None = None,
        limit: int = 20,
    ) -> list[tuple[Message, float]]:
        q = fts_query(query)
        if not q:
            return []
        sql = (
            "SELECT m.*, bm25(messages_fts) AS rank FROM messages_fts "
            "JOIN messages m ON m.id = messages_fts.rowid WHERE messages_fts MATCH ?"
        )
        args: list[object] = [q]
        if conversation is not None:
            sql += " AND m.conversation=?"
            args.append(conversation)
        if thread_id is not None:
            sql += " AND m.thread_id=?"
            args.append(thread_id)
        sql += " ORDER BY rank LIMIT ?"
        args.append(limit)
        try:
            rows = self.db.execute(sql, args).fetchall()
        except sqlite3.OperationalError:
            return []
        return [(self._msg(r), float(r["rank"])) for r in rows]

    def speakers(self, space: str) -> list[str]:
        rows = self.db.execute(
            "SELECT DISTINCT speaker FROM messages WHERE space=? AND role='user'", (space,)
        ).fetchall()
        return [r[0] for r in rows if r[0]]

    def search_keys(
        self,
        query: str,
        *,
        conversation: str | None = None,
        space: str | None = None,
        thread_id: int | None = None,
        exclude_thread: int | None = None,
        limit: int = 30,
    ) -> list[int]:
        """Keyword search over contextual keys; returns message ids, best first."""
        q = fts_query(query)
        if not q:
            return []
        sql = (
            "SELECT m.id FROM message_keys k JOIN messages m ON m.id = k.rowid "
            "WHERE message_keys MATCH ?"
        )
        args: list[object] = [q]
        for col, val in (
            ("conversation", conversation),
            ("space", space),
            ("thread_id", thread_id),
        ):
            if val is not None:
                sql += f" AND m.{col}=?"
                args.append(val)
        if exclude_thread is not None:
            sql += " AND (m.thread_id IS NULL OR m.thread_id != ?)"
            args.append(exclude_thread)
        sql += " ORDER BY bm25(message_keys) LIMIT ?"
        args.append(limit)
        try:
            return [r[0] for r in self.db.execute(sql, args).fetchall()]
        except sqlite3.OperationalError:
            return []

    def key_vectors(
        self,
        *,
        conversation: str | None = None,
        space: str | None = None,
        thread_id: int | None = None,
        exclude_thread: int | None = None,
        limit: int | None = None,
    ) -> dict[int, Vector]:
        """Contextual vectors of the selected messages, newest `limit` only (cached)."""
        sql = "SELECT id, thread_id FROM messages WHERE 1=1"
        args: list[object] = []
        for col, val in (
            ("conversation", conversation),
            ("space", space),
            ("thread_id", thread_id),
        ):
            if val is not None:
                sql += f" AND {col}=?"
                args.append(val)
        if limit is not None:
            sql += " ORDER BY id DESC LIMIT ?"
            args.append(limit)
        rows = self.db.execute(sql, args).fetchall()
        ids = [r["id"] for r in rows if exclude_thread is None or r["thread_id"] != exclude_thread]
        missing = [i for i in ids if i not in self._kvec_cache]
        todo: list[tuple[int, str]] = []
        for start in range(0, len(missing), 500):
            chunk = missing[start : start + 500]
            q = ",".join("?" * len(chunk))
            for r in self.db.execute(
                "SELECT m.id, m.kvec, m.vec, COALESCE(k.key, m.text) AS key FROM messages m "
                f"LEFT JOIN message_keys k ON k.rowid = m.id WHERE m.id IN ({q})",
                chunk,
            ):
                if r["kvec"] is not None:
                    self._kvec_cache[r["id"]] = from_blob(r["kvec"])
                elif self.kvec_fn is not None:
                    todo.append((r["id"], r["key"]))
                else:
                    self._kvec_cache[r["id"]] = from_blob(r["vec"])
        if todo and self.kvec_fn is not None:
            for start in range(0, len(todo), 256):
                part = todo[start : start + 256]
                vecs = self.kvec_fn([k for _, k in part])
                self.db.executemany(
                    "UPDATE messages SET kvec=? WHERE id=?",
                    [(to_blob(v), i) for (i, _), v in zip(part, vecs, strict=True)],
                )
                for (i, _), v in zip(part, vecs, strict=True):
                    self._kvec_cache[i] = v
            self.db.commit()
        return {i: self._kvec_cache[i] for i in ids}

    def messages_by_ids(self, ids: Iterable[int]) -> dict[int, Message]:
        ids = list(ids)
        if not ids:
            return {}
        q = ",".join("?" * len(ids))
        rows = self.db.execute(f"SELECT * FROM messages WHERE id IN ({q})", ids).fetchall()
        return {r["id"]: self._msg(r) for r in rows}

    def set_pinned(self, message_id: int, pinned: bool = True) -> None:
        self.db.execute("UPDATE messages SET pinned=? WHERE id=?", (int(pinned), message_id))
        self.db.commit()

    # ---------------------------------------------------------------- pins
    def add_pin(
        self, space: str, text: str, conversation: str | None = None, source_mid: str | None = None
    ) -> int:
        cur = self.db.execute(
            "INSERT INTO pins(space, conversation, text, source_mid, created) VALUES(?,?,?,?,?)",
            (space, conversation, text, source_mid, time.time()),
        )
        self.db.commit()
        return int(cur.lastrowid or 0)

    def pins(self, space: str, conversation: str | None) -> list[tuple[int, str, str | None]]:
        rows = self.db.execute(
            "SELECT id, text, source_mid FROM pins WHERE space=? AND "
            "(conversation IS NULL OR conversation=?) ORDER BY id",
            (space, conversation),
        ).fetchall()
        return [(r["id"], r["text"], r["source_mid"]) for r in rows]

    def remove_pin(self, pin_id: int) -> bool:
        cur = self.db.execute("DELETE FROM pins WHERE id=?", (pin_id,))
        self.db.commit()
        return cur.rowcount > 0

    # ------------------------------------------------------------- threads
    def create_thread(
        self,
        *,
        conversation: str,
        space: str,
        title: str,
        owner: str,
        goal: str = "",
        created: float | None = None,
    ) -> ThreadCard:
        ts = created if created is not None else time.time()
        cur = self.db.execute(
            "INSERT INTO threads(conversation, space, title, owner, goal, last_active) "
            "VALUES(?,?,?,?,?,?)",
            (conversation, space, title, owner, goal, ts),
        )
        self.db.commit()
        return self.thread(int(cur.lastrowid or 0))  # type: ignore[return-value]

    @staticmethod
    def _card(row: sqlite3.Row) -> ThreadCard:
        return ThreadCard(
            id=row["id"],
            conversation=row["conversation"],
            space=row["space"],
            title=row["title"],
            owner=row["owner"],
            goal=row["goal"],
            status=row["status"],
            decisions=_loads(row["decisions"]),
            open_questions=_loads(row["open_questions"]),
            entities=_loads(row["entities"]),
            last_active=row["last_active"],
            last_mid=row["last_mid"],
            n_messages=row["n_messages"],
            archived_at=row["archived_at"],
        )

    def thread(self, thread_id: int) -> ThreadCard | None:
        row = self.db.execute("SELECT * FROM threads WHERE id=?", (thread_id,)).fetchone()
        return self._card(row) if row else None

    def threads(
        self, conversation: str | None = None, space: str | None = None, include_done: bool = True
    ) -> list[ThreadCard]:
        sql = "SELECT * FROM threads WHERE 1=1"
        args: list[object] = []
        if conversation is not None:
            sql += " AND conversation=?"
            args.append(conversation)
        if space is not None:
            sql += " AND space=?"
            args.append(space)
        if not include_done:
            sql += " AND status != 'done'"
        sql += " ORDER BY last_active DESC"
        return [self._card(r) for r in self.db.execute(sql, args).fetchall()]

    def save_card(self, card: ThreadCard) -> None:
        self.db.execute(
            "UPDATE threads SET title=?, owner=?, goal=?, status=?, decisions=?, open_questions=?,"
            " entities=?, last_active=?, last_mid=?, n_messages=?, archived_at=? WHERE id=?",
            (
                card.title,
                card.owner,
                card.goal,
                card.status,
                json.dumps(card.decisions),
                json.dumps(card.open_questions),
                json.dumps(card.entities),
                card.last_active,
                card.last_mid,
                card.n_messages,
                card.archived_at,
                card.id,
            ),
        )
        self.db.commit()

    def thread_centroid(self, thread_id: int) -> Vector:
        row = self.db.execute("SELECT centroid FROM threads WHERE id=?", (thread_id,)).fetchone()
        return from_blob(row["centroid"]) if row else []

    def set_thread_centroid(self, thread_id: int, vec: Vector) -> None:
        self.db.execute("UPDATE threads SET centroid=? WHERE id=?", (to_blob(vec), thread_id))
        self.db.commit()

    def card_counter(self, thread_id: int) -> int:
        row = self.db.execute("SELECT card_n FROM threads WHERE id=?", (thread_id,)).fetchone()
        return int(row["card_n"]) if row else 0

    def set_card_counter(self, thread_id: int, n: int) -> None:
        self.db.execute("UPDATE threads SET card_n=? WHERE id=?", (n, thread_id))
        self.db.commit()

    # --------------------------------------------------------------- notes
    def add_note(
        self,
        *,
        space: str,
        owner: str | None,
        kind: str,
        text: str,
        vec: Vector,
        entities: list[str],
        thread_id: int | None = None,
        conversation: str | None = None,
        source_mids: list[str] | None = None,
        created: float | None = None,
    ) -> int:
        cur = self.db.execute(
            "INSERT INTO notes(space, owner, kind, text, thread_id, conversation, entities, "
            "source_mids, created, vec) VALUES(?,?,?,?,?,?,?,?,?,?)",
            (
                space,
                owner,
                kind,
                text,
                thread_id,
                conversation,
                json.dumps(entities),
                json.dumps(source_mids or []),
                created if created is not None else time.time(),
                to_blob(vec),
            ),
        )
        note_id = int(cur.lastrowid or 0)
        for name in entities:
            eid = self.entity_id(space, name)
            self.db.execute(
                "INSERT OR IGNORE INTO note_entities(note_id, entity_id) VALUES(?,?)",
                (note_id, eid),
            )
        self.db.commit()
        return note_id

    def delete_thread_notes(self, thread_id: int) -> None:
        self.db.execute("DELETE FROM notes WHERE thread_id=?", (thread_id,))
        self.db.commit()

    @staticmethod
    def _note(row: sqlite3.Row) -> Note:
        return Note(
            id=row["id"],
            space=row["space"],
            owner=row["owner"],
            kind=row["kind"],
            text=row["text"],
            thread_id=row["thread_id"],
            conversation=row["conversation"],
            entities=_loads(row["entities"]),
            source_mids=_loads(row["source_mids"]),
            created=row["created"],
        )

    def note(self, note_id: int) -> Note | None:
        row = self.db.execute("SELECT * FROM notes WHERE id=?", (note_id,)).fetchone()
        return self._note(row) if row else None

    def notes(self, space: str | None = None) -> list[Note]:
        if space is None:
            rows = self.db.execute("SELECT * FROM notes ORDER BY id").fetchall()
        else:
            rows = self.db.execute(
                "SELECT * FROM notes WHERE space=? ORDER BY id", (space,)
            ).fetchall()
        return [self._note(r) for r in rows]

    def note_vectors(self, space: str) -> list[tuple[int, Vector]]:
        rows = self.db.execute("SELECT id, vec FROM notes WHERE space=?", (space,)).fetchall()
        return [(r["id"], from_blob(r["vec"])) for r in rows]

    def search_notes(self, query: str, space: str, limit: int = 20) -> list[tuple[int, float]]:
        q = fts_query(query)
        if not q:
            return []
        try:
            rows = self.db.execute(
                "SELECT n.id, bm25(notes_fts) AS rank FROM notes_fts JOIN notes n "
                "ON n.id = notes_fts.rowid WHERE notes_fts MATCH ? AND n.space=? "
                "ORDER BY rank LIMIT ?",
                (q, space, limit),
            ).fetchall()
        except sqlite3.OperationalError:
            return []
        return [(r["id"], float(r["rank"])) for r in rows]

    # -------------------------------------------------------------- graph
    def entity_id(self, space: str, name: str) -> int:
        key = name.lower()
        row = self.db.execute(
            "SELECT id FROM entities WHERE space=? AND key=?", (space, key)
        ).fetchone()
        if row:
            return int(row["id"])
        cur = self.db.execute(
            "INSERT INTO entities(space, name, key) VALUES(?,?,?)", (space, name, key)
        )
        return int(cur.lastrowid or 0)

    def entity_keys(self, space: str) -> dict[str, int]:
        rows = self.db.execute("SELECT id, key FROM entities WHERE space=?", (space,)).fetchall()
        return {r["key"]: r["id"] for r in rows}

    def notes_for_entities(self, entity_ids: Iterable[int]) -> dict[int, int]:
        """note_id -> number of the given entities it links to."""
        ids = list(entity_ids)
        if not ids:
            return {}
        q = ",".join("?" * len(ids))
        rows = self.db.execute(
            f"SELECT note_id, COUNT(*) AS c FROM note_entities WHERE entity_id IN ({q}) "
            "GROUP BY note_id",
            ids,
        ).fetchall()
        return {r["note_id"]: r["c"] for r in rows}

    def entities_for_notes(self, note_ids: Iterable[int]) -> set[int]:
        ids = list(note_ids)
        if not ids:
            return set()
        q = ",".join("?" * len(ids))
        rows = self.db.execute(
            f"SELECT DISTINCT entity_id FROM note_entities WHERE note_id IN ({q})", ids
        ).fetchall()
        return {r["entity_id"] for r in rows}

    def graph(self, space: str) -> dict[str, list[str]]:
        """Entity co-occurrence graph (entity -> neighbours) for inspection and export."""
        rows = self.db.execute(
            "SELECT a.name AS a, b.name AS b FROM note_entities x "
            "JOIN note_entities y ON x.note_id = y.note_id AND x.entity_id < y.entity_id "
            "JOIN entities a ON a.id = x.entity_id JOIN entities b ON b.id = y.entity_id "
            "WHERE a.space=?",
            (space,),
        ).fetchall()
        out: dict[str, set[str]] = {}
        for r in rows:
            out.setdefault(r["a"], set()).add(r["b"])
            out.setdefault(r["b"], set()).add(r["a"])
        return {k: sorted(v) for k, v in sorted(out.items())}

    # -------------------------------------------------------------- admin
    def reset(self, space: str | None = None) -> None:
        if space is None:
            for t in (
                "note_entities",
                "entities",
                "notes",
                "pins",
                "threads",
                "messages",
                "message_keys",
            ):
                self.db.execute(f"DELETE FROM {t}")
            self._kvec_cache.clear()
        else:
            self.db.execute(
                "DELETE FROM note_entities WHERE note_id IN (SELECT id FROM notes WHERE space=?)",
                (space,),
            )
            self.db.execute(
                "DELETE FROM message_keys WHERE rowid IN (SELECT id FROM messages WHERE space=?)",
                (space,),
            )
            for t in ("entities", "notes", "pins", "threads", "messages"):
                self.db.execute(f"DELETE FROM {t} WHERE space=?", (space,))
            self._kvec_cache.clear()
        self.db.commit()

    def spaces(self) -> list[str]:
        rows = self.db.execute(
            "SELECT space FROM messages UNION SELECT space FROM notes ORDER BY 1"
        ).fetchall()
        return [r[0] for r in rows]
