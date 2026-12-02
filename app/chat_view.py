"""Store chat and Ask the Book.                                    UC-09, UC-14

Backend used (Jessica, llm/chat.py)
    answer(question, role) -> str                     UC-09; starts with [RAG] or [LLM]
    ask_book(username, role, book_id, book_path, question, allow_spoilers) -> str   UC-14

Both talk to Ollama, which can take several seconds, so they run in the background.
If Ollama is not running, Jessica's code returns a friendly message instead of crashing (NFR-10).

TODO with Jessica: where full book texts live. BOOK_TEXT_DIR below is a guess.
"""
from __future__ import annotations

from pathlib import Path

from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QHBoxLayout,
    QLineEdit,
    QPushButton,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from app.common import book, friendly_error, muted_label, run_in_background, title_label

# Folder with each book's full text: data/books/<id>.txt  (e.g. data/books/84.txt)
BOOK_TEXT_DIR = Path(__file__).resolve().parent.parent / "data" / "books"


class ChatPanel(QWidget):
    """Message history + input box + Send button, shared by both chat screens.

    on_send(text) is called with what the user typed. The screen then calls
    reply(answer) or failed(error) when the answer comes back.
    """

    def __init__(self, placeholder: str, on_send):
        super().__init__()
        self.on_send = on_send
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)  # no extra padding around the panel

        self.history = QTextBrowser()  # read-only box that shows the conversation
        self.history.setObjectName("chatHistory")
        layout.addWidget(self.history, stretch=1)

        row = QHBoxLayout()
        self.input = QLineEdit(placeholderText=placeholder)
        self.input.returnPressed.connect(self._send)  # Enter sends
        self.send_btn = QPushButton("Send")
        self.send_btn.setObjectName("primary")
        self.send_btn.clicked.connect(self._send)
        row.addWidget(self.input, stretch=1)
        row.addWidget(self.send_btn)
        layout.addLayout(row)

    def _send(self):
        text = self.input.text().strip()
        if not text:  # ignore empty messages
            return
        self.input.clear()
        self.add("You", text)
        self.set_busy(True)   # lock the input until the answer arrives
        self.on_send(text)

    def add(self, who: str, text: str):
        # Escape < and & so the message shows as plain text, then keep line breaks.
        safe = text.replace("&", "&amp;").replace("<", "&lt;").replace("\n", "<br>")
        self.history.append(f"<p><b>{who}:</b> {safe}</p>")

    def set_busy(self, busy: bool):
        self.send_btn.setEnabled(not busy)
        self.input.setEnabled(not busy)
        self.send_btn.setText("Thinking…" if busy else "Send")
        if not busy:
            self.input.setFocus()  # put the cursor back in the box, ready for the next question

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

    return answer(question, role)  # the role changes the tone; only SU gets finance reports


class StoreChatView(QWidget):
    def __init__(self, window):
        super().__init__()
        self.window = window
        self.role = "VS"

        layout = QVBoxLayout(self)
        layout.addWidget(title_label("Store Chat"))
        self.hint = muted_label()
        layout.addWidget(self.hint)

        self.chat = ChatPanel("Ask about the store, books, opening hours…", self.ask)
        layout.addWidget(self.chat, stretch=1)  # the chat fills the rest of the page

    def on_show(self, user):
        self.role = user.role
        tip = "Ask about the store, our team, or any book."
        if user.role == "SU":
            tip += " You can also ask for the finance report."
        self.hint.setText(tip + " [RAG] = answer from store documents, [LLM] = general answer.")

    def ask(self, question: str):
        # ChatPanel calls this; the answer goes to chat.reply, errors to chat.failed.
        run_in_background(self, _store_answer, self.chat.reply, self.chat.failed, question, self.role)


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
        layout.addWidget(title_label("Ask the Book"))
        layout.addWidget(muted_label("Ask questions about a book you own. Answers cite chapters."))

        row = QHBoxLayout()
        self.books = QComboBox()  # dropdown of the books this user owns
        self.books.setMinimumWidth(300)
        self.spoilers = QCheckBox("Allow spoilers")
        row.addWidget(self.books)
        row.addWidget(self.spoilers)
        row.addStretch()
        layout.addLayout(row)

        self.chat = ChatPanel("e.g. Why does Elizabeth dislike Mr. Darcy at first?", self.ask)
        layout.addWidget(self.chat, stretch=1)

    def on_show(self, user):
        from core.accounts import purchase_history

        self.user = user
        self.books.clear()
        seen = set()  # a book bought twice should only appear once
        for row in purchase_history(user.username):
            if row["book_id"] in seen:
                continue
            seen.add(row["book_id"])
            b = book(row["book_id"])
            # addItem(text shown, hidden data) — we hide the book id and read it in ask()
            self.books.addItem(b["title"] if b else row["book_id"], row["book_id"])

        has_books = self.books.count() > 0
        self.chat.input.setEnabled(has_books)
        self.chat.send_btn.setEnabled(has_books)
        if not has_books:
            self.chat.history.setPlainText("You don't own any books yet. Buy one to ask questions about it.")

    def ask(self, question: str):
        book_id = self.books.currentData()  # the hidden id of the selected book
        book_path = BOOK_TEXT_DIR / f"{book_id}.txt"
        if not book_path.exists():
            self.chat.reply(f"The full text of this book isn't available yet ({book_path.name} is missing).")
            return
        run_in_background(self, _book_answer, self.chat.reply, self.chat.failed,
                          self.user.username, self.user.role, book_id, str(book_path),
                          question, self.spoilers.isChecked())
