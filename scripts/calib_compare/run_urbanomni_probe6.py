#!/usr/bin/env python
"""Run UrbanOmniDetect-2 on the Cawang probe frames and save 8-corner boxes."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import cv2

ROOT = Path(__file__).resolve().parents[2]
URBAN = Path(r"C:\Users\omega\AppData\Local\Temp\opencode\urbanomnidetect")
OUT = ROOT / "out" / "vehicle_anchor_scan" / "autocalib_vehicle"

sys.path.insert(0, str(URBAN))
from ultralytics import YOLO  # noqa: E402

MODEL = URBAN / "checkpoints" / "urbanomnidetect_v2_s_640.pt"


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    model = YOLO(str(MODEL))
    all_rows: dict[str, list[dict]] = {}

    for t in (0, 120, 240, 360, 480, 570):
        path = ROOT / "out/vehicle_anchor_scan/cawang_probe" / f"t{t}.png"
        image = cv2.imread(str(path))
        if image is None:
            raise FileNotFoundError(path)
        result = model.predict(image, imgsz=1280, conf=0.10, iou=0.5,
                               device="cpu", verbose=False)[0]
        rows: list[dict] = []
        for i, box in enumerate(result.boxes):
            cls = int(box.cls)
            if model.names[cls] != "car":
                continue
            x1, y1, x2, y2 = [float(v) for v in box.xyxy[0].tolist()]
            if y2 - y1 < 25:
                continue
            kp = result.keypoints.data[i].cpu().numpy()
            rows.append({
                "idx": i,
                "conf": round(float(box.conf), 4),
                "bbox": [round(x1, 2), round(y1, 2), round(x2, 2), round(y2, 2)],
                "hpx": round(y2 - y1, 2),
                "kp": [
                    [round(float(p[0]), 2), round(float(p[1]), 2), round(float(p[2]), 3)]
                    for p in kp
                ],
            })
        rows.sort(key=lambda z: -z["hpx"])
        all_rows[f"t{t}"] = rows
        print(f"=== t{t}: {len(rows)} cars")
        for row in rows[:5]:
            print(f"  car{row['idx']} conf {row['conf']:.3f} "
                  f"h {row['hpx']:.0f} bbox {row['bbox']}")

    path = OUT / "urbanomni_probe6.json"
    path.write_text(json.dumps(all_rows, indent=2), encoding="utf-8")
    print(f"wrote {path}")


if __name__ == "__main__":
    main()
