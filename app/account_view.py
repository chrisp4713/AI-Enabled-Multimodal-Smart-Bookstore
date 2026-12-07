"""My Account: balance, deposits, warnings, VIP progress and purchase history.   UC-06

Backend used (Sahadat)
    core.accounts.get_user(username), deposit(username, amount), purchase_history(username)
    core.purchases.VIP_MIN_PURCHASES / VIP_MIN_SPENT   (the VIP rule, BR-04)
"""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDoubleSpinBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from app.common import book, muted_label, section_label, show_error, title_label

ROLE_NAMES = {"RC": "Regular customer", "VC": "VIP customer", "SU": "Store manager"}


def _stat(caption: str) -> tuple[QFrame, QLabel, QLabel]:
    """A small card with a caption, a big value and a note under it."""
    card = QFrame()
    card.setObjectName("statCard")
    v = QVBoxLayout(card)
    v.setContentsMargins(18, 14, 18, 14)
    cap = QLabel(caption.upper())
    cap.setObjectName("statCaption")
    value = QLabel()
    value.setObjectName("statValue")
    note = muted_label()
    v.addWidget(cap)
    v.addWidget(value)
    v.addWidget(note)
    return card, value, note


class AccountView(QWidget):
    def __init__(self, window):
        super().__init__()
        self.window = window
        self.username = None  # set in on_show()

        layout = QVBoxLayout(self)
        layout.setContentsMargins(36, 30, 36, 24)
        layout.setAlignment(Qt.AlignTop)
        layout.addWidget(title_label("My Account"))
        self.subtitle = muted_label()
        layout.addWidget(self.subtitle)
        layout.addSpacing(10)

        # --- stat cards ---
        stats = QGridLayout()
        stats.setHorizontalSpacing(16)
        card, self.balance, self.balance_note = _stat("Balance")
        stats.addWidget(card, 0, 0)
        card, self.membership, self.membership_note = _stat("Membership")
        stats.addWidget(card, 0, 1)
        card, self.warnings, self.warnings_note = _stat("Warnings")
        stats.addWidget(card, 0, 2)
        layout.addLayout(stats)

        self.vip_bar = QProgressBar()  # progress toward VIP (BR-04)
        self.vip_bar.setTextVisible(False)
        self.vip_bar.setFixedHeight(8)
        layout.addSpacing(8)
        layout.addWidget(self.vip_bar)
        self.vip_note = muted_label()
        layout.addWidget(self.vip_note)

        # --- deposit (positive amounts only; Sahadat's deposit() also checks) ---
        layout.addSpacing(14)
        layout.addWidget(section_label("Add money"))
        dep = QFrame()
        dep.setObjectName("panel")
        dep_row = QHBoxLayout(dep)
        dep_row.setContentsMargins(16, 12, 16, 12)
        for amount in (10, 25, 50):
            quick = QPushButton(f"+${amount}")
            quick.clicked.connect(lambda _c=False, a=amount: self.amount.setValue(self.amount.value() + a))
            dep_row.addWidget(quick)
        self.amount = QDoubleSpinBox()
        self.amount.setPrefix("$ ")
        self.amount.setRange(0.0, 10_000.0)  # can't type a negative amount
        self.amount.setDecimals(2)
        self.amount.setSingleStep(5.0)
        self.amount.setMinimumWidth(130)
        dep_btn = QPushButton("Deposit")
        dep_btn.setObjectName("primary")
        dep_btn.clicked.connect(self.deposit)
        dep_row.addSpacing(10)
        dep_row.addWidget(self.amount)
        dep_row.addWidget(dep_btn)
        dep_row.addStretch()
        self.dep_note = muted_label()
        dep_row.addWidget(self.dep_note)
        layout.addWidget(dep)

        # --- purchase history table ---
        layout.addSpacing(14)
        layout.addWidget(section_label("Purchase history"))
        layout.addWidget(muted_label("Double-click a row to open the book."))
        self.history = QTableWidget(0, 5)
        self.history.setHorizontalHeaderLabels(["Date", "Book", "Paid", "Discount", "Fine"])
        from PySide6.QtWidgets import QHeaderView
        self.history.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
        self.history.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)  # Book column
        self.history.verticalHeader().setVisible(False)
        self.history.setShowGrid(False)
        self.history.setAlternatingRowColors(True)
        self.history.setSelectionBehavior(QTableWidget.SelectRows)
        self.history.setEditTriggers(QTableWidget.NoEditTriggers)  # read-only
        self.history.cellDoubleClicked.connect(self.open_book)
        layout.addWidget(self.history, stretch=1)

    def on_show(self, user):
        # Runs every time My Account opens, so the balance is always current.
        self.username = user.username
        self.dep_note.setText("")
        self.refresh()

    def refresh(self):
        from core.accounts import get_user, purchase_history

        account = get_user(self.username)
        if account is None:
            self.subtitle.setText(f"No stored account named '{self.username}'.")
            return

        self.subtitle.setText(f"{account.display_name}  ·  @{account.username}")
        self.balance.setText(f"${account.balance:.2f}")
        self.balance.setProperty("negative", account.balance < 0)  # red in style.qss
        self.balance.style().polish(self.balance)
        self.balance_note.setText("Buying more than your balance adds a $1.00 fine "
                                  "and suspends the account.")

        self.membership.setText(ROLE_NAMES.get(account.role, account.role))
        self.membership_note.setText("10% off every book" if account.role == "VC"
                                     else f"{account.purchase_count} purchase(s), ${account.total_spent:.2f} spent")

        self.warnings.setText(f"{account.warnings} / 2")
        self.warnings_note.setText("More than 2 warnings: VIPs become regular customers."
                                   if account.role == "VC" else
                                   "More than 2 warnings suspends the account.")

        self._vip_progress(account)
        self._fill_history(purchase_history(self.username))

    def _vip_progress(self, account):
        try:
            from core.purchases import VIP_MIN_PURCHASES, VIP_MIN_SPENT
        except ImportError:
            VIP_MIN_PURCHASES, VIP_MIN_SPENT = 3, 200.0
        if account.role != "RC":
            self.vip_bar.hide()
            self.vip_note.setText("")
            return
        self.vip_bar.show()
        by_count = account.purchase_count / (VIP_MIN_PURCHASES + 1)
        by_money = account.total_spent / VIP_MIN_SPENT
        self.vip_bar.setValue(int(min(1.0, max(by_count, by_money)) * 100))
        left = VIP_MIN_PURCHASES + 1 - account.purchase_count
        self.vip_note.setText(f"VIP progress: {max(left, 0)} more purchase(s), or spend over "
                              f"${VIP_MIN_SPENT:.0f} in total, to unlock 10% off.")

    def _fill_history(self, rows):
        self.history.setRowCount(len(rows))
        for i, r in enumerate(rows):  # newest first
            b = book(r["book_id"])
            fine = float(r.get("fine") or 0)
            cells = [r["date"].replace("T", " ")[:16], b["title"] if b else r["book_id"],
                     f"${float(r['price_paid']):.2f}", f"${float(r['discount']):.2f}",
                     f"${fine:.2f}" if fine else "—"]
            for j, text in enumerate(cells):
                item = QTableWidgetItem(text)
                item.setData(Qt.UserRole, r["book_id"])  # hidden book id, used by open_book
                self.history.setItem(i, j, item)
        if not rows:
            self.history.setRowCount(1)
            empty = QTableWidgetItem("No purchases yet")
            self.history.setItem(0, 1, empty)

    def deposit(self):
        from core.accounts import AccountError, deposit

        amount = self.amount.value()
        try:
            account = deposit(self.username, amount)
        except AccountError as exc:  # e.g. "Deposit amount must be greater than $0.00."
            show_error(self, str(exc))
            return
        self.dep_note.setText(f"Deposited ${amount:.2f}.  New balance: ${account.balance:.2f}")
        self.amount.setValue(0)
        self.refresh()

    def open_book(self, row, _col):
        item = self.history.item(row, 0) or self.history.item(row, 1)
        book_id = item.data(Qt.UserRole) if item else None
        if book_id:
            self.window.show_book(book_id)
