"""Registration and face login screen.                          UC-01, UC-02

AuthView      the sidebar's "Log in / Register" screen: two tabs holding the panels below.
LoginView     UC-02: look at the camera -> identify() -> logged in.
RegisterView  UC-01: pick a username -> camera takes 5 photos -> enroll() -> account created.

Backend used
    ai.biometrics: capture_frames, enroll, identify, delete_enrollment   (Christopher)
    core.accounts: create_account, get_user                              (Sahadat)

The camera and face models are slow, so every call runs in the background (common.run_in_background).
TODO (with Christopher): show a live camera preview instead of just a "Look at the camera" label.
"""
from __future__ import annotations

import os

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QFormLayout,
    QHBoxLayout,
    QLineEdit,
    QPushButton,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from app.common import friendly_error, muted_label, run_in_background, show_error, title_label

LOGIN_FRAMES = 3      # photos taken for one login attempt
ENROLL_FRAMES = 5     # photos taken when registering
COUNTDOWN_SECONDS = 3  # "Photos in 3... 2... 1..." before the camera turns on
# Which camera to use: 0 = the first one macOS lists. If your iPhone (Continuity Camera)
# is picked instead of the laptop webcam, run with  CAMERA_INDEX=1 python main.py
CAMERA_INDEX = int(os.environ.get("CAMERA_INDEX", "0"))


def _capture(count: int):
    """Take `count` photos. Tries CAMERA_INDEX first, then cameras 0-2, and uses
    the first one that opens (the Mac may list the iPhone or webcam at any number)."""
    from ai.biometrics import CameraError, capture_frames

    last_error = None
    for index in dict.fromkeys([CAMERA_INDEX, 0, 1, 2]):  # no duplicates, CAMERA_INDEX first
        try:
            frames = capture_frames(count, camera_index=index)
            print(f"camera {index} used")  # shows in the terminal, handy for debugging
            return frames
        except CameraError as exc:
            print(f"camera {index} failed: {exc}")
            last_error = exc
    raise last_error


def _session_for(username: str):
    """Build the main window's CurrentUser from Sahadat's stored account."""
    from app.main_window import CurrentUser
    from core.accounts import get_user

    user = get_user(username)  # reads data/users.json
    if user is None:
        return None
    return CurrentUser(username=user.username, role=user.role)  # role decides the sidebar


def _countdown(label, then, seconds: int = COUNTDOWN_SECONDS):
    """Show "Look at the camera. Photos in 3... 2... 1..." in `label`, then call then().

    The camera is only on for a few seconds, so the user needs to be ready first.
    The timers are tied to the label, so leaving the screen cancels them.
    """
    def tick(n):
        if n == 0:
            label.setText("Hold still... taking photos.")
            then()
            return
        label.setText(f"Look at the camera. Photos in {n}...")
        QTimer.singleShot(1000, label, lambda: tick(n - 1))

    tick(seconds)


# ---------------------------------------------------------------------------
# UC-02 Log in
# ---------------------------------------------------------------------------
def _face_login():
    """Runs in the background: take photos, then identify the face."""
    from ai.biometrics import identify  # imported here: loading cv2/torch is slow

    return identify(_capture(LOGIN_FRAMES))  # -> IdentifyResult(ok, username, message, ...)


class LoginView(QWidget):
    def __init__(self, window, on_register=None):
        super().__init__()
        self.window = window  # the MainWindow, used to log in (set_user) and change screens
        self.on_register = on_register  # AuthView passes "switch to the Register tab"

        # QVBoxLayout stacks widgets top to bottom (like a column).
        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 18, 8, 8)
        layout.setAlignment(Qt.AlignTop)  # keep everything at the top instead of centered
        layout.addWidget(title_label("Log in"))
        layout.addWidget(muted_label("Look straight at the camera in good light, then press the button."))

        self.login_btn = QPushButton("Log in with my face")
        self.login_btn.setObjectName("primary")  # styled as the main blue button in style.qss
        self.login_btn.clicked.connect(self.start_login)  # when clicked, call start_login()
        layout.addWidget(self.login_btn, alignment=Qt.AlignLeft)

        self.status = muted_label()  # shows "Look at the camera...", errors, etc.
        self.status.setObjectName("statusText")
        layout.addWidget(self.status)

        # Developer shortcut: log in by typing a username (only while DEV_MODE is on).
        from app.main_window import DEV_MODE

        if DEV_MODE:
            row = QHBoxLayout()  # QHBoxLayout puts widgets side by side (like a row)
            self.dev_name = QLineEdit(placeholderText="DEV: username, e.g. reader_ray")
            dev_btn = QPushButton("DEV log in")
            dev_btn.clicked.connect(self.dev_login)
            row.addWidget(self.dev_name)
            row.addWidget(dev_btn)
            layout.addSpacing(30)  # empty gap in pixels
            layout.addLayout(row)

        layout.addSpacing(20)
        go_register = QPushButton("New here? Register")
        go_register.setObjectName("link")  # looks like a text link (see style.qss)
        go_register.clicked.connect(lambda: self.on_register and self.on_register())
        layout.addWidget(go_register, alignment=Qt.AlignLeft)

    def on_show(self, user):
        # MainWindow calls this every time the screen opens: clear old messages.
        self.status.setText("")

    def start_login(self):
        self.login_btn.setEnabled(False)  # stop double clicks while the camera works
        # After a short countdown, _face_login runs on a background thread;
        # login_finished gets its result.
        _countdown(self.status, lambda: run_in_background(
            self, _face_login, self.login_finished, self.login_failed))

    def login_finished(self, result):
        self.login_btn.setEnabled(True)
        self.status.setText(result.message)  # Christopher's messages are user-friendly
        if getattr(result, "locked_out", False):  # 3 failed attempts (UC-02)
            self.status.setText(result.message + "  The button will work again after the wait.")
        if result.ok:
            session = _session_for(result.username)
            if session is None:  # face enrolled, but the account was deleted from users.json
                self.status.setText(f"Face matched '{result.username}', but that account no longer exists.")
                return
            self.window.set_user(session)  # logs in: rebuilds the sidebar and opens Home

    def login_failed(self, exc):
        # Camera missing, model not installed, etc. (NFR-10)
        self.login_btn.setEnabled(True)
        self.status.setText(friendly_error(exc))

    def dev_login(self):
        session = _session_for(self.dev_name.text().strip())
        if session is None:
            show_error(self, "No account with that username.")
        else:
            self.window.set_user(session)


# ---------------------------------------------------------------------------
# UC-01 Register
# ---------------------------------------------------------------------------
def _face_register(username: str, display_name: str):
    """Runs in the background: photos -> enroll -> create the account.

    The face is enrolled first, so a bad photo session does not leave behind
    an account that can never log in.
    """
    from ai.biometrics import delete_enrollment, enroll
    from core.accounts import AccountError, create_account

    result = enroll(username, _capture(ENROLL_FRAMES))  # checks photos aren't dark/blurry
    if not result.ok:
        return result  # e.g. "Too dark" — no account is created
    try:
        create_account(username, display_name)  # new RC account with $0.00
    except AccountError as exc:
        delete_enrollment(username)  # undo the face so nothing is left half-done
        result.ok, result.message = False, str(exc)
    return result


class RegisterView(QWidget):
    def __init__(self, window):
        super().__init__()
        self.window = window

        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 18, 8, 8)
        layout.setAlignment(Qt.AlignTop)
        layout.addWidget(title_label("Create an account"))
        layout.addWidget(muted_label(
            "Your face is your password. The camera will take 5 photos; "
            "they stay on this computer."))

        # QFormLayout = two columns: a label on the left, an input on the right.
        form = QFormLayout()
        self.username = QLineEdit()      # single-line text box
        self.display_name = QLineEdit()
        form.addRow("Username", self.username)
        form.addRow("Display name", self.display_name)
        layout.addLayout(form)

        self.register_btn = QPushButton("Take photos and register")
        self.register_btn.setObjectName("primary")
        self.register_btn.clicked.connect(self.start_register)
        layout.addWidget(self.register_btn, alignment=Qt.AlignLeft)

        self.status = muted_label()
        layout.addWidget(self.status)

    def on_show(self, user):
        self.status.setText("")

    def start_register(self):
        from core.accounts import get_user

        username = self.username.text().strip()  # .text() reads what the user typed
        if not username:
            self.status.setText("Please choose a username.")
            return
        if get_user(username) is not None:  # check before using the camera
            self.status.setText(f"The username '{username}' is already taken.")
            return

        self.register_btn.setEnabled(False)
        display_name = self.display_name.text().strip()
        # Extra arguments after the callbacks are passed to _face_register.
        _countdown(self.status, lambda: run_in_background(
            self, _face_register, self.register_finished, self.register_failed,
            username, display_name))

    def register_finished(self, result):
        self.register_btn.setEnabled(True)
        self.status.setText(result.message)
        if result.ok:
            self.window.set_user(_session_for(self.username.text().strip()))  # log them straight in

    def register_failed(self, exc):
        self.register_btn.setEnabled(True)
        self.status.setText(friendly_error(exc))


# ---------------------------------------------------------------------------
# The sidebar's "Log in / Register" screen: both panels as tabs.  UC-01, UC-02
# ---------------------------------------------------------------------------
class AuthView(QWidget):
    def __init__(self, window):
        super().__init__()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(36, 24, 36, 24)

        self.tabs = QTabWidget()  # clickable tabs along the top; one page each
        self.register_panel = RegisterView(window)
        self.login_panel = LoginView(window, on_register=lambda: self.tabs.setCurrentWidget(self.register_panel))
        self.tabs.addTab(self.login_panel, "Log in")
        self.tabs.addTab(self.register_panel, "Register")
        layout.addWidget(self.tabs)

    def on_show(self, user):
        # Every time the screen opens: start on "Log in" with no old messages.
        self.tabs.setCurrentWidget(self.login_panel)
        self.login_panel.on_show(user)
        self.register_panel.on_show(user)
