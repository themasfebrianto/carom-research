#!/usr/bin/env python
"""Build a visual comparison of SVLD GT boxes vs UrbanOmni boxes.

The sheet contains 20 crops (4 per scene): best IoU, median IoU, worst matched
IoU, and the largest GT object.  Green = GT bbox/8 corners, red = UrbanOmni
bbox, yellow = UrbanOmni 8 keypoints.

Run:
  py scripts/calib_compare/make_svld_box_compare.py
"""
from __future__ import annotations

import argparse
import ast
import csv
import sys
from collections import defaultdict
from pathlib import Path

import cv2
import numpy as np

SCRIPTS = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPTS))
from test_svld_vehicle_anchor import (  # noqa: E402
    DEFAULT_SVLD, ROOT, box_area, iou, numbers,
)

OUT = ROOT / "out" / "svld_vehicle_anchor"
DEFAULT_WEIGHTS = Path(
    r"C:\Users\omega\AppData\Local\Temp\opencode\urbanomnidetect"
    r"\checkpoints\urbanomnidetect_v2_s_640.pt"
)
TILE_W, TILE_H = 320, 230
LABEL_H = 36
HEADER_H = 76
FACES = [(0, 1, 4, 5), (2, 3, 6, 7)]


def load_rows(path: Path) -> list[dict]:
    rows = []
    for row in csv.DictReader(path.open(encoding="utf-8")):
        if row["matched"] != "True":
            continue
        try:
            row["gt_box"] = ast.literal_eval(row["gt_bbox"])
            row["iou_f"] = float(row["iou"])
            row["gt_h"] = float(row["gt_bbox_h"])
            row["det_conf_f"] = float(row["det_conf"]) if row["det_conf"] else 0.0
            row["area_ratio_f"] = float(row["area_ratio"]) if row["area_ratio"] else 0.0
        except (ValueError, SyntaxError):
            continue
        rows.append(row)
    return rows


def select_rows(rows: list[dict], per_scene: int = 4) -> list[dict]:
    by_scene = defaultdict(list)
    for row in rows:
        if row["iou_f"] >= 0.3 and row["gt_h"] >= 40:
            by_scene[row["scene"]].append(row)
    selected = []
    for scene, items in sorted(by_scene.items()):
        items = sorted(items, key=lambda r: -r["iou_f"])
        picks = [items[0], items[len(items) // 2], items[-1],
                 max(items, key=lambda r: r["gt_h"])]
        used_images = set()
        out = []
        for row in picks:
            if row["image"] in used_images:
                continue
            out.append(row)
            used_images.add(row["image"])
        for row in items:
            if len(out) >= per_scene:
                break
            if row["image"] not in used_images:
                out.append(row)
                used_images.add(row["image"])
        selected.extend(out[:per_scene])
    return selected


def parse_gt_corners(ann_path: Path, gt_box: list[float]) -> np.ndarray | None:
    import xml.etree.ElementTree as ET
    root = ET.parse(ann_path).getroot()
    best = None
    best_iou = 0.0
    for obj in root.findall("object"):
        bbox = numbers(obj.findtext("bbox2d") or "")
        v2 = numbers(obj.findtext("vertex2d") or "")
        if len(bbox) != 4 or len(v2) != 16:
            continue
        box = [bbox[0], bbox[1], bbox[0] + bbox[2], bbox[1] + bbox[3]]
        value = iou(box, gt_box)
        if value > best_iou:
            best_iou = value
            best = np.asarray(v2, dtype=float).reshape(8, 2)
    return best if best_iou >= 0.5 else None


def fit_tile(image: np.ndarray, gt_box, det_box, gt_corners, kp) -> np.ndarray:
    x1 = min(gt_box[0], det_box[0])
    y1 = min(gt_box[1], det_box[1])
    x2 = max(gt_box[2], det_box[2])
    y2 = max(gt_box[3], det_box[3])
    w, h = x2 - x1, y2 - y1
    margin = 0.45 * max(w, h)
    cx1 = max(0, int(round(x1 - margin)))
    cy1 = max(0, int(round(y1 - margin)))
    cx2 = min(image.shape[1], int(round(x2 + margin)))
    cy2 = min(image.shape[0], int(round(y2 + margin)))
    crop = image[cy1:cy2, cx1:cx2]
    if crop.size == 0:
        return np.full((TILE_H, TILE_W, 3), 114, np.uint8)
    scale = min(TILE_W / crop.shape[1], TILE_H / crop.shape[0])
    nw = max(1, int(round(crop.shape[1] * scale)))
    nh = max(1, int(round(crop.shape[0] * scale)))
    resized = cv2.resize(crop, (nw, nh), interpolation=cv2.INTER_CUBIC)
    canvas = np.full((TILE_H, TILE_W, 3), 114, np.uint8)
    ox = (TILE_W - nw) // 2
    oy = (TILE_H - nh) // 2
    canvas[oy:oy + nh, ox:ox + nw] = resized

    def tf_box(box):
        return [int(round((box[0] - cx1) * scale + ox)),
                int(round((box[1] - cy1) * scale + oy)),
                int(round((box[2] - cx1) * scale + ox)),
                int(round((box[3] - cy1) * scale + oy))]

    def tf_points(points):
        arr = np.asarray(points, dtype=float)
        out = np.empty_like(arr)
        out[:, 0] = (arr[:, 0] - cx1) * scale + ox
        out[:, 1] = (arr[:, 1] - cy1) * scale + oy
        return out

    gt_t = tf_box(gt_box)
    det_t = tf_box(det_box)
    cv2.rectangle(canvas, (gt_t[0], gt_t[1]), (gt_t[2], gt_t[3]), (0, 200, 0), 2)
    cv2.rectangle(canvas, (det_t[0], det_t[1]), (det_t[2], det_t[3]), (0, 0, 255), 2)
    if gt_corners is not None:
        pts = tf_points(gt_corners).astype(int)
        for i, j in ((0, 1), (1, 2), (2, 3), (3, 0),
                     (4, 5), (5, 6), (6, 7), (7, 4),
                     (0, 4), (1, 5), (2, 6), (3, 7)):
            cv2.line(canvas, tuple(pts[i]), tuple(pts[j]), (0, 150, 0), 1, cv2.LINE_AA)
        for p in pts:
            cv2.circle(canvas, tuple(p), 2, (0, 220, 0), -1, cv2.LINE_AA)
    if kp is not None:
        kp_t = tf_points(kp[:, :2])
        for idx, (x, y) in enumerate(kp_t):
            if 0 <= x < TILE_W and 0 <= y < TILE_H:
                cv2.circle(canvas, (int(x), int(y)), 3, (0, 255, 255), -1, cv2.LINE_AA)
                cv2.putText(canvas, str(idx), (int(x) + 3, int(y) - 3),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.3, (0, 255, 255), 1,
                            cv2.LINE_AA)
    return canvas


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=str(DEFAULT_SVLD))
    ap.add_argument("--rows", default=str(OUT / "urbanomni_rows.csv"))
    ap.add_argument("--weights", default=str(DEFAULT_WEIGHTS))
    ap.add_argument("--urban-root",
                    default=r"C:\Users\omega\AppData\Local\Temp\opencode\urbanomnidetect")
    ap.add_argument("--imgsz", type=int, default=1280)
    ap.add_argument("--conf", type=float, default=0.10)
    args = ap.parse_args()

    root = Path(args.root)
    rows = load_rows(Path(args.rows))
    selected = select_rows(rows)
    print(f"selected {len(selected)} objects from {len(rows)} matched rows")

    sys.path.insert(0, str(Path(args.urban_root)))
    from ultralytics import YOLO
    model = YOLO(args.weights)

    tiles = []
    cache = {}
    for row in selected:
        image_name = row["image"]
        image_path = root / "JPEGImages" / f"{image_name}.jpg"
        if image_name not in cache:
            image = cv2.imread(str(image_path))
            result = model.predict(
                str(image_path), imgsz=args.imgsz, conf=args.conf, iou=0.5,
                agnostic_nms=True, device="cpu", verbose=False, save=False,
            )[0]
            dets = []
            for i, box in enumerate(result.boxes):
                if model.names[int(box.cls)] not in {"car", "truck", "bus"}:
                    continue
                kp = result.keypoints.data[i].cpu().numpy() if result.keypoints is not None else None
                dets.append({"bbox": [float(v) for v in box.xyxy[0].tolist()],
                             "conf": float(box.conf), "kp": kp,
                             "class": model.names[int(box.cls)]})
            cache[image_name] = (image, dets)
        image, dets = cache[image_name]
        gt_box = row["gt_box"]
        gt_area = box_area(gt_box)
        cands = [d for d in dets
                 if gt_area > 0 and 0.5 <= box_area(d["bbox"]) / gt_area <= 2.0]
        best = max(cands, key=lambda d: iou(d["bbox"], gt_box), default=None)
        if best is None or iou(best["bbox"], gt_box) < 0.3:
            continue
        ann_path = root / "Annotations" / f"{image_name}.xml"
        gt_corners = parse_gt_corners(ann_path, gt_box)
        tile = fit_tile(image, gt_box, best["bbox"], gt_corners, best["kp"])
        bar = np.full((LABEL_H, TILE_W, 3), 245, np.uint8)
        text1 = f'{row["scene"]}  IoU {best and iou(best["bbox"], gt_box):.2f}'
        text2 = f'GT H {float(row["H_gt_m"]):.2f} m   {best["class"]} {best["conf"]:.2f}'
        cv2.putText(bar, text1, (6, 14), cv2.FONT_HERSHEY_SIMPLEX, 0.40,
                    (20, 20, 20), 1, cv2.LINE_AA)
        cv2.putText(bar, text2, (6, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.40,
                    (20, 20, 20), 1, cv2.LINE_AA)
        tiles.append(np.vstack([tile, bar]))

    cols = 4
    rows_n = (len(tiles) + cols - 1) // cols
    header = np.full((HEADER_H, cols * TILE_W, 3), 255, np.uint8)
    cv2.putText(header, "SVLD: GT box (green) vs UrbanOmni box (red)",
                (12, 26), cv2.FONT_HERSHEY_SIMPLEX, 0.65, (20, 20, 20), 2,
                cv2.LINE_AA)
    cv2.putText(header, "Green cuboid = GT 8 corners; yellow dots = UrbanOmni 8 keypoints.",
                (12, 50), cv2.FONT_HERSHEY_SIMPLEX, 0.48, (60, 60, 60), 1,
                cv2.LINE_AA)
    cv2.putText(header, "Selected: best, median, worst matched IoU, largest GT per scene.",
                (12, 68), cv2.FONT_HERSHEY_SIMPLEX, 0.42, (90, 90, 90), 1,
                cv2.LINE_AA)
    sheet = np.full((HEADER_H + rows_n * (TILE_H + LABEL_H),
                     cols * TILE_W, 3), 255, np.uint8)
    sheet[:HEADER_H] = header
    for i, tile in enumerate(tiles):
        r, c = divmod(i, cols)
        y = HEADER_H + r * (TILE_H + LABEL_H)
        x = c * TILE_W
        sheet[y:y + tile.shape[0], x:x + tile.shape[1]] = tile

    out = OUT / "box_gt_vs_urbanomni.png"
    cv2.imwrite(str(out), sheet)
    print(f"wrote {out} ({sheet.shape[1]}x{sheet.shape[0]})")
    for row in selected:
        print(f'{row["scene"]:18s} {row["image"]:32s} '
              f'IoU={row["iou_f"]:.2f} GT_H={row["H_gt_m"]} '
              f'det={row["det_class"]} {row["det_conf"]}')


if __name__ == "__main__":
    main()
