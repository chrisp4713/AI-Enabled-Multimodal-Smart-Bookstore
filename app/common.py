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

from PySide6.QtCore import QObject, QThread, Signal
from PySide6.QtWidgets import QLabel, QMessageBox


# ---------------------------------------------------------------------------
# Background work (keeps the window responsive)
# ---------------------------------------------------------------------------
# Qt can only redraw the window while the main ("GUI") thread is free. If we call
# the camera or Ollama directly, the window freezes until they finish. So we run
# those calls on a separate QThread and get the result back through a Signal.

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
            traceback.print_exc()  # also print the full error in the terminal for debugging
            self.failed.emit(exc)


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
    jobs.add((thread, worker))

    def finish():
        thread.quit()   # stop the thread's event loop
        thread.wait()   # wait until it has really stopped
        jobs.discard((thread, worker))  # now it's safe to let Python delete them

    worker.done.connect(on_done)  # .connect(x) = "when this signal fires, call x"
    worker.failed.connect(on_error or (lambda exc: show_error(owner, friendly_error(exc))))
    worker.done.connect(finish)
    worker.failed.connect(finish)
    thread.started.connect(worker.run)  # start working as soon as the thread starts
    thread.start()


def friendly_error(exc: Exception) -> str:
    """Turn common failures into messages a user understands (NFR-10)."""
    name = type(exc).__name__  # e.g. "CameraError"
    text = str(exc)
    if name == "CameraError":  # Christopher's error when the webcam can't be opened
        return f"Camera unavailable: {text}\nCheck that a webcam is connected and not used by another app."
    if name in ("ModuleNotFoundError", "ImportError"):  # e.g. torch or cv2 not installed
        return f"A required package is not installed: {text}"
    if "ollama" in text.lower():
        return "The chat assistant (Ollama) is not running. Start it with `ollama serve` and try again."
    return f"{name}: {text}" if text else name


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
    """Every book in the catalog, normalized, skipping blank entries.

    Reads Jin's raw book list (load_books) rather than get_list(), because
    get_list() currently crashes on a blank book with id "" in book.json.
    """
    loader = optional("catalog.catalog", "load_books")
    if loader is None:  # Jin's file missing: use Sahadat's fallback reader
        from core.purchases import list_books as loader
    books = [normalize_book(b) for b in loader()]
    books = [b for b in books if b["id"] and b["title"] != "Untitled"]  # drop the blank book
    return sorted(books, key=lambda b: b["title"].lower())  # A-Z by title


def search_books(keyword: str = "", category: str = "", author: str = "", year: str = "") -> list[dict]:
    """Keyword search + browse filters.  UC-04, UC-05

    Uses Jin's keyword_search / browse_book when they work; falls back to a simple
    local filter if they crash (e.g. on the blank book), so the screen still works.
    """
    try:
        if keyword:
            from catalog.catalog import keyword_search
            found = keyword_search(keyword)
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


def show_error(parent, message: str):
    """Pop-up with a warning icon and an OK button."""
    QMessageBox.warning(parent, "Something went wrong", message)


def show_info(parent, message: str):
    """Pop-up with an info icon and an OK button."""
    QMessageBox.information(parent, "Smart Bookstore", message)
