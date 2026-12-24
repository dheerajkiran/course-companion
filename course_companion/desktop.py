"""Desktop chat, transcript reader, and request history."""

import html
import re
import sys
import threading
from pathlib import Path

from PySide6.QtCore import QObject, QRunnable, Qt, QThreadPool, QTimer, Signal
from PySide6.QtGui import QIcon, QTextCursor
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QDialog,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSplitter,
    QStackedWidget,
    QTableWidget,
    QTableWidgetItem,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from .config import SECTIONS

STYLE = """
QWidget { color: #25342f; font-family: '.AppleSystemUIFont', 'Segoe UI', sans-serif; font-size: 13px; }
QMainWindow, QDialog { background: #fcfcf8; }
QFrame#sidebar { background: #f0f2eb; border-right: 1px solid #e1e5dc; }
QFrame#sourcePanel { background: #f5f6f0; border-left: 1px solid #e2e6dd; }
QLabel#brand { color: #203e32; font-size: 18px; font-weight: 700; }
QLabel#brandMark { background: #224c3b; color: #eff7e8; border-radius: 12px;
    font-size: 28px; font-weight: 600; }
QLabel#eyebrow { color: #7a857c; font-size: 10px; font-weight: 650; letter-spacing: 1.3px; }
QLabel#pageTitle { font-size: 25px; font-weight: 650; color: #243f32; }
QLabel#heroTitle { font-size: 38px; font-weight: 600; color: #254b39; }
QLabel#muted { color: #79847c; font-size: 12px; }
QLabel#bodyCopy { color: #6c7970; font-size: 14px; line-height: 1.4; }
QLabel#offline { color: #387451; background: #e6efdf; padding: 6px 10px;
    border-radius: 10px; font-size: 11px; font-weight: 600; }
QLabel#sourceNumber { background: #e5ecdc; color: #496544; border-radius: 7px;
    font-size: 12px; font-weight: 700; }
QLabel#statValue { color: #284b38; font-size: 27px; font-weight: 650; }
QLabel#messageRole { color: #7b877b; font-size: 10px; letter-spacing: 1px; font-weight: 650; }
QPushButton { background: #ffffff; border: 1px solid #dce2d5; border-radius: 9px;
    padding: 9px 13px; color: #3b5142; font-weight: 500; }
QPushButton:hover { background: #eaf0e1; border-color: #b5c7a9; }
QPushButton:pressed { background: #dfe9d5; }
QPushButton:disabled { color: #a3aaa0; background: #f1f2ed; border-color: #e4e7df; }
QPushButton#primary { background: #2e593f; color: #ffffff; border: 1px solid #2e593f; }
QPushButton#primary:hover { background: #214832; }
QPushButton#primary:disabled { background: #a6b5a3; border-color: #a6b5a3; }
QPushButton#nav { background: transparent; border: 0; text-align: left;
    padding: 12px 13px; font-weight: 500; }
QPushButton#nav:checked { background: #e0e8d6; color: #2c5138; font-weight: 650; }
QPushButton#nav:hover { background: #e8edde; }
QPushButton#example { text-align: left; padding: 15px; background: #f8faf3;
    border: 1px solid #e1e7d7; font-size: 13px; }
QPushButton#sourceCard { text-align: left; border: 0; padding: 0; background: transparent; }
QFrame#composer { background: white; border: 1px solid #cfdac6; border-radius: 14px; }
QFrame#answer { background: #ffffff; border: 1px solid #e3e7dc; border-radius: 13px; }
QFrame#question { background: #edf2e5; border: 1px solid #e0e7d6; border-radius: 13px; }
QFrame#sourceCard { background: #ffffff; border: 1px solid #e1e6d9; border-radius: 11px; }
QFrame#stat { background: #f4f7ed; border: 1px solid #dfe7d5; border-radius: 12px; }
QPlainTextEdit { background: transparent; border: 0; padding: 2px; font-size: 14px; }
QTextBrowser { background: transparent; border: 0; padding: 0; font-size: 14px; }
QLineEdit, QComboBox { background: white; border: 1px solid #dce2d5;
    border-radius: 8px; padding: 8px 10px; }
QComboBox::drop-down { border: 0; width: 22px; }
QComboBox QAbstractItemView { background: white; selection-background-color: #e3edda; }
QListWidget { border: 0; background: transparent; outline: none; }
QListWidget::item { padding: 10px 8px; border-radius: 7px; color: #61705f; }
QListWidget::item:selected { background: #e1e9d7; color: #2c5138; }
QListWidget::item:hover { background: #e8edde; }
QTableWidget { background: white; border: 1px solid #e0e5d9; border-radius: 9px;
    gridline-color: #edf0e7; selection-background-color: #edf4e4; selection-color: #27452f; }
QHeaderView::section { background: #f4f6ef; color: #78846e; padding: 10px;
    border: 0; border-bottom: 1px solid #e1e5d9; font-size: 11px; }
QTableWidget::item { padding: 9px; }
QScrollArea { border: 0; background: transparent; }
QScrollArea > QWidget > QWidget { background: transparent; }
QScrollBar:vertical { background: transparent; width: 7px; margin: 0; }
QScrollBar::handle:vertical { background: #d7dece; border-radius: 3px; min-height: 25px; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QSplitter::handle { background: #e4e8de; width: 1px; }
QToolTip { color: #263c2d; background: #fcfff8; border: 1px solid #d5dfc9; }
"""


def label(text, name=None, wrap=False):
    widget = QLabel(text)
    if name:
        widget.setObjectName(name)
    widget.setWordWrap(wrap)
    return widget


def button(text, action, name=None):
    widget = QPushButton(text)
    widget.setCursor(Qt.CursorShape.PointingHandCursor)
    if name:
        widget.setObjectName(name)
    widget.clicked.connect(action)
    return widget


def clear_layout(layout):
    while layout.count():
        item = layout.takeAt(0)
        if item.widget():
            item.widget().hide()
            item.widget().deleteLater()
        elif item.layout():
            clear_layout(item.layout())


class Signals(QObject):
    result = Signal(object)
    error = Signal(str)
    status = Signal(str)
    sources = Signal(object)
    token = Signal(str)
    finished = Signal()


class Worker(QRunnable):
    def __init__(self, function):
        super().__init__()
        self.function = function
        self.signals = Signals()

    def run(self):
        try:
            self.signals.result.emit(self.function(self.signals))
        except Exception as error:
            self.signals.error.emit(str(error))
        finally:
            self.signals.finished.emit()


class Composer(QPlainTextEdit):
    submitted = Signal()

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and not (
            event.modifiers() & Qt.KeyboardModifier.ShiftModifier
        ):
            self.submitted.emit()
        else:
            super().keyPressEvent(event)


class OfflineText(QTextBrowser):
    """Display answer text without loading external resources."""

    def loadResource(self, resource_type, url):
        return None


class MessageCard(QFrame):
    citation_clicked = Signal(int)

    def __init__(self, role: str, text: str = "", sources=None):
        super().__init__()
        self.setObjectName("question" if role == "user" else "answer")
        self.sources = sources or []
        self.role = role
        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 14, 18, 16)
        layout.setSpacing(8)
        layout.addWidget(label("YOU" if role == "user" else "COURSE COMPANION", "messageRole"))
        self.body = OfflineText()
        self.body.setOpenLinks(False)
        self.body.setOpenExternalLinks(False)
        self.body.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.body.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.body.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.body.anchorClicked.connect(self._citation)
        self.body.document().documentLayout().documentSizeChanged.connect(self._fit)
        layout.addWidget(self.body)
        if role == "assistant":
            self.detail = label("Generated locally · check the supporting passages", "muted")
            layout.addWidget(self.detail)
        self.set_text(text)

    def _citation(self, url):
        if url.scheme() == "source" and url.path().isdigit():
            self.citation_clicked.emit(int(url.path()))

    def set_text(self, text):
        # Escape HTML from both user input and the model before accepting Markdown.
        text = html.escape(text)
        valid = {s["number"] for s in self.sources}
        text = re.sub(
            r"\[(\d+)\]", lambda m: f"[{m[0]}](source:{m[1]})" if int(m[1]) in valid else m[0], text
        )
        self.body.setMarkdown(text)
        QTimer.singleShot(0, self._fit)

    def _fit(self, *args):
        height = int(self.body.document().size().height()) + 8
        self.body.setFixedHeight(max(30, height))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.body.document().setTextWidth(max(100, self.body.viewport().width()))
        self._fit()


class Reader(QDialog):
    ask_lecture = Signal(int)

    def __init__(self, store, document_id: int, source=None, parent=None):
        super().__init__(parent)
        doc = store.document(document_id)
        if not doc:
            doc = {
                "lecture": source["lecture"],
                "section": source["section"],
                "title": source["title"],
                "words": len(source["text"].split()),
                "content": source["text"],
            }
            source = None
        self.setWindowTitle(f"Lecture {doc['lecture']:03} · Course Companion")
        self.resize(900, 720)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(26, 22, 26, 24)
        layout.setSpacing(13)
        layout.addWidget(
            label(f"LECTURE {doc['lecture']:03}  /  SECTION {doc['section']}", "eyebrow")
        )
        layout.addWidget(label(doc["title"], "pageTitle", True))
        layout.addWidget(label(f"Original transcript · {doc['words']:,} words", "muted"))
        self.text = QPlainTextEdit()
        self.text.setReadOnly(True)
        self.text.setPlainText(doc["content"])
        self.text.setStyleSheet(
            "QPlainTextEdit { background: white; border: 1px solid #e0e5d9; border-radius: 9px; padding: 16px; }"
        )
        layout.addWidget(self.text, 1)
        if source and source.get("fingerprint", doc.get("fingerprint")) == doc.get("fingerprint"):
            paragraphs = [p.strip() for p in re.split(r"\n\s*\n", doc["content"]) if p.strip()]
            if 0 < source["paragraph"] <= len(paragraphs):
                paragraph = paragraphs[source["paragraph"] - 1]
                position = doc["content"].find(paragraph)
                cursor = self.text.textCursor()
                cursor.setPosition(position)
                cursor.setPosition(position + len(paragraph), QTextCursor.MoveMode.KeepAnchor)
                self.text.setTextCursor(cursor)
                self.text.centerCursor()
        actions = QHBoxLayout()
        actions.addWidget(label("Source text is shown exactly as provided.", "muted"))
        actions.addStretch()
        actions.addWidget(
            button("Ask about this lecture", lambda: self._ask(document_id), "primary")
        )
        layout.addLayout(actions)

    def _ask(self, document_id):
        self.ask_lecture.emit(document_id)
        self.accept()


class MainWindow(QMainWindow):
    def __init__(self, companion):
        super().__init__()
        self.companion = companion
        self.store = companion.store
        self.pool = QThreadPool(self)
        self.pool.setMaxThreadCount(1)
        self.workers = []
        self.busy = False
        self.ready = False
        self.stop_event = threading.Event()
        self.conversation_id = None
        self.current_sources = []
        self.partial = ""
        self.pending_card = None
        self.setWindowTitle("Course Companion — Offline study space")
        self.resize(1400, 920)
        self.setMinimumSize(1120, 760)
        icon = companion.settings.root / "assets" / "icon.svg"
        if icon.exists():
            self.setWindowIcon(QIcon(str(icon)))
        root = QWidget()
        self.setCentralWidget(root)
        layout = QHBoxLayout(root)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self._sidebar())
        self.pages = QStackedWidget()
        self.pages.addWidget(self._chat_page())
        self.pages.addWidget(self._library_page())
        self.pages.addWidget(self._activity_page())
        layout.addWidget(self.pages, 1)
        self.stream_timer = QTimer(self)
        self.stream_timer.setInterval(70)
        self.stream_timer.timeout.connect(self._paint_stream)
        QTimer.singleShot(50, self._initialize)

    def _sidebar(self):
        frame = QFrame()
        frame.setObjectName("sidebar")
        frame.setFixedWidth(236)
        box = QVBoxLayout(frame)
        box.setContentsMargins(19, 26, 19, 20)
        box.setSpacing(12)
        brand = QHBoxLayout()
        mark = label("c", "brandMark")
        mark.setFixedSize(43, 43)
        mark.setAlignment(Qt.AlignmentFlag.AlignCenter)
        brand.addWidget(mark)
        brand.addWidget(label("course\ncompanion", "brand"))
        brand.addStretch()
        box.addLayout(brand)
        box.addSpacing(15)
        self.new_button = button("+  New conversation", self.new_conversation, "primary")
        box.addWidget(self.new_button)
        self.nav_buttons = []
        for index, text in enumerate(("Ask a question", "Lecture library", "Activity")):
            nav = button(text, lambda checked=False, i=index: self.navigate(i), "nav")
            nav.setCheckable(True)
            nav.setChecked(index == 0)
            self.nav_buttons.append(nav)
            box.addWidget(nav)
        box.addSpacing(16)
        box.addWidget(label("RECENT CONVERSATIONS", "eyebrow"))
        self.recent = QListWidget()
        self.recent.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.recent.itemClicked.connect(self._open_conversation)
        box.addWidget(self.recent, 1)
        self.library_count = label("Preparing your library…", "muted", True)
        box.addWidget(self.library_count)
        box.addSpacing(12)
        box.addWidget(label("●  Offline", "offline"))
        box.addWidget(label("Your files and conversations\nstay on this computer.", "muted"))
        return frame

    def _chat_page(self):
        splitter = QSplitter(Qt.Orientation.Horizontal)
        main = QWidget()
        box = QVBoxLayout(main)
        box.setContentsMargins(30, 27, 30, 20)
        box.setSpacing(16)
        top = QHBoxLayout()
        top.addWidget(label("Ask a question", "pageTitle"))
        top.addStretch()
        self.export_button = button("Export", self.export_conversation)
        top.addWidget(self.export_button)
        box.addLayout(top)
        scope_row = QHBoxLayout()
        scope_row.addWidget(label("SEARCH IN", "eyebrow"))
        self.scope = QComboBox()
        self.scope.addItem("All lectures", (None, None))
        for number, title in SECTIONS.items():
            self.scope.addItem(f"Section {number} · {title}", (number, None))
        self.scope.setMaximumWidth(325)
        scope_row.addWidget(self.scope)
        scope_row.addStretch()
        box.addLayout(scope_row)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.feed = QWidget()
        self.feed_layout = QVBoxLayout(self.feed)
        self.feed_layout.setContentsMargins(0, 12, 0, 10)
        self.feed_layout.setSpacing(16)
        self.feed_layout.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.scroll.setWidget(self.feed)
        box.addWidget(self.scroll, 1)
        self._welcome()
        composer = QFrame()
        composer.setObjectName("composer")
        compose_box = QVBoxLayout(composer)
        compose_box.setContentsMargins(15, 12, 12, 12)
        self.input = Composer()
        self.input.setPlaceholderText("What would you like to understand?")
        self.input.setFixedHeight(65)
        self.input.submitted.connect(self.ask)
        compose_box.addWidget(self.input)
        compose_bottom = QHBoxLayout()
        self.status = label("Preparing your local library…", "muted")
        self.status.setWordWrap(True)
        compose_bottom.addWidget(self.status, 1)
        self.stop_button = button("Stop", self.stop_answer)
        self.stop_button.hide()
        compose_bottom.addWidget(self.stop_button)
        self.send_button = button("Ask Companion", self.ask, "primary")
        self.send_button.setEnabled(False)
        compose_bottom.addWidget(self.send_button)
        compose_box.addLayout(compose_bottom)
        box.addWidget(composer)
        foot = label("Enter to send · Shift + Enter for a new line", "muted")
        foot.setAlignment(Qt.AlignmentFlag.AlignCenter)
        box.addWidget(foot)
        splitter.addWidget(main)
        sources = QFrame()
        sources.setObjectName("sourcePanel")
        sources.setMinimumWidth(290)
        source_box = QVBoxLayout(sources)
        source_box.setContentsMargins(21, 31, 21, 20)
        source_box.setSpacing(12)
        source_box.addWidget(label("Supporting passages", "pageTitle"))
        self.source_count = label("Read the passages used for each answer.", "muted", True)
        source_box.addWidget(self.source_count)
        source_scroll = QScrollArea()
        source_scroll.setWidgetResizable(True)
        source_widget = QWidget()
        self.sources_layout = QVBoxLayout(source_widget)
        self.sources_layout.setContentsMargins(0, 10, 0, 0)
        self.sources_layout.setSpacing(12)
        self.sources_layout.setAlignment(Qt.AlignmentFlag.AlignTop)
        source_scroll.setWidget(source_widget)
        source_box.addWidget(source_scroll, 1)
        source_box.addWidget(
            label("Open a passage to read it in the original transcript.", "muted", True)
        )
        splitter.addWidget(sources)
        splitter.setSizes([730, 330])
        splitter.setChildrenCollapsible(False)
        self._show_sources([])
        return splitter

    def _welcome(self):
        clear_layout(self.feed_layout)
        welcome = QWidget()
        box = QVBoxLayout(welcome)
        box.setContentsMargins(8, 45, 8, 15)
        box.setSpacing(16)
        box.addWidget(label("COURSE NOTES", "eyebrow"))
        box.addWidget(label("Ask about\nyour lectures.", "heroTitle"))
        box.addWidget(
            label(
                "Ask a question and read the lecture passages used in the answer.",
                "bodyCopy",
                True,
            )
        )
        box.addSpacing(12)
        for question in (
            "Why does Terraform need state?",
            "How does the digital twin remember a conversation?",
            "How are embeddings used in the research pipeline?",
        ):
            box.addWidget(
                button(question, lambda checked=False, q=question: self._example(q), "example")
            )
        box.addStretch()
        self.feed_layout.addWidget(welcome)

    def _library_page(self):
        page = QWidget()
        box = QVBoxLayout(page)
        box.setContentsMargins(32, 29, 32, 28)
        box.setSpacing(17)
        top = QHBoxLayout()
        top.addWidget(label("Your lecture library", "pageTitle"))
        top.addStretch()
        self.rebuild_button = button("Refresh library", lambda: self._initialize(force=True))
        top.addWidget(self.rebuild_button)
        box.addLayout(top)
        box.addWidget(
            label("Browse transcripts or choose a lecture to read or summarize.", "bodyCopy")
        )
        self.lecture_search = QLineEdit()
        self.lecture_search.setPlaceholderText("Find a lecture by title, number, or section…")
        self.lecture_search.textChanged.connect(self._filter_lectures)
        box.addWidget(self.lecture_search)
        self.lecture_table = QTableWidget(0, 4)
        self.lecture_table.setHorizontalHeaderLabels(["Lecture", "Title", "Section", "Words"])
        self.lecture_table.horizontalHeader().setSectionResizeMode(
            1, QHeaderView.ResizeMode.Stretch
        )
        self.lecture_table.setColumnWidth(0, 80)
        self.lecture_table.setColumnWidth(2, 90)
        self.lecture_table.setColumnWidth(3, 90)
        self.lecture_table.verticalHeader().hide()
        self.lecture_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.lecture_table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.lecture_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.lecture_table.setShowGrid(False)
        self.lecture_table.setWordWrap(False)
        self.lecture_table.cellDoubleClicked.connect(lambda row, col: self._read_selected())
        box.addWidget(self.lecture_table, 1)
        bottom = QHBoxLayout()
        self.library_detail = label("Reading local transcripts…", "muted")
        bottom.addWidget(self.library_detail, 1)
        bottom.addWidget(button("Read transcript", self._read_selected))
        self.summary_button = button("Summarize lecture", self._summarize_selected, "primary")
        bottom.addWidget(self.summary_button)
        box.addLayout(bottom)
        return page

    def _activity_page(self):
        page = QWidget()
        box = QVBoxLayout(page)
        box.setContentsMargins(32, 29, 32, 28)
        box.setSpacing(17)
        top = QHBoxLayout()
        top.addWidget(label("Request history", "pageTitle"))
        top.addStretch()
        top.addWidget(label("●  All processing is local", "offline"))
        box.addLayout(top)
        box.addWidget(
            label(
                "Check response times, errors, and the passages used for each answer.",
                "bodyCopy",
                True,
            )
        )
        stat_row = QHBoxLayout()
        self.stat_values = []
        for title in ("QUESTIONS ASKED", "AVERAGE RESPONSE", "INDEXED PASSAGES"):
            card = QFrame()
            card.setObjectName("stat")
            card_box = QVBoxLayout(card)
            card_box.setContentsMargins(19, 18, 19, 18)
            card_box.addWidget(label(title, "eyebrow"))
            value = label("—", "statValue")
            self.stat_values.append(value)
            card_box.addWidget(value)
            stat_row.addWidget(card)
        box.addLayout(stat_row)
        box.addWidget(label("RECENT REQUESTS", "eyebrow"))
        self.activity_table = QTableWidget(0, 5)
        self.activity_table.setHorizontalHeaderLabels(
            ["Question", "Result", "Retrieval", "Generation", "Sources"]
        )
        self.activity_table.horizontalHeader().setSectionResizeMode(
            0, QHeaderView.ResizeMode.Stretch
        )
        for i in range(1, 5):
            self.activity_table.setColumnWidth(i, 105)
        self.activity_table.verticalHeader().hide()
        self.activity_table.setShowGrid(False)
        self.activity_table.setWordWrap(False)
        self.activity_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.activity_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        box.addWidget(self.activity_table, 1)
        self.model_detail = label("", "muted", True)
        box.addWidget(self.model_detail)
        return page

    def _start(self, function, done, status=None, sources=None, token=None):
        worker = Worker(function)
        worker.signals.result.connect(done)
        worker.signals.error.connect(self._error)
        if status:
            worker.signals.status.connect(status)
        if sources:
            worker.signals.sources.connect(sources)
        if token:
            worker.signals.token.connect(token)
        self.workers.append(worker)
        worker.signals.finished.connect(lambda: self._release(worker))
        self.pool.start(worker)
        return worker

    def _release(self, worker):
        if worker in self.workers:
            self.workers.remove(worker)
        self._set_busy(False)

    def _initialize(self, force=False):
        if self.busy:
            return
        self._set_busy(True)
        self._start(
            lambda signals: self.companion.library.index(signals.status.emit, force),
            self._initialized,
            self.status.setText,
        )

    def _initialized(self, stats):
        self.ready = True
        self.library_count.setText(f"{stats['lectures']} lectures · {stats['words']:,} words")
        self.library_detail.setText(f"{stats['lectures']} original transcripts · 4 course sections")
        self.status.setText("Ready. Ask something from your course.")
        self._load_lectures()
        self._recent()
        self._refresh_activity()

    def _set_busy(self, busy):
        self.busy = busy
        self.send_button.setEnabled(not busy and self.ready)
        self.new_button.setEnabled(not busy)
        self.rebuild_button.setEnabled(not busy)
        self.summary_button.setEnabled(not busy and self.ready)
        self.scope.setEnabled(not busy)
        self.recent.setEnabled(not busy)
        self.input.setReadOnly(busy)

    def navigate(self, index):
        self.pages.setCurrentIndex(index)
        for i, btn in enumerate(self.nav_buttons):
            btn.setChecked(i == index)
        if index == 2:
            self._refresh_activity()

    def new_conversation(self):
        if self.busy:
            return
        self.conversation_id = None
        self.current_sources = []
        self._welcome()
        self._show_sources([])
        self.recent.clearSelection()
        self.scope.setCurrentIndex(0)
        self.navigate(0)
        self.input.clear()
        self.input.setFocus()

    def _recent(self):
        self.recent.clear()
        for conversation in self.store.conversations():
            title = conversation["title"]
            item = QListWidgetItem(title[:28] + ("…" if len(title) > 28 else ""))
            item.setData(Qt.ItemDataRole.UserRole, conversation["id"])
            item.setToolTip(title)
            self.recent.addItem(item)
            if conversation["id"] == self.conversation_id:
                item.setSelected(True)

    def _open_conversation(self, item):
        if self.busy:
            return
        self.conversation_id = item.data(Qt.ItemDataRole.UserRole)
        clear_layout(self.feed_layout)
        last_sources = []
        for message in self.store.messages(self.conversation_id):
            self._add_message(message["role"], message["content"], message["sources"])
            if message["role"] == "assistant":
                last_sources = message["sources"]
        self._show_sources(last_sources)
        self.navigate(0)
        self._scroll_bottom()

    def _example(self, question):
        if not self.busy and self.ready:
            self.input.setPlainText(question)
            self.ask()

    def _add_message(self, role, text="", sources=None):
        card = MessageCard(role, text, sources)
        card.citation_clicked.connect(lambda n, ss=sources or []: self._open_citation(n, ss))
        self.feed_layout.addWidget(card)
        return card

    def ask(self):
        question = self.input.toPlainText().strip()
        if self.busy or not self.ready or not question:
            return
        if len(question) > 2000:
            self.status.setText("Please shorten your question to 2,000 characters.")
            return
        if not self.conversation_id:
            self.conversation_id = self.store.new_conversation()
            clear_layout(self.feed_layout)
        self._add_message("user", question)
        self.pending_card = self._add_message("assistant", "Finding relevant lecture passages…")
        self.partial = ""
        self.stop_event = threading.Event()
        self.input.clear()
        self._set_busy(True)
        self.stop_button.show()
        self.stop_button.setEnabled(True)
        self.stream_timer.start()
        section, document_id = self.scope.currentData()
        self._start(
            lambda signals: self.companion.answer(
                self.conversation_id,
                question,
                on_sources=signals.sources.emit,
                on_token=signals.token.emit,
                on_status=signals.status.emit,
                stop=self.stop_event,
                section=section,
                document_id=document_id,
            ),
            self._answer_done,
            self.status.setText,
            self._answer_sources,
            self._token,
        )
        self._scroll_bottom()

    def _answer_sources(self, sources):
        self._show_sources(sources)
        self.pending_card.sources = sources
        self.pending_card.citation_clicked.disconnect()
        self.pending_card.citation_clicked.connect(lambda n, ss=sources: self._open_citation(n, ss))

    def _token(self, token):
        self.partial += token

    def _paint_stream(self):
        if self.pending_card and self.partial:
            self.pending_card.set_text(self.partial)
            self._scroll_bottom()

    def _answer_done(self, answer):
        self.stream_timer.stop()
        self.pending_card.set_text(answer.text)
        self.pending_card.detail.setText(
            f"Local answer · {answer.generation_ms / 1000:.1f}s · {len(answer.sources)} supporting passages"
            if answer.status == "complete"
            else answer.status.capitalize()
        )
        self.pending_card = None
        self.stop_button.hide()
        self.status.setText(
            "Saved on this computer."
            if answer.status == "complete"
            else "Ready for another question."
        )
        self._recent()
        self._refresh_activity()
        self._scroll_bottom()

    def stop_answer(self):
        self.stop_event.set()
        self.stop_button.setEnabled(False)
        self.status.setText("Stopping the response…")

    def _error(self, message):
        self.stream_timer.stop()
        self.stop_button.hide()
        if self.pending_card:
            self.pending_card.set_text(
                "This answer could not be completed. Your question was saved so you can retry."
            )
            self.pending_card = None
        self.status.setText("Something needs attention. See the message for details.")
        self._recent()
        self._refresh_activity()
        QMessageBox.warning(self, "Course Companion", message)

    def _show_sources(self, sources):
        self.current_sources = sources
        clear_layout(self.sources_layout)
        self.source_count.setText(
            f"{len(sources)} retrieved passages · original lecture text"
            if sources
            else "Read the passages used for each answer."
        )
        if not sources:
            self.sources_layout.addSpacing(40)
            self.sources_layout.addWidget(label("No sources yet", "bodyCopy", True))
            self.sources_layout.addWidget(
                label("Sources appear here after you ask a question.", "muted", True)
            )
            return
        for source in sources:
            frame = QFrame()
            frame.setObjectName("sourceCard")
            box = QVBoxLayout(frame)
            box.setContentsMargins(14, 14, 14, 14)
            box.setSpacing(10)
            top = QHBoxLayout()
            number = label(str(source["number"]), "sourceNumber")
            number.setAlignment(Qt.AlignmentFlag.AlignCenter)
            number.setFixedSize(26, 26)
            top.addWidget(number)
            top.addWidget(label(f"LECTURE {source['lecture']:03}", "eyebrow"))
            top.addStretch()
            box.addLayout(top)
            title = re.sub(r"^Day \d+ - ", "", source["title"])
            heading = label(title, None, True)
            heading.setStyleSheet("font-weight: 600; font-size: 13px;")
            box.addWidget(heading)
            excerpt = source["text"][:250].rsplit(" ", 1)[0] + "…"
            box.addWidget(label(excerpt, "muted", True))
            box.addWidget(
                label(f"Section {source['section']} · paragraph {source['paragraph']}", "muted")
            )
            box.addWidget(
                button(
                    "Read in transcript",
                    lambda checked=False, s=source: self._reader(s["document_id"], s),
                )
            )
            self.sources_layout.addWidget(frame)

    def _open_citation(self, number, sources):
        match = next((s for s in sources if s["number"] == number), None)
        if match:
            self._reader(match["document_id"], match)

    def _reader(self, document_id, source=None):
        reader = Reader(self.store, document_id, source, self)
        reader.ask_lecture.connect(self._set_lecture)
        reader.exec()

    def _set_lecture(self, document_id):
        if self.busy:
            return
        doc = self.store.document(document_id)
        if not doc:
            self.status.setText("That lecture is no longer in the current library.")
            return
        self.scope.addItem(f"Lecture {doc['lecture']:03} only", (None, document_id))
        self.scope.setCurrentIndex(self.scope.count() - 1)
        self.navigate(0)
        self.input.setFocus()
        self.status.setText(f"Searching only lecture {doc['lecture']:03}.")

    def _load_lectures(self):
        self.documents = self.store.documents()
        self.lecture_table.setRowCount(len(self.documents))
        for row, doc in enumerate(self.documents):
            for col, text in enumerate(
                (f"{doc['lecture']:03}", doc["title"], str(doc["section"]), f"{doc['words']:,}")
            ):
                item = QTableWidgetItem(text)
                item.setToolTip(text)
                self.lecture_table.setItem(row, col, item)
            self.lecture_table.setRowHeight(row, 47)
        self._filter_lectures()

    def _filter_lectures(self):
        if not hasattr(self, "documents"):
            return
        query = self.lecture_search.text().lower().strip()
        for row, doc in enumerate(self.documents):
            haystack = f"{doc['lecture']:03} {doc['title']} section {doc['section']}".lower()
            self.lecture_table.setRowHidden(row, query not in haystack)

    def _selected_document(self):
        row = self.lecture_table.currentRow()
        return self.documents[row] if row >= 0 and hasattr(self, "documents") else None

    def _read_selected(self):
        doc = self._selected_document()
        if doc:
            self._reader(doc["id"])

    def _summarize_selected(self):
        doc = self._selected_document()
        if doc and not self.busy:
            self._set_lecture(doc["id"])
            self.input.setPlainText(
                f"Summarize the main ideas taught in lecture {doc['lecture']}: {doc['title']}"
            )
            self.ask()

    def _refresh_activity(self):
        rows = self.store.activities()
        stats = self.store.stats()
        self.stat_values[0].setText(str(stats["questions"]))
        completed = [r for r in rows if r["status"] == "complete"]
        average = sum(r["generation_ms"] + r["retrieval_ms"] for r in completed) / max(
            len(completed), 1
        )
        self.stat_values[1].setText(f"{average / 1000:.1f}s" if completed else "—")
        self.stat_values[2].setText(f"{stats['chunks']:,}")
        self.activity_table.setRowCount(len(rows))
        for row, entry in enumerate(rows):
            for col, text in enumerate(
                (
                    entry["question"],
                    entry["status"].capitalize(),
                    f"{entry['retrieval_ms']:.0f}ms",
                    f"{entry['generation_ms'] / 1000:.1f}s",
                    str(entry["sources"]),
                )
            ):
                item = QTableWidgetItem(text)
                item.setToolTip(entry["detail"] or text)
                self.activity_table.setItem(row, col, item)
            self.activity_table.setRowHeight(row, 44)
        models_ready = (
            self.companion.settings.chat_model.exists()
            and self.companion.settings.embedding_model.exists()
        )
        self.model_detail.setText(
            f"{'Models ready' if models_ready else 'Model setup needed'} · Qwen2.5 1.5B for answers · "
            "MiniLM for retrieval · Conversation history and activity are saved in local SQLite."
        )

    def export_conversation(self):
        if not self.conversation_id:
            self.status.setText("Start a conversation before exporting it.")
            return
        path, _ = QFileDialog.getSaveFileName(
            self, "Export conversation", "conversation.md", "Markdown (*.md)"
        )
        if path:
            self.companion.library.export_conversation(self.conversation_id, Path(path))
            self.status.setText("Conversation exported with its supporting passages.")

    def _scroll_bottom(self):
        QTimer.singleShot(
            35,
            lambda: self.scroll.verticalScrollBar().setValue(
                self.scroll.verticalScrollBar().maximum()
            ),
        )

    def closeEvent(self, event):
        if self.busy:
            self.stop_event.set()
            self.status.setText("Finishing local work before closing…")
            event.ignore()
            QTimer.singleShot(250, self.close)
        else:
            event.accept()


def run(companion, screenshot=None):
    app = QApplication.instance() or QApplication(sys.argv[:1])
    app.setApplicationName("Course Companion")
    app.setOrganizationName("CourseCompanionLocal")
    app.setStyle("Fusion")
    app.setStyleSheet(STYLE)
    window = MainWindow(companion)
    window.show()
    if screenshot:

        def capture():
            if not window.ready or window.busy:
                QTimer.singleShot(250, capture)
                return
            target = Path(screenshot)
            target.parent.mkdir(parents=True, exist_ok=True)
            window.grab().save(str(target))
            window.close()
            app.quit()

        QTimer.singleShot(1000, capture)
    return app.exec()
