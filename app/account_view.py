"""My Account: balance, deposits, warnings and purchase history.   UC-06

Backend used (Sahadat, core.accounts)
    get_user(username), deposit(username, amount), purchase_history(username)
"""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDoubleSpinBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from app.common import book, muted_label, show_error, title_label

ROLE_NAMES = {"RC": "Regular customer", "VC": "VIP customer (10% off)", "SU": "Store manager"}


class AccountView(QWidget):
    def __init__(self, window):
        super().__init__()
        self.window = window
        self.username = None  # set in on_show()

        layout = QVBoxLayout(self)
        layout.setAlignment(Qt.AlignTop)
        layout.addWidget(title_label("My Account"))

        # Label-on-the-left, value-on-the-right list. refresh() fills in the values.
        info = QFormLayout()
        self.name = QLabel()
        self.role = QLabel()
        self.balance = QLabel()
        self.balance.setObjectName("balance")  # big bold number, see style.qss
        self.warnings = QLabel()
        info.addRow("Name", self.name)
        info.addRow("Membership", self.role)
        info.addRow("Balance", self.balance)
        info.addRow("Warnings", self.warnings)
        layout.addLayout(info)

        # --- deposit (positive amounts only; Sahadat's deposit() also checks) ---
        dep_row = QHBoxLayout()
        self.amount = QDoubleSpinBox()  # number box with up/down arrows
        self.amount.setPrefix("$ ")
        self.amount.setRange(0.0, 10_000.0)  # can't type a negative amount
        self.amount.setDecimals(2)
        self.amount.setSingleStep(10.0)  # arrows change it by $10
        dep_btn = QPushButton("Deposit")
        dep_btn.setObjectName("primary")
        dep_btn.clicked.connect(self.deposit)
        dep_row.addWidget(QLabel("Add money:"))
        dep_row.addWidget(self.amount)
        dep_row.addWidget(dep_btn)
        dep_row.addStretch()
        layout.addLayout(dep_row)
        self.dep_note = muted_label()  # "Deposited $20.00. New balance: ..."
        layout.addWidget(self.dep_note)

        # --- purchase history table ---
        layout.addSpacing(12)
        layout.addWidget(QLabel("<b>Purchase history</b>"))
        self.history = QTableWidget(0, 5)  # 0 rows for now, 5 columns
        self.history.setHorizontalHeaderLabels(["Date", "Book", "Paid", "Discount", "Fine"])
        self.history.horizontalHeader().setStretchLastSection(True)  # last column fills the width
        self.history.setEditTriggers(QTableWidget.NoEditTriggers)  # read-only
        self.history.cellDoubleClicked.connect(self.open_book)  # double-click a row to open the book
        layout.addWidget(self.history, stretch=1)

    def on_show(self, user):
        # Runs every time My Account opens, so the balance is always current.
        self.username = user.username
        self.dep_note.setText("")
        self.refresh()

    def refresh(self):
        from core.accounts import get_user, purchase_history

        account = get_user(self.username)
        if account is None:  # the DEV role switcher uses fake users like "dev_rc"
            self.name.setText(f"{self.username} (no stored account; are you a DEV role user?)")
            return

        self.name.setText(account.display_name)
        self.role.setText(ROLE_NAMES.get(account.role, account.role))
        self.balance.setText(f"${account.balance:.2f}")  # :.2f = always 2 decimals
        warn = f"{account.warnings}"
        if account.warnings:
            warn += "  (more than 2 = suspension, or VIPs lose VIP status)"
        self.warnings.setText(warn)

        rows = purchase_history(self.username)  # newest first
        self.history.setRowCount(len(rows))
        for i, r in enumerate(rows):  # i = row number
            b = book(r["book_id"])
            cells = [r["date"].replace("T", " "), b["title"] if b else r["book_id"],
                     f"${r['price_paid']}", f"${r['discount']}", f"${r['fine']}"]
            for j, text in enumerate(cells):  # j = column number
                item = QTableWidgetItem(text)
                item.setData(Qt.UserRole, r["book_id"])  # hidden book id, used by open_book
                self.history.setItem(i, j, item)
        self.history.resizeColumnsToContents()

    def deposit(self):
        from core.accounts import AccountError, deposit

        try:
            account = deposit(self.username, self.amount.value())
        except AccountError as exc:  # e.g. "Deposit amount must be greater than $0.00."
            show_error(self, str(exc))
            return
        self.dep_note.setText(f"Deposited ${self.amount.value():.2f}. New balance: ${account.balance:.2f}")
        self.amount.setValue(0)
        self.refresh()

    def open_book(self, row, _col):
        self.window.show_book(self.history.item(row, 0).data(Qt.UserRole))
