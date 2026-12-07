"""
Download book covers so picture search has real image files to index.

For every book in data/book.json this saves  data/covers/<id>.jpg  and sets
the book's "Cover_img" to "covers/<id>.jpg" (the same format add_book uses).

Run from the project root:
    python scripts/fetch_covers.py            # skips covers you already have
    python scripts/fetch_covers.py --force    # download everything again

Then build the picture-search index:
    python -m ai.vision index data/covers
"""
from __future__ import annotations

import io
import json
import sys
import time
import urllib.request
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
BOOK_FILE = ROOT / "data" / "book.json"
COVER_DIR = ROOT / "data" / "covers"

# Project Gutenberg cover locations, tried in order until one gives a real image.
CANDIDATE_URLS = [
    "https://www.gutenberg.org/cache/epub/{id}/pg{id}.cover.medium.jpg",
    "https://www.gutenberg.org/cache/epub/{id}/images/cover.jpg",
    "https://www.gutenberg.org/cache/epub/{id}/pg{id}.cover.small.jpg",
]
HEADERS = {"User-Agent": "Mozilla/5.0 (Smart Bookstore class project)"}
MIN_SIDE = 100          # anything smaller is probably an icon, not a cover
PAUSE_SECONDS = 1.0     # be polite to the server


def fetch(url: str) -> bytes:
    request = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(request, timeout=20) as response:
        return response.read()


def decode_cover(data: bytes) -> Image.Image:
    """Bytes -> RGB image, or raise ValueError if it isn't a usable picture."""
    try:
        image = Image.open(io.BytesIO(data))
        image.load()
    except Exception as exc:                      # HTML error pages land here
        raise ValueError(f"not an image ({type(exc).__name__})") from None
    if min(image.size) < MIN_SIDE:
        raise ValueError(f"image too small ({image.size[0]}x{image.size[1]})")
    return image.convert("RGB")


def download_cover(book_id: str) -> tuple[Image.Image | None, str]:
    """Try each candidate URL. Returns (image, url_used) or (None, last_error)."""
    last_error = "no URL worked"
    for template in CANDIDATE_URLS:
        url = template.format(id=book_id)
        try:
            return decode_cover(fetch(url)), url
        except Exception as exc:
            last_error = f"{url} -> {exc}"
    return None, last_error


def existing_cover(book_id: str) -> Path | None:
    """A cover you already have (or saved by hand) as .jpg, .jpeg or .png."""
    for suffix in (".jpg", ".jpeg", ".png"):
        path = COVER_DIR / f"{book_id}{suffix}"
        if path.exists():
            return path
    return None


def main(force: bool = False) -> int:
    books = json.loads(BOOK_FILE.read_text(encoding="utf-8"))
    COVER_DIR.mkdir(parents=True, exist_ok=True)

    saved, kept, failed = [], [], []
    for book in books:
        book_id = str(book.get("id", "")).strip()
        title = str(book.get("Title", "")).strip() or "(no title)"
        if not book_id:
            failed.append((title, "book has no id"))
            continue

        path = existing_cover(book_id)
        if path is not None and not force:
            kept.append(book_id)
        else:
            image, info = download_cover(book_id)
            if image is None:
                failed.append((f"{book_id} {title}", info))
                continue
            path = COVER_DIR / f"{book_id}.jpg"
            image.save(path, "JPEG", quality=90)
            saved.append(book_id)
            print(f"saved   {book_id:>6}  {title[:40]}  <- {info}")
            time.sleep(PAUSE_SECONDS)

        book["Cover_img"] = f"covers/{path.name}"   # same format as add_book

    BOOK_FILE.write_text(json.dumps(books, indent=4, ensure_ascii=False) + "\n",
                         encoding="utf-8")

    print(f"\n{len(saved)} downloaded, {len(kept)} already there, {len(failed)} failed")
    for name, reason in failed:
        print(f"  FAILED {name}: {reason}")
    if failed:
        print("\nFor failed books: save a cover image yourself as data/covers/<id>.jpg "
              "(or .png), then run this script again - it keeps the ones you have.")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(force="--force" in sys.argv))