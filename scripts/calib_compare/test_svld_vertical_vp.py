#!/usr/bin/env python
"""Estimate the vertical vanishing point from SVLD vehicle boxes.

Every 8-corner vehicle box has four vertical edges.  In a static scene those
edges should meet at the vertical VP.  This script fits one VP per frame, takes
the median VP across frames, then combines it with the road VP:

    f^2 = -[(u_road-cx)(u_vert-cx) + (v_road-cy)(v_vert-cy)]

Modes:

* ``gt``        : SVLD 8 GT corners (geometry upper bound).
* ``urbanomni`` : UrbanOmniDetect-2 8 predicted corners (real perception).

Run:
  py scripts/calib_compare/test_svld_vertical_vp.py --mode gt
  py scripts/calib_compare/test_svld_vertical_vp.py --mode urbanomni
"""
from __future__ import annotations

import argparse
import json
import math
import random
import sys
from collections import defaultdict
from pathlib import Path

import cv2
import numpy as np

SCRIPTS = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPTS))
from test_svld_vehicle_anchor import (  # noqa: E402
    DEFAULT_SVLD, ROOT, box_area, iou, load_svld,
)

OUT = ROOT / "out" / "svld_vehicle_anchor"
DEFAULT_WEIGHTS = Path(
    r"C:\Users\omega\AppData\Local\Temp\opencode\urbanomnidetect"
    r"\checkpoints\urbanomnidetect_v2_s_640.pt"
)


def vertical_lines(p2: np.ndarray) -> list[list[float]]:
    lines = []
    for i, j in ((0, 4), (1, 5), (2, 6), (3, 7)):
        x1, y1 = p2[i]
        x2, y2 = p2[j]
        a, b = y1 - y2, x2 - x1
        c = x1 * y2 - x2 * y1
        n = math.hypot(a, b)
        if n > 1e-6:
            lines.append([a / n, b / n, c / n])
    return lines


def fit_vp(lines: list[list[float]]) -> np.ndarray | None:
    if len(lines) < 2:
        return None
    _, _, vt = np.linalg.svd(np.asarray(lines, dtype=float))
    vp = vt[-1]
    if abs(vp[2]) < 1e-9:
        return None
    return vp[:2] / vp[2]


def f_from_vps(vp_road, vp_vert, width: int, height: int) -> float | None:
    cx, cy = width / 2.0, height / 2.0
    f2 = -((vp_road[0] - cx) * (vp_vert[0] - cx)
           + (vp_road[1] - cy) * (vp_vert[1] - cy))
    return math.sqrt(f2) if f2 > 0 else None


def summarize_scene(frames: dict[str, list[list[float]]], width: int,
                    height: int, road_vp: list[float], f_gt: float) -> dict:
    vps = []
    for frame, lines in frames.items():
        vp = fit_vp(lines)
        if vp is not None:
            vps.append((frame, vp))
    if not vps:
        return {"n_frames": 0, "n_lines": 0, "vertical_vp_median": None,
                "f_median_px": None, "f_per_frame_median_px": None,
                "f_gt_px": f_gt, "df_pct": None}
    u_med = float(np.median([vp[0] for _, vp in vps]))
    v_med = float(np.median([vp[1] for _, vp in vps]))
    f_med = f_from_vps(road_vp, (u_med, v_med), width, height)
    per_frame_f = [
        f for _, vp in vps
        if (f := f_from_vps(road_vp, vp, width, height)) is not None
    ]
    f_per = float(np.median(per_frame_f)) if per_frame_f else None
    return {
        "n_frames": len(vps),
        "n_lines": sum(len(v) for v in frames.values()),
        "vertical_vp_median": [round(u_med, 3), round(v_med, 3)],
        "f_median_px": round(f_med, 3) if f_med else None,
        "f_per_frame_median_px": round(f_per, 3) if f_per else None,
        "f_gt_px": round(f_gt, 3),
        "df_pct": round(100 * (f_med - f_gt) / f_gt, 3) if f_med else None,
        "df_per_frame_pct": round(100 * (f_per - f_gt) / f_gt, 3) if f_per else None,
        "per_frame_vp": {frame: [round(float(vp[0]), 3), round(float(vp[1]), 3)]
                         for frame, vp in vps},
    }


def add_road_vps(objects: list[dict], root: Path) -> None:
    import xml.etree.ElementTree as ET

    cache = {}
    for obj in objects:
        key = obj["calib"]
        if key not in cache:
            raw = {c.tag: (c.text or "").strip()
                   for c in ET.parse(root / "Calib" / key).getroot()}
            vp = [float(x) for x in raw["vanishPoints"].replace(",", " ").split()]
            cache[key] = vp[:2]
        obj["road_vp"] = cache[key]


def run_gt(objects: list[dict], out_dir: Path) -> dict:
    frames = defaultdict(list)
    meta = {}
    for obj in objects:
        if obj["class"] != "Car":
            continue
        frames[obj["image"]].extend(vertical_lines(obj["v2"]))
        meta[obj["scene"]] = (obj["width"], obj["height"],
                              obj["f_px"], obj["road_vp"])
    result = {"mode": "gt", "scenes": {}}
    for scene in sorted(meta):
        scene_frames = {f: ls for f, ls in frames.items()
                        if next(o for o in objects if o["image"] == f)["scene"] == scene}
        width, height, f_gt, road_vp = meta[scene]
        result["scenes"][scene] = summarize_scene(
            scene_frames, width, height, road_vp, f_gt)
    (out_dir / "vertical_vp_gt.json").write_text(
        json.dumps(result, indent=2), encoding="utf-8")
    return result


def run_urbanomni(objects: list[dict], root: Path, out_dir: Path,
                  weights: Path, urban_root: Path, images_per_scene: int,
                  imgsz: int, conf: float, seed: int) -> dict:
    sys.path.insert(0, str(urban_root))
    from ultralytics import YOLO

    by_image = defaultdict(list)
    by_scene_images = defaultdict(list)
    meta = {}
    for obj in objects:
        if obj["class"] != "Car":
            continue
        by_image[obj["image"]].append(obj)
        meta[obj["scene"]] = (obj["width"], obj["height"],
                              obj["f_px"], obj["road_vp"])
        if obj["bbox"][3] >= 40:
            by_scene_images[obj["scene"]].append(obj["image"])

    rng = random.Random(seed)
    selected = []
    for scene in sorted(by_scene_images):
        pool = sorted(set(by_scene_images[scene]))
        rng.shuffle(pool)
        selected.extend((scene, image) for image in pool[:images_per_scene])

    model = YOLO(str(weights))
    by_scene_frames = defaultdict(dict)
    for scene, image in selected:
        image_path = root / "JPEGImages" / f"{image}.jpg"
        image_bgr = cv2.imread(str(image_path))
        if image_bgr is None:
            continue
        result = model.predict(
            str(image_path), imgsz=imgsz, conf=conf, iou=0.5,
            agnostic_nms=True, device="cpu", verbose=False, save=False,
        )[0]
        dets = []
        for i, box in enumerate(result.boxes):
            cls_name = model.names[int(box.cls)]
            if cls_name not in {"car", "truck", "bus"}:
                continue
            kp = result.keypoints.data[i].cpu().numpy() if result.keypoints is not None else None
            dets.append({"bbox": [float(v) for v in box.xyxy[0].tolist()],
                         "conf": float(box.conf), "kp": kp})
        lines = []
        for gt in by_image.get(image, []):
            if gt["bbox"][3] < 40:
                continue
            x, y, w, h = gt["bbox"]
            gt_box = [x, y, x + w, y + h]
            gt_area = box_area(gt_box)
            cands = [d for d in dets
                     if gt_area > 0 and 0.5 <= box_area(d["bbox"]) / gt_area <= 2.0]
            best = max(cands, key=lambda d: iou(d["bbox"], gt_box), default=None)
            if best is None or iou(best["bbox"], gt_box) < 0.3:
                continue
            if best["kp"] is None or np.any(best["kp"][:, 2] < 0.5):
                continue
            lines.extend(vertical_lines(best["kp"][:, :2]))
        if lines:
            by_scene_frames[scene][image] = lines

    result = {"mode": "urbanomni", "images": len(selected), "scenes": {}}
    for scene, frames in sorted(by_scene_frames.items()):
        width, height, f_gt, road_vp = meta[scene]
        result["scenes"][scene] = summarize_scene(
            frames, width, height, road_vp, f_gt)
    (out_dir / "vertical_vp_urbanomni.json").write_text(
        json.dumps(result, indent=2), encoding="utf-8")
    return result


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=["gt", "urbanomni"], default="gt")
    ap.add_argument("--root", default=str(DEFAULT_SVLD))
    ap.add_argument("--out", default=str(OUT))
    ap.add_argument("--weights", default=str(DEFAULT_WEIGHTS))
    ap.add_argument("--urban-root",
                    default=r"C:\Users\omega\AppData\Local\Temp\opencode\urbanomnidetect")
    ap.add_argument("--images-per-scene", type=int, default=10)
    ap.add_argument("--imgsz", type=int, default=1280)
    ap.add_argument("--conf", type=float, default=0.10)
    ap.add_argument("--seed", type=int, default=42)
    args = ap.parse_args()

    root = Path(args.root)
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    objects = load_svld(root)
    add_road_vps(objects, root)

    if args.mode == "gt":
        summary = run_gt(objects, out_dir)
    else:
        summary = run_urbanomni(
            objects, root, out_dir, Path(args.weights), Path(args.urban_root),
            args.images_per_scene, args.imgsz, args.conf, args.seed,
        )
    print(f"mode={summary['mode']}")
    for scene, item in summary["scenes"].items():
        print(f"{scene:18s} frames={item['n_frames']:4d} "
              f"vp={item['vertical_vp_median']} "
              f"f={item['f_median_px']} gt={item['f_gt_px']} "
              f"err={item['df_pct']}%")
    print(f"wrote {out_dir}")


if __name__ == "__main__":
    main()
