"""Tests for: BR-08 taboo masking, visitor/SU ratings (UC-08), add_book cover
indexing (UC-10), camera warm-up and black-frame handling (UC-01/02), the
missing-face-detector message, and scripts/enroll_face.py. Run: pytest tests/"""
import json
import shutil
import sys
import time
import types
from pathlib import Path

import numpy as np
import pytest

from core import accounts as acc
from core import store

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture(autouse=True)
def tmp_store(tmp_path):
    real_dir = store.DATA_DIR
    shutil.copy(ROOT / "data" / "book.json", tmp_path / "book.json")
    store.set_data_dir(tmp_path)
    (tmp_path / "taboo_words.txt").write_text("darn\nheck\nblast\nfoo\n")
    acc.seed_demo_users(overwrite=True)
    yield tmp_path
    store.set_data_dir(real_dir)


# --- BR-08: mask taboo words, block only more than 3 -------------------------
def test_two_taboo_words_are_masked_and_saved():
    from catalog import community as com
    r = com.submit_review("reader_ray", "1342", 4, "Darn good, heck yes")
    assert r.ok and "2 word(s) were hidden" in r.message
    assert com.get_reviews("1342")[0]["comment"] == "**** good, **** yes"
    assert acc.get_user("reader_ray").warnings == 0


def test_more_than_three_taboo_words_block_and_warn():
    from catalog import community as com
    r = com.submit_review("reader_ray", "1342", 1, "darn heck blast foo")
    assert not r.ok and r.warning_action == "warned"
    assert com.get_reviews("1342") == []
    assert acc.get_user("reader_ray").warnings == 1


def test_exactly_three_taboo_words_are_allowed():
    from catalog import community as com
    assert com.submit_review("reader_ray", "1342", 3, "darn heck blast").ok


# --- UC-08 actors: VS, RC, VC, SU --------------------------------------------
def test_visitor_can_rate_anonymously_and_is_never_merged():
    from catalog import community as com
    assert com.submit_review(None, "1342", 5, "Great").ok
    assert com.submit_review("visitor", "1342", 4, "").ok
    reviews = com.get_reviews("1342")
    assert len(reviews) == 2 and all(r["username"] == "" for r in reviews)


def test_visitor_blocked_comment_gives_no_warning():
    from catalog import community as com
    r = com.submit_review(None, "1342", 1, "darn heck blast foo")
    assert not r.ok and r.warning_action is None and com.get_reviews("1342") == []


def test_manager_can_rate():
    from catalog import community as com
    assert com.submit_review("manager", "1342", 5, "Staff pick").ok


def test_unknown_or_suspended_account_cannot_rate():
    from catalog import community as com
    with pytest.raises(com.CommunityError):
        com.submit_review("ghost", "1342", 5, "")
    acc.suspend("reader_ray", "test")
    with pytest.raises(com.CommunityError):
        com.submit_review("reader_ray", "1342", 5, "")


def test_logged_in_user_still_has_one_review_per_book():
    from catalog import community as com
    com.submit_review("reader_ray", "1342", 2, "first")
    com.submit_review("reader_ray", "1342", 5, "second")
    reviews = com.get_reviews("1342")
    assert len(reviews) == 1 and reviews[0]["comment"] == "second"


# --- UC-10: add_book indexes the cover for picture search --------------------
def _new_book(tmp_path):
    cover = tmp_path / "walden.jpg"
    shutil.copy(ROOT / "data" / "covers" / "84.jpg", cover)
    text = tmp_path / "walden.txt"
    text.write_text("Walden " * 50)
    return {"Title": "Walden", "Author": "Thoreau", "Category": "Essays", "Pub_year": "1854",
            "Description": "Simple living.", "price": "9.99",
            "cover_path": str(cover), "text_path": str(text)}


def test_add_book_indexes_its_cover(tmp_store, monkeypatch):
    from catalog import community as com
    calls = []
    monkeypatch.setitem(sys.modules, "ai.vision",
                        types.SimpleNamespace(index_images=lambda covers: calls.append(covers)))
    book = com.add_book(acc.Session("manager", acc.SU), _new_book(tmp_store))
    assert calls == [{str(book["id"]): str(tmp_store / book["Cover_img"])}]
    assert Path(next(iter(calls[0].values()))).is_file()


def test_add_book_still_saves_if_indexing_fails(tmp_store, monkeypatch):
    from catalog import community as com

    def broken(_covers):
        raise RuntimeError("CLIP not installed")

    monkeypatch.setitem(sys.modules, "ai.vision", types.SimpleNamespace(index_images=broken))
    book = com.add_book(acc.Session("manager", acc.SU), _new_book(tmp_store))
    saved = json.loads((tmp_store / "book.json").read_text())
    assert any(b["id"] == book["id"] for b in saved)


# --- UC-01/02: camera warm-up and black frames (Christopher's capture_frames) ---
class FakeCamera:
    """Black until `ready_after` seconds have passed, then a normal gray picture."""

    def __init__(self, ready_after=0.0, opened=True):
        self.start, self.ready_after, self.opened = time.monotonic(), ready_after, opened

    def isOpened(self):
        return self.opened

    def read(self):
        dark = time.monotonic() - self.start < self.ready_after
        return True, np.full((480, 640, 3), 5 if dark else 120, np.uint8)

    def release(self):
        pass


@pytest.fixture
def bio():
    from ai import biometrics
    return biometrics


FAST = dict(delay=0, warmup_seconds=0.02, max_dark_wait=0.4)


def test_slow_camera_waits_until_picture_is_not_black(bio, monkeypatch):
    monkeypatch.setattr(bio, "_open_camera", lambda _i: FakeCamera(ready_after=0.15))
    frames = bio.capture_frames(5, **FAST)
    assert len(frames) == 5 and all(f.mean() > bio.MIN_CAMERA_BRIGHTNESS for f in frames)


def test_black_camera_gives_clear_message(bio, monkeypatch):
    monkeypatch.setattr(bio, "_open_camera", lambda _i: FakeCamera(ready_after=99))
    with pytest.raises(bio.CameraError, match="black image"):
        bio.capture_frames(5, **FAST)


def test_missing_camera(bio, monkeypatch):
    monkeypatch.setattr(bio, "_open_camera", lambda _i: None)
    with pytest.raises(bio.CameraError, match="not available"):
        bio.capture_frames(5, **FAST)


def test_windows_tries_directshow_then_falls_back(bio, monkeypatch):
    tried = []

    def fake_capture(index, backend):
        tried.append(backend)
        return FakeCamera(opened=backend != bio.cv2.CAP_DSHOW)  # DirectShow fails

    monkeypatch.setattr(bio.cv2, "VideoCapture", fake_capture)
    monkeypatch.setattr(bio.sys, "platform", "win32")
    assert bio._open_camera(0).isOpened()
    assert tried == [bio.cv2.CAP_DSHOW, bio.cv2.CAP_ANY]


def test_no_face_detector_shows_setup_message(bio, monkeypatch):
    monkeypatch.setattr(bio, "_haar", None)
    monkeypatch.setattr(bio, "_haar_checked", False)
    monkeypatch.setattr(bio, "_load_yolo", lambda: None)
    monkeypatch.setattr(bio.cv2, "CascadeClassifier",
                        lambda _p: types.SimpleNamespace(empty=lambda: True))
    with pytest.raises(RuntimeError, match="No face detector") as err:
        bio.detect_faces(np.full((480, 640, 3), 120, np.uint8))
    from app.common import friendly_error
    assert friendly_error(err.value).startswith("No face detector available")


# --- scripts/enroll_face.py ---------------------------------------------------
def test_enroll_face_script(bio, monkeypatch, capsys):
    sys.path.insert(0, str(ROOT / "scripts"))
    import enroll_face
    monkeypatch.setattr(enroll_face.time, "sleep", lambda _s: None)
    saved = {}
    monkeypatch.setattr(bio, "capture_frames", lambda n, camera_index=0: ["frame"] * n)
    monkeypatch.setattr(bio, "is_enrolled", lambda u: u in saved)
    monkeypatch.setattr(bio, "enroll", lambda u, f: (saved.setdefault(u, f),
                        bio.EnrollResult(True, "Face registered successfully", len(f)))[1])

    monkeypatch.setattr(sys, "argv", ["enroll_face.py", "manager"])
    assert enroll_face.main() == 0 and saved["manager"] == ["frame"] * 5
    monkeypatch.setattr(sys, "argv", ["enroll_face.py", "manager"])
    assert enroll_face.main() == 1 and "already has a face" in capsys.readouterr().out
    monkeypatch.setattr(sys, "argv", ["enroll_face.py", "nobody"])
    assert enroll_face.main() == 1
