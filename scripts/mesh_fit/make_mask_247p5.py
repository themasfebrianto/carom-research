#!/usr/bin/env python
"""Make the container-only mask for the Cawang t=247.5 frame.

The small container is poorly segmented by the old GrabCut/color pipeline.
This script isolates the red container in a tight crop, takes the largest red
component, fills it, and trims the truck bumper below the container floor.
The result is used by ``run_multiframe_edge.py`` as the edge-only frame; the
mask itself is not used in the edge term, only the image/crop.

Run:
  python scripts/mesh_fit/make_mask_247p5.py
"""

from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np

BASE = Path("out/timepass")
IMAGE = BASE / "c20b_247.5.jpg"
CROP = (395, 410, 540, 550)  # x1,y1,x2,y2
TRIM_ROW = 512               # container floor; below is bumper/chassis
OUT = BASE / "c20b_247.5_red_trim.npy"


def main() -> None:
    image = cv2.imread(str(IMAGE))
    if image is None:
        raise FileNotFoundError(IMAGE)
    x1, y1, x2, y2 = CROP
    roi = image[y1:y2, x1:x2]
    hsv = cv2.cvtColor(roi, cv2.COLOR_BGR2HSV)
    h, s, v = hsv[:, :, 0], hsv[:, :, 1], hsv[:, :, 2]
    lo = ((h < 12) | (h > 168)) & (s > 70) & (v > 30)
    hi = (h < 12) & (s > 40) & (v > 15)
    m = (lo | hi).astype(np.uint8) * 255
    m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8))
    m = cv2.morphologyEx(m, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))

    n, labels, stats, _ = cv2.connectedComponentsWithStats(m, 8)
    if n > 1:
        idx = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))
        m = (labels == idx).astype(np.uint8) * 255

    cnts, _ = cv2.findContours(m, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    fill = np.zeros_like(m)
    if cnts:
        c = max(cnts, key=cv2.contourArea)
        cv2.drawContours(fill, [c], -1, 255, -1)

    full = np.zeros(image.shape[:2], np.uint8)
    full[y1:y2, x1:x2] = fill
    full[TRIM_ROW:, :] = 0

    n, labels, stats, _ = cv2.connectedComponentsWithStats(
        (full > 0).astype(np.uint8), 8)
    if n > 1:
        idx = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))
        full = ((labels == idx) * 255).astype(np.uint8)

    mask = full.astype(bool)
    np.save(OUT, mask)
    ys, xs = np.where(mask)
    print(f"mask px={int(mask.sum())} bbox="
          f"({xs.min()},{ys.min()})-({xs.max()},{ys.max()})")
    print(f"wrote {OUT}")

    out = image.copy()
    cnts, _ = cv2.findContours(full, cv2.RETR_EXTERNAL,
                               cv2.CHAIN_APPROX_NONE)
    if cnts:
        cv2.polylines(out, [max(cnts, key=cv2.contourArea)], True,
                      (0, 255, 255), 2)
    cv2.imwrite(str(BASE / "c20b_247.5_red_trim_preview.jpg"),
                out[y1:y2, x1:x2])


if __name__ == "__main__":
    main()
