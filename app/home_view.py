"""Home page: greeting + 3 recommended books.                       UC-03

Backend used
    core.recommendations.recommend(session, count=3)   (Sahadat)
        RC/VC: personalized from browsing (catalog.log_view) and purchases;
        everyone else (VS, SU): store-wide top 3 (most purchased, then most browsed).
"""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from app.common import all_books, clear_layout, cover_label, muted_label, normalize_book, section_label, title_label

CARD_COVER = (150, 225)  # cover size on a card, in pixels (2:3 like a real book)


def book_card(book: dict, on_open) -> QFrame:
    """Cover, title, author, price and a View button. on_open(book_id) opens the book."""
    card = QFrame()
    card.setObjectName("bookCard")  # styled by QFrame#bookCard in style.qss
    card.setFixedWidth(230)
    card.setCursor(Qt.PointingHandCursor)
    layout = QVBoxLayout(card)
    layout.setContentsMargins(16, 16, 16, 14)
    layout.setSpacing(6)

    layout.addWidget(cover_label(book, *CARD_COVER), alignment=Qt.AlignHCenter)
    layout.addSpacing(4)

    title = QLabel(book["title"])
    title.setObjectName("cardTitle")
    title.setWordWrap(True)
    layout.addWidget(title)
    layout.addWidget(muted_label(book["author"]))

    bottom = QHBoxLayout()
    price = QLabel(f"${book['price']:.2f}" if book["price"] else "")
    price.setObjectName("cardPrice")
    open_btn = QPushButton("View")
    open_btn.setObjectName("primary")
    open_btn.clicked.connect(lambda: on_open(book["id"]))
    bottom.addWidget(price)
    bottom.addStretch()
    bottom.addWidget(open_btn)
    layout.addStretch()
    layout.addLayout(bottom)

    # Clicking anywhere on the card also opens the book.
    card.mouseReleaseEvent = lambda _event: on_open(book["id"])
    return card


class HomeView(QWidget):
    def __init__(self, window):
        super().__init__()
        self.window = window  # MainWindow; window.show_book(id) opens a book

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        outer.addWidget(scroll)
        page = QWidget()
        scroll.setWidget(page)
        layout = QVBoxLayout(page)
        layout.setContentsMargins(36, 30, 36, 30)
        layout.setAlignment(Qt.AlignTop)

        # --- banner ---
        banner = QFrame()
        banner.setObjectName("banner")
        b = QVBoxLayout(banner)
        b.setContentsMargins(28, 24, 28, 24)
        self.greeting = QLabel("Welcome to the Smart Bookstore")
        self.greeting.setObjectName("bannerTitle")
        self.tagline = QLabel()
        self.tagline.setObjectName("bannerText")
        self.tagline.setWordWrap(True)
        actions = QHBoxLayout()
        browse = QPushButton("Browse all books")
        browse.setObjectName("bannerButton")
        browse.clicked.connect(lambda: self.window.show_screen("browse"))
        chat = QPushButton("Ask the store assistant")
        chat.setObjectName("bannerGhost")
        chat.clicked.connect(lambda: self.window.show_screen("store_chat"))
        actions.addWidget(browse)
        actions.addWidget(chat)
        actions.addStretch()
        b.addWidget(self.greeting)
        b.addWidget(self.tagline)
        b.addSpacing(8)
        b.addLayout(actions)
        layout.addWidget(banner)
        layout.addSpacing(26)

        # --- recommendations ---
        self.heading = section_label("")
        layout.addWidget(self.heading)
        self.subtitle = muted_label()
        layout.addWidget(self.subtitle)
        layout.addSpacing(6)

        self.cards = QGridLayout()
        self.cards.setHorizontalSpacing(22)
        self.cards.setAlignment(Qt.AlignLeft | Qt.AlignTop)
        layout.addLayout(self.cards)

    def on_show(self, user):
        # Runs every time Home opens, so recommendations stay up to date.
        from core.accounts import Session, get_user
        from core.recommendations import recommend

        account = get_user(user.username) if user.role != "VS" else None
        name = account.display_name if account else ""
        self.greeting.setText(f"Welcome back, {name}" if name else "Welcome to the Smart Bookstore")
        self.tagline.setText({
            "VS": "Browse classic books, search by keyword or by a picture of the cover, "
                  "and chat with our assistant. Register with your face to start buying.",
            "RC": "Your picks are based on what you browse and buy. "
                  "Make more than 3 purchases or spend over $200 to become a VIP.",
            "VC": "Thanks for being a VIP: you get 10% off every book and longer answers in Ask the Book.",
            "SU": "Store manager view. Manage accounts, books, taboo words and order lists from the sidebar.",
        }[user.role])

        personal = user.role in ("RC", "VC")
        self.heading.setText("Recommended for you" if personal else "Popular in the store")
        self.subtitle.setText("Based on the categories and authors you browse and buy."
                              if personal else "The most purchased and browsed books right now.")

        clear_layout(self.cards)  # remove the cards from last time

        try:
            books = [normalize_book(b) for b in recommend(Session(user.username, user.role), 3)]
        except Exception as exc:  # never show a raw error on Home
            print(f"recommend() failed: {exc}")
            books = []
        if not books:
            books = all_books()[:3]

        for col, b in enumerate(books):
            self.cards.addWidget(book_card(b, self.window.show_book), 0, col)
