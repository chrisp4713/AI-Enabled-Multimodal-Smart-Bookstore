"""Book detail: info, buy, rate and comment.                       UC-07, UC-08

Backend used
    core.purchases.quote / buy_book                       (Sahadat)  UC-07, BR-01/02/04/05
    catalog.catalog.log_view                              (Jin)      records browsing for UC-03
    catalog.community.rate_book / get_ratings / average_rating   (Jin, NOT WRITTEN YET)

TODO with Jin: the community function names below are guesses. Change them here
once catalog/community.py exists:
    rate_book(username, book_id, stars, comment) -> object with .message (and .ok)
    get_ratings(book_id) -> [{"user", "stars", "comment"}, ...]
    average_rating(book_id) -> float | None
"""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from app.common import book, muted_label, optional, show_error, show_info, title_label

COMMUNITY = "catalog.community"  # Jin's ratings module (file must be renamed from comunity.py)


class BookView(QWidget):
    def __init__(self, window):
        super().__init__()
        self.window = window
        self.book = None  # the book being shown (a normalized dict from common.book)
        self.user = None  # who is looking at it

        # Scrollable page, since descriptions and comments can be long.
        # The real content goes inside `page`, which sits inside the scroll area.
        outer = QVBoxLayout(self)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)  # page grows to the scroll area's width
        outer.addWidget(scroll)
        page = QWidget()
        scroll.setWidget(page)
        layout = QVBoxLayout(page)
        layout.setAlignment(Qt.AlignTop)

        back = QPushButton("← Back to browse")
        back.setObjectName("link")
        back.clicked.connect(lambda: self.window.show_screen("browse"))
        layout.addWidget(back, alignment=Qt.AlignLeft)

        # Empty labels now; load_book() fills them in for each book.
        self.title = title_label("")
        self.title.setWordWrap(True)
        self.meta = muted_label()      # author · category · year
        self.rating = QLabel()         # "Rating: 4.2 / 5"
        self.description = QLabel()
        self.description.setWordWrap(True)
        for w in (self.title, self.meta, self.rating, self.description):
            layout.addWidget(w)

        # --- buy (UC-07) ---
        layout.addSpacing(12)
        buy_row = QHBoxLayout()
        self.price = QLabel()
        self.price.setObjectName("price")  # big bold price, see style.qss
        self.buy_btn = QPushButton("Buy")
        self.buy_btn.setObjectName("primary")
        self.buy_btn.clicked.connect(self.buy)
        buy_row.addWidget(self.price)
        buy_row.addWidget(self.buy_btn)
        buy_row.addStretch()  # pushes the price and button to the left
        layout.addLayout(buy_row)
        self.buy_note = muted_label()  # why Buy is disabled, e.g. "Please log in"
        layout.addWidget(self.buy_note)

        # --- rate and comment (UC-08) ---
        layout.addSpacing(12)
        layout.addWidget(QLabel("<b>Rate and comment</b>"))  # QLabel understands simple HTML like <b>
        rate_row = QHBoxLayout()
        self.stars = QComboBox()  # dropdown; the first character of each option is the number
        self.stars.addItems(["5 ★★★★★", "4 ★★★★", "3 ★★★", "2 ★★", "1 ★"])
        rate_row.addWidget(self.stars)
        rate_row.addStretch()
        layout.addLayout(rate_row)
        self.comment = QTextEdit(placeholderText="Write a comment (optional)")  # multi-line box
        self.comment.setFixedHeight(80)
        layout.addWidget(self.comment)
        self.rate_btn = QPushButton("Submit rating")
        self.rate_btn.clicked.connect(self.submit_rating)
        layout.addWidget(self.rate_btn, alignment=Qt.AlignLeft)
        self.rate_note = muted_label()
        layout.addWidget(self.rate_note)

        layout.addWidget(QLabel("<b>Comments</b>"))
        self.comments = QListWidget()
        self.comments.setMinimumHeight(160)
        layout.addWidget(self.comments)

    # Called by MainWindow.show_book() whenever a book is opened from Home/Browse/Account.
    def load_book(self, book_id, user):
        self.user = user
        self.book = book(book_id)
        if self.book is None:
            self.title.setText("Book not found")
            return

        b = self.book
        self.title.setText(b["title"])
        self.meta.setText(f"{b['author']}  ·  {b['category']}  ·  {b['year']}")
        self.description.setText(b["description"])
        self.comment.clear()
        self.rate_note.setText("")

        self._log_view()      # remember this view for recommendations
        self._load_price()    # price + whether Buy is allowed
        self._load_ratings()  # average + comments

        # Only customers can rate; visitors and the SU just read.
        logged_in = user.role in ("RC", "VC")
        self.rate_btn.setEnabled(logged_in)  # setEnabled(False) grays a widget out
        self.stars.setEnabled(logged_in)
        self.comment.setEnabled(logged_in)
        if not logged_in:
            self.rate_note.setText("Log in as a customer to rate and comment.")

    # ---------- UC-07 buy ----------

    def _load_price(self):
        from core.purchases import quote

        try:
            # quote() works out the price (10% off for VIPs) and whether this user may buy.
            q = quote(self.user.username if self.user.role != "VS" else None, self.book["id"])
        except Exception as exc:  # catalog/purchases mismatch, see README "data contract"
            self.price.setText(f"${self.book['price']:.2f}")
            self.buy_btn.setEnabled(False)
            self.buy_note.setText(f"Buying is unavailable right now ({type(exc).__name__}: {exc}).")
            return

        if q.discount:  # VIP price
            self.price.setText(f"${q.final_price:.2f}  (VIP: ${q.discount:.2f} off ${q.list_price:.2f})")
        else:
            self.price.setText(f"${q.final_price:.2f}")
        self.buy_btn.setEnabled(q.can_buy)
        self.buy_note.setText("" if q.can_buy else q.message)  # e.g. "Please log in to buy books."

    def buy(self):
        from core.purchases import buy_book, quote

        q = quote(self.user.username, self.book["id"])
        confirm = False
        if q.exceeds_balance:  # BR-01/BR-02: warn before an overdraft
            # QMessageBox.question shows Yes/No buttons and returns which one was clicked.
            answer = QMessageBox.question(self, "Not enough balance", q.message + "\n\nContinue anyway?")
            if answer != QMessageBox.Yes:
                return
            confirm = True
        elif QMessageBox.question(self, "Confirm purchase", q.message) != QMessageBox.Yes:
            return

        result = buy_book(self.user.username, self.book["id"], confirm_overdraft=confirm)
        show_info(self, result.message)

        if result.logged_out:  # BR-02: suspended after overdraft -> back to visitor
            self.window.set_user(None)
        elif result.promoted_to_vip:  # BR-04: role changed, rebuild the sidebar
            from app.main_window import CurrentUser

            self.window.set_user(CurrentUser(self.user.username, "VC"))
        else:
            self._load_price()  # refresh in case the balance changed what's allowed

    # ---------- UC-08 rate and comment ----------

    def _load_ratings(self):
        self.comments.clear()
        average = optional(COMMUNITY, "average_rating")  # None until Jin writes it
        get_ratings = optional(COMMUNITY, "get_ratings")
        if average is None or get_ratings is None:
            self.rating.setText("Ratings: not available yet")
            return

        avg = average(self.book["id"])  # weighted: purchasers count double (BR-10)
        self.rating.setText(f"Rating: {avg:.1f} / 5" if avg else "No ratings yet")
        for r in get_ratings(self.book["id"]):
            text = f"{'★' * int(r.get('stars', 0))}  {r.get('user', '')}"  # e.g. "★★★★  reader_ray"
            if r.get("comment"):
                text += f"\n    {r['comment']}"  # taboo words already masked by Jin's code
            self.comments.addItem(text)

    def submit_rating(self):
        rate_book = optional(COMMUNITY, "rate_book")
        if rate_book is None:
            show_error(self, "Ratings are not connected yet (catalog/community.py).")
            return

        stars = int(self.stars.currentText()[0])  # "4 ★★★★" -> 4
        result = rate_book(self.user.username, self.book["id"], stars, self.comment.toPlainText().strip())
        self.rate_note.setText(getattr(result, "message", "Thanks for your rating!"))
        self.comment.clear()

        # BR-08/BR-09: a blocked comment gives a warning, which can suspend the account.
        from core.accounts import get_user

        account = get_user(self.user.username)  # re-read: the warning may have changed it
        if account and not account.is_active:
            show_info(self, "Your account has been suspended after too many warnings.")
            self.window.set_user(None)  # log out
            return
        if account and account.role != self.user.role:  # VC demoted to RC
            from app.main_window import CurrentUser

            show_info(self, "You lost VIP status after too many warnings.")
            self.window.set_user(CurrentUser(account.username, account.role))
            return
        self._load_ratings()  # show the new rating in the list

    # ---------- browsing history (feeds UC-03 recommendations) ----------

    def _log_view(self):
        log_view = optional("catalog.catalog", "log_view")
        if log_view and self.user.role != "VS":  # visitors have no history
            try:
                log_view(self.book["raw"], self.user.username)  # Jin wants his own book format
            except Exception as exc:  # never block the page just because logging failed
                print("log_view failed:", exc)
