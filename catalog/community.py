"""
Book reviews and taboo-word moderation.

    submit_review(username, book_id, rating, comment) -> ReviewResult
    get_reviews(book_id) -> list[dict]
    rating_summary(book_id) -> dict
    add_taboo_word(actor, word) -> list[str]
    remove_taboo_word(actor, word) -> list[str]
    list_taboo_words(actor) -> list[str]

Ratings are stored in data/ratings.csv. 
Taboo words are stored one per line in data/taboo_words.txt. 
"""
from __future__ import annotations

import re
import math
import shutil
from pathlib import Path
from dataclasses import dataclass
from datetime import datetime, timezone

from core import store
from core.accounts import (
    RC, VC, SU, AccountError, Session, has_purchased, get_user, apply_warning
)

RATINGS_FILE = "ratings.csv"
RATING_FIELDS = ["username", "book_id", "rating", "comment", "date"]
TABOO_FILE = "taboo_words.txt"
ORDER_LISTS_FILE = "order_lists.json"
MIN_RATINGS_FOR_LISTS = 3    # BR-06/BR-07: more than 3 ratings
TO_ORDER_ABOVE = 4.0         # BR-06: weighted average above 4.0
NO_ORDER_BELOW = 2.0         # BR-07: weighted average below 2.0


class CommunityError(Exception):
    """A community action was invalid; message is safe to show in the UI."""


@dataclass
class ReviewResult:
    ok: bool
    message: str
    review: dict | None = None
    blocked_words: list[str] | None = None
    warning_action: str | None = None


def _actor_role(actor) -> str:
    """Accept either a Session/User-like object or a role string."""
    if isinstance(actor, str):
        return actor
    return getattr(actor, "role", "")


def _require_su(actor) -> None:
    if _actor_role(actor) != SU:
        raise CommunityError("Only the store manager (SU) can perform this operation.")


def _normalise_word(word: str) -> str:
    word = str(word or "").strip()
    if not word:
        raise CommunityError("Taboo word cannot be empty.")
    if "\n" in word or "\r" in word:
        raise CommunityError("Enter one taboo word or phrase at a time.")
    return word


def _read_taboo_words() -> list[str]:
    text = store.load_text(TABOO_FILE, "")
    # Preserve insertion order while removing duplicates case-insensitively.
    words = []
    seen = set()
    for line in text.splitlines():
        word = line.strip()
        key = word.casefold()
        if word and key not in seen:
            words.append(word)
            seen.add(key)
    return words


def _save_taboo_words(words: list[str]) -> None:
    store.save_text(TABOO_FILE, "".join(word + "\n" for word in words))


def list_taboo_words(actor) -> list[str]:
    """Return the taboo list. Only SU may view/manage this administrative list."""
    _require_su(actor)
    return _read_taboo_words()


def add_taboo_word(actor, word: str) -> list[str]:
    """Add a taboo word/phrase. Duplicate entries are ignored."""
    _require_su(actor)
    word = _normalise_word(word)
    words = _read_taboo_words()
    if word.casefold() not in {w.casefold() for w in words}:
        words.append(word)
        _save_taboo_words(words)
    return words


def remove_taboo_word(actor, word: str) -> list[str]:
    """Remove a taboo word/phrase, case-insensitively."""
    _require_su(actor)
    key = _normalise_word(word).casefold()
    words = [w for w in _read_taboo_words() if w.casefold() != key]
    _save_taboo_words(words)
    return words


def _find_taboo_matches(comment: str) -> list[str]:
    """Find taboo words/phrases as whole words, ignoring letter case."""
    matches = []
    for word in _read_taboo_words():
        pattern = r"(?<!\w)" + re.escape(word) + r"(?!\w)"
        if re.search(pattern, comment, flags=re.IGNORECASE):
            matches.append(word)
    return matches


def _book_exists(book_id) -> bool:
    """Check the project's actual book.json catalog, with books.json fallback."""
    wanted = str(book_id)
    try:
        from catalog.catalog import get_book
        if get_book(wanted) is not None:
            return True
    except (ImportError, FileNotFoundError, KeyError, TypeError, ValueError):
        pass

    books = store.load_json("books.json", default=[]) or []
    if isinstance(books, dict):
        books = list(books.values())
    return any(str(book.get("id")) == wanted for book in books)


def _update_order_lists(book_id) -> None:
    """Update the order-list membership using the book's weighted average."""
    lists = store.load_json(ORDER_LISTS_FILE, default={}) or {}
    to_order = [str(item) for item in lists.get("to_order", [])]
    no_order = [str(item) for item in lists.get("no_order", [])]
    book_key = str(book_id)

    # Remove the book from both lists first so it can move between them.
    to_order = [item for item in to_order if item != book_key]
    no_order = [item for item in no_order if item != book_key]

    # BR-06 / BR-07: only books with more than 3 ratings qualify.
    summary = rating_summary(book_id)
    if summary["review_count"] > MIN_RATINGS_FOR_LISTS:
        if summary["average"] > TO_ORDER_ABOVE:
            to_order.append(book_key)
        elif summary["average"] < NO_ORDER_BELOW:
            no_order.append(book_key)

    # Preserve the order of other books and avoid duplicate IDs.
    lists["to_order"] = list(dict.fromkeys(to_order))
    lists["no_order"] = list(dict.fromkeys(no_order))
    store.save_json(ORDER_LISTS_FILE, lists)


def add_book(actor, data: dict) -> dict:
    """Add a book to data/book.json after SU authorization and validation."""
    _require_su(actor)
    if not isinstance(data, dict):
        raise CommunityError("Invalid book information.")

    title = str(data.get("Title", "")).strip()
    author = str(data.get("Author", "")).strip()
    category = str(data.get("Category", "")).strip()
    year = str(data.get("Pub_year", "")).strip()
    description = str(data.get("Description", "")).strip()

    if not title or not author or not category or not description:
        raise CommunityError("Title, author, category and description are required.")
    if not re.fullmatch(r"\d{4}", year):
        raise CommunityError("Publication year must contain four digits.")
    if int(year) < 1000 or int(year) > datetime.now().year:
        raise CommunityError("Publication year is outside the valid range.")

    try:
        price = float(data.get("price", ""))
    except (TypeError, ValueError):
        raise CommunityError("Price must be a valid number.") from None
    if not math.isfinite(price) or price <= 0:
        raise CommunityError("Price must be greater than zero.")

    books = store.load_json("book.json", default=[])
    if not isinstance(books, list):
        raise CommunityError("The book catalog has an invalid format.")

    for existing in books:
        if str(existing.get("Title", "")).strip().casefold() == title.casefold():
            raise CommunityError("A book with this title already exists.")

    numeric_ids = []
    for existing in books:
        try:
            numeric_ids.append(int(existing.get("id")))
        except (TypeError, ValueError):
            continue
    new_id = max(numeric_ids, default=0) + 1

    # Validate optional files before copying either one.
    cover_source = None
    cover_path = str(data.get("cover_path", "")).strip()
    if cover_path:
        cover_source = Path(cover_path).expanduser()
        if not cover_source.is_file():
            raise CommunityError("Cover image file does not exist.")
        if cover_source.suffix.lower() not in (".jpg", ".jpeg", ".png"):
            raise CommunityError("Cover image must be JPG, JPEG or PNG.")

    text_source = None
    text_path = str(data.get("text_path", "")).strip()
    if text_path:
        text_source = Path(text_path).expanduser()
        if not text_source.is_file():
            raise CommunityError("Full-text file does not exist.")
        if text_source.suffix.lower() != ".txt":
            raise CommunityError("Full-text file must be a .txt file.")

    cover_img = ""
    if cover_source:
        cover_dir = store.data_path("covers")
        cover_dir.mkdir(parents=True, exist_ok=True)
        destination = cover_dir / f"{new_id}{cover_source.suffix.lower()}"
        try:
            shutil.copy2(cover_source, destination)
        except OSError as exc:
            raise CommunityError(f"Could not save cover image: {exc}") from None
        cover_img = f"covers/{destination.name}"

    if text_source:
        text_dir = store.data_path("books")
        text_dir.mkdir(parents=True, exist_ok=True)
        destination = text_dir / f"{new_id}.txt"
        try:
            shutil.copy2(text_source, destination)
        except OSError as exc:
            raise CommunityError(f"Could not save full-text file: {exc}") from None

    new_book = {
        "Title": title,
        "id": new_id,
        "Author": author,
        "Category": category,
        "Pub_year": year,
        "Cover_img": cover_img,
        "Description": description,
        "price": round(price, 2),
    }
    books.append(new_book)
    store.save_json("book.json", books)
    return new_book

def submit_review(username: str, book_id, rating: int, comment: str = "") -> ReviewResult:
    """
    Submit or update one customer's review for a book.

    Any taboo-word match blocks the review. The rejected attempt adds one
    warning, using the existing RC/VC warning and sanction policy.
    """
    user = get_user(username) if username else None
    if user is None:
        raise CommunityError("Please log in before submitting a review.")
    if user.role not in (RC, VC):
        raise CommunityError("Only registered customers can submit reviews.")
    if not user.is_active:
        raise CommunityError("Your account is suspended.")
    if not _book_exists(book_id):
        raise CommunityError("Book not found.")

    try:
        rating = int(rating)
    except (TypeError, ValueError):
        raise CommunityError("Rating must be a whole number from 1 to 5.") from None
    if rating < 1 or rating > 5:
        raise CommunityError("Rating must be from 1 to 5.")

    comment = str(comment or "").strip()
    blocked = _find_taboo_matches(comment)
    if blocked:
        warning = apply_warning(username)
        return ReviewResult(
            ok=False,
            message=(
                "Your comment was blocked because it contains a taboo word. "
                + warning.message
            ),
            blocked_words=blocked,
            warning_action=warning.action,
        )

    rows = store.read_csv(RATINGS_FILE)
    book_key = str(book_id)
    review = {
        "username": username,
        "book_id": book_key,
        "rating": str(rating),
        "comment": comment,
        "date": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }

    # One review per user per book. Resubmitting edits the existing review.
    rows = [
        row for row in rows
        if not (row.get("username") == username and row.get("book_id") == book_key)
    ]
    rows.append(review)
    store.write_csv(RATINGS_FILE, rows, RATING_FIELDS)
    _update_order_lists(book_id)

    return ReviewResult(True, "Your review was submitted.", review=review)


def get_reviews(book_id) -> list[dict]:
    """Return published reviews for a book, newest first."""
    key = str(book_id)
    rows = [r for r in store.read_csv(RATINGS_FILE) if r.get("book_id") == key]
    return sorted(rows, key=lambda r: r.get("date", ""), reverse=True)


def rating_summary(book_id) -> dict:
    """
    Return the weighted average and review counts for one book.

    Purchased reviewers count twice in the average, but each review still
    counts once in the displayed review count.
    """
    reviews = get_reviews(book_id)
    weighted_total = 0
    total_weight = 0
    purchased_count = 0

    for review in reviews:
        try:
            stars = int(review["rating"])
        except (KeyError, TypeError, ValueError):
            continue
        purchased = has_purchased(review["username"], book_id)
        weight = 2 if purchased else 1
        weighted_total += stars * weight
        total_weight += weight
        if purchased:
            purchased_count += 1

    average = weighted_total / total_weight if total_weight else 0.0
    return {
        "book_id": str(book_id),
        "average": round(average, 2),
        "review_count": len(reviews),
        "weighted_review_count": total_weight,
        "purchased_review_count": purchased_count,
        "non_purchased_review_count": len(reviews) - purchased_count,
    }


# Friendly aliases for callers that use shorter names.
submit_rating = submit_review
get_rating_summary = rating_summary
