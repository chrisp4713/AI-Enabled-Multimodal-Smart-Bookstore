"""
Give an EXISTING account a face so it can log in.             UC-01, UC-02

The registration screen only creates new customer accounts, on purpose:
letting it attach a face to an existing account would let anyone at the
computer claim the store manager's account. The demo accounts in
data/users.json (manager = SU, vip_vera = VC, reader_ray = RC) start with no
face, so run this once from a terminal on the store's computer:

    python scripts/enroll_face.py manager
    python scripts/enroll_face.py vip_vera --camera 1
    python scripts/enroll_face.py manager --replace     # re-take a saved face

It counts down, takes 5 photos with the same checks as registration, and
saves the face in biometrics/<username>.npy (never committed to Git, NFR-07).
"""
from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))  # run from anywhere


def main() -> int:
    parser = argparse.ArgumentParser(description="Enroll a face for an existing account.")
    parser.add_argument("username", help="account in data/users.json, e.g. manager")
    parser.add_argument("--camera", type=int, default=0, help="camera number (default 0)")
    parser.add_argument("--replace", action="store_true", help="replace a face already saved")
    args = parser.parse_args()

    from core.accounts import get_user

    user = get_user(args.username)
    if user is None:
        print(f"No account named '{args.username}' in data/users.json.")
        return 1

    from ai.biometrics import CameraError, capture_frames, enroll, is_enrolled

    if is_enrolled(user.username) and not args.replace:
        print(f"'{user.username}' already has a face saved. Use --replace to take it again.")
        return 1

    print(f"Enrolling a face for {user.username} ({user.role}).")
    print("Look straight at the camera in even light.")
    for n in (3, 2, 1):
        print(f"  Photos in {n}...")
        time.sleep(1)
    try:
        frames = capture_frames(5, camera_index=args.camera)
    except CameraError as exc:
        print(f"Camera problem: {exc}")
        return 1

    result = enroll(user.username, frames)
    print(result.message)
    if result.ok:
        print(f"Done. {user.username} can now log in with face login.")
    return 0 if result.ok else 1


if __name__ == "__main__":
    sys.exit(main())
