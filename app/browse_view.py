"""Browse and search: filters, keyword search and picture search together.   UC-04, UC-05

Backend used
    catalog.catalog.browse_book(category, author, date), keyword_search(keyword)   (Jin, via common.search_books)
    ai.vision.search_by_image(path)  -> [{"book_id", "score"}]                       (Christopher)

Results show as a shelf of covers. Click a cover to open the book.
"""
from __future__ import annotations

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLineEdit,
    QListView,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from app.common import (all_books, book, categories, cover_pixmap, friendly_error, muted_label,
                        run_in_background, search_books, title_label)

COVER = (120, 180)


def _picture_search(path: str) -> list[tuple[dict, float]]:
    """Runs in the background (CLIP is slow the first time)."""
    from ai.vision import search_by_image

    hits = search_by_image(path, top_k=5)  # 5 closest covers: [{"book_id", "score"}, ...]
    return [(b, h["score"]) for h in hits if (b := book(h["book_id"]))]


class BrowseView(QWidget):
    def __init__(self, window):
        super().__init__()
        self.window = window

        layout = QVBoxLayout(self)
        layout.setContentsMargins(36, 30, 36, 24)
        layout.addWidget(title_label("Browse & Search"))
        layout.addWidget(muted_label("Search by keyword, filter by category, author or year, "
                                     "or upload a photo of a cover to find the book."))
        layout.addSpacing(8)

        # --- search panel ---
        panel = QFrame()
        panel.setObjectName("panel")
        p = QVBoxLayout(panel)
        p.setContentsMargins(16, 14, 16, 14)

        search_row = QHBoxLayout()
        self.keyword = QLineEdit(placeholderText="Search titles and descriptions, e.g. 'vampire' or 'marriage'")
        self.keyword.setClearButtonEnabled(True)
        self.keyword.returnPressed.connect(self.search)
        search_btn = QPushButton("Search")
        search_btn.setObjectName("primary")
        search_btn.clicked.connect(self.search)
        self.picture_btn = QPushButton("📷  Search by picture")
        self.picture_btn.clicked.connect(self.picture_search)
        search_row.addWidget(self.keyword, stretch=1)
        search_row.addWidget(search_btn)
        search_row.addWidget(self.picture_btn)
        p.addLayout(search_row)

        filter_row = QHBoxLayout()
        self.category = QComboBox()
        self.category.setMinimumWidth(220)
        self.category.currentIndexChanged.connect(lambda _i: self.search())
        self.author = QLineEdit(placeholderText="Author")
        self.year = QLineEdit(placeholderText="Year")
        self.year.setMaximumWidth(110)
        for w in (self.author, self.year):
            w.returnPressed.connect(self.search)
        clear_btn = QPushButton("Clear")
        clear_btn.setObjectName("link")
        clear_btn.clicked.connect(self.show_all)
        filter_row.addWidget(self.category)
        filter_row.addWidget(self.author, stretch=1)
        filter_row.addWidget(self.year)
        filter_row.addWidget(clear_btn)
        p.addLayout(filter_row)
        layout.addWidget(panel)

        self.status = muted_label()
        layout.addWidget(self.status)

        # --- results: a shelf of covers ---
        self.results = QListWidget()
        self.results.setObjectName("shelf")
        self.results.setViewMode(QListView.IconMode)
        self.results.setIconSize(QSize(*COVER))
        self.results.setGridSize(QSize(COVER[0] + 46, COVER[1] + 70))
        self.results.setResizeMode(QListView.Adjust)  # re-flow when the window resizes
        self.results.setMovement(QListView.Static)
        self.results.setWordWrap(True)
        self.results.setSpacing(6)
        self.results.itemClicked.connect(self.open_selected)
        layout.addWidget(self.results, stretch=1)

    def on_show(self, user):
        if self.category.count() == 0:  # first visit: fill the category list
            self.category.blockSignals(True)
            self.category.addItem("All categories", "")
            for c in categories():
                self.category.addItem(c, c)
            self.category.blockSignals(False)
        if self.results.count() == 0:  # first visit: show every book
            self.show_all()

    # ---------- searches ----------

    def show_all(self):
        for w in (self.keyword, self.author, self.year):
            w.clear()
        self.category.blockSignals(True)
        self.category.setCurrentIndex(0)
        self.category.blockSignals(False)
        self._show(all_books(), "All books")

    def search(self):
        # UC-04 browse + UC-05 keyword search, in any combination (empty boxes are ignored)
        word = self.keyword.text().strip()
        cat = self.category.currentData() or ""
        author, year = self.author.text().strip(), self.year.text().strip()
        if not (word or cat or author or year):
            return self.show_all()
        books = search_books(keyword=word, category=cat, author=author, year=year)
        parts = [f"“{word}”" if word else "", cat, author, year]
        self._show(books, "Results for " + " · ".join(x for x in parts if x))

    def picture_search(self):
        # UC-05: pick an image file; only JPG/PNG are allowed by the file filter
        path, _ = QFileDialog.getOpenFileName(self, "Choose a picture of a book cover", "",
                                              "Images (*.jpg *.jpeg *.png)")
        if not path:
            return
        self.picture_btn.setEnabled(False)
        self.picture_btn.setText("Searching…")
        self.status.setText("Comparing your picture with every cover…")
        run_in_background(self, _picture_search, self._picture_done, self._picture_failed, path)

    def _picture_done(self, hits):
        self._picture_reset()
        if not hits:
            self.results.clear()
            self.status.setText("No book covers have been indexed for picture search yet.")
            return
        self._show([b for b, _ in hits], "Closest covers to your picture",
                   notes={b["id"]: f"{score:.0%} match" for b, score in hits})

    def _picture_failed(self, exc):
        self._picture_reset()
        self.status.setText(f"Picture search failed. {friendly_error(exc)}")

    def _picture_reset(self):
        self.picture_btn.setEnabled(True)
        self.picture_btn.setText("📷  Search by picture")

    # ---------- results ----------

    def _show(self, books: list[dict], heading: str, notes: dict | None = None):
        self.results.clear()
        self.status.setText(f"{heading}  ·  {len(books)} book(s)" if books
                            else f"{heading}  ·  no books found. Try fewer filters.")
        for b in books:
            label = b["title"] if len(b["title"]) < 40 else b["title"][:38] + "…"
            extra = (notes or {}).get(b["id"]) or (f"${b['price']:.2f}" if b["price"] else "")
            item = QListWidgetItem(QIcon(cover_pixmap(b, *COVER)), f"{label}\n{extra}")
            item.setToolTip(f"{b['title']}\n{b['author']}  ·  {b['year']}\n{b['category']}")
            item.setData(Qt.UserRole, b["id"])  # hidden book id, read back when clicked
            item.setTextAlignment(Qt.AlignHCenter | Qt.AlignTop)
            self.results.addItem(item)

    def open_selected(self, item):
        if item is not None:
            self.window.show_book(item.data(Qt.UserRole))
