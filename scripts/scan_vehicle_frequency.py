"""Scan a fixed CCTV video for vehicle tracks and save one best crop per track.

The goal is to find which vehicle models pass often enough to be used as
metric anchors. This script does detection + tracking only; model naming is
left to a separate classifier/manual check.

Run with the environment that has ultralytics installed (D:\\Yolo\\app\\.python311).
"""

from __future__ import annotations

import argparse
import csv
import math
from collections import defaultdict
from pathlib import Path

import cv2
import numpy as np
from ultralytics import YOLO


CLASS_NAMES = {2: "car", 3: "motorcycle", 5: "bus", 7: "truck"}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--video", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--model", default=r"D:\Yolo\app\models\yolo11n.pt")
    parser.add_argument("--imgsz", type=int, default=1280)
    parser.add_argument("--stride", type=int, default=16, help="infer every Nth 25-fps frame")
    parser.add_argument("--conf", type=float, default=0.25)
    parser.add_argument("--max-seconds", type=float, default=0.0)
    parser.add_argument("--min-hits", type=int, default=3)
    parser.add_argument("--pad", type=float, default=0.08)
    return parser.parse_args()


def crop_with_pad(img: np.ndarray, box: list[float], pad: float) -> np.ndarray:
    x1, y1, x2, y2 = box
    w, h = x2 - x1, y2 - y1
    x1 = max(0, int(x1 - pad * w))
    y1 = max(0, int(y1 - pad * h))
    x2 = min(img.shape[1], int(x2 + pad * w))
    y2 = min(img.shape[0], int(y2 + pad * h))
    return img[y1:y2, x1:x2].copy()


def make_sheet(rows: list[dict], path: Path, title: str, thumb_h: int = 220, cols: int = 6) -> None:
    if not rows:
        return
    tiles = []
    for row in rows:
        img = cv2.imread(row["crop_path"])
        if img is None:
            continue
        h, w = img.shape[:2]
        scale = thumb_h / max(1, h)
        img = cv2.resize(img, (max(1, int(w * scale)), thumb_h), interpolation=cv2.INTER_AREA)
        canvas = np.full((thumb_h + 34, max(img.shape[1], 240), 3), 245, np.uint8)
        canvas[34 : 34 + thumb_h, : img.shape[1]] = img
        label = f"{row['class']} #{row['track_id']} t={float(row['best_t']):.0f}s"
        cv2.putText(canvas, label, (4, 22), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (20, 20, 20), 1, cv2.LINE_AA)
        tiles.append(canvas)
    if not tiles:
        return
    tw = max(t.shape[1] for t in tiles)
    th = max(t.shape[0] for t in tiles)
    rows_n = math.ceil(len(tiles) / cols)
    sheet = np.full((60 + rows_n * th, cols * tw, 3), 255, np.uint8)
    cv2.putText(sheet, title, (12, 36), cv2.FONT_HERSHEY_SIMPLEX, 0.9, (0, 0, 0), 2, cv2.LINE_AA)
    for i, tile in enumerate(tiles):
        r, c = divmod(i, cols)
        y, x = 60 + r * th, c * tw
        sheet[y : y + tile.shape[0], x : x + tile.shape[1]] = tile
    cv2.imwrite(str(path), sheet, [cv2.IMWRITE_JPEG_QUALITY, 92])


def main() -> None:
    args = parse_args()
    video = Path(args.video)
    out = Path(args.out)
    crops_dir = out / "crops"
    out.mkdir(parents=True, exist_ok=True)
    crops_dir.mkdir(parents=True, exist_ok=True)

    cap = cv2.VideoCapture(str(video))
    fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
    frame_count = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
    cap.release()
    if frame_count:
        duration = frame_count / fps
        if args.max_seconds > 0:
            duration = min(duration, args.max_seconds)
    else:
        duration = args.max_seconds

    model = YOLO(args.model)
    tracks: dict[int, dict] = {}
    det_rows: list[dict] = []
    sampled = 0

    results = model.track(
        source=str(video),
        stream=True,
        persist=True,
        tracker="bytetrack.yaml",
        imgsz=args.imgsz,
        conf=args.conf,
        iou=0.5,
        classes=list(CLASS_NAMES),
        vid_stride=args.stride,
        verbose=False,
        device="cpu",
    )

    for result in results:
        t = sampled * args.stride / fps
        if args.max_seconds > 0 and t > args.max_seconds:
            break
        sampled += 1
        img = result.orig_img
        boxes = result.boxes
        if boxes is None or boxes.id is None:
            continue
        ids = boxes.id.int().cpu().tolist()
        xyxy = boxes.xyxy.cpu().numpy()
        confs = boxes.conf.cpu().numpy()
        clss = boxes.cls.int().cpu().tolist()
        for tid, box, conf, cls_id in zip(ids, xyxy, confs, clss):
            x1, y1, x2, y2 = [float(v) for v in box]
            w, h = x2 - x1, y2 - y1
            area = w * h
            cls_name = CLASS_NAMES.get(cls_id, str(cls_id))
            det_rows.append(
                {
                    "t": f"{t:.3f}",
                    "track_id": tid,
                    "class": cls_name,
                    "conf": f"{float(conf):.4f}",
                    "x1": f"{x1:.1f}",
                    "y1": f"{y1:.1f}",
                    "x2": f"{x2:.1f}",
                    "y2": f"{y2:.1f}",
                    "w": f"{w:.1f}",
                    "h": f"{h:.1f}",
                }
            )
            rec = tracks.get(tid)
            if rec is None:
                rec = {
                    "track_id": tid,
                    "class": cls_name,
                    "first_t": t,
                    "last_t": t,
                    "hits": 0,
                    "max_area": 0.0,
                    "max_h": 0.0,
                    "best_t": t,
                    "best_box": [x1, y1, x2, y2],
                    "conf_sum": 0.0,
                    "crop_path": "",
                }
                tracks[tid] = rec
            rec["last_t"] = t
            rec["hits"] += 1
            rec["conf_sum"] += float(conf)
            if area > rec["max_area"]:
                rec["max_area"] = area
                rec["max_h"] = h
                rec["best_t"] = t
                rec["best_box"] = [x1, y1, x2, y2]
                crop = crop_with_pad(img, [x1, y1, x2, y2], args.pad)
                if crop.size:
                    crop_path = crops_dir / f"{cls_name}_{tid:05d}.jpg"
                    cv2.imwrite(str(crop_path), crop, [cv2.IMWRITE_JPEG_QUALITY, 94])
                    rec["crop_path"] = str(crop_path)

    with (out / "detections.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(
            f, fieldnames=["t", "track_id", "class", "conf", "x1", "y1", "x2", "y2", "w", "h"]
        )
        writer.writeheader()
        writer.writerows(det_rows)

    rows = []
    for rec in tracks.values():
        if rec["hits"] < args.min_hits or not rec["crop_path"]:
            continue
        rows.append(
            {
                "track_id": rec["track_id"],
                "class": rec["class"],
                "first_t": f"{rec['first_t']:.2f}",
                "last_t": f"{rec['last_t']:.2f}",
                "duration_s": f"{rec['last_t'] - rec['first_t']:.2f}",
                "hits": rec["hits"],
                "max_h_px": f"{rec['max_h']:.0f}",
                "max_area_px": f"{rec['max_area']:.0f}",
                "mean_conf": f"{rec['conf_sum'] / max(1, rec['hits']):.3f}",
                "best_t": f"{rec['best_t']:.2f}",
                "best_box": " ".join(f"{v:.1f}" for v in rec["best_box"]),
                "crop_path": rec["crop_path"],
            }
        )
    rows.sort(key=lambda r: (r["class"], -float(r["max_h_px"])))

    with (out / "tracks.csv").open("w", newline="", encoding="utf-8") as f:
        fieldnames = [
            "track_id",
            "class",
            "first_t",
            "last_t",
            "duration_s",
            "hits",
            "max_h_px",
            "max_area_px",
            "mean_conf",
            "best_t",
            "best_box",
            "crop_path",
        ]
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)

    # Keep only reasonably large crops for visual inspection.
    by_class = defaultdict(list)
    for r in rows:
        if float(r["max_h_px"]) >= 45:
            by_class[r["class"]].append(r)

    for cls_name, cls_rows in by_class.items():
        make_sheet(
            cls_rows[:60],
            out / f"sheet_{cls_name}.jpg",
            f"{cls_name}: top {min(len(cls_rows), 60)} tracks by max height",
        )

    print(f"video={video.name} fps={fps:.2f} duration={duration:.0f}s sampled={sampled}")
    print(f"detections={len(det_rows)} tracks={len(tracks)} kept={len(rows)}")
    for cls_name in CLASS_NAMES.values():
        n = sum(1 for r in rows if r["class"] == cls_name)
        large = sum(1 for r in rows if r["class"] == cls_name and float(r["max_h_px"]) >= 80)
        print(f"  {cls_name:10s} tracks={n:4d} max_h>=80px={large:4d}")
    print(f"out={out}")


if __name__ == "__main__":
    main()
