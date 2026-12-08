"""
Camera + face-detection check. Saves what the camera sees so you can look at it.

Run from the project root:
    python scripts/camera_debug.py

It waits 2 seconds (get in front of the camera), captures 5 frames exactly the
way registration does, saves them to debug_frames/, and prints for each frame:
its size, brightness, how many faces were found, and why it was rejected.
"""
import sys
import time
from pathlib import Path

import cv2

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from ai.biometrics import CameraError, capture_frames, check_frame_quality, detect_faces  # noqa: E402

out = ROOT / "debug_frames"
out.mkdir(exist_ok=True)

print("Get in front of the camera - capturing in 2 seconds...")
time.sleep(2)
start = time.time()
try:
    frames = capture_frames(5)
except CameraError as err:
    print("CAMERA PROBLEM:", err)
    sys.exit(1)
print(f"Captured {len(frames)} frames in {time.time() - start:.1f} s\n")

for i, frame in enumerate(frames):
    cv2.imwrite(str(out / f"frame{i}.jpg"), frame)
    faces = detect_faces(frame)
    ok, reason = check_frame_quality(frame)
    height, width = frame.shape[:2]
    print(f"frame {i}: {width}x{height}  brightness {frame.mean():.0f}  "
          f"faces found {len(faces)}  usable={ok}  {reason}")

print(f"\nOpen the pictures in {out} and look at them.") 
