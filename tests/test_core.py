import hashlib
import threading
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import pytest

from course_companion.assistant import Companion
from course_companion.config import Settings, section_for
from course_companion.library import Library, split_transcript
from course_companion.storage import Store


class FakeEmbedder:
    def __init__(self):
        self.calls = 0
        self.fail = False

    def encode(self, texts, progress=None):
        self.calls += 1
        if self.fail:
            raise RuntimeError("Simulated encoder failure")
        rows = []
        for text in texts:
            values = np.frombuffer(hashlib.sha384(text.encode()).digest(), dtype=np.uint8)
            vector = np.tile(values.astype(np.float32), 8)
            rows.append(vector / np.linalg.norm(vector))
        if progress:
            progress(len(texts), len(texts))
        return np.array(rows, dtype=np.float32)


@pytest.fixture
def local_library(tmp_path):
    directory = tmp_path / "transcripts"
    directory.mkdir()
    (directory / "050 - Infrastructure.en_US.txt").write_text(
        "Terraform state tracks infrastructure.\n\nWorkspaces separate development and production."
    )
    (directory / "080 - Embeddings.en_US.txt").write_text(
        "Embeddings represent document meaning. Cosine similarity compares vectors."
    )
    store = Store(tmp_path / "local.sqlite3")
    encoder = FakeEmbedder()
    library = Library(store, encoder, directory)
    library.index()
    return library, store, encoder


def test_chunk_boundaries_keep_paragraph_references():
    text = " ".join(f"word{i}" for i in range(330)) + "\n\nA second paragraph."
    chunks = split_transcript(text)
    assert all(len(chunk.split()) <= 145 for _, chunk in chunks)
    assert chunks[0][0] == 1 and chunks[-1] == (2, "A second paragraph.")
    assert "word329" in chunks[-2][1]
    assert set(chunks[0][1].split()) & set(chunks[1][1].split())


def test_index_is_reused_and_sources_survive_refresh(local_library):
    library, store, encoder = local_library
    before = {d["filename"]: d["id"] for d in store.documents()}
    library.index()
    assert encoder.calls == 1
    library.index(force=True)
    assert before == {d["filename"]: d["id"] for d in store.documents()}
    with store.connect() as db:
        assert db.execute("SELECT COUNT(*) FROM chunk_search").fetchone()[0] == 3


def test_failed_rebuild_preserves_index(local_library):
    library, store, encoder = local_library
    before = store.stats()
    encoder.fail = True
    with pytest.raises(RuntimeError, match="encoder failure"):
        library.index(force=True)
    assert store.stats() == before
    assert len(store.documents()) == 2


def test_deleted_documents_are_removed_without_dangling_fts_rows(local_library):
    library, store, _ = local_library
    (library.directory / "080 - Embeddings.en_US.txt").unlink()
    library.index()
    assert store.stats()["lectures"] == 1
    with store.connect() as db:
        assert db.execute("SELECT COUNT(*) FROM chunk_search").fetchone()[0] == 2


def test_section_and_document_filters(local_library):
    library, store, _ = local_library
    results = library.search("Terraform", section=2)
    assert results and all(s["lecture"] == 50 for s in results)
    document_id = store.documents()[1]["id"]
    results = library.search("vectors", document_id=document_id)
    assert results and all(s["document_id"] == document_id for s in results)
    assert library.search("vectors", section=1) == []


def test_search_escapes_fts_operators(local_library):
    library, _, _ = local_library
    assert library.search('" OR * NOT (Terraform) --')


def test_conversations_survive_reopening_and_keep_source_snapshots(tmp_path):
    store = Store(tmp_path / "history.sqlite3")
    conversation = store.new_conversation()
    store.add_message(conversation, "user", "Why does state matter?")
    sources = [
        {
            "number": 1,
            "lecture": 50,
            "title": "Terraform",
            "paragraph": 1,
            "text": "State tracks infrastructure.",
        }
    ]
    store.add_message(conversation, "assistant", "It tracks resources. [1]", sources)
    reopened = Store(store.path)
    assert reopened.conversations()[0]["title"] == "Why does state matter?"
    assert reopened.messages(conversation)[1]["sources"] == sources
    export = tmp_path / "conversation.md"
    Library(reopened, None, tmp_path).export_conversation(conversation, export)
    assert "State tracks infrastructure." in export.read_text()


def test_store_handles_worker_connections_and_rolls_back(tmp_path):
    store = Store(tmp_path / "workers.sqlite3")
    conversation = store.new_conversation()
    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(lambda n: store.add_message(conversation, "user", f"Question {n}"), range(8)))
    assert len(store.messages(conversation)) == 8
    with pytest.raises(RuntimeError), store.connect() as db:
        db.execute("DELETE FROM conversations")
        raise RuntimeError("rollback")
    assert len(store.messages(conversation)) == 8


def make_companion(tmp_path, sources, model):
    companion = Companion(Settings(root=tmp_path, transcripts=tmp_path))
    companion.library.search = lambda *args, **kwargs: sources
    companion.model = model
    return companion


class StubModel:
    def __init__(self, error=False):
        self.called = False
        self.error = error
        self.history = None

    def stream(self, question, sources, history, stop):
        self.called = True
        self.history = history
        if self.error:
            raise RuntimeError("Model unavailable")
        yield "State tracks resources. "
        yield "[99]"


def test_unrelated_question_does_not_call_model(tmp_path):
    model = StubModel()
    companion = make_companion(tmp_path, [{"similarity": 0.15}], model)
    conversation = companion.store.new_conversation()
    result = companion.answer(conversation, "How do I bake a cake?")
    assert result.status == "unsupported" and not model.called
    assert companion.store.messages(conversation)[-1]["status"] == "unsupported"


def test_answers_link_only_retrieved_sources_and_keep_history(tmp_path):
    source = {
        "number": 1,
        "similarity": 0.8,
        "lecture": 50,
        "title": "Terraform",
        "paragraph": 1,
        "text": "State tracks resources.",
    }
    model = StubModel()
    companion = make_companion(tmp_path, [source], model)
    conversation = companion.store.new_conversation()
    result = companion.answer(conversation, "Explain state")
    assert "[99]" not in result.text and "[1]" in result.text
    assert result.sources == [source]
    companion.answer(conversation, "Can you give an example?")
    assert len(model.history) == 2
    assert len(companion.store.messages(conversation)) == 4


def test_generation_failure_keeps_question_and_activity(tmp_path):
    companion = make_companion(tmp_path, [{"number": 1, "similarity": 0.8}], StubModel(error=True))
    conversation = companion.store.new_conversation()
    with pytest.raises(RuntimeError, match="Model unavailable"):
        companion.answer(conversation, "Explain embeddings")
    messages = companion.store.messages(conversation)
    assert messages[0]["content"] == "Explain embeddings"
    assert messages[-1]["status"] == "error"
    assert companion.store.activities()[0]["status"] == "error"


def test_cancelled_request_is_saved(tmp_path):
    companion = make_companion(tmp_path, [], StubModel())
    conversation = companion.store.new_conversation()
    stop = threading.Event()
    stop.set()
    result = companion.answer(conversation, "Explain Terraform", stop=stop)
    assert result.status == "stopped"
    assert len(companion.store.messages(conversation)) == 2


@pytest.mark.parametrize("question", ["", "  ", "a" * 2001])
def test_invalid_questions_do_not_pollute_history(tmp_path, question):
    companion = make_companion(tmp_path, [], StubModel())
    conversation = companion.store.new_conversation()
    with pytest.raises(ValueError):
        companion.answer(conversation, question)
    assert companion.store.messages(conversation) == []


def test_course_boundaries():
    assert [section_for(n) for n in [1, 31, 32, 63, 64, 88, 89, 124]] == [1, 1, 2, 2, 3, 3, 4, 4]
