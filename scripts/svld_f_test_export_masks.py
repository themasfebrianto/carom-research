#!/usr/bin/env python
"""Export YOLO-seg masks for the SVLD f-validation candidates.

Run with the ultralytics environment (no scipy needed):
  & "D:\Kerjaan\LearnPinhole\backend\.venv\Scripts\python.exe" ^
    scripts\svld_f_test_export_masks.py --limit 5
"""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

import cv2
import numpy as np
from ultralytics import YOLO

CSV = Path("reports/svld-vehicle-ruler-2026-11-27/candidates.csv")
WEIGHTS = Path("out/keypoint/yolo11n-seg.pt")
OUT = Path("out/svld_f_test")


def iou_box(a, b):
    ax1, ay1, ax2, ay2 = a
    bx1, by1, bx2, by2 = b
    ix1, iy1 = max(ax1, bx1), max(ay1, by1)
    ix2, iy2 = min(ax2, bx2), min(ay2, by2)
    iw, ih = max(0.0, ix2 - ix1), max(0.0, iy2 - iy1)
    inter = iw * ih
    if inter <= 0:
        return 0.0
    aa = max(0.0, ax2 - ax1) * max(0.0, ay2 - ay1)
    bb = max(0.0, bx2 - bx1) * max(0.0, by2 - by1)
    return inter / (aa + bb - inter)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--imgsz", type=int, default=1280)
    ap.add_argument("--csv", default=str(CSV))
    ap.add_argument("--out", default=str(OUT))
    args = ap.parse_args()
    out = Path(args.out)
    (out / "masks").mkdir(parents=True, exist_ok=True)

    rows = list(csv.DictReader(Path(args.csv).open(encoding="utf-8")))
    if args.limit:
        rows = rows[:args.limit]
    model = YOLO(str(WEIGHTS))
    meta = []
    for i, row in enumerate(rows, 1):
        img_path = Path(row["image"])
        img = cv2.imread(str(img_path))
        if img is None:
            print(f"[skip] {row['id']} image missing")
            continue
        h, w = img.shape[:2]
        gt = [float(row["bbox_x"]), float(row["bbox_y"]),
              float(row["bbox_x"]) + float(row["bbox_w"]),
              float(row["bbox_y"]) + float(row["bbox_h"])]
        res = model.predict(img, imgsz=args.imgsz, conf=0.15,
                            verbose=False, retina_masks=True)[0]
        best = None
        if res.masks is not None and len(res.boxes):
            for k, box in enumerate(res.boxes):
                xyxy = box.xyxy[0].cpu().numpy().tolist()
                score = float(box.conf[0])
                iou = iou_box(xyxy, gt)
                if best is None or iou > best[0]:
                    best = (iou, score, k)
        if best is None or best[0] < 0.05:
            print(f"[skip] {row['id']} no match")
            continue
        iou, score, k = best
        mask = res.masks.data[k].cpu().numpy()
        mask = cv2.resize(mask, (w, h), interpolation=cv2.INTER_NEAREST) > 0.5
        # keep largest component
        n, labels, stats, _ = cv2.connectedComponentsWithStats(
            mask.astype(np.uint8), 8)
        if n > 1:
            idx = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))
            mask = labels == idx
        np.save(out / "masks" / f"{row['id']}.npy", mask)
        meta.append({
            "id": row["id"], "class": row["class"],
            "image": row["image"], "annotation": row["annotation"],
            "calib": row["calib"],
            "bbox_gt": gt, "bbox_iou": round(iou, 4),
            "det_score": round(score, 4),
            "mask_px": int(mask.sum()),
        })
        print(f"[ok] {row['id']} iou={iou:.3f} score={score:.3f} "
              f"mask={int(mask.sum())}")
    (out / "masks_meta.json").write_text(json.dumps(meta, indent=2),
                                         encoding="utf-8")
    print(f"wrote {len(meta)} masks to {out / 'masks'}")


if __name__ == "__main__":
    main()
