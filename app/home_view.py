"""Home page: 3 recommended books.                                 UC-03

Backend used
    core.recommendations.recommend(session, count=3)   (Sahadat)
        RC/VC: personalized; everyone else: store-wide top 3.
"""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from app.common import muted_label, normalize_book, title_label


def book_card(book: dict, on_open) -> QFrame:
    """A simple card: cover, title, author, category, and a View button.

    on_open is the function to call with the book id when "View book" is clicked.
    TODO: show the cover image once covers are saved locally (data/covers/<id>.jpg).
    """
    card = QFrame()  # QFrame = a plain box we can give a border/background
    card.setObjectName("bookCard")  # styled by QFrame#bookCard in style.qss
    card.setFixedWidth(240)
    layout = QVBoxLayout(card)  # the card's contents stack top to bottom

    cover = QLabel("📖")  # placeholder until we have real cover images
    cover.setObjectName("cover")
    cover.setAlignment(Qt.AlignCenter)
    cover.setFixedHeight(140)
    layout.addWidget(cover)

    title = QLabel(book["title"])
    title.setObjectName("cardTitle")
    title.setWordWrap(True)  # long titles go onto a second line
    layout.addWidget(title)
    layout.addWidget(muted_label(book["author"]))
    layout.addWidget(muted_label(book["category"]))

    open_btn = QPushButton("View book")
    # lambda: "when clicked, call on_open with this card's book id"
    open_btn.clicked.connect(lambda: on_open(book["id"]))
    layout.addWidget(open_btn)
    return card


class HomeView(QWidget):
    def __init__(self, window):
        super().__init__()
        self.window = window  # MainWindow; we use window.show_book(id) to open a book

        layout = QVBoxLayout(self)
        layout.setAlignment(Qt.AlignTop)
        layout.addWidget(title_label("Welcome To The Smart Bookstore"))
        self.subtitle = muted_label()  # "Recommended for you" / "Popular in the store"
        layout.addWidget(self.subtitle)

        self.cards = QHBoxLayout()  # the book cards sit side by side in this row
        self.cards.setAlignment(Qt.AlignLeft)
        layout.addLayout(self.cards)

    def on_show(self, user):
        # Runs every time Home opens, so recommendations stay up to date.
        from core.accounts import Session
        from core.recommendations import recommend

        personal = user.role in ("RC", "VC")  # only customers get personal picks
        self.subtitle.setText("Recommended for you" if personal else "Popular in the store")

        while self.cards.count():  # remove the cards from last time
            self.cards.takeAt(0).widget().deleteLater()

        try:
            books = [normalize_book(b) for b in recommend(Session(user.username, user.role), 3)]
        except Exception as exc:
            self.subtitle.setText(f"Could not load recommendations: {exc}")
            return

        if not books:
            # TEMP: recommend() reads books.json, but Jin's file is book.json, so it finds
            # nothing. Show 3 catalog books until that data contract is fixed.
            from app.common import all_books

            books = all_books()[:3]
            self.subtitle.setText(self.subtitle.text() + "  (placeholder picks: recommendations can't see the catalog yet)")
        for b in books:
            self.cards.addWidget(book_card(b, self.window.show_book))  # one card per book
