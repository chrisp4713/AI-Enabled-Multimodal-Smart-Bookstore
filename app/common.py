"""Shared helpers for every screen: background work, book data, small widgets.   NFR-10

Why this file exists
    - Worker: runs slow calls (camera, CLIP, Ollama) off the GUI thread so the window
      never freezes. Use run_in_background(self, fn, on_done, on_error).
    - Book helpers: Jin's book.json uses keys like "Title" and "Author"; other code
      expects "title" and "author". book() / all_books() return one clean shape,
      so the screens don't care which format the catalog uses.
    - optional(): gets a backend function that might not be written yet
      (e.g. Jin's ratings), so the screen can show "not available yet" instead of crashing.
"""
from __future__ import annotations

import traceback
from importlib import import_module  # lets us import a module by its name as a string

from PySide6.QtCore import QObject, QRectF, Qt, QThread, Signal, Slot
from PySide6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPixmap
from PySide6.QtWidgets import QLabel, QMessageBox


# ---------------------------------------------------------------------------
# Background work (keeps the window responsive)
# ---------------------------------------------------------------------------
# Qt can only redraw the window while the main ("GUI") thread is free. If we call
# the camera or Ollama directly, the window freezes until they finish. So we run
# those calls on a separate QThread and get the result back through a Signal.

# Teammates' errors whose messages are written for users (see friendly_error).
USER_ERRORS = {"CameraError", "VisionError", "AccountError", "CommunityError", "OllamaError"}


class _Worker(QObject):
    done = Signal(object)    # fired with the function's return value when it succeeds
    failed = Signal(object)  # fired with the exception when it fails

    def __init__(self, fn, args, kwargs):
        super().__init__()
        self.fn, self.args, self.kwargs = fn, args, kwargs  # the slow call to make later

    def run(self):
        # This method runs on the background thread.
        try:
            self.done.emit(self.fn(*self.args, **self.kwargs))  # send the result back to the GUI
        except Exception as exc:  # report to the GUI instead of killing the thread
            if type(exc).__name__ in USER_ERRORS:
                print(f"{type(exc).__name__}: {exc}")  # expected (e.g. bad form input): one line
            else:
                traceback.print_exc()  # unexpected: print the full error for debugging
            self.failed.emit(exc)


class _Relay(QObject):
    """Lives on the GUI thread and calls the screen's callbacks there.

    Signals from the worker are queued to this object, so on_done / on_error
    always run on the GUI thread, even when they are plain functions or lambdas
    (Qt only does that automatically for methods of QObjects).
    """

    def __init__(self, on_done, on_error, cleanup):
        super().__init__()
        self.on_done, self.on_error, self.cleanup = on_done, on_error, cleanup

    @Slot(object)
    def deliver(self, result):
        self.cleanup()
        self.on_done(result)

    @Slot(object)
    def fail(self, exc):
        self.cleanup()
        self.on_error(exc)


def run_in_background(owner, fn, on_done, on_error=None, *args, **kwargs):
    """Call fn(*args, **kwargs) on a worker thread.

    on_done(result) and on_error(exception) run back on the GUI thread.
    `owner` is the widget starting the job; it keeps the thread alive until it finishes.

    Example:
        run_in_background(self, identify, self.login_finished, self.login_failed, frames)
    """
    thread = QThread()
    worker = _Worker(fn, args, kwargs)
    worker.moveToThread(thread)  # the worker's run() will now execute on `thread`

    # Python would delete thread/worker as soon as this function returns, so we
    # store them on the widget until the job finishes.
    jobs = owner.__dict__.setdefault("_bg_jobs", set())

    def finish():  # runs on the GUI thread (called by the relay)
        thread.quit()   # stop the thread's event loop
        thread.wait()   # wait until it has really stopped
        jobs.discard(job)  # now it's safe to let Python delete them

    relay = _Relay(on_done, on_error or (lambda exc: show_error(owner, friendly_error(exc))), finish)
    job = (thread, worker, relay)
    jobs.add(job)

    worker.done.connect(relay.deliver)   # queued: worker thread -> GUI thread
    worker.failed.connect(relay.fail)
    thread.started.connect(worker.run)   # start working as soon as the thread starts
    thread.start()


def friendly_error(exc: Exception) -> str:
    """Turn common failures into messages a user understands (NFR-10).

    The full technical error is always printed in the terminal (see _Worker.run),
    so the screen only needs a short, plain explanation.
    """
    name = type(exc).__name__  # e.g. "CameraError"
    text = str(exc)
    if name == "CameraError":  # Christopher's error when the webcam can't be opened
        return f"Camera unavailable: {text}\nCheck that a webcam is connected and not used by another app."
    if name in ("VisionError", "AccountError", "CommunityError", "OllamaError"):
        return text  # teammates' errors are already written for users
    if name in ("ModuleNotFoundError", "ImportError"):  # e.g. torch or cv2 not installed
        missing = getattr(exc, "name", None) or text
        return (f"This feature needs a package that isn't installed ({missing}). "
                "Install everything with:  pip install -r requirements.txt")
    if "ollama" in text.lower() or name in ("ConnectionError", "ConnectTimeout"):
        return "The chat assistant (Ollama) is not running. Start it with `ollama serve` and try again."
    if "face detector" in text.lower():  # Christopher's message when OpenCV 5 / no YOLO weights
        return text
    if "cv2" in text or "CascadeClassifier" in text:
        return ("Face login isn't set up correctly on this computer (OpenCV problem). "
                "Run:  pip install \"opencv-python<5\"")
    return "Something went wrong. Please try again. (Details are in the terminal.)"


# ---------------------------------------------------------------------------
# Optional backend functions (not every teammate's code exists yet)
# ---------------------------------------------------------------------------
def optional(module: str, name: str):
    """Return module.name, or None if that file/function doesn't exist yet.

    Example: optional("catalog.community", "rate_book") is None until Jin writes it.
    """
    try:
        return getattr(import_module(module), name)
    except (ImportError, AttributeError):  # file missing, or function missing inside it
        return None


# ---------------------------------------------------------------------------
# Books: one clean shape for every screen
# ---------------------------------------------------------------------------
def normalize_book(raw: dict) -> dict:
    """Accept either Jin's keys ("Title") or lowercase keys ("title")."""
    def pick(*keys, default=""):
        # Return the first key that exists and isn't empty, e.g. pick("title", "Title").
        for k in keys:
            if raw.get(k) not in (None, ""):
                return raw[k]
        return default

    return {
        "id": str(pick("id", "book_id")),  # always a string, so "84" == "84" (never 84 vs "84")
        "title": str(pick("title", "Title", default="Untitled")).strip(),
        "author": str(pick("author", "Author", default="Unknown author")).strip(),
        "category": str(pick("category", "Category")).strip(),
        "year": str(pick("year", "Pub_year"))[:4],  # "1998-06-01T04:00..." -> "1998"
        "description": str(pick("description", "Description")).strip(),
        "cover": str(pick("cover", "Cover_img")).strip(),
        "price": float(pick("price", "Price", default=0) or 0),  # book.json has no prices yet
        "raw": raw,  # the original dict, for backend functions that want Jin's format
    }


def all_books() -> list[dict]:
    """Every book in the catalog, normalized, A-Z by title.

    Reads Jin's raw list (catalog.load_books) and skips blank entries itself,
    because catalog.list_books() crashes on the blank book (id "") in book.json.
    """
    loader = optional("catalog.catalog", "load_books")
    if loader is None:  # Jin's file missing: use Sahadat's fallback reader
        from core.purchases import list_books as loader
    books = [normalize_book(b) for b in loader()]
    books = [b for b in books if b["id"] and b["title"] != "Untitled"]  # drop the blank book
    return sorted(books, key=lambda b: b["title"].lower())


def categories() -> list[str]:
    """Every category used in the catalog, A-Z (book.json uses "A, B, C")."""
    found = set()
    for b in all_books():
        found.update(c.strip() for c in b["category"].split(",") if c.strip())
    return sorted(found)


def search_books(keyword: str = "", category: str = "", author: str = "", year: str = "") -> list[dict]:
    """Keyword search + browse filters.  UC-04, UC-05

    Uses Jin's keyword_search / browse_book; falls back to a simple local
    filter if they ever fail, so the screen still works.
    """
    try:
        if keyword:
            from catalog.catalog import keyword_search
            found = keyword_search(keyword)
            if category or author or year:  # keyword + filters together
                found = [r for r in found if r in browse_book_safe(category, author, year)]
        else:
            from catalog.catalog import browse_book
            found = browse_book(category=category or None, author=author or None, date=year or None)
        return [b for b in (normalize_book(r) for r in found) if b["id"]]
    except Exception as exc:
        print(f"catalog search failed ({exc}); using local filter")

    def matches(b):
        # A book matches if it passes every filter that was filled in (empty = ignore).
        return ((not keyword or keyword.lower() in (b["description"] + " " + b["title"]).lower())
                and (not category or category.lower() in b["category"].lower())
                and (not author or author.lower() in b["author"].lower())
                and (not year or b["year"].startswith(year)))

    return [b for b in all_books() if matches(b)]


def browse_book_safe(category, author, year) -> list[dict]:
    from catalog.catalog import browse_book
    return browse_book(category=category or None, author=author or None, date=year or None)


def book(book_id) -> dict | None:
    """One book by id, normalized (None if not found)."""
    return next((b for b in all_books() if b["id"] == str(book_id)), None)


# ---------------------------------------------------------------------------
# Small UI helpers
# ---------------------------------------------------------------------------
# These labels get an "object name". app/style.qss uses that name to style them,
# e.g.  QLabel#title { font-size: 24px; }  — like an id selector in CSS.

def title_label(text: str) -> QLabel:
    """Big page heading. Styled by QLabel#title in style.qss."""
    label = QLabel(text)
    label.setObjectName("title")
    return label


def muted_label(text: str = "") -> QLabel:
    """Small gray helper text that wraps onto several lines. Styled by QLabel#muted."""
    label = QLabel(text)
    label.setWordWrap(True)
    label.setObjectName("muted")
    return label


def stars_text(average: float) -> str:
    """4.3 -> "★★★★☆" (rounded to the nearest whole star)."""
    full = max(0, min(5, round(average)))
    return "★" * full + "☆" * (5 - full)


def section_label(text: str) -> QLabel:
    """Small bold heading inside a page. Styled by QLabel#section."""
    label = QLabel(text)
    label.setObjectName("section")
    return label


# ---------------------------------------------------------------------------
# Book covers
# ---------------------------------------------------------------------------
# If the data has a cover image (data/covers/<id>.jpg, or the path add_book saves),
# it is shown. Otherwise we draw a simple colored cover with the title on it,
# so every book still looks like a book. Nothing is downloaded or saved.

_COVER_COLORS = ["#1f4e79", "#7a3e48", "#2f6b4f", "#5b4a8b", "#8a5a1f", "#2d5f73", "#6b3a2a", "#3d4f7a"]
_cover_cache: dict = {}


def cover_pixmap(b: dict, width: int, height: int) -> QPixmap:
    """The book's cover scaled to fill width x height (cropped, rounded corners)."""
    from app.assets import cover_file

    path = cover_file(b)
    key = (b["id"], width, height, str(path))
    if key in _cover_cache:
        return _cover_cache[key]

    source = QPixmap(str(path)) if path else QPixmap()
    canvas = QPixmap(width, height)
    canvas.fill(Qt.transparent)
    p = QPainter(canvas)
    p.setRenderHint(QPainter.Antialiasing)
    p.setRenderHint(QPainter.SmoothPixmapTransform)
    clip = QPainterPath()
    clip.addRoundedRect(QRectF(0, 0, width, height), 8, 8)
    p.setClipPath(clip)

    if not source.isNull():
        scaled = source.scaled(width, height, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)
        p.drawPixmap((width - scaled.width()) // 2, (height - scaled.height()) // 2, scaled)
    else:
        try:
            color = QColor(_COVER_COLORS[int(b["id"]) % len(_COVER_COLORS)])
        except ValueError:
            color = QColor(_COVER_COLORS[0])
        grad = QLinearGradient(0, 0, width, height)
        grad.setColorAt(0, color.lighter(125))
        grad.setColorAt(1, color.darker(130))
        p.fillRect(0, 0, width, height, grad)
        p.fillRect(int(width * 0.08), 0, 3, height, QColor(255, 255, 255, 60))  # spine line
        p.setPen(QColor("white"))
        title_font = QFont()
        title_font.setBold(True)
        title_font.setPointSizeF(max(7.0, width / 13))
        p.setFont(title_font)
        margin = int(width * 0.14)
        p.drawText(QRectF(margin, height * 0.12, width - margin * 1.6, height * 0.6),
                   Qt.AlignLeft | Qt.TextWordWrap, b["title"])
        author_font = QFont()
        author_font.setPointSizeF(max(6.0, width / 19))
        p.setFont(author_font)
        p.setPen(QColor(255, 255, 255, 200))
        p.drawText(QRectF(margin, height * 0.74, width - margin * 1.6, height * 0.22),
                   Qt.AlignLeft | Qt.AlignBottom | Qt.TextWordWrap, b["author"])
    p.end()
    _cover_cache[key] = canvas
    return canvas


def cover_label(b: dict, width: int, height: int) -> QLabel:
    label = QLabel()
    label.setFixedSize(width, height)
    label.setPixmap(cover_pixmap(b, width, height))
    label.setObjectName("cover")
    return label


def clear_layout(layout) -> None:
    """Remove and delete every widget in a layout, right away.

    deleteLater() alone leaves the old widget visible (floating over the page)
    until Qt gets around to deleting it, so hide and detach it first.
    """
    while layout.count():
        item = layout.takeAt(0)
        w = item.widget()
        if w is not None:
            w.hide()
            w.setParent(None)
            w.deleteLater()


def show_error(parent, message: str):
    """Pop-up with a warning icon and an OK button."""
    QMessageBox.warning(parent, "Something went wrong", message)


def show_info(parent, message: str):
    """Pop-up with an info icon and an OK button."""
    QMessageBox.information(parent, "Smart Bookstore", message)
