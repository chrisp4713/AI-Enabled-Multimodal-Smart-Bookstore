
import json
from pathlib import Path
from datetime import datetime, timezone

# Locate database files
DATA = Path(__file__).resolve().parent.parent / "data"
BOOK_FILE = DATA / "book.json"
HISTORY_FILE = DATA / "view_history.json"


# Load all books
def load_books():
    with open(BOOK_FILE, "r", encoding="utf-8") as file:
        return json.load(file)


# Search for a book by id
def get_book(book_id):
    books = load_books()

    for book in books:
        if str(book["id"]) == str(book_id):
            return book

    return None

# Search for a book by title
def get_book_by_title(title):
    books = load_books()

    for book in books:
        if book["Title"].lower() == title.lower():
            return book

    return None


# Sort key for book ids: numbers in numeric order, then any other ids
def _id_key(book):
    book_id = str(book.get("id", "")).strip()
    return (0, int(book_id), "") if book_id.isdigit() else (1, 0, book_id)


# Return all books sorted by ID (entries with no id are skipped)
def list_books():
    books = [book for book in load_books() if str(book.get("id", "")).strip()]
    return sorted(books, key=_id_key)


# Browse books by category, author, or publication date
def browse_book(category=None, author=None, date=None):
    books = load_books()
    results = []

    for book in books:
        match = True

        if category and category.lower() not in book["Category"].lower():
            match = False

        if author and author.lower() not in book["Author"].lower():
            match = False

        if date and not book["Pub_year"].startswith(str(date)):
            match = False

        if match:
            results.append(book)

    return sorted(results, key=_id_key)


# Search keywords in book descriptions
def keyword_search(keyword):
    books = load_books()
    results = []

    for book in books:
        if keyword.lower() in book["Description"].lower():
            results.append(book)

    return sorted(results, key=_id_key)


# Record browsing history
def log_view(book, user_id):
    if book is None or user_id is None:
        return

    # Load existing history
    if HISTORY_FILE.exists():
        with open(HISTORY_FILE, "r", encoding="utf-8") as file:
            history = json.load(file)
    else:
        history = []

    # Create history record
    record = {
        "user_id": user_id,
        "book_id": book["id"],
        "Title": book["Title"],
        "Viewed_at": datetime.now(timezone.utc).isoformat()
    }

    history.append(record)

    # Save updated history
    with open(HISTORY_FILE, "w", encoding="utf-8") as file:
        json.dump(history, file, indent=4, ensure_ascii=False)
