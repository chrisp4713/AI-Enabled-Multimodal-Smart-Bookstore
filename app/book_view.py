"""Book detail: cover, info, buy, rate and comment.                UC-07, UC-08

Backend used
    core.purchases.quote / buy_book                  (Sahadat)  price, VIP discount, overdraft fine
    core.accounts.get_user / has_purchased           (Sahadat)  warnings, "Purchased" badge
    catalog.catalog.log_view                         (Jin)      browsing history for recommendations
    catalog.community.submit_review / get_reviews / rating_summary   (Jin)
"""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QButtonGroup,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from app.common import (book, clear_layout, cover_label, muted_label, optional, section_label, show_error, show_info,
                        stars_text, title_label)

COMMUNITY = "catalog.community"
COVER = (220, 330)


class BookView(QWidget):
    def __init__(self, window):
        super().__init__()
        self.window = window
        self.book = None  # the book being shown (normalized dict from common.book)
        self.user = None  # who is looking at it

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        outer.addWidget(scroll)
        page = QWidget()
        scroll.setWidget(page)
        layout = QVBoxLayout(page)
        layout.setContentsMargins(36, 22, 36, 30)
        layout.setAlignment(Qt.AlignTop)

        back = QPushButton("← Back to browse")
        back.setObjectName("link")
        back.clicked.connect(lambda: self.window.show_screen("browse"))
        layout.addWidget(back, alignment=Qt.AlignLeft)
        layout.addSpacing(6)

        # --- top: cover on the left, details + buy on the right ---
        top = QHBoxLayout()
        top.setSpacing(30)
        self.cover_slot = QVBoxLayout()
        self.cover_slot.setAlignment(Qt.AlignTop)
        top.addLayout(self.cover_slot)

        info = QVBoxLayout()
        info.setAlignment(Qt.AlignTop)
        self.title = title_label("")
        self.title.setWordWrap(True)
        self.meta = muted_label()
        self.rating = QLabel()
        self.rating.setObjectName("ratingLine")
        self.category = QLabel()
        self.category.setObjectName("chip")
        info.setSpacing(6)
        for w in (self.title, self.meta, self.rating):
            w.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Maximum)  # don't grow taller than the text
            info.addWidget(w)
        info.addWidget(self.category, alignment=Qt.AlignLeft)
        info.addSpacing(14)

        buy_box = QFrame()
        buy_box.setObjectName("panel")
        bb = QVBoxLayout(buy_box)
        bb.setContentsMargins(18, 14, 18, 14)
        price_row = QHBoxLayout()
        self.price = QLabel()
        self.price.setObjectName("price")
        self.was_price = QLabel()
        self.was_price.setObjectName("wasPrice")
        self.buy_btn = QPushButton("Buy now")
        self.buy_btn.setObjectName("primary")
        self.buy_btn.setMinimumWidth(140)
        self.buy_btn.clicked.connect(self.buy)
        price_row.addWidget(self.price)
        price_row.addWidget(self.was_price)
        price_row.addStretch()
        price_row.addWidget(self.buy_btn)
        bb.addLayout(price_row)
        self.buy_note = muted_label()
        bb.addWidget(self.buy_note)
        info.addWidget(buy_box)

        info.addSpacing(14)
        info.addWidget(section_label("About this book"))
        self.description = QLabel()
        self.description.setWordWrap(True)
        self.description.setObjectName("body")
        info.addWidget(self.description)
        info.addStretch()
        top.addLayout(info, stretch=1)
        layout.addLayout(top)

        # --- rate and comment (UC-08) ---
        layout.addSpacing(24)
        layout.addWidget(section_label("Rate and comment"))
        rate_box = QFrame()
        rate_box.setObjectName("panel")
        rb = QVBoxLayout(rate_box)
        rb.setContentsMargins(18, 14, 18, 14)
        star_row = QHBoxLayout()
        self.star_group = QButtonGroup(self)
        self.star_buttons = []
        for n in range(1, 6):
            btn = QPushButton("☆")
            btn.setObjectName("star")
            btn.setCheckable(True)
            btn.setCursor(Qt.PointingHandCursor)
            btn.clicked.connect(lambda _c=False, n=n: self._set_stars(n))
            self.star_group.addButton(btn, n)
            self.star_buttons.append(btn)
            star_row.addWidget(btn)
        self.star_caption = muted_label()
        star_row.addWidget(self.star_caption)
        star_row.addStretch()
        rb.addLayout(star_row)
        self.comment = QTextEdit(placeholderText="Share what you thought (optional)")
        self.comment.setFixedHeight(80)
        rb.addWidget(self.comment)
        submit_row = QHBoxLayout()
        self.rate_note = muted_label()
        self.rate_btn = QPushButton("Submit review")
        self.rate_btn.setObjectName("primary")
        self.rate_btn.clicked.connect(self.submit_rating)
        submit_row.addWidget(self.rate_note, stretch=1)
        submit_row.addWidget(self.rate_btn)
        rb.addLayout(submit_row)
        layout.addWidget(rate_box)

        layout.addSpacing(18)
        self.reviews_heading = section_label("Reviews")
        layout.addWidget(self.reviews_heading)
        self.reviews = QVBoxLayout()
        self.reviews.setSpacing(8)
        layout.addLayout(self.reviews)

    # Called by MainWindow.show_book() whenever a book is opened from Home/Browse/Account.
    def load_book(self, book_id, user):
        self.user = user
        self.book = book(book_id)
        if self.book is None:
            self.title.setText("Book not found")
            return

        b = self.book
        clear_layout(self.cover_slot)
        self.cover_slot.addWidget(cover_label(b, *COVER))

        self.title.setText(b["title"])
        self.meta.setText(f"by {b['author']}  ·  {b['year']}")
        self.category.setText(b["category"])
        self.description.setText(b["description"])
        self.comment.clear()
        self.rate_note.setText("")
        self._set_stars(5)

        self._log_view()      # remember this view for recommendations
        self._load_price()    # price + whether Buy is allowed
        self._load_ratings()  # average + reviews

        # UC-08: everyone can rate and comment (VS, RC, VC, SU). Visitors post anonymously.
        for w in [self.rate_btn, self.comment, *self.star_buttons]:
            w.setEnabled(True)
        if user.role == "VS":
            self.rate_note.setText("You can rate as a visitor; log in to have your rating saved to your account.")

    # ---------- UC-07 buy ----------

    def _load_price(self):
        from core.purchases import quote

        self.was_price.setText("")
        try:
            # quote() works out the price (10% off for VIPs) and whether this user may buy.
            q = quote(self.user.username if self.user.role != "VS" else None, self.book["id"])
        except Exception as exc:
            print("quote() failed:", exc)
            self.price.setText(f"${self.book['price']:.2f}")
            self.buy_btn.setEnabled(False)
            self.buy_note.setText("Buying is unavailable right now.")
            return

        self.price.setText(f"${q.final_price:.2f}" if q.list_price else "Price not set")
        if q.discount:  # VIP price: show the old price crossed out
            self.was_price.setText(f"${q.list_price:.2f}  ·  VIP 10% off")
        self.buy_btn.setEnabled(q.can_buy)
        if not q.can_buy:
            self.buy_note.setText(q.message)  # e.g. "Please log in to buy books."
        else:
            from core.accounts import get_user

            account = get_user(self.user.username)
            self.buy_note.setText(f"Your balance: ${account.balance:.2f}" if account else "")

    def buy(self):
        from core.purchases import buy_book, quote

        q = quote(self.user.username, self.book["id"])
        confirm = False
        if q.exceeds_balance:  # BR-01/BR-02: warn before an overdraft
            answer = QMessageBox.question(self, "Not enough balance", q.message + "\n\nContinue anyway?")
            if answer != QMessageBox.Yes:
                return
            confirm = True
        elif QMessageBox.question(self, "Confirm purchase", f"{self.book['title']}\n\n{q.message}") != QMessageBox.Yes:
            return

        result = buy_book(self.user.username, self.book["id"], confirm_overdraft=confirm)
        show_info(self, result.message)

        if result.logged_out:  # BR-02: suspended after overdraft -> back to visitor
            self.window.set_user(None)
        elif result.promoted_to_vip:  # BR-04: role changed, rebuild the sidebar
            from app.main_window import CurrentUser

            self.window.set_user(CurrentUser(self.user.username, "VC"))
            self.window.show_book(self.book["id"])
        else:
            self._load_price()
            self._load_ratings()  # the "Purchased" badge and weighting may change

    # ---------- UC-08 rate and comment ----------

    def _set_stars(self, n: int):
        self.selected_stars = n
        for i, btn in enumerate(self.star_buttons, start=1):
            btn.setText("★" if i <= n else "☆")
            btn.setChecked(i <= n)
        self.star_caption.setText(["", "Poor", "Fair", "Good", "Very good", "Excellent"][n])

    def _load_ratings(self):
        clear_layout(self.reviews)

        get_summary = optional(COMMUNITY, "rating_summary")
        get_reviews = optional(COMMUNITY, "get_reviews")
        if get_summary is None or get_reviews is None:
            self.rating.setText("Ratings are not available")
            return

        summary = get_summary(self.book["id"])
        count = summary["review_count"]
        if count:
            self.rating.setText(f"<span style='color:#d99a00;font-size:18px'>{stars_text(summary['average'])}</span>"
                                f"&nbsp;&nbsp;{summary['average']:.1f} / 5  ·  {count} review(s)")
        else:
            self.rating.setText("<span style='color:#c4c9d2;font-size:18px'>☆☆☆☆☆</span>&nbsp;&nbsp;No reviews yet")
        self.reviews_heading.setText(f"Reviews ({count})" if count else "Reviews")

        from core.accounts import has_purchased

        rows = get_reviews(self.book["id"])
        if not rows:
            self.reviews.addWidget(muted_label("Be the first to review this book."))
        for review in rows:
            self.reviews.addWidget(self._review_card(review, has_purchased(review["username"], self.book["id"])))

    def _review_card(self, review: dict, purchased: bool) -> QFrame:
        card = QFrame()
        card.setObjectName("reviewCard")
        v = QVBoxLayout(card)
        v.setContentsMargins(16, 10, 16, 10)
        head = QHBoxLayout()
        stars = QLabel(stars_text(int(review.get("rating", 0) or 0)))
        stars.setObjectName("reviewStars")
        who = QLabel(f"<b>{review.get('username') or 'Visitor'}</b>")
        head.addWidget(stars)
        head.addWidget(who)
        if purchased:  # purchasers' ratings count double (BR-10)
            badge = QLabel("Purchased")
            badge.setObjectName("badge")
            head.addWidget(badge)
        head.addStretch()
        head.addWidget(muted_label(str(review.get("date", ""))[:10]))
        v.addLayout(head)
        if review.get("comment"):
            text = QLabel(review["comment"])
            text.setWordWrap(True)
            v.addWidget(text)
        return card

    def submit_rating(self):
        submit_review = optional(COMMUNITY, "submit_review")
        if submit_review is None:
            show_error(self, "Ratings are not connected (catalog/community.py).")
            return

        try:
            username = None if self.user.role == "VS" else self.user.username  # visitors are anonymous
            result = submit_review(username, self.book["id"], self.selected_stars,
                                   self.comment.toPlainText().strip())
        except Exception as exc:  # Jin's CommunityError messages are user-friendly
            show_error(self, str(exc))
            return

        if result.ok:
            self.comment.clear()
            self.rate_note.setText(result.message)
        else:  # blocked: more than 3 taboo words -> warning (BR-08, BR-09)
            show_error(self, result.message)
            self.rate_note.setText("")

        # A warning may suspend an RC or demote a VC (BR-09).
        from core.accounts import get_user

        account = get_user(self.user.username)
        if account and not account.is_active:
            show_info(self, "Your account has been suspended after too many warnings. "
                            "Please contact the store manager.")
            self.window.set_user(None)
            return
        if account and account.role != self.user.role:
            from app.main_window import CurrentUser

            self.window.set_user(CurrentUser(account.username, account.role))
            self.window.show_book(self.book["id"])
            return

        self._load_ratings()

    # ---------- browsing history (feeds UC-03 recommendations) ----------

    def _log_view(self):
        log_view = optional("catalog.catalog", "log_view")
        if log_view and self.user.role in ("RC", "VC"):  # only customers get personal picks
            try:
                log_view(self.book["raw"], self.user.username)
            except Exception as exc:  # never block the page just because logging failed
                print("log_view failed:", exc)
