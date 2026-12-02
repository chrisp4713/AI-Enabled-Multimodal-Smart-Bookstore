"""Browse and search: filters, keyword search and picture search together.   UC-04, UC-05

Backend used
    catalog.catalog.browse_book(category, author, date), keyword_search(keyword)   (Jin, via common.search_books)
    ai.vision.search_by_image(path)  -> [{"book_id", "score"}]                       (Christopher)

Double-click a result (or press "View book") to open it.
"""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QFileDialog,
    QHBoxLayout,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from app.common import (all_books, book, friendly_error, muted_label, run_in_background,
                        search_books, title_label)


def _picture_search(path: str) -> list[dict]:
    """Runs in the background (CLIP is slow the first time)."""
    from ai.vision import search_by_image

    hits = search_by_image(path, top_k=5)  # 5 closest covers: [{"book_id", "score"}, ...]
    return [b for b in (book(h["book_id"]) for h in hits) if b]  # turn ids into full books


class BrowseView(QWidget):
    def __init__(self, window):
        super().__init__()
        self.window = window

        layout = QVBoxLayout(self)
        layout.addWidget(title_label("Browse & Search"))

        # --- row 1: keyword + picture search ---
        search_row = QHBoxLayout()
        self.keyword = QLineEdit(placeholderText="Search descriptions, e.g. 'monster' or 'marriage'")
        self.keyword.returnPressed.connect(self.keyword_search)  # pressing Enter also searches
        search_btn = QPushButton("Search")
        search_btn.setObjectName("primary")
        search_btn.clicked.connect(self.keyword_search)
        self.picture_btn = QPushButton("Search by picture…")
        self.picture_btn.clicked.connect(self.picture_search)
        search_row.addWidget(self.keyword, stretch=1)  # stretch=1: the box takes the spare width
        search_row.addWidget(search_btn)
        search_row.addWidget(self.picture_btn)
        layout.addLayout(search_row)

        # --- row 2: browse filters ---
        filter_row = QHBoxLayout()
        self.category = QLineEdit(placeholderText="Category")
        self.author = QLineEdit(placeholderText="Author")
        self.year = QLineEdit(placeholderText="Year")
        filter_btn = QPushButton("Filter")
        filter_btn.clicked.connect(self.browse)
        clear_btn = QPushButton("Show all")
        clear_btn.clicked.connect(self.show_all)
        for w in (self.category, self.author, self.year):
            w.returnPressed.connect(self.browse)  # Enter in any filter box applies the filters
            filter_row.addWidget(w)
        filter_row.addWidget(filter_btn)
        filter_row.addWidget(clear_btn)
        layout.addLayout(filter_row)

        self.status = muted_label()  # e.g. "Results for “gothic”: 2 book(s)"
        layout.addWidget(self.status)

        self.results = QListWidget()  # scrollable list of matching books
        self.results.itemDoubleClicked.connect(self.open_selected)
        layout.addWidget(self.results, stretch=1)  # the list fills the rest of the page

        open_btn = QPushButton("View book")
        open_btn.clicked.connect(lambda: self.open_selected(self.results.currentItem()))
        layout.addWidget(open_btn, alignment=Qt.AlignRight)

    def on_show(self, user):
        if self.results.count() == 0:  # first visit: show every book
            self.show_all()

    # ---------- searches ----------

    def show_all(self):
        for w in (self.keyword, self.category, self.author, self.year):
            w.clear()  # empty all the search boxes
        self._show(all_books(), "All books")

    def browse(self):
        # UC-04: any combination of category / author / year (empty boxes are ignored)
        books = search_books(
            category=self.category.text().strip(),
            author=self.author.text().strip(),
            year=self.year.text().strip(),
        )
        self._show(books, "Filtered results")

    def keyword_search(self):
        # UC-05: search inside book descriptions
        word = self.keyword.text().strip()
        if not word:
            return self.show_all()
        self._show(search_books(keyword=word), f"Results for “{word}”")

    def picture_search(self):
        # UC-05: pick an image file; only JPG/PNG are allowed by the file filter
        path, _ = QFileDialog.getOpenFileName(self, "Choose a picture", "", "Images (*.jpg *.jpeg *.png)")
        if not path:  # the user pressed Cancel
            return
        self.picture_btn.setEnabled(False)
        self.status.setText("Searching by picture…")
        run_in_background(self, _picture_search, self._picture_done, self._picture_failed, path)

    def _picture_done(self, books):
        self.picture_btn.setEnabled(True)
        self._show(books, "Closest covers to your picture")

    def _picture_failed(self, exc):
        self.picture_btn.setEnabled(True)
        self.status.setText(f"Picture search failed. {friendly_error(exc)}")

    # ---------- results ----------

    def _show(self, books: list[dict], heading: str):
        """Replace the list with these books."""
        self.results.clear()
        self.status.setText(f"{heading}: {len(books)} book(s)")
        for b in books:
            item = QListWidgetItem(f"{b['title']}  —  {b['author']}  ({b['year']})\n    {b['category']}")
            item.setData(Qt.UserRole, b["id"])  # hide the book id inside the row, to open it later
            self.results.addItem(item)

    def open_selected(self, item):
        if item is not None:  # None when nothing is selected
            self.window.show_book(item.data(Qt.UserRole))  # read back the hidden id
