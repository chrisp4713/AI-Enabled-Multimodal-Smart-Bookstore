"""Store chat and Ask the Book.                                    UC-09, UC-14

Backend used
    llm.chat.answer(question, role) -> str             (Jessica) UC-09; starts with [RAG] or [LLM];
                                                       finance questions answered for the SU only
    llm.chat.ask_book(username, role, book_id, book_path, question, allow_spoilers) -> str   UC-14
    core.purchases.finance_report_text("SU")           (Sahadat) the SU's "Finance report" button
    core.accounts.purchase_history(username)           (Sahadat) which books the user owns

Ollama can take several seconds, so every call runs in the background.
If Ollama is not running, the answer explains how to start it (NFR-10).
"""
from __future__ import annotations

import html
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLineEdit,
    QPushButton,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from app.common import book, friendly_error, muted_label, run_in_background, title_label

# Folder with each book's full text: data/books/<id>.txt  (same folder llm/chat.py uses)
BOOK_TEXT_DIR = Path(__file__).resolve().parent.parent / "data" / "books"

_BADGES = {  # where the answer came from (UC-09 says it must be shown)
    "[RAG]": ("#2f6b4f", "From store documents"),
    "[LLM]": ("#5b4a8b", "General AI answer"),
}


class ChatPanel(QWidget):
    """Conversation bubbles + input box + Send button, shared by both chat screens.

    on_send(text) is called with what the user typed. The screen then calls
    reply(answer) or failed(error) when the answer comes back.
    """

    def __init__(self, placeholder: str, on_send, examples: list[str] | None = None):
        super().__init__()
        self.on_send = on_send
        self._messages: list[str] = []
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        self.history = QTextBrowser()
        self.history.setObjectName("chatHistory")
        self.history.setOpenExternalLinks(True)
        layout.addWidget(self.history, stretch=1)

        if examples:  # one-click example questions
            row = QHBoxLayout()
            for text in examples:
                chip = QPushButton(text)
                chip.setObjectName("chipButton")
                chip.clicked.connect(lambda _c=False, t=text: self.send_text(t))
                row.addWidget(chip)
            row.addStretch()
            layout.addLayout(row)

        bar = QFrame()
        bar.setObjectName("inputBar")
        row = QHBoxLayout(bar)
        row.setContentsMargins(8, 6, 6, 6)
        self.input = QLineEdit(placeholderText=placeholder)
        self.input.setObjectName("chatInput")
        self.input.returnPressed.connect(self._send)
        self.send_btn = QPushButton("Send")
        self.send_btn.setObjectName("primary")
        self.send_btn.clicked.connect(self._send)
        row.addWidget(self.input, stretch=1)
        row.addWidget(self.send_btn)
        layout.addWidget(bar)

    def _send(self):
        self.send_text(self.input.text().strip())

    def send_text(self, text: str):
        if not text or not self.send_btn.isEnabled():
            return
        self.input.clear()
        self.add("You", text)
        self.set_busy(True)   # lock the input until the answer arrives
        self.on_send(text)

    def clear(self, intro: str = ""):
        self._messages = []
        if intro:
            self.add("Assistant", intro)
        else:
            self._render()

    def add(self, who: str, text: str):
        badge = ""
        for tag, (color, caption) in _BADGES.items():
            if text.startswith(tag):
                text = text[len(tag):].strip()
                badge = (f"<span style='background:{color};color:white;border-radius:4px;'>"
                         f"&nbsp;{tag[1:-1]}&nbsp;</span> <span style='color:#6b7280'>{caption}</span><br>")
        safe = html.escape(text).replace("\n", "<br>")
        # Qt's rich text supports table colors and padding (not div backgrounds), so each
        # message is a one-cell table: right-aligned navy for you, left-aligned gray for the assistant.
        if who == "You":
            bubble = (f"<table align='right' cellpadding='10' cellspacing='0' bgcolor='#1f4e79' "
                      f"style='margin: 4px 0 10px 80px;'><tr><td style='color:white;'>{safe}</td></tr></table>"
                      f"<br clear='all'>")
        else:
            bubble = (f"<table align='left' cellpadding='10' cellspacing='0' bgcolor='#eef2f7' "
                      f"style='margin: 4px 80px 10px 0;'><tr><td style='color:#1f2933;'>{badge}{safe}</td></tr></table>"
                      f"<br clear='all'>")
        self._messages.append(bubble)
        self._render()

    def _render(self):
        self.history.setHtml("".join(self._messages))
        bar = self.history.verticalScrollBar()
        bar.setValue(bar.maximum())  # keep the newest message in view

    def set_busy(self, busy: bool):
        self.send_btn.setEnabled(not busy)
        self.input.setEnabled(not busy)
        self.send_btn.setText("Thinking…" if busy else "Send")
        if not busy:
            self.input.setFocus()

    def reply(self, text: str):
        self.add("Assistant", text)
        self.set_busy(False)

    def failed(self, exc):
        self.add("Assistant", friendly_error(exc))  # e.g. "Ollama is not running..." (NFR-10)
        self.set_busy(False)


# ---------------------------------------------------------------------------
# UC-09 Store chat (everyone, including visitors)
# ---------------------------------------------------------------------------
def _store_answer(question: str, role: str) -> str:
    """Runs in the background."""
    from llm.chat import answer  # imported here: it loads the embedding model, which is slow

    return answer(question, role)  # the role changes the detail; only SU gets finance reports


def _finance_report() -> str:
    """Runs in the background. SU only (the button is only shown to the SU)."""
    from core.purchases import finance_report_text

    return "Finance report\n\n" + finance_report_text("SU")


class StoreChatView(QWidget):
    def __init__(self, window):
        super().__init__()
        self.window = window
        self.role = "VS"

        layout = QVBoxLayout(self)
        layout.setContentsMargins(36, 30, 36, 24)
        head = QHBoxLayout()
        head.addWidget(title_label("Store Chat"))
        head.addStretch()
        self.finance_btn = QPushButton("📊  Finance report")
        self.finance_btn.clicked.connect(self.finance)
        head.addWidget(self.finance_btn)
        layout.addLayout(head)
        self.hint = muted_label()
        layout.addWidget(self.hint)
        layout.addSpacing(6)

        self.chat = ChatPanel("Ask about the store, our team, or any book…", self.ask,
                              examples=["What are your opening hours?", "Who built this store?",
                                        "Recommend a gothic novel"])
        layout.addWidget(self.chat, stretch=1)

    def on_show(self, user):
        self.role = user.role
        self.finance_btn.setVisible(user.role == "SU")
        tip = "Answers marked RAG come from our store documents; LLM answers come from the AI model."
        if user.role == "SU":
            tip += " As the manager you can also ask about revenue and sales."
        self.hint.setText(tip)
        if not self.chat._messages:
            self.chat.clear("Hi! I'm the Smart Bookstore assistant. How can I help?")

    def ask(self, question: str):
        run_in_background(self, _store_answer, self.chat.reply, self.chat.failed, question, self.role)

    def finance(self):
        self.chat.add("You", "Show me the finance report.")
        self.chat.set_busy(True)
        run_in_background(self, _finance_report, self.chat.reply, self._finance_failed)

    def _finance_failed(self, exc):
        print("finance_report_text failed:", exc)
        self.chat.reply("The finance report couldn't be generated right now "
                        "(core/catalog error; details are in the terminal).")


# ---------------------------------------------------------------------------
# UC-14 Ask the Book (owned books only)
# ---------------------------------------------------------------------------
def _book_answer(username, role, book_id, book_path, question, spoilers) -> str:
    """Runs in the background."""
    from llm.chat import ask_book

    return ask_book(username, role, book_id, book_path, question, allow_spoilers=spoilers)


class AskBookView(QWidget):
    def __init__(self, window):
        super().__init__()
        self.window = window
        self.user = None

        layout = QVBoxLayout(self)
        layout.setContentsMargins(36, 30, 36, 24)
        layout.addWidget(title_label("Ask the Book"))
        self.hint = muted_label()
        layout.addWidget(self.hint)
        layout.addSpacing(6)

        row = QHBoxLayout()
        self.books = QComboBox()  # the books this user owns
        self.books.setMinimumWidth(320)
        self.books.currentIndexChanged.connect(self._book_changed)
        self.spoilers = QCheckBox("Allow spoilers")
        row.addWidget(self.books)
        row.addWidget(self.spoilers)
        row.addStretch()
        layout.addLayout(row)
        layout.addSpacing(6)

        self.chat = ChatPanel("e.g. Why does Elizabeth dislike Mr. Darcy at first?", self.ask)
        layout.addWidget(self.chat, stretch=1)

    def on_show(self, user):
        from core.accounts import purchase_history

        self.user = user
        self.hint.setText("Ask questions about a book you own. Answers quote the chapters they use."
                          + ("  As a VIP you get longer, more detailed answers." if user.role == "VC" else ""))
        self.books.blockSignals(True)
        self.books.clear()
        seen = set()  # a book bought twice should only appear once
        for row in purchase_history(user.username):
            if row["book_id"] in seen:
                continue
            seen.add(row["book_id"])
            b = book(row["book_id"])
            self.books.addItem(b["title"] if b else row["book_id"], row["book_id"])
        self.books.blockSignals(False)

        has_books = self.books.count() > 0
        self.books.setEnabled(has_books)
        self.chat.input.setEnabled(has_books)
        self.chat.send_btn.setEnabled(has_books)
        if has_books:
            self._book_changed()
        else:
            self.chat.clear("You don't own any books yet. Buy one from Browse & Search, "
                            "then come back to ask questions about it.")

    def _book_changed(self, _index=None):
        title = self.books.currentText()
        if title:
            self.chat.clear(f"Ask me anything about “{title}”. "
                            "Spoilers are hidden unless you tick “Allow spoilers”.")

    def ask(self, question: str):
        book_id = self.books.currentData()
        book_path = BOOK_TEXT_DIR / f"{book_id}.txt"
        if not book_path.exists():
            self.chat.reply("The full text of this book isn't in the store yet, so I can't answer "
                            "questions about it.")
            return
        run_in_background(self, _book_answer, self.chat.reply, self.chat.failed,
                          self.user.username, self.user.role, book_id, str(book_path),
                          question, self.spoilers.isChecked())
