import hashlib
import re
import threading
from pathlib import Path

import numpy as np

from .config import section_for
from .storage import Store

INDEX_VERSION = "minilm-arm64-int8-paragraph-v1"
STOP_WORDS = set(
    "a an and are as at be can could did do does explain for from how i in is it "
    "me my of on or please should tell that the their them these they this to "
    "was we what when where which why will with would you your about course "
    "lecture lectures session learn learned work works help understand using use".split()
)


def tokens(text: str) -> list[str]:
    return [t for t in re.findall(r"[a-zA-Z][a-zA-Z0-9_]+", text.lower()) if t not in STOP_WORDS]


def split_transcript(text: str) -> list[tuple[int, str]]:
    """Split transcripts into overlapping passages and keep their paragraph numbers."""
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
    result = []
    for number, paragraph in enumerate(paragraphs, 1):
        words = paragraph.split()
        for start in range(0, len(words), 115):
            fragment = " ".join(words[start : start + 145])
            if fragment:
                result.append((number, fragment))
            if start + 145 >= len(words):
                break
    return result


class Library:
    def __init__(self, store: Store, embedder, directory: Path):
        self.store = store
        self.embedder = embedder
        self.directory = directory
        self._lock = threading.RLock()
        self._rows = None
        self._vectors = None

    def index(self, progress=lambda text: None, force: bool = False) -> dict:
        with self._lock:
            files = sorted(self.directory.glob("*.txt"))
            if not files:
                raise FileNotFoundError(f"No transcript .txt files found in {self.directory}")
            entries = []
            signature = hashlib.sha256(INDEX_VERSION.encode())
            for file in files:
                match = re.match(r"(\d+)\s*-\s*(.+?)(?:\.en_US)?\.txt$", file.name)
                if not match:
                    continue
                content = file.read_text(encoding="utf-8-sig")
                fingerprint = hashlib.sha256(content.encode()).hexdigest()
                signature.update(file.name.encode())
                signature.update(fingerprint.encode())
                entries.append(
                    (file, int(match[1]), match[2].replace("_", ":"), content, fingerprint)
                )
            if not entries:
                raise ValueError(
                    "Transcript files must start with a lecture number, such as 001 - Title.txt."
                )
            with self.store.connect() as db:
                row = db.execute(
                    "SELECT value FROM metadata WHERE key='index_signature'"
                ).fetchone()
                if row and row[0] == signature.hexdigest() and not force:
                    self._reload()
                    return self.store.stats()
            progress("Reading your lecture transcripts…")
            records = []
            prepared = []
            for file, lecture, title, content, fingerprint in entries:
                chunks = split_transcript(content)
                prepared.append((file, lecture, title, content, fingerprint, chunks))
                records.extend(f"{title}\n{text}" for _, text in chunks)
            vectors = self.embedder.encode(
                records,
                progress=lambda done, total: progress(
                    f"Building searchable memory · {done:,} of {total:,} passages"
                ),
            )
            progress("Saving your local library…")
            # Keep the old index if any part of the refresh fails.
            with self.store.connect() as db:
                db.execute("DELETE FROM chunk_search")
                db.execute("DELETE FROM chunks")
                filenames = [entry[0].name for entry in prepared]
                db.execute(
                    "DELETE FROM documents WHERE filename NOT IN ("
                    + ",".join("?" for _ in filenames)
                    + ")",
                    filenames,
                )
                offset = 0
                for file, lecture, title, content, fingerprint, chunks in prepared:
                    cursor = db.execute(
                        "INSERT INTO documents (filename,title,lecture,section,words,fingerprint,content) "
                        "VALUES (?,?,?,?,?,?,?) ON CONFLICT(filename) DO UPDATE SET "
                        "title=excluded.title,lecture=excluded.lecture,section=excluded.section,"
                        "words=excluded.words,fingerprint=excluded.fingerprint,content=excluded.content "
                        "RETURNING id",
                        (
                            file.name,
                            title,
                            lecture,
                            section_for(lecture),
                            len(content.split()),
                            fingerprint,
                            content,
                        ),
                    )
                    document_id = cursor.fetchone()[0]
                    for ordinal, (paragraph, text) in enumerate(chunks):
                        cursor = db.execute(
                            "INSERT INTO chunks (document_id,ordinal,paragraph,text,vector) "
                            "VALUES (?,?,?,?,?)",
                            (document_id, ordinal, paragraph, text, vectors[offset].tobytes()),
                        )
                        db.execute(
                            "INSERT INTO chunk_search(rowid,text,title) VALUES (?,?,?)",
                            (cursor.lastrowid, text, title),
                        )
                        offset += 1
                db.execute(
                    "INSERT OR REPLACE INTO metadata VALUES ('index_signature',?)",
                    (signature.hexdigest(),),
                )
                db.execute(
                    "INSERT OR REPLACE INTO metadata VALUES ('index_version',?)", (INDEX_VERSION,)
                )
            self._reload()
            return self.store.stats()

    def _reload(self):
        with self.store.connect() as db:
            records = db.execute(
                "SELECT c.id,c.document_id,c.paragraph,c.text,c.vector,d.lecture,d.title,d.section,"
                "d.filename,d.fingerprint "
                "FROM chunks c JOIN documents d ON d.id=c.document_id ORDER BY c.id"
            ).fetchall()
        self._rows = [{k: row[k] for k in row.keys() if k != "vector"} for row in records]
        self._vectors = (
            np.vstack([np.frombuffer(r["vector"], dtype=np.float32) for r in records])
            if records
            else np.empty((0, 384), dtype=np.float32)
        )

    def search(
        self, query: str, section: int | None = None, document_id: int | None = None, limit: int = 5
    ) -> list[dict]:
        with self._lock:
            if self._rows is None:
                self._reload()
            if not self._rows:
                return []
            query_vector = self.embedder.encode([query])[0]
            dense = self._vectors @ query_vector
            keywords = list(dict.fromkeys(tokens(query)))[:20]
            lexical = {}
            if keywords:
                expression = " OR ".join(f'"{word}"' for word in keywords)
                with self.store.connect() as db:
                    lexical = {
                        r["rowid"]: rank
                        for rank, r in enumerate(
                            db.execute(
                                "SELECT rowid FROM chunk_search WHERE chunk_search MATCH ? "
                                "ORDER BY bm25(chunk_search,1.0,2.5) LIMIT 100",
                                (expression,),
                            )
                        )
                    }
            candidates = []
            for index, row in enumerate(self._rows):
                if section and row["section"] != section:
                    continue
                if document_id and row["document_id"] != document_id:
                    continue
                title_tokens = set(tokens(row["title"]))
                title_bonus = sum(word in title_tokens for word in keywords) / max(len(keywords), 1)
                rank_bonus = 0.15 / (1 + lexical[row["id"]] / 10) if row["id"] in lexical else 0
                score = float(dense[index]) + rank_bonus + 0.12 * title_bonus
                candidates.append((score, index))
            candidates.sort(reverse=True)
            chosen = []
            counts = {}
            for score, index in candidates:
                row = self._rows[index]
                if counts.get(row["document_id"], 0) >= (limit if document_id else 2):
                    continue
                # Skip near-duplicates so the results cover more of the lecture.
                if any(
                    row["document_id"] == old["document_id"]
                    and float(self._vectors[index] @ self._vectors[old["_index"]]) > 0.94
                    for old in chosen
                ):
                    continue
                chosen.append(
                    {
                        **row,
                        "score": round(score, 4),
                        "similarity": round(float(dense[index]), 4),
                        "_index": index,
                    }
                )
                counts[row["document_id"]] = counts.get(row["document_id"], 0) + 1
                if len(chosen) == limit:
                    break
            for number, row in enumerate(chosen, 1):
                del row["_index"]
                row["number"] = number
            return chosen

    def export_conversation(self, conversation_id: str, target: Path):
        messages = self.store.messages(conversation_id)
        lines = [
            "# Course Companion conversation",
            "",
            "Generated locally. Verify answers against the cited lecture passages.",
            "",
        ]
        for message in messages:
            lines += [
                f"## {'You' if message['role'] == 'user' else 'Course Companion'}",
                "",
                message["content"],
                "",
            ]
            for source in message["sources"]:
                lines += [
                    f"[{source['number']}] Lecture {source['lecture']} · {source['title']}",
                    f"Paragraph {source['paragraph']}",
                    "",
                    "> " + source["text"],
                    "",
                ]
        target.write_text("\n".join(lines), encoding="utf-8")
