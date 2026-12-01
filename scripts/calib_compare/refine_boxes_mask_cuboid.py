#!/usr/bin/env python
"""Refine UrbanOmni 8 corners with a segmentation mask + 3D cuboid fit.

Pilot on SVLD (0cam + session6_right):
  * take UrbanOmni 8 corners as initialization,
  * take a YOLO-seg mask for the same vehicle,
  * fit a 3D cuboid with known L/W/H and GT camera (f/phi/theta/h),
  * optimize pose (X,Y,yaw) to maximize mask IoU + stay near UrbanOmni.

This is an upper-bound pilot: the camera is GT, so the h metric is not an
independent validation. The meaningful metric is corner error vs GT and mask
IoU before/after.

Run:
  py scripts/calib_compare/refine_boxes_mask_cuboid.py
"""
from __future__ import annotations

import argparse
import ast
import csv
import json
import math
import sys
from collections import defaultdict
from pathlib import Path

import cv2
import numpy as np
from scipy.optimize import least_squares, minimize

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "calib_compare"))
sys.path.insert(0, str(ROOT / "scripts"))
from test_svld_vehicle_anchor import (  # noqa: E402
    DEFAULT_SVLD, box_area, iou, parse_annotation,
)
from svld_fit_dims import (  # noqa: E402
    backproject_ground, box_corners, project,
)

OUT = ROOT / "out" / "svld_vehicle_anchor" / "mask_cuboid_refine"
DEFAULT_WEIGHTS = Path(
    r"C:\Users\omega\AppData\Local\Temp\opencode\urbanomnidetect"
    r"\checkpoints\urbanomnidetect_v2_s_640.pt"
)
SEG_WEIGHTS = ROOT / "out" / "keypoint" / "yolo11n-seg.pt"


def load_rows(path: Path, scenes: set[str], n: int) -> list[dict]:
    by_scene = defaultdict(list)
    for row in csv.DictReader(path.open(encoding="utf-8")):
        if row["matched"] != "True" or row["scene"] not in scenes:
            continue
        if float(row["iou"]) < 0.6 or float(row["gt_bbox_h"]) < 50:
            continue
        row["gt_box"] = ast.literal_eval(row["gt_bbox"])
        by_scene[row["scene"]].append(row)
    selected = []
    for scene, rows in sorted(by_scene.items()):
        rows = sorted(rows, key=lambda r: float(r["gt_bbox_h"]))
        seen = set()
        picks = []
        for i in np.linspace(0, len(rows) - 1, n).astype(int):
            row = rows[int(i)]
            if row["image"] in seen:
                continue
            seen.add(row["image"])
            picks.append(row)
        selected.extend(picks[:n])
    return selected


def align_shift(kp: np.ndarray, gt: np.ndarray) -> np.ndarray:
    best, best_d = None, float("inf")
    for shift in range(4):
        perm = [(shift + i) % 4 for i in range(4)] + \
               [4 + (shift + i) % 4 for i in range(4)]
        d = float(np.mean(np.linalg.norm(kp[perm] - gt, axis=1)))
        if d < best_d:
            best_d = d
            best = perm
    return kp[best] if best else kp


def fit_pose(q: np.ndarray, obj: dict) -> np.ndarray:
    calib = {
        "f_px": obj["f_px"],
        "phi_rad": obj["phi_rad"],
        "theta_rad": obj["theta_rad"],
        "h_m": obj["h_gt_m"],
    }
    dims = [obj["L_m"], obj["W_m"], obj["H_m"]]
    ground = backproject_ground(
        float(np.mean(q[:4, 0])), float(np.mean(q[:4, 1])),
        calib, obj["width"], obj["height"],
    )
    if ground is None:
        raise RuntimeError("ground backprojection failed")
    best = None
    for yaw0 in (0.0, math.pi / 2.0, math.pi, -math.pi / 2.0):
        p0 = np.array([ground[0], ground[1], yaw0])
        p0 = np.clip(p0, [-500, -500, -math.pi + 1e-6],
                     [500, 500, math.pi - 1e-6])

        def residual(p):
            corners = box_corners(np.array([p[0], p[1], p[2], *dims]))
            return (project(corners, calib, obj["width"], obj["height"]) - q).ravel()

        res = least_squares(
            residual, p0,
            bounds=([-500, -500, -math.pi], [500, 500, math.pi]),
            max_nfev=200, x_scale="jac",
        )
        cost = float(np.mean(res.fun ** 2))
        if best is None or cost < best[0]:
            best = (cost, res.x)
    return best[1]


def mask_iou(poly: np.ndarray, mask: np.ndarray,
             roi: tuple[int, int, int, int]) -> float:
    x1, y1, x2, y2 = roi
    local = poly - np.array([x1, y1])
    canvas = np.zeros((y2 - y1, x2 - x1), np.uint8)
    cv2.fillConvexPoly(canvas, np.round(local).astype(np.int32), 1)
    m = mask[y1:y2, x1:x2] > 0
    p = canvas > 0
    inter = np.logical_and(m, p).sum()
    union = np.logical_or(m, p).sum()
    return float(inter / union) if union else 0.0


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=str(DEFAULT_SVLD))
    ap.add_argument("--weights", default=str(DEFAULT_WEIGHTS))
    ap.add_argument("--seg-weights", default=str(SEG_WEIGHTS))
    ap.add_argument("--urban-root",
                    default=r"C:\Users\omega\AppData\Local\Temp\opencode\urbanomnidetect")
    ap.add_argument("--scenes", default="0cam,session6_right")
    ap.add_argument("--n", type=int, default=10)
    ap.add_argument("--imgsz", type=int, default=1280)
    ap.add_argument("--conf", type=float, default=0.10)
    args = ap.parse_args()

    root = Path(args.root)
    out_dir = Path(OUT)
    out_dir.mkdir(parents=True, exist_ok=True)
    rows = load_rows(ROOT / "out" / "svld_vehicle_anchor" / "urbanomni_rows.csv",
                     {s.strip() for s in args.scenes.split(",") if s.strip()},
                     args.n)
    print(f"selected {len(rows)} rows")

    sys.path.insert(0, str(Path(args.urban_root)))
    from ultralytics import YOLO
    urban = YOLO(args.weights)
    seg = YOLO(args.seg_weights)

    cache = {}
    results = []
    for row in rows:
        image_name = row["image"]
        if image_name not in cache:
            image_path = root / "JPEGImages" / f"{image_name}.jpg"
            image = cv2.imread(str(image_path))
            ures = urban.predict(
                str(image_path), imgsz=args.imgsz, conf=args.conf, iou=0.5,
                agnostic_nms=True, device="cpu", verbose=False, save=False,
            )[0]
            udets = []
            for i, box in enumerate(ures.boxes):
                if urban.names[int(box.cls)] not in {"car", "truck", "bus"}:
                    continue
                kp = ures.keypoints.data[i].cpu().numpy() if ures.keypoints is not None else None
                udets.append({"bbox": [float(v) for v in box.xyxy[0].tolist()],
                              "kp": kp})
            sres = seg.predict(
                str(image_path), imgsz=args.imgsz, conf=args.conf, iou=0.5,
                agnostic_nms=True, device="cpu", verbose=False, save=False,
            )[0]
            sdets = []
            if sres.masks is not None:
                masks = sres.masks.data.cpu().numpy()
                for i, box in enumerate(sres.boxes):
                    if seg.names[int(box.cls)] not in {"car", "truck", "bus"}:
                        continue
                    m = cv2.resize(masks[i], (image.shape[1], image.shape[0]),
                                   interpolation=cv2.INTER_NEAREST) > 0.5
                    sdets.append({"bbox": [float(v) for v in box.xyxy[0].tolist()],
                                  "mask": m})
            cache[image_name] = (image, udets, sdets)
        image, udets, sdets = cache[image_name]
        gt_box = row["gt_box"]
        gt_area = box_area(gt_box)
        ucands = [d for d in udets
                  if gt_area > 0 and 0.5 <= box_area(d["bbox"]) / gt_area <= 2.0]
        u = max(ucands, key=lambda d: iou(d["bbox"], gt_box), default=None)
        if u is None or u["kp"] is None or np.any(u["kp"][:, 2] < 0.5):
            continue
        scands = [d for d in sdets if iou(d["bbox"], gt_box) >= 0.3]
        s = max(scands, key=lambda d: iou(d["bbox"], gt_box), default=None)
        if s is None:
            continue

        ann_path = root / "Annotations" / f"{image_name}.xml"
        _, objects = parse_annotation(ann_path, root / "Calib")
        gt_obj = None
        for obj in objects:
            x, y, w, h = obj["bbox"]
            if iou([x, y, x + w, y + h], gt_box) > 0.8:
                gt_obj = obj
                break
        if gt_obj is None:
            continue

        q = align_shift(u["kp"][:, :2], gt_obj["v2"])
        p0 = fit_pose(q, gt_obj)
        calib = {"f_px": gt_obj["f_px"], "phi_rad": gt_obj["phi_rad"],
                 "theta_rad": gt_obj["theta_rad"], "h_m": gt_obj["h_gt_m"]}
        dims = [gt_obj["L_m"], gt_obj["W_m"], gt_obj["H_m"]]
        x, y, w, h = gt_box
        margin = 0.5 * max(w, h)
        x1 = max(0, int(x - margin))
        y1 = max(0, int(y - margin))
        x2 = min(image.shape[1], int(x + w + margin))
        y2 = min(image.shape[0], int(y + h + margin))
        roi = (x1, y1, x2, y2)

        def objective(p):
            corners = project(box_corners(np.array([p[0], p[1], p[2], *dims])),
                              calib, gt_obj["width"], gt_obj["height"])
            poly = cv2.convexHull(corners.astype(np.float32)).reshape(-1, 2)
            miou = mask_iou(poly, s["mask"], roi)
            prior = float(np.mean(np.linalg.norm(corners - q, axis=1)))
            return (1.0 - miou) * 1000.0 + 0.05 * prior * prior

        res = minimize(objective, p0, method="Nelder-Mead",
                       options={"maxiter": 250, "xatol": 1e-3, "fatol": 1e-3})
        p = res.x
        corners0 = project(box_corners(np.array([p0[0], p0[1], p0[2], *dims])),
                           calib, gt_obj["width"], gt_obj["height"])
        corners1 = project(box_corners(np.array([p[0], p[1], p[2], *dims])),
                           calib, gt_obj["width"], gt_obj["height"])
        poly0 = cv2.convexHull(corners0.astype(np.float32)).reshape(-1, 2)
        poly1 = cv2.convexHull(corners1.astype(np.float32)).reshape(-1, 2)
        results.append({
            "scene": row["scene"],
            "image": image_name,
            "corner_before_px": round(float(np.mean(np.linalg.norm(q - gt_obj["v2"], axis=1))), 3),
            "corner_after_px": round(float(np.mean(np.linalg.norm(corners1 - gt_obj["v2"], axis=1))), 3),
            "mask_iou_before": round(mask_iou(poly0, s["mask"], roi), 4),
            "mask_iou_after": round(mask_iou(poly1, s["mask"], roi), 4),
            "pnp_prior_px": round(float(np.mean(np.linalg.norm(corners0 - q, axis=1))), 3),
        })
        print(f'{row["scene"]:18s} {image_name:32s} '
              f'corner {results[-1]["corner_before_px"]:5.1f}->{results[-1]["corner_after_px"]:5.1f}px '
              f'mask {results[-1]["mask_iou_before"]:.3f}->{results[-1]["mask_iou_after"]:.3f}')

    (out_dir / "mask_cuboid_refine_results.json").write_text(
        json.dumps(results, indent=2), encoding="utf-8")
    for key in ("corner_before_px", "corner_after_px", "mask_iou_before", "mask_iou_after"):
        vals = [r[key] for r in results]
        print(f"{key}: median={np.median(vals):.3f} p90={np.percentile(vals,90):.3f}")
    print(f"wrote {out_dir / 'mask_cuboid_refine_results.json'}")


if __name__ == "__main__":
    main()
