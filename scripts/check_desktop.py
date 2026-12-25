"""Check the desktop workflow with local models and a temporary database."""

import json
import os
import sys
import tempfile
import time
from pathlib import Path

os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["HF_HUB_DISABLE_TELEMETRY"] = "1"
os.environ["TOKENIZERS_PARALLELISM"] = "false"

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtWidgets import QApplication

from course_companion.assistant import Companion
from course_companion.config import PROJECT_DIR, Settings
from course_companion.desktop import STYLE, MainWindow, Reader
from course_companion.storage import Store


def wait_for(app, predicate, timeout=90):
    deadline = time.monotonic() + timeout
    while not predicate():
        if time.monotonic() > deadline:
            raise TimeoutError("Desktop check did not finish")
        app.processEvents()
        time.sleep(0.015)
    for _ in range(10):
        app.processEvents()
        time.sleep(0.02)


def main():
    artifacts = PROJECT_DIR / "artifacts"
    artifacts.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="companion-ui-") as directory:
        root = Path(directory)
        (root / "models").symlink_to(PROJECT_DIR / "models", target_is_directory=True)
        original = Store(PROJECT_DIR / "data" / "companion.sqlite3")
        local = Store(root / "data" / "companion.sqlite3")
        with original.connect() as source, local.connect() as destination:
            source.backup(destination)
        with local.connect() as db:
            db.execute("DELETE FROM conversations")
            db.execute("DELETE FROM activity")
        companion = Companion(Settings(root=root, transcripts=PROJECT_DIR.parent / "transcripts"))
        app = QApplication.instance() or QApplication([])
        app.setStyle("Fusion")
        app.setStyleSheet(STYLE)
        window = MainWindow(companion)
        errors = []
        window._error = errors.append
        window.show()
        wait_for(app, lambda: window.ready and not window.busy)
        window.grab().save(str(artifacts / "01-welcome.png"))
        window.input.setPlainText("Why does Terraform need state?")
        window.ask()
        wait_for(app, lambda: not window.busy)
        assert not errors, errors
        conversation_id = window.conversation_id
        messages = companion.store.messages(conversation_id)
        assert len(messages) == 2 and messages[-1]["status"] == "complete"
        assert "[1]" in messages[-1]["content"]
        assert len(window.current_sources) == 4
        window.grab().save(str(artifacts / "02-conversation.png"))
        source = window.current_sources[0]
        reader = Reader(companion.store, source["document_id"], source, window)
        reader.show()
        app.processEvents()
        assert (
            reader.text.toPlainText() == companion.store.document(source["document_id"])["content"]
        )
        reader.grab().save(str(artifacts / "03-source-reader.png"))
        reader.close()
        window.navigate(1)
        window.lecture_search.setText("terraform")
        app.processEvents()
        assert any(
            not window.lecture_table.isRowHidden(i) for i in range(window.lecture_table.rowCount())
        )
        window.grab().save(str(artifacts / "04-library.png"))
        window.navigate(2)
        app.processEvents()
        assert window.activity_table.rowCount() == 1
        window.grab().save(str(artifacts / "05-activity.png"))
        export = artifacts / "example-conversation.md"
        companion.library.export_conversation(conversation_id, export)
        assert "Paragraph" in export.read_text()
        window.new_conversation()
        assert window.conversation_id is None
        window._open_conversation(window.recent.item(0))
        assert window.conversation_id == conversation_id
        window.input.setPlainText("How does it separate development and production?")
        window.ask()
        window.stop_answer()
        wait_for(app, lambda: not window.busy)
        assert companion.store.messages(conversation_id)[-1]["status"] == "stopped"
        assert not window.input.isReadOnly() and window.send_button.isEnabled()
        window.input.setPlainText("Give me a recipe for chocolate cake frosting.")
        window.ask()
        wait_for(app, lambda: not window.busy)
        assert companion.store.messages(conversation_id)[-1]["status"] == "unsupported"
        window.close()
        app.processEvents()
        checks = {
            "ready": True,
            "generation": True,
            "source_reader": True,
            "library_filter": True,
            "activity": True,
            "export": True,
            "history_reopen": True,
            "stop_and_recover": True,
            "unsupported_question": True,
            "network": "denied by OS sandbox",
        }
        (artifacts / "desktop-checks.json").write_text(json.dumps(checks, indent=2))
        print(json.dumps(checks, indent=2))


if __name__ == "__main__":
    main()
