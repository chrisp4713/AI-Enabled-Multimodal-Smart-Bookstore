"""
Project Root: main.py
Starts the Smart Bookstore app.
Run from the project root with: python main.py
"""
import sys
import threading
from pathlib import Path

from PySide6.QtCore import QFileSystemWatcher
from PySide6.QtWidgets import QApplication

from app.main_window import DEV_MODE, MainWindow

STYLE_FILE = Path(__file__).resolve().parent / "app" / "style.qss"  # colors + design for every screen


def load_style(qt_app: QApplication) -> None:
    """Apply style.qss to the whole app."""
    if STYLE_FILE.exists():
        qt_app.setStyleSheet(STYLE_FILE.read_text(encoding="utf-8"))

def warm_up_models() -> None:
    """Load the face and picture-search models in the background (NFR-01, UC-05)."""
    try:
        from ai.biometrics import warm_up as warm_up_faces
        from ai.vision import warm_up as warm_up_pictures
        warm_up_faces()
        warm_up_pictures()
    except Exception as exc:  # never stop the app from starting
        print("model warm-up skipped:", exc)


def main() -> int:
    qt_app = QApplication(sys.argv)
    threading.Thread(target=warm_up_models, daemon=True).start()
    qt_app.setStyle("Fusion")  # same look on Mac and Windows, and it follows the stylesheet closely
    load_style(qt_app)

    # DEV: re-apply style.qss every time it is saved, so design changes show up live.
    if DEV_MODE:
        watcher = QFileSystemWatcher([str(STYLE_FILE)], qt_app)

        def on_style_saved(path):
            load_style(qt_app)
            if str(STYLE_FILE) not in watcher.files():  # some editors replace the file on save
                watcher.addPath(str(STYLE_FILE))        # so watch the new one too

        watcher.fileChanged.connect(on_style_saved)

    window = MainWindow()
    window.show()
    return qt_app.exec()


if __name__ == "__main__":
    sys.exit(main())