"""
Find out WHY registration says "too dark" (or "no face found").

Run from the project root, sitting in front of the camera as you would for
registration:
    python scripts/camera_debug.py

It opens the camera and watches it for 6 seconds. Twice a second it prints:
  * how bright the whole picture is (0 = black, 255 = white),
  * how many faces were found,
  * how bright and sharp the FACE is, next to the minimum the app requires.
It also saves pictures with a green box around each face it found, so you can
see whether the "face" is really you. Open the pictures in debug_frames/.
"""
import sys
import time
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from ai import biometrics as bio  # noqa: E402

OUT = ROOT / "debug_frames"
OUT.mkdir(exist_ok=True)
for old in OUT.glob("*.jpg"):
    old.unlink()

WATCH_SECONDS = 6.0
REPORT_EVERY = 0.5
SAVE_AT = (0.5, 2.0, 4.0, 5.5)      # seconds after the camera opened

print("Loading the face detector (the first time takes a few seconds)...")
bio.detect_faces(np.zeros((480, 640, 3), np.uint8))   # load it BEFORE timing the camera

print("Opening camera...")
opened_at = time.monotonic()
cap = bio._open_camera(0)
if cap is None:
    print("CAMERA PROBLEM: camera 0 could not be opened.")
    sys.exit(1)
print(f"Camera opened after {time.monotonic() - opened_at:.1f} s. Look at it now.\n")

start = time.monotonic()
next_report = 0.0
saved = set()
try:
    while True:
        elapsed = time.monotonic() - start
        if elapsed > WATCH_SECONDS:
            break
        ok, frame = cap.read()
        if not ok or frame is None:
            continue
        if elapsed < next_report:
            continue
        next_report += REPORT_EVERY

        faces = bio.detect_faces(frame)
        line = f"t={elapsed:3.1f}s  picture brightness {frame.mean():5.1f}  faces found {len(faces)}"
        shown = frame.copy()
        if faces:
            x1, y1, x2, y2, _ = faces[0]
            face = cv2.resize(bio._crop_face(frame, faces[0]), (bio.FACE_SIZE, bio.FACE_SIZE))
            gray = cv2.cvtColor(face, cv2.COLOR_BGR2GRAY)
            brightness = float(gray.mean())
            sharpness = float(cv2.Laplacian(gray, cv2.CV_64F).var())
            line += (f"  | face brightness {brightness:5.1f} (needs {bio.MIN_BRIGHTNESS}-{bio.MAX_BRIGHTNESS})"
                     f"  sharpness {sharpness:6.1f} (needs {bio.MIN_SHARPNESS:.0f}+)  width {x2 - x1}px")
            for (a, b, c, d, _) in faces:
                cv2.rectangle(shown, (a, b), (c, d), (0, 255, 0), 2)
        print(line)

        for mark in SAVE_AT:
            if mark not in saved and elapsed >= mark - 0.25:
                saved.add(mark)
                cv2.imwrite(str(OUT / f"t{mark:.1f}s.jpg"), shown)
finally:
    cap.release()

print(f"\nPictures saved in {OUT}  (green box = what the app thinks is a face).")