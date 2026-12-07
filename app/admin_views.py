"""Store manager (SU) screens.                                    UC-10 to UC-13

SuspendedView   UC-12  list suspended accounts, record a deposit, reactivate (BR-03)
AddBookView     UC-10  form for a new book -> add_book (validation is Jin's)
TabooWordsView  UC-11  add / remove taboo words
OrderListsView  UC-13  show the to-order and no-order lists (BR-06, BR-07)

Backend used
    core.accounts: list_suspended, reactivate, Session          (Sahadat, ready)
    core.store: load_json("order_lists.json")                    (agreed format: {"to_order": [...], "no_order": [...]})
    catalog.community: add_book, list_taboo_words, add_taboo_word, remove_taboo_word
"""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from app.common import (book, friendly_error, muted_label, optional, run_in_background,
                        section_label, show_error, show_info, title_label)

COMMUNITY = "catalog.community"


def _not_ready(name: str) -> str:
    """Message shown when Jin's function doesn't exist yet."""
    return f"{name}() is not connected yet (waiting on catalog/community.py)."


# ---------------------------------------------------------------------------
# UC-12 Suspended accounts
# ---------------------------------------------------------------------------
class SuspendedView(QWidget):
    def __init__(self, window):
        super().__init__()
        self.window = window

        layout = QVBoxLayout(self)
        layout.setContentsMargins(36, 30, 36, 24)
        layout.addWidget(title_label("Suspended Accounts"))
        layout.addWidget(muted_label("An account can be reopened only if its balance is above $0.00 (BR-03)."))

        self.table = QTableWidget(0, 4)  # 0 rows to start, 4 columns
        self.table.setHorizontalHeaderLabels(["Username", "Balance", "Warnings", "Reason"])
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.setSelectionBehavior(QTableWidget.SelectRows)  # clicking selects the whole row
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)   # read-only
        self.table.verticalHeader().setVisible(False)
        self.table.setShowGrid(False)
        self.table.setAlternatingRowColors(True)
        layout.addWidget(self.table, stretch=1)
        self.empty = muted_label("No suspended accounts right now.")
        layout.addWidget(self.empty)

        row = QHBoxLayout()
        self.amount = QDoubleSpinBox()
        self.amount.setPrefix("$ ")
        self.amount.setRange(0.0, 10_000.0)
        self.amount.setDecimals(2)
        btn = QPushButton("Record deposit and reactivate")
        btn.setObjectName("primary")
        btn.clicked.connect(self.reactivate)
        row.addWidget(QLabel("Deposit received:"))
        row.addWidget(self.amount)
        row.addWidget(btn)
        row.addStretch()
        layout.addLayout(row)

    def on_show(self, user):
        self.user = user  # the SU; reactivate() checks the role
        self.refresh()

    def refresh(self):
        from core.accounts import list_suspended

        users = list_suspended()
        self.empty.setVisible(not users)
        self.table.setRowCount(len(users))
        for i, u in enumerate(users):  # one row per suspended account
            for j, text in enumerate([u.username, f"${u.balance:.2f}", str(u.warnings),
                                      u.suspension_reason or "—"]):
                self.table.setItem(i, j, QTableWidgetItem(text))
        self.table.resizeColumnsToContents()

    def reactivate(self):
        from core.accounts import AccountError, Session, reactivate

        row = self.table.currentRow()  # -1 if nothing is selected
        if row < 0:
            show_error(self, "Select an account first.")
            return
        username = self.table.item(row, 0).text()  # column 0 = username
        try:
            # Adds the deposit, then reopens only if the balance is above $0 (BR-03).
            reactivate(Session(self.user.username, self.user.role), username, self.amount.value())
        except AccountError as exc:  # e.g. "Balance is $-3.00. It must be above $0.00..."
            show_error(self, str(exc))
            return
        show_info(self, f"{username} is active again and can log in.")
        self.amount.setValue(0)
        self.refresh()


# ---------------------------------------------------------------------------
# UC-10 Add book
# ---------------------------------------------------------------------------
class AddBookView(QWidget):
    def __init__(self, window):
        super().__init__()
        self.window = window
        self.user = None

        layout = QVBoxLayout(self)
        layout.setContentsMargins(36, 30, 36, 24)
        layout.setAlignment(Qt.AlignTop)
        layout.addWidget(title_label("Add Book"))

        form = QFormLayout()
        form.setVerticalSpacing(10)
        # Keys match Jin's book.json field names, so the dict can be passed straight to add_book.
        self.fields = {
            "Title": QLineEdit(),
            "Author": QLineEdit(),
            "Category": QLineEdit(placeholderText="e.g. Fiction, Gothic Fiction"),
            "Pub_year": QLineEdit(placeholderText="e.g. 1818"),
            "price": QLineEdit(placeholderText="e.g. 12.99"),
        }
        labels = {"Pub_year": "Year", "price": "Price"}  # nicer text for the form
        for key, widget in self.fields.items():
            form.addRow(labels.get(key, key), widget)

        self.description = QTextEdit()  # multi-line text box
        self.description.setFixedHeight(100)
        form.addRow("Description", self.description)

        self.cover_path = self._file_picker(form, "Cover (JPG/PNG)", "Images (*.jpg *.jpeg *.png)")
        self.text_path = self._file_picker(form, "Full text (.txt)", "Text (*.txt)")
        layout.addLayout(form)

        self.save_btn = QPushButton("Add book")
        self.save_btn.setObjectName("primary")
        self.save_btn.clicked.connect(self.save)
        layout.addWidget(self.save_btn, alignment=Qt.AlignLeft)
        layout.addStretch()

    def on_show(self, user):
        self.user = user

    def _file_picker(self, form, label, file_filter) -> QLineEdit:
        """A text box + "Choose…" button that opens a file dialog and fills in the path."""
        row = QHBoxLayout()
        path = QLineEdit()
        browse = QPushButton("Choose…")
        # getOpenFileName returns ("" , "") if cancelled, so keep the old text in that case.
        browse.clicked.connect(lambda: path.setText(
            QFileDialog.getOpenFileName(self, label, "", file_filter)[0] or path.text()))
        row.addWidget(path)
        row.addWidget(browse)
        form.addRow(label, row)
        return path

    def save(self):
        add_book = optional(COMMUNITY, "add_book") or optional("catalog.catalog", "add_book")
        if add_book is None:
            show_error(self, _not_ready("add_book"))
            return

        # Collect everything typed into one dict.
        data = {k: w.text().strip() for k, w in self.fields.items()}
        data["Description"] = self.description.toPlainText().strip()
        data["cover_path"] = self.cover_path.text().strip()
        data["text_path"] = self.text_path.text().strip()

        self.save_btn.setEnabled(False)
        self.save_btn.setText("Adding…")
        # Runs in the background so the window never freezes while Jin's add_book works.
        run_in_background(self, add_book, self._saved, self._save_failed, self.user, data)

    def _save_failed(self, exc):
        self.save_btn.setEnabled(True)
        self.save_btn.setText("Add book")
        show_error(self, str(exc) if type(exc).__name__ == "CommunityError" else friendly_error(exc))

    def _saved(self, result):
        self.save_btn.setEnabled(True)
        self.save_btn.setText("Add book")
        title = result.get("Title") if isinstance(result, dict) else None
        show_info(self, f"Added “{title or 'the book'}” to the catalog.")
        for w in self.fields.values():  # empty the form for the next book
            w.clear()
        self.description.clear()
        self.cover_path.clear()
        self.text_path.clear()


# ---------------------------------------------------------------------------
# UC-11 Taboo words
# ---------------------------------------------------------------------------
class TabooWordsView(QWidget):
    def __init__(self, window):
        super().__init__()
        self.window = window

        layout = QVBoxLayout(self)
        layout.setContentsMargins(36, 30, 36, 24)
        layout.addWidget(title_label("Taboo Words"))
        layout.addWidget(muted_label(
            "Taboo words are masked in comments. A comment with more than 3 is blocked "
            "and its author gets a warning."))

        self.words = QListWidget()
        layout.addWidget(self.words, stretch=1)

        row = QHBoxLayout()
        self.new_word = QLineEdit(placeholderText="New taboo word")
        self.new_word.returnPressed.connect(self.add)  # Enter adds the word
        add_btn = QPushButton("Add")
        add_btn.setObjectName("primary")
        add_btn.clicked.connect(self.add)
        remove_btn = QPushButton("Remove selected")
        remove_btn.setObjectName("danger")  # red button, see style.qss
        remove_btn.clicked.connect(self.remove)
        row.addWidget(self.new_word, stretch=1)
        row.addWidget(add_btn)
        row.addWidget(remove_btn)
        layout.addLayout(row)

    def on_show(self, user):
        self.user = user
        self.refresh()

    def refresh(self):
        self.words.clear()
        list_words = optional(COMMUNITY, "list_taboo_words")
        if list_words is None:
            self.words.addItem(_not_ready("list_taboo_words"))
            return
        try:
            self.words.addItems(sorted(list_words(self.user)))  # A-Z
        except Exception as exc:
            show_error(self, str(exc))

    def add(self):
        word = self.new_word.text().strip()
        add_word = optional(COMMUNITY, "add_taboo_word")
        if not word:
            return
        if add_word is None:
            show_error(self, _not_ready("add_taboo_word"))
            return
        try:
            add_word(self.user, word)
        except Exception as exc:
            show_error(self, str(exc))
            return
        self.new_word.clear()
        self.refresh()

    def remove(self):
        item = self.words.currentItem()  # the highlighted word, or None
        remove_word = optional(COMMUNITY, "remove_taboo_word")
        if item is None:
            return
        if remove_word is None:
            show_error(self, _not_ready("remove_taboo_word"))
            return
        try:
            remove_word(self.user, item.text())
        except Exception as exc:
            show_error(self, str(exc))
            return
        self.refresh()


# ---------------------------------------------------------------------------
# UC-13 To-order and no-order lists (updated by Jin's code on every rating)
# ---------------------------------------------------------------------------
class OrderListsView(QWidget):
    def __init__(self, window):
        super().__init__()
        self.window = window

        layout = QVBoxLayout(self)
        layout.setContentsMargins(36, 30, 36, 24)
        layout.addWidget(title_label("To-Order / No-Order"))
        layout.addWidget(muted_label(
            "These lists update automatically when customers rate books. "
            "Books on the no-order list can't be bought."))

        # Two columns side by side, each with a heading and a list.
        lists = QHBoxLayout()
        self.to_order = QListWidget()
        self.no_order = QListWidget()
        for heading, widget in (("To order (highly rated)", self.to_order),
                                ("No order (poorly rated)", self.no_order)):
            col = QVBoxLayout()
            col.addWidget(QLabel(f"<b>{heading}</b>"))
            col.addWidget(widget)
            lists.addLayout(col)
        layout.addLayout(lists, stretch=1)

        refresh = QPushButton("Refresh")
        refresh.clicked.connect(self.refresh)
        layout.addWidget(refresh, alignment=Qt.AlignRight)

    def on_show(self, user):
        self.refresh()

    def refresh(self):
        from core.store import load_json

        # The file looks like {"to_order": ["84", ...], "no_order": ["345", ...]}
        data = load_json("order_lists.json", default={}) or {}
        for widget, key in ((self.to_order, "to_order"), (self.no_order, "no_order")):
            widget.clear()
            ids = data.get(key, [])
            if not ids:
                widget.addItem("(empty)")
            for book_id in ids:
                b = book(book_id)  # turn the id into a title for display
                text = f"{b['title']} — {b['author']}" if b else f"Book {book_id}"
                summary = optional(COMMUNITY, "rating_summary")
                if summary:
                    try:
                        s = summary(book_id)
                        text += f"\n    {s['average']:.1f} ★ average from {s['review_count']} rating(s)"
                    except Exception:
                        pass
                widget.addItem(QListWidgetItem(text))
