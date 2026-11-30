#!/usr/bin/env python
"""Contact sheets of Cawang vehicles for body-class labelling."""
from __future__ import annotations

import json
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "out" / "vehicle_anchor_scan" / "autocalib_vehicle"
PROBE = ROOT / "out" / "vehicle_anchor_scan" / "cawang_probe"


def main() -> None:
    data = json.loads((OUT / "urbanomni_probe6.json").read_text(encoding="utf-8"))
    dest = OUT / "classify"
    dest.mkdir(parents=True, exist_ok=True)
    for frame, cars in data.items():
        image = cv2.imread(str(PROBE / f"{frame}.png"))
        if image is None:
            continue
        selected = []
        for car in cars:
            x1, y1, x2, y2 = car["bbox"]
            if car["conf"] < 0.4 or car["hpx"] < 40:
                continue
            if x1 < 8 or x2 > 1272 or y1 < 8 or y2 > 712:
                continue
            selected.append(car)
        selected.sort(key=lambda c: -c["hpx"])
        selected = selected[:4]
        tiles = []
        for car in selected:
            x1, y1, x2, y2 = [int(round(v)) for v in car["bbox"]]
            pad = 22
            cx1, cy1 = max(0, x1 - pad), max(0, y1 - pad)
            cx2, cy2 = min(image.shape[1], x2 + pad), min(image.shape[0], y2 + pad)
            crop = image[cy1:cy2, cx1:cx2]
            crop = cv2.resize(crop, None, fx=4, fy=4, interpolation=cv2.INTER_CUBIC)
            canvas = np.full((crop.shape[0] + 46, crop.shape[1], 3), 255, np.uint8)
            canvas[46:] = crop
            label = f"{frame} car{car['idx']} hpx {car['hpx']:.0f}"
            cv2.putText(canvas, label, (5, 20), cv2.FONT_HERSHEY_SIMPLEX, 0.6,
                        (0, 0, 0), 2, cv2.LINE_AA)
            cv2.putText(canvas, f"conf {car['conf']:.2f}", (5, 40),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.45, (60, 60, 60), 1,
                        cv2.LINE_AA)
            tiles.append(canvas)
        if not tiles:
            continue
        height = max(t.shape[0] for t in tiles)
        width = sum(t.shape[1] for t in tiles) + 18 * (len(tiles) - 1)
        sheet = np.full((height, width, 3), 255, np.uint8)
        x = 0
        for tile in tiles:
            sheet[:tile.shape[0], x:x + tile.shape[1]] = tile
            x += tile.shape[1] + 18
        path = dest / f"{frame}_sheet.jpg"
        cv2.imwrite(str(path), sheet, [cv2.IMWRITE_JPEG_QUALITY, 95])
        print(path, [f"car{c['idx']}" for c in selected])


if __name__ == "__main__":
    main()
