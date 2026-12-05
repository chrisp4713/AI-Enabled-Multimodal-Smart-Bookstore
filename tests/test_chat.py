"""Tests for llm/ (UC-09 chatbot and UC-14 Ask the Book). Run: pytest tests/

Covers 12 scenarios:
  1. Finance question denied for non-SU roles (VS, RC, VC)
  2. Finance question allowed for SU role
  3. Store question routes to RAG and returns [RAG] label
  4. General question routes to LLM and returns [LLM] label
  5. Role style applied to prompt (VC perks & unknown role fallback to VS)
  6. Ollama error in answer() returns plain message without [RAG]/[LLM] label
  7. ask_book blocks users who do not own the book
  8. ask_book handles missing book text file gracefully
  9. ask_book auto-resolves data/books/<book_id>.txt when book_path is None
 10. ask_book enforces no-spoiler rule when allow_spoilers=False
 11. ask_book allows spoilers when allow_spoilers=True
 12. ask_book gives concise replies (200 tokens) to RC and detailed replies (450 tokens) to VC
"""
import pytest

from core import store
from core import accounts as acc
from core import purchases as pur
import llm.chat as chat

BOOKS = [
    {"id": "1342", "title": "Pride and Prejudice", "author": "Jane Austen", "category": "literature", "price": 15.0},
    {"id": "999999", "title": "Missing Text Book", "author": "Unknown", "category": "fiction", "price": 10.0},
]


@pytest.fixture(autouse=True)
def tmp_store(tmp_path, monkeypatch):
    store.set_data_dir(tmp_path)
    store.save_json("books.json", BOOKS)
    store.save_json("order_lists.json", {"to_order": [], "no_order": []})
    acc.seed_demo_users(overwrite=True)
    monkeypatch.setattr(
        pur,
        "get_book",
        lambda bid: next((b for b in BOOKS if str(b["id"]) == str(bid)), None),
    )
    yield


# --- Scenario 1: Finance denied for non-SU ----------------------------------
def test_01_finance_denied_for_non_su():
    for role in ("VS", "RC", "VC"):
        reply = chat.answer("What was our total revenue this month?", role)
        assert "only available to SU" in reply


# --- Scenario 2: Finance allowed for SU -------------------------------------
def test_02_finance_allowed_for_su():
    acc.deposit("reader_ray", 50)
    pur.buy_book("reader_ray", "1342")
    reply = chat.answer("What was our total revenue this month?", "SU")
    assert "Pride and Prejudice" in reply or "15.0" in reply


# --- Scenario 3: Store question uses [RAG] ----------------------------------
def test_03_store_question_uses_rag(monkeypatch):
    monkeypatch.setattr(chat, "ask_ollama", lambda prompt, num_predict=250: "Mocked store answer.")
    reply = chat.answer("What are the store's opening hours?", "VS")
    assert reply.startswith("[RAG]")


# --- Scenario 4: General question uses [LLM] --------------------------------
def test_04_general_question_uses_llm(monkeypatch):
    monkeypatch.setattr(chat, "ask_ollama", lambda prompt, num_predict=250: "Mocked general answer.")
    reply = chat.answer("What is the boiling point of water in Celsius?", "RC")
    assert reply.startswith("[LLM]")


# --- Scenario 5: Role style & unknown role fallback -------------------------
def test_05_role_style_and_unknown_role_fallback(monkeypatch):
    prompts = []

    def fake_ollama(prompt, num_predict=250):
        prompts.append(prompt)
        return "Mocked reply."

    monkeypatch.setattr(chat, "ask_ollama", fake_ollama)

    chat.answer("What is the boiling point of water?", "VC")
    chat.answer("What is the boiling point of water?", "INVALID_ROLE")

    assert "VC member perks" in prompts[0]
    assert "friendly and simple" in prompts[1]


# --- Scenario 6: Ollama error returns plain message (no label) --------------
def test_06_ollama_error_has_no_label(monkeypatch):
    def fail_ollama(prompt, num_predict=250):
        raise chat.OllamaError("Can't reach Ollama. Please start it (run `ollama serve`) and try again.")

    monkeypatch.setattr(chat, "ask_ollama", fail_ollama)
    reply = chat.answer("What is the boiling point of water?", "RC")
    assert not reply.startswith("[RAG]")
    assert not reply.startswith("[LLM]")
    assert "Can't reach Ollama" in reply


# --- Scenario 7: ask_book blocks unowned book -------------------------------
def test_07_ask_book_blocks_unowned_book():
    reply = chat.ask_book("reader_ray", "RC", "1342", "data/books/1342.txt", "Who is Mr. Darcy?")
    assert "only ask questions about books you own" in reply


# --- Scenario 8: ask_book handles missing text file -------------------------
def test_08_ask_book_missing_text_file():
    acc.deposit("reader_ray", 50)
    pur.buy_book("reader_ray", "999999")
    reply = chat.ask_book("reader_ray", "RC", "999999", None, "What is this book about?")
    assert "isn't available yet" in reply


# --- Scenario 9: ask_book auto-resolves data/books/<book_id>.txt ------------
def test_09_ask_book_auto_resolves_book_path(monkeypatch):
    acc.deposit("reader_ray", 50)
    pur.buy_book("reader_ray", "1342")
    monkeypatch.setattr(chat, "ask_ollama", lambda prompt, num_predict=250: "Chapter 3: Darcy seems proud.")

    reply = chat.ask_book("reader_ray", "RC", "1342", None, "Why does Elizabeth dislike Mr. Darcy?")
    assert "Chapter 3" in reply


# --- Scenario 10: ask_book enforces no-spoiler rule -------------------------
def test_10_ask_book_spoilers_off(monkeypatch):
    acc.deposit("reader_ray", 50)
    pur.buy_book("reader_ray", "1342")
    captured = {}

    def fake_ollama(prompt, num_predict=250):
        captured["prompt"] = prompt
        return "No spoilers here."

    monkeypatch.setattr(chat, "ask_ollama", fake_ollama)
    chat.ask_book("reader_ray", "RC", "1342", None, "How does it end?", allow_spoilers=False)
    assert "Do NOT reveal major plot twists" in captured["prompt"]


# --- Scenario 11: ask_book allows spoilers when enabled ---------------------
def test_11_ask_book_spoilers_on(monkeypatch):
    acc.deposit("reader_ray", 50)
    pur.buy_book("reader_ray", "1342")
    captured = {}

    def fake_ollama(prompt, num_predict=250):
        captured["prompt"] = prompt
        return "Full ending details."

    monkeypatch.setattr(chat, "ask_ollama", fake_ollama)
    chat.ask_book("reader_ray", "RC", "1342", None, "How does it end?", allow_spoilers=True)
    assert "Spoilers are allowed" in captured["prompt"]


# --- Scenario 12: ask_book length limit (RC vs VC) --------------------------
def test_12_ask_book_rc_concise_vs_vc_detailed(monkeypatch):
    acc.deposit("reader_ray", 50)
    pur.buy_book("reader_ray", "1342")
    calls = []

    def fake_ollama(prompt, num_predict=250):
        calls.append((prompt, num_predict))
        return "Mocked book reply."

    monkeypatch.setattr(chat, "ask_ollama", fake_ollama)

    chat.ask_book("reader_ray", "RC", "1342", None, "Who is Mr. Darcy?")
    chat.ask_book("reader_ray", "VC", "1342", None, "Who is Mr. Darcy?")

    assert calls[0][1] == 200 and "concise" in calls[0][0]
    assert calls[1][1] == 450 and "thorough, detailed" in calls[1][0]
