"""SQLite storage with a separate connection for each operation."""

import json
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class Store:
    def __init__(self, path: Path):
        self.path = path
        path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as db:
            db.executescript("""
                PRAGMA journal_mode=WAL;
                CREATE TABLE IF NOT EXISTS documents (
                    id INTEGER PRIMARY KEY, filename TEXT NOT NULL UNIQUE,
                    title TEXT NOT NULL, lecture INTEGER NOT NULL,
                    section INTEGER NOT NULL, words INTEGER NOT NULL,
                    fingerprint TEXT NOT NULL, content TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS chunks (
                    id INTEGER PRIMARY KEY, document_id INTEGER NOT NULL
                        REFERENCES documents(id) ON DELETE CASCADE,
                    ordinal INTEGER NOT NULL, paragraph INTEGER NOT NULL,
                    text TEXT NOT NULL, vector BLOB NOT NULL
                );
                CREATE INDEX IF NOT EXISTS chunk_document ON chunks(document_id);
                CREATE VIRTUAL TABLE IF NOT EXISTS chunk_search
                    USING fts5(text, title, tokenize='porter unicode61');
                CREATE TABLE IF NOT EXISTS metadata (key TEXT PRIMARY KEY, value TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS conversations (
                    id TEXT PRIMARY KEY, title TEXT NOT NULL,
                    created_at TEXT NOT NULL, updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS messages (
                    id INTEGER PRIMARY KEY, conversation_id TEXT NOT NULL
                        REFERENCES conversations(id) ON DELETE CASCADE,
                    role TEXT NOT NULL CHECK(role IN ('user','assistant')),
                    content TEXT NOT NULL, sources TEXT NOT NULL DEFAULT '[]',
                    status TEXT NOT NULL DEFAULT 'complete', created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS activity (
                    id INTEGER PRIMARY KEY, conversation_id TEXT,
                    question TEXT NOT NULL, status TEXT NOT NULL,
                    retrieval_ms REAL NOT NULL, generation_ms REAL NOT NULL,
                    sources INTEGER NOT NULL, tokens INTEGER NOT NULL DEFAULT 0,
                    detail TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL
                );
            """)

    @contextmanager
    def connect(self):
        db = sqlite3.connect(self.path, timeout=30)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        try:
            yield db
            db.commit()
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()

    def new_conversation(self, title: str = "New conversation") -> str:
        identifier = uuid.uuid4().hex
        with self.connect() as db:
            db.execute(
                "INSERT INTO conversations VALUES (?,?,?,?)", (identifier, title, now(), now())
            )
        return identifier

    def conversations(self) -> list[dict]:
        with self.connect() as db:
            return [
                dict(r)
                for r in db.execute(
                    "SELECT * FROM conversations ORDER BY updated_at DESC LIMIT 100"
                )
            ]

    def add_message(
        self,
        conversation_id: str,
        role: str,
        content: str,
        sources: list | None = None,
        status: str = "complete",
    ) -> int:
        with self.connect() as db:
            cursor = db.execute(
                "INSERT INTO messages (conversation_id,role,content,sources,status,created_at) "
                "VALUES (?,?,?,?,?,?)",
                (conversation_id, role, content, json.dumps(sources or []), status, now()),
            )
            count = db.execute(
                "SELECT COUNT(*) FROM messages WHERE conversation_id=? AND role='user'",
                (conversation_id,),
            ).fetchone()[0]
            if role == "user" and count == 1:
                title = " ".join(content.split())[:65]
                db.execute("UPDATE conversations SET title=? WHERE id=?", (title, conversation_id))
            db.execute("UPDATE conversations SET updated_at=? WHERE id=?", (now(), conversation_id))
            return cursor.lastrowid

    def messages(self, conversation_id: str) -> list[dict]:
        with self.connect() as db:
            rows = db.execute(
                "SELECT * FROM messages WHERE conversation_id=? ORDER BY id", (conversation_id,)
            ).fetchall()
        result = []
        for row in rows:
            message = dict(row)
            message["sources"] = json.loads(message["sources"])
            result.append(message)
        return result

    def documents(self) -> list[dict]:
        with self.connect() as db:
            return [
                dict(r)
                for r in db.execute(
                    "SELECT id,filename,title,lecture,section,words FROM documents ORDER BY lecture"
                )
            ]

    def document(self, identifier: int) -> dict | None:
        with self.connect() as db:
            row = db.execute("SELECT * FROM documents WHERE id=?", (identifier,)).fetchone()
            return dict(row) if row else None

    def stats(self) -> dict:
        with self.connect() as db:
            return {
                "lectures": db.execute("SELECT COUNT(*) FROM documents").fetchone()[0],
                "chunks": db.execute("SELECT COUNT(*) FROM chunks").fetchone()[0],
                "words": db.execute("SELECT COALESCE(SUM(words),0) FROM documents").fetchone()[0],
                "conversations": db.execute("SELECT COUNT(*) FROM conversations").fetchone()[0],
                "questions": db.execute("SELECT COUNT(*) FROM activity").fetchone()[0],
            }

    def record_activity(
        self,
        conversation_id: str,
        question: str,
        status: str,
        retrieval_ms: float,
        generation_ms: float,
        sources: int,
        tokens: int = 0,
        detail: str = "",
    ) -> None:
        with self.connect() as db:
            db.execute(
                "INSERT INTO activity (conversation_id,question,status,retrieval_ms,"
                "generation_ms,sources,tokens,detail,created_at) VALUES (?,?,?,?,?,?,?,?,?)",
                (
                    conversation_id,
                    question,
                    status,
                    retrieval_ms,
                    generation_ms,
                    sources,
                    tokens,
                    detail,
                    now(),
                ),
            )

    def activities(self) -> list[dict]:
        with self.connect() as db:
            return [
                dict(r) for r in db.execute("SELECT * FROM activity ORDER BY id DESC LIMIT 200")
            ]
