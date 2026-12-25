import re
import socket

import pytest

from course_companion.assistant import Companion
from course_companion.config import PROJECT_DIR, Settings
from course_companion.storage import Store


@pytest.fixture(scope="module")
def real_companion(tmp_path_factory):
    if not (PROJECT_DIR / "models" / "qwen2.5-1.5b-instruct-q4_k_m.gguf").exists():
        pytest.skip("Run the one-time model download first")
    root = tmp_path_factory.mktemp("offline-integration")
    (root / "models").symlink_to(PROJECT_DIR / "models", target_is_directory=True)
    (root / "data").mkdir()
    original = Store(PROJECT_DIR / "data" / "companion.sqlite3")
    copied = Store(root / "data" / "companion.sqlite3")
    with original.connect() as source, copied.connect() as dest:
        source.backup(dest)
    return Companion(Settings(root=root, transcripts=PROJECT_DIR.parent / "transcripts"))


@pytest.mark.integration
@pytest.mark.parametrize(
    "query,expected",
    [
        ("Why does Terraform need state?", {50, 51, 58, 60, 61}),
        ("How does the digital twin remember conversations?", {35, 38, 40, 42}),
        ("Which embedding dimensions does the S3 vector index need?", {77, 80, 82}),
        ("What does Langfuse show about agent activity?", {111, 112, 113}),
        ("How does Clerk authenticate users?", {15, 16, 17, 18}),
    ],
)
def test_retrieval_finds_taught_material(real_companion, query, expected):
    results = real_companion.library.search(query, limit=4)
    assert any(s["lecture"] in expected for s in results)
    for source in results:
        doc = real_companion.store.document(source["document_id"])
        assert source["text"] in " ".join(doc["content"].split())
        assert source["filename"] == doc["filename"]


@pytest.mark.integration
def test_actual_generation_without_python_network_access(real_companion, monkeypatch):
    def blocked(*args, **kwargs):
        raise AssertionError("Runtime attempted network access")

    monkeypatch.setattr(socket.socket, "connect", blocked)
    monkeypatch.setattr(socket, "create_connection", blocked)
    conversation = real_companion.store.new_conversation()
    result = real_companion.answer(conversation, "Why does Terraform need state?")
    assert result.status == "complete"
    assert "state" in result.text.lower() and "terraform" in result.text.lower()
    assert len(result.text) > 80 and result.sources
    references = {int(n) for n in re.findall(r"\[(\d+)\]", result.text)}
    assert references and references <= {s["number"] for s in result.sources}
    assert len(real_companion.store.messages(conversation)) == 2


@pytest.mark.integration
def test_outside_course_question_is_declined(real_companion):
    conversation = real_companion.store.new_conversation()
    result = real_companion.answer(conversation, "Give me a recipe for chocolate cake frosting.")
    assert result.status == "unsupported"
    assert result.sources == []
