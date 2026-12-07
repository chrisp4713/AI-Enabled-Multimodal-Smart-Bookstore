"""Start-up: warm up teammates' AI models in the background.   NFR-01, NFR-03, UC-05

Christopher's modules say to call warm_up() once at app start, so the first
face login / picture search is fast. Importing Jessica's llm.chat loads the
embedding model for the same reason. MainWindow runs prepare() on a
background thread, so the window is usable right away.

Covers: the UI shows a cover image only if one already exists in the data
(data/covers/<id>.jpg/.png, or a local "Cover_img" path saved by add_book).
Otherwise common.cover_pixmap() draws a simple placeholder. The frontend never
downloads or creates cover images itself.
"""
from __future__ import annotations

from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"
COVERS_DIR = DATA_DIR / "covers"
IMAGE_TYPES = (".jpg", ".jpeg", ".png")


def cover_file(book: dict) -> Path | None:
    """The cover image on disk for this (normalized) book, or None."""
    for ext in IMAGE_TYPES:
        path = COVERS_DIR / f"{book['id']}{ext}"
        if path.is_file():
            return path
    cover = str(book.get("cover", ""))
    if cover and not cover.startswith("http"):  # add_book stores "covers/<id>.jpg"
        path = DATA_DIR / cover
        if path.is_file():
            return path
    return None


def prepare() -> list[str]:
    """Load the AI models now instead of on first use. One status line per model."""
    notes = []
    for label, module, fn in (("Face login", "ai.biometrics", "warm_up"),
                              ("Picture search", "ai.vision", "warm_up"),
                              ("Chat", "llm.chat", None)):
        try:
            mod = __import__(module, fromlist=["_"])
            if fn:
                getattr(mod, fn)()
            notes.append(f"{label}: ready")
        except Exception as exc:
            notes.append(f"{label}: unavailable ({type(exc).__name__}: {exc})")
    return notes


if __name__ == "__main__":
    for line in prepare():
        print(line)
