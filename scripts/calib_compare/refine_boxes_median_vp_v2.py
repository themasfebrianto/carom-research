#!/usr/bin/env python
"""Refine UrbanOmni 8 corners with the scene median road VP.

Pilot: 10 objects from 0cam and 10 from session6_right, one object per image.
The refinement keeps corners close to UrbanOmni, keeps edge lengths, and pulls
the four length edges toward the median road VP.  Vertical edges are not
constrained in this first test.

Run:
  py scripts/calib_compare/refine_boxes_median_vp.py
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
from scipy.optimize import least_squares

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "calib_compare"))
sys.path.insert(0, str(ROOT / "scripts"))
from test_svld_vehicle_anchor import (  # noqa: E402
    DEFAULT_SVLD, box_area, iou, numbers, parse_annotation,
)
from svld_fit_dims import rotation  # noqa: E402

OUT = ROOT / "out" / "svld_vehicle_anchor" / "median_vp_refine_v2"
VP_CSV = ROOT / "out" / "svld_vp" / "vp_scene_median.csv"
DEFAULT_WEIGHTS = Path(
    r"C:\Users\omega\AppData\Local\Temp\opencode\urbanomnidetect"
    r"\checkpoints\urbanomnidetect_v2_s_640.pt"
)
LENGTH_EDGES = [(1, 2), (3, 0), (5, 6), (7, 4)]
VERTICAL_EDGES = [(0, 4), (1, 5), (2, 6), (3, 7)]
ALL_EDGES = [(0, 1), (1, 2), (2, 3), (3, 0),
             (4, 5), (5, 6), (6, 7), (7, 4),
             (0, 4), (1, 5), (2, 6), (3, 7)]


def load_vp(path: Path) -> dict[str, tuple[float, float]]:
    out = {}
    for row in csv.DictReader(path.open(encoding="utf-8")):
        if row["source_f"] == "gt":
            out[row["scene"]] = (float(row["u"]), float(row["v"]))
    return out


def vertical_vp(phi: float, theta: float, f: float,
                width: int, height: int) -> tuple[float, float] | None:
    R = rotation(phi, theta)
    d = R @ np.array([0.0, 0.0, 1.0])
    if abs(d[2]) < 1e-9:
        return None
    cx, cy = width / 2.0, height / 2.0
    return (float(f * d[0] / d[2] + cx),
            float(f * d[1] / d[2] + cy))


def load_rows(path: Path, scenes: set[str], n: int) -> list[dict]:
    by_scene = defaultdict(list)
    for row in csv.DictReader(path.open(encoding="utf-8")):
        if row["matched"] != "True" or row["scene"] not in scenes:
            continue
        if float(row["iou"]) < 0.6 or float(row["gt_bbox_h"]) < 50:
            continue
        if not row["area_ratio"] or not (0.5 <= float(row["area_ratio"]) <= 2.0):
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


def edge_angle(p: np.ndarray, i: int, j: int, vp: tuple[float, float]) -> float:
    a = p[i]
    b = p[j]
    mid = (a + b) / 2.0
    e = b - a
    v = np.asarray(vp) - mid
    cross = e[0] * v[1] - e[1] * v[0]
    dot = e[0] * v[0] + e[1] * v[1]
    return math.atan2(cross, dot)


def refine(q: np.ndarray, vp: tuple[float, float],
           vert_vp: tuple[float, float] | None,
           vp_weight: float = 20000.0,
           vert_weight: float = 20000.0,
           shape_weight: float = 2.0) -> np.ndarray:
    init_len = np.array([np.linalg.norm(q[i] - q[j]) for i, j in ALL_EDGES])
    lo = (q - 35.0).ravel()
    hi = (q + 35.0).ravel()

    def residual(p):
        pts = p.reshape(8, 2)
        parts = [(pts - q).ravel()]
        parts.append(np.sqrt(vp_weight) * np.array(
            [edge_angle(pts, i, j, vp) for i, j in LENGTH_EDGES]))
        if vert_vp is not None:
            parts.append(np.sqrt(vert_weight) * np.array(
                [edge_angle(pts, i, j, vert_vp) for i, j in VERTICAL_EDGES]))
        lens = np.array([np.linalg.norm(pts[i] - pts[j]) for i, j in ALL_EDGES])
        parts.append(np.sqrt(shape_weight) * (lens - init_len))
        return np.concatenate(parts)

    result = least_squares(
        residual, q.ravel(), bounds=(lo, hi),
        loss="soft_l1", f_scale=3.0, max_nfev=200, x_scale="jac",
    )
    return result.x.reshape(8, 2)


def height_error(p2: np.ndarray, H: float, f: float, phi: float,
                 h_gt: float, width: int, height: int) -> tuple[float, float]:
    # face with the roof peak; same rule as the SVLD anchor test
    faces = [(0, 1, 4, 5), (2, 3, 6, 7)]
    face = min(faces, key=lambda x: float(p2[list(x[2:]), 1].mean()))
    ground = p2[list(face[:2])]
    top = p2[list(face[2:])]
    vb = float(ground[:, 1].mean())
    vt = float(top[:, 1].mean())
    horizon = height / 2.0 - f * math.tan(phi)
    hpx = vb - vt
    if hpx < 20.0 or vb <= horizon:
        return float("nan"), float("nan")
    h_est = H * (vb - horizon) / hpx
    return h_est, 100.0 * (h_est - h_gt) / h_gt


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=str(DEFAULT_SVLD))
    ap.add_argument("--weights", default=str(DEFAULT_WEIGHTS))
    ap.add_argument("--urban-root",
                    default=r"C:\Users\omega\AppData\Local\Temp\opencode\urbanomnidetect")
    ap.add_argument("--scenes", default="0cam,session6_right")
    ap.add_argument("--n", type=int, default=10)
    ap.add_argument("--imgsz", type=int, default=1280)
    ap.add_argument("--conf", type=float, default=0.10)
    ap.add_argument("--max-angle", type=float, default=12.0,
                    help="Skip boxes whose length edges are farther than this "
                         "angle (deg) from the median road VP")
    ap.add_argument("--vert-weight", type=float, default=20000.0)
    args = ap.parse_args()

    root = Path(args.root)
    scenes = {s.strip() for s in args.scenes.split(",") if s.strip()}
    rows = load_rows(ROOT / "out" / "svld_vehicle_anchor" / "urbanomni_rows.csv",
                     scenes, args.n)
    vps = load_vp(VP_CSV)
    print(f"selected {len(rows)} rows; VPs { {s: vps.get(s) for s in scenes} }")

    sys.path.insert(0, str(Path(args.urban_root)))
    from ultralytics import YOLO
    model = YOLO(args.weights)
    cache = {}
    out_dir = Path(OUT)
    out_dir.mkdir(parents=True, exist_ok=True)
    results = []

    for row in rows:
        scene = row["scene"]
        image_name = row["image"]
        if image_name not in cache:
            image_path = root / "JPEGImages" / f"{image_name}.jpg"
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
                             "kp": kp})
            cache[image_name] = (image, dets)
        image, dets = cache[image_name]
        gt_box = row["gt_box"]
        gt_area = box_area(gt_box)
        cands = [d for d in dets
                 if gt_area > 0 and 0.5 <= box_area(d["bbox"]) / gt_area <= 2.0]
        best = max(cands, key=lambda d: iou(d["bbox"], gt_box), default=None)
        if best is None or best["kp"] is None or np.any(best["kp"][:, 2] < 0.5):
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

        q = align_shift(best["kp"][:, :2], gt_obj["v2"])
        raw = [abs(math.degrees(edge_angle(q, i, j, vps[scene])))
               for i, j in LENGTH_EDGES]
        angle = max(min(a, 180.0 - a) for a in raw)
        if angle > args.max_angle:
            print(f'{scene:18s} {image_name:32s} skip angle={angle:.1f}°')
            continue
        vvp = vertical_vp(gt_obj["phi_rad"], gt_obj["theta_rad"],
                          gt_obj["f_px"], gt_obj["width"], gt_obj["height"])
        p = refine(q, vps[scene], vvp, vert_weight=args.vert_weight)
        h_gt = gt_obj["h_gt_m"]
        H = gt_obj["H_m"]
        f = gt_obj["f_px"]
        phi = gt_obj["phi_rad"]
        h0, e0 = height_error(q, H, f, phi, h_gt, gt_obj["width"], gt_obj["height"])
        h1, e1 = height_error(p, H, f, phi, h_gt, gt_obj["width"], gt_obj["height"])
        corner0 = float(np.mean(np.linalg.norm(q - gt_obj["v2"], axis=1)))
        corner1 = float(np.mean(np.linalg.norm(p - gt_obj["v2"], axis=1)))
        results.append({
            "scene": scene,
            "image": image_name,
            "angle_deg": round(angle, 2),
            "h_gt": round(h_gt, 3),
            "h_before": round(h0, 3),
            "h_after": round(h1, 3),
            "err_before": round(e0, 3),
            "err_after": round(e1, 3),
            "corner_before_px": round(corner0, 3),
            "corner_after_px": round(corner1, 3),
        })
        print(f'{scene:18s} {image_name:32s} '
              f'h {h0:6.2f}->{h1:6.2f} err {e0:+6.1f}->{e1:+6.1f}% '
              f'corner {corner0:5.1f}->{corner1:5.1f}px')

    (out_dir / "median_vp_refine_v2_results.json").write_text(
        json.dumps(results, indent=2), encoding="utf-8")
    for key in ("err_before", "err_after"):
        vals = [abs(r[key]) for r in results if math.isfinite(r[key])]
        if vals:
            print(f"{key}: n={len(vals)} median_abs={np.median(vals):.2f}% "
                  f"p90={np.percentile(vals, 90):.2f}%")
    for key in ("corner_before_px", "corner_after_px"):
        vals = [r[key] for r in results]
        if vals:
            print(f"{key}: median={np.median(vals):.2f}px "
                  f"p90={np.percentile(vals, 90):.2f}px")
    print(f"wrote {out_dir / 'median_vp_refine_v2_results.json'}")


if __name__ == "__main__":
    main()
