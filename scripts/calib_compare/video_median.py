#!/usr/bin/env python
"""Build a temporal-median background from a video segment.

Median filtering removes moving vehicles while keeping static road markings.
Use 20-50 frames sampled over 20-60 s.  The camera must be static; check it
first with two frames several minutes apart.

Example:
  py scripts/calib_compare/video_median.py videos/pluit_km24_800_2026-08-10.mp4 \
     --start 300 --duration 30 --n 30 --out out/pluit_med_300.png
"""
from __future__ import annotations

import argparse
from pathlib import Path

import cv2
import numpy as np


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("video")
    ap.add_argument("--start", type=float, default=30.0,
                    help="start time in seconds")
    ap.add_argument("--duration", type=float, default=30.0,
                    help="segment length in seconds")
    ap.add_argument("--n", type=int, default=30,
                    help="number of frames to sample")
    ap.add_argument("--out", required=True, help="output PNG")
    args = ap.parse_args()

    cap = cv2.VideoCapture(args.video)
    if not cap.isOpened():
        raise SystemExit(f"cannot open {args.video}")
    fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
    cap.set(cv2.CAP_PROP_POS_MSEC, args.start * 1000.0)
    step = max(1, int(round(fps * args.duration / max(args.n, 1))))

    frames = []
    i = 0
    while len(frames) < args.n:
        ok, img = cap.read()
        if not ok:
            break
        if i % step == 0:
            frames.append(img)
        i += 1
    cap.release()
    if not frames:
        raise SystemExit("no frames read")

    med = np.median(np.stack(frames, axis=0), axis=0).astype(np.uint8)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(out), med)
    print(f"{len(frames)} frames -> {out} {med.shape[1]}x{med.shape[0]}")


if __name__ == "__main__":
    main()
