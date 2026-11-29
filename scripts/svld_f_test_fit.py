#!/usr/bin/env python
"""SVLD f-recovery pilot: fixed GT box size/pose, fit f to the YOLO mask.

SVLD gives camera GT (f, phi, theta, h) and 3D box annotations.  We use the
annotated box dimensions and pose as the "known vehicle" template; the image
mask is the independent evidence.  f is the only fitted camera parameter, so
the f error directly measures how well the mask/box geometry determines f.

Caveat: ``veh_size`` in SVLD is an annotation preset, not a tape measurement.
The camera f GT is independent, so the f error is meaningful for the image
geometry, but the test is conditional on the annotated box size/pose.

Run with the scipy/opencv environment:
  & "...\geoenv\Scripts\python.exe" scripts\svld_f_test_fit.py --limit 5
"""

from __future__ import annotations

import argparse
import csv
import json
import math
from pathlib import Path

import cv2
import numpy as np
from scipy.optimize import differential_evolution

from svld_fit_dims import (
    parse_annotation,
    parse_calib,
    project,
    box_corners,
    fit_object,
    backproject_ground,
)

CSV = Path("reports/svld-vehicle-ruler-2026-11-27/candidates.csv")
MASK_DIR = Path("out/svld_f_test/masks")
OUT = Path("out/svld_f_test")


def iou_box(a, b) -> float:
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


def make_crop(bbox, width, height, margin=0.25, size=256):
    x, y, w, h = bbox
    cx, cy = x + w / 2.0, y + h / 2.0
    side = max(w, h) * (1 + 2 * margin)
    x1, y1 = max(0.0, cx - side / 2), max(0.0, cy - side / 2)
    x2, y2 = min(width, cx + side / 2), min(height, cy + side / 2)
    return x1, y1, x2, y2


def to_crop(points, crop, size):
    x1, y1, x2, y2 = crop
    out = np.empty_like(points, dtype=float)
    out[:, 0] = (points[:, 0] - x1) * size / (x2 - x1)
    out[:, 1] = (points[:, 1] - y1) * size / (y2 - y1)
    return out


def mask_iou_at_f(f, pose, dims, calib, width, height, crop, size, obs):
    c = dict(calib)
    c["f_px"] = float(f)
    X, Y, yaw = pose
    L, W, H = dims
    pts = project(box_corners([X, Y, yaw, L, W, H]), c, width, height)
    pts = to_crop(pts, crop, size)
    poly = cv2.convexHull(pts.astype(np.float32)).astype(np.int32)
    pred = np.zeros((size, size), np.uint8)
    cv2.fillPoly(pred, [poly], 1)
    pred = pred > 0
    inter = np.logical_and(pred, obs).sum()
    union = np.logical_or(pred, obs).sum()
    return float(inter / union) if union else 0.0


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--pose-free", action="store_true",
                    help="also fit X,Y,yaw together with f")
    ap.add_argument("--fix-yaw", action="store_true",
                    help="fit f+X+Y with yaw fixed to the GT box yaw")
    ap.add_argument("--ground-pose", action="store_true",
                    help="use the GT bbox bottom + road plane for X,Y; fit f")
    ap.add_argument("--out", default=str(OUT))
    args = ap.parse_args()
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)

    rows = list(csv.DictReader(CSV.open(encoding="utf-8")))
    if args.limit:
        rows = rows[:args.limit]

    results = []
    pose_results = []
    for row in rows:
        mask_path = MASK_DIR / f"{row['id']}.npy"
        if not mask_path.exists():
            print(f"[skip] {row['id']} no mask")
            continue
        ann_path = Path(row["annotation"])
        calib_path = Path(row["calib"])
        if not ann_path.exists() or not calib_path.exists():
            print(f"[skip] {row['id']} annotation/calib missing")
            continue
        parsed = parse_annotation(ann_path, calib_path.parent)
        if not parsed:
            print(f"[skip] {row['id']} parse failed")
            continue
        gt = [float(row["bbox_x"]), float(row["bbox_y"]),
              float(row["bbox_w"]), float(row["bbox_h"])]
        gt_xyxy = [gt[0], gt[1], gt[0] + gt[2], gt[1] + gt[3]]
        obj = None
        best_iou = -1
        for o in parsed:
            b = o["bbox2d"]
            iou = iou_box(gt_xyxy, [b[0], b[1], b[0] + b[2], b[1] + b[3]])
            if iou > best_iou:
                best_iou, obj = iou, o
        if obj is None or best_iou < 0.5:
            print(f"[skip] {row['id']} annotation match {best_iou:.2f}")
            continue

        calib = obj["calib_data"]
        f_gt = float(calib["f_px"])
        dims = (float(obj["L_gt"]), float(obj["W_gt"]), float(obj["H_gt"]))
        # GT box pose from the annotated 2D box vertices (not used as image
        # evidence; only to place the known template).
        fit = fit_object(obj["vertex2d"], calib, obj["width"], obj["height"],
                         obj["class"])
        if fit is None:
            print(f"[skip] {row['id']} pose fit failed")
            continue
        X, Y, yaw = float(fit.x[0]), float(fit.x[1]), float(fit.x[2])
        pose_source = "gt_box"
        if args.ground_pose:
            ground = backproject_ground(
                gt[0] + gt[2] / 2.0, gt[1] + gt[3],
                calib, obj["width"], obj["height"])
            if ground is not None:
                X, Y = float(ground[0]), float(ground[1])
                pose_source = "bbox_ground"

        mask = np.load(mask_path).astype(bool)
        crop = make_crop(gt, obj["width"], obj["height"], 0.25, 256)
        x1, y1, x2, y2 = [int(round(v)) for v in crop]
        obs = mask[y1:y2, x1:x2]
        obs = cv2.resize(obs.astype(np.uint8), (256, 256),
                         interpolation=cv2.INTER_NEAREST) > 0
        if obs.sum() < 50:
            print(f"[skip] {row['id']} empty mask crop")
            continue

        iou_gt = mask_iou_at_f(f_gt, (X, Y, yaw), dims, calib,
                               obj["width"], obj["height"], crop, 256, obs)
        # 1-D grid + local refinement.
        fs = np.linspace(0.55 * f_gt, 1.45 * f_gt, 361)
        ious = np.array([mask_iou_at_f(f, (X, Y, yaw), dims, calib,
                                       obj["width"], obj["height"], crop,
                                       256, obs) for f in fs])
        i = int(np.argmax(ious))
        lo = fs[max(0, i - 1)]
        hi = fs[min(len(fs) - 1, i + 1)]
        fs2 = np.linspace(lo, hi, 41)
        ious2 = np.array([mask_iou_at_f(f, (X, Y, yaw), dims, calib,
                                        obj["width"], obj["height"], crop,
                                        256, obs) for f in fs2])
        j = int(np.argmax(ious2))
        f_fit = float(fs2[j])
        iou_fit = float(ious2[j])

        results.append({
            "id": row["id"], "class": row["class"],
            "pose_source": pose_source,
            "dist_m": float(row["dist_m"]),
            "f_gt": round(f_gt, 2),
            "f_fit": round(f_fit, 2),
            "e_f_pct": round(100.0 * (f_fit - f_gt) / f_gt, 3),
            "iou_gt_f": round(iou_gt, 4),
            "iou_fit": round(iou_fit, 4),
            "mask_px": int(mask.sum()),
            "dims": [round(d, 3) for d in dims],
        })
        print(f"[ok] {row['id']} f_gt={f_gt:.1f} f_fit={f_fit:.1f} "
              f"err={100*(f_fit-f_gt)/f_gt:+.2f}% "
              f"IoU {iou_gt:.3f}->{iou_fit:.3f}")

        if args.pose_free or args.fix_yaw:
            if args.fix_yaw:
                def objective(p):
                    xx, yy, ff = p
                    iou = mask_iou_at_f(ff, (xx, yy, yaw), dims, calib,
                                        obj["width"], obj["height"], crop,
                                        256, obs)
                    return 1.0 - iou

                bounds = [
                    (X - 8.0, X + 8.0), (Y - 8.0, Y + 8.0),
                    (0.70 * f_gt, 1.30 * f_gt),
                ]
            else:
                def objective(p):
                    xx, yy, yr, ff = p
                    iou = mask_iou_at_f(ff, (xx, yy, yr), dims, calib,
                                        obj["width"], obj["height"], crop,
                                        256, obs)
                    return 1.0 - iou

                bounds = [
                    (X - 8.0, X + 8.0), (Y - 8.0, Y + 8.0),
                    (yaw - math.radians(15), yaw + math.radians(15)),
                    (0.70 * f_gt, 1.30 * f_gt),
                ]
            res = differential_evolution(
                objective, bounds, seed=0, maxiter=40, popsize=10,
                tol=1e-4, polish=True, workers=1)
            if args.fix_yaw:
                xx, yy, f_pf = [float(v) for v in res.x]
                yr = yaw
            else:
                xx, yy, yr, f_pf = [float(v) for v in res.x]
            iou_pf = 1.0 - float(res.fun)
            mode = "yawfixed" if args.fix_yaw else "posefree"
            pose_results.append({
                "id": row["id"], "class": row["class"],
                "mode": mode,
                "dist_m": float(row["dist_m"]),
                "f_gt": round(f_gt, 2),
                "f_fit": round(f_pf, 2),
                "e_f_pct": round(100.0 * (f_pf - f_gt) / f_gt, 3),
                "iou_fit": round(iou_pf, 4),
                "dX_m": round(xx - X, 3),
                "dY_m": round(yy - Y, 3),
                "dyaw_deg": round(math.degrees(yr - yaw), 3),
                "mask_px": int(mask.sum()),
            })
            print(f"     {mode} f_fit={f_pf:.1f} "
                  f"err={100*(f_pf-f_gt)/f_gt:+.2f}% "
                  f"IoU={iou_pf:.3f}")

    if not results:
        print("no results")
        return
    with (out_dir / "f_results.csv").open("w", newline="",
                                          encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(results[0].keys()))
        w.writeheader()
        w.writerows(results)

    errs = [abs(r["e_f_pct"]) for r in results]
    summary = {
        "n": len(results),
        "median_abs_e_f_pct": round(float(np.median(errs)), 3),
        "p90_abs_e_f_pct": round(float(np.percentile(errs, 90)), 3),
        "max_abs_e_f_pct": round(float(np.max(errs)), 3),
        "pass_1pct": int(sum(e < 1 for e in errs)),
        "pass_2pct": int(sum(e < 2 for e in errs)),
        "pass_5pct": int(sum(e < 5 for e in errs)),
        "pass_10pct": int(sum(e < 10 for e in errs)),
        "pass_20pct": int(sum(e < 20 for e in errs)),
        "note": ("GT box dims; pose source=" +
                 ",".join(sorted(set(r["pose_source"] for r in results))) +
                 "; f fitted to YOLO mask; SVLD veh_size is annotation "
                 "preset, camera f GT independent"),
    }
    (out_dir / "summary.json").write_text(json.dumps(summary, indent=2),
                                          encoding="utf-8")
    print(json.dumps(summary, indent=2))

    if pose_results:
        mode = pose_results[0].get("mode", "posefree")
        with (out_dir / f"f_results_{mode}.csv").open(
                "w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=list(pose_results[0].keys()))
            w.writeheader()
            w.writerows(pose_results)
        errs = [abs(r["e_f_pct"]) for r in pose_results]
        ps = {
            "n": len(pose_results),
            "median_abs_e_f_pct": round(float(np.median(errs)), 3),
            "p90_abs_e_f_pct": round(float(np.percentile(errs, 90)), 3),
            "max_abs_e_f_pct": round(float(np.max(errs)), 3),
            "pass_1pct": int(sum(e < 1 for e in errs)),
            "pass_2pct": int(sum(e < 2 for e in errs)),
            "pass_5pct": int(sum(e < 5 for e in errs)),
            "pass_10pct": int(sum(e < 10 for e in errs)),
            "pass_20pct": int(sum(e < 20 for e in errs)),
            "note": ("GT dims/camera pose; f+X+Y+yaw fitted to YOLO mask; "
                     "pose initialized at GT box pose"),
        }
        (out_dir / f"summary_{mode}.json").write_text(
            json.dumps(ps, indent=2), encoding="utf-8")
        print(json.dumps(ps, indent=2))


if __name__ == "__main__":
    main()
