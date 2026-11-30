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
VP_CSV = Path("reports/svld-vp/vp_scene_median.csv")


def load_scene_vp() -> dict:
    out = {}
    for r in csv.DictReader(VP_CSV.open(encoding="utf-8")):
        if r["source_f"] != "gt":
            continue
        out[r["scene"]] = (float(r["u"]), float(r["v"]))
    return out


def pose_from_vp(u: float, v: float, focal: float,
                 cx: float, cy: float, roll_deg: float = 0.0):
    """SVLD/OpenCV road VP -> camera pitch/yaw (degrees)."""
    xn = (u - cx) / focal
    yn = (v - cy) / focal
    roll = math.radians(roll_deg)
    cr, sr = math.cos(roll), math.sin(roll)
    tan_pitch = -sr * xn - cr * yn
    pitch = math.atan(tan_pitch)
    cos_pitch = math.cos(pitch)
    tan_yaw = (-cr * xn + sr * yn) * cos_pitch
    yaw = math.atan(tan_yaw)
    return math.degrees(pitch), math.degrees(yaw)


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


def vp_camera(f, vp, calib, width, height, roll_deg=0.0):
    phi_deg, theta_deg = pose_from_vp(vp[0], vp[1], float(f),
                                      width / 2.0, height / 2.0,
                                      roll_deg)
    c = dict(calib)
    c["f_px"] = float(f)
    c["phi_rad"] = math.radians(phi_deg)
    c["theta_rad"] = math.radians(theta_deg)
    return c


def vp_mask_iou(f, vp, dims, calib, gt, width, height, crop, size, obs,
                roll_deg=0.0):
    c = vp_camera(f, vp, calib, width, height, roll_deg)
    ground = backproject_ground(gt[0] + gt[2] / 2.0, gt[1] + gt[3],
                                c, width, height)
    if ground is None:
        return 0.0
    L, W, H = dims
    pts = project(box_corners([float(ground[0]), float(ground[1]), 0.0,
                               L, W, H]), c, width, height)
    pts = to_crop(pts, crop, size)
    poly = cv2.convexHull(pts.astype(np.float32)).astype(np.int32)
    pred = np.zeros((size, size), np.uint8)
    cv2.fillPoly(pred, [poly], 1)
    pred = pred > 0
    inter = np.logical_and(pred, obs).sum()
    union = np.logical_or(pred, obs).sum()
    return float(inter / union) if union else 0.0


def vp_box_iou(f, vp, dims, calib, crop, size, obs, X, Y, yaw,
               roll_deg=0.0, width=1920, height=720):
    c = vp_camera(f, vp, calib, width, height, roll_deg)
    L, W, H = dims
    pts = project(box_corners([float(X), float(Y), float(yaw), L, W, H]),
                  c, width, height)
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
    ap.add_argument("--vp-contact", action="store_true",
                    help="camera pose from median VP + contact; yaw=0; fit f")
    ap.add_argument("--vp-fixed", action="store_true",
                    help="VP pose at GeoCalib f0 + contact fixed; fit f")
    ap.add_argument("--vp-box", action="store_true",
                    help="VP camera at every f + GeoCalib f0; fit 3D box "
                         "X,Y,yaw and f against the mask (factory dims)")
    ap.add_argument("--vp-box-contact", action="store_true",
                    help="VP camera + bbox contact at every f; fit box yaw "
                         "and f against the mask (factory dims)")
    ap.add_argument("--f-range", default="0.50,2.00",
                    help="f bounds as multiples of GeoCalib f0 for --vp-box*")
    ap.add_argument("--ids", default="", help="comma-separated candidate ids")
    ap.add_argument("--dims", default="", help="override L,W,H (factory anchor)")
    ap.add_argument("--csv", default=str(CSV))
    ap.add_argument("--masks", default=str(MASK_DIR))
    ap.add_argument("--geo", default=str(OUT / "geocalib_results.csv"))
    ap.add_argument("--out", default=str(OUT))
    args = ap.parse_args()
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    mask_dir = Path(args.masks)

    rows = list(csv.DictReader(Path(args.csv).open(encoding="utf-8")))
    if args.limit:
        rows = rows[:args.limit]
    f_lo, f_hi = [float(x) for x in args.f_range.split(",")]
    only_ids = set(x.strip() for x in args.ids.split(",") if x.strip())
    scene_vp = load_scene_vp()
    geo_path = Path(args.geo)
    geo_f = {}
    geo_roll = {}
    if geo_path.exists():
        geo_rows = list(csv.DictReader(geo_path.open(encoding="utf-8")))
        geo_f = {r["id"]: float(r["f_geo"]) for r in geo_rows}
        geo_roll = {r["id"]: float(r.get("roll_deg_geo", 0.0))
                    for r in geo_rows}

    results = []
    pose_results = []
    for row in rows:
        if only_ids and row["id"] not in only_ids:
            continue
        mask_path = mask_dir / f"{row['id']}.npy"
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
        if args.dims:
            dims = tuple(float(x) for x in args.dims.split(","))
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

        if args.vp_contact:
            vp = scene_vp.get(row["scene"])
            if vp is None:
                print(f"[skip] {row['id']} no scene VP")
                continue
            iou_gt = vp_mask_iou(f_gt, vp, dims, calib, gt,
                                 obj["width"], obj["height"], crop, 256, obs)
            fs = np.linspace(0.55 * f_gt, 1.45 * f_gt, 361)
            ious = np.array([vp_mask_iou(f, vp, dims, calib, gt,
                                         obj["width"], obj["height"], crop,
                                         256, obs) for f in fs])
            i = int(np.argmax(ious))
            lo = fs[max(0, i - 1)]
            hi = fs[min(len(fs) - 1, i + 1)]
            fs2 = np.linspace(lo, hi, 41)
            ious2 = np.array([vp_mask_iou(f, vp, dims, calib, gt,
                                          obj["width"], obj["height"], crop,
                                          256, obs) for f in fs2])
            j = int(np.argmax(ious2))
            f_fit = float(fs2[j])
            iou_fit = float(ious2[j])
            results.append({
                "id": row["id"], "class": row["class"],
                "pose_source": "vp_contact",
                "dist_m": float(row["dist_m"]),
                "f_gt": round(f_gt, 2),
                "f_fit": round(f_fit, 2),
                "e_f_pct": round(100.0 * (f_fit - f_gt) / f_gt, 3),
                "iou_gt_f": round(iou_gt, 4),
                "iou_fit": round(iou_fit, 4),
                "mask_px": int(mask.sum()),
                "dims": [round(d, 3) for d in dims],
            })
            print(f"[ok] {row['id']} vp-contact f_gt={f_gt:.1f} "
                  f"f_fit={f_fit:.1f} err={100*(f_fit-f_gt)/f_gt:+.2f}% "
                  f"IoU {iou_gt:.3f}->{iou_fit:.3f}")
            continue

        if args.vp_fixed:
            vp = scene_vp.get(row["scene"])
            f0 = geo_f.get(row["id"])
            if vp is None or f0 is None:
                print(f"[skip] {row['id']} no VP/GeoCalib f")
                continue
            phi0, theta0 = pose_from_vp(vp[0], vp[1], f0,
                                        obj["width"] / 2.0,
                                        obj["height"] / 2.0)
            c0 = dict(calib)
            c0["f_px"] = f0
            c0["phi_rad"] = math.radians(phi0)
            c0["theta_rad"] = math.radians(theta0)
            ground = backproject_ground(
                gt[0] + gt[2] / 2.0, gt[1] + gt[3],
                c0, obj["width"], obj["height"])
            if ground is None:
                print(f"[skip] {row['id']} ground backproject failed")
                continue
            Xg, Yg = float(ground[0]), float(ground[1])
            iou_gt = mask_iou_at_f(f_gt, (Xg, Yg, 0.0), dims, c0,
                                   obj["width"], obj["height"], crop, 256,
                                   obs)
            fs = np.linspace(0.40 * f0, 2.50 * f0, 421)
            ious = np.array([mask_iou_at_f(f, (Xg, Yg, 0.0), dims, c0,
                                           obj["width"], obj["height"], crop,
                                           256, obs) for f in fs])
            i = int(np.argmax(ious))
            lo = fs[max(0, i - 1)]
            hi = fs[min(len(fs) - 1, i + 1)]
            fs2 = np.linspace(lo, hi, 41)
            ious2 = np.array([mask_iou_at_f(f, (Xg, Yg, 0.0), dims, c0,
                                            obj["width"], obj["height"], crop,
                                            256, obs) for f in fs2])
            j = int(np.argmax(ious2))
            f_fit = float(fs2[j])
            iou_fit = float(ious2[j])
            results.append({
                "id": row["id"], "class": row["class"],
                "pose_source": "vp_fixed_contact",
                "dist_m": float(row["dist_m"]),
                "f_gt": round(f_gt, 2),
                "f_geo": round(f0, 2),
                "f_fit": round(f_fit, 2),
                "e_geo_pct": round(100.0 * (f0 - f_gt) / f_gt, 3),
                "e_f_pct": round(100.0 * (f_fit - f_gt) / f_gt, 3),
                "iou_gt_f": round(iou_gt, 4),
                "iou_fit": round(iou_fit, 4),
                "mask_px": int(mask.sum()),
                "dims": [round(d, 3) for d in dims],
            })
            print(f"[ok] {row['id']} vp-fixed f_gt={f_gt:.1f} "
                  f"f_geo={f0:.1f} f_fit={f_fit:.1f} "
                  f"err={100*(f_fit-f_gt)/f_gt:+.2f}% "
                  f"IoU {iou_gt:.3f}->{iou_fit:.3f}")
            continue

        if args.vp_box or args.vp_box_contact:
            vp = scene_vp.get(row["scene"])
            f0 = geo_f.get(row["id"])
            if vp is None or f0 is None:
                print(f"[skip] {row['id']} no VP/GeoCalib f")
                continue
            roll = geo_roll.get(row["id"], 0.0)
            c0 = vp_camera(f0, vp, calib, obj["width"], obj["height"], roll)
            ground = backproject_ground(
                gt[0] + gt[2] / 2.0, gt[1] + gt[3],
                c0, obj["width"], obj["height"])
            if ground is None:
                print(f"[skip] {row['id']} ground backproject failed")
                continue
            X0, Y0 = float(ground[0]), float(ground[1])
            iou_gt = vp_box_iou(f_gt, vp, dims, calib, crop, 256, obs,
                                X0, Y0, 0.0, roll,
                                obj["width"], obj["height"])

            if args.vp_box_contact:
                def objective(p):
                    ff, yr = float(p[0]), float(p[1])
                    cc = vp_camera(ff, vp, calib, obj["width"],
                                   obj["height"], roll)
                    g = backproject_ground(
                        gt[0] + gt[2] / 2.0, gt[1] + gt[3], cc,
                        obj["width"], obj["height"])
                    if g is None:
                        return 1.0
                    iou = vp_box_iou(
                        ff, vp, dims, calib, crop, 256, obs,
                        float(g[0]), float(g[1]), yr, roll,
                        obj["width"], obj["height"])
                    return 1.0 - iou

                bounds = [(f_lo * f0, f_hi * f0),
                          (-math.radians(15), math.radians(15))]
                res = differential_evolution(
                    objective, bounds, seed=0, maxiter=45, popsize=10,
                    tol=1e-4, polish=True, workers=1)
                f_fit, yaw_fit = float(res.x[0]), float(res.x[1])
                cc = vp_camera(f_fit, vp, calib, obj["width"],
                               obj["height"], roll)
                g = backproject_ground(
                    gt[0] + gt[2] / 2.0, gt[1] + gt[3], cc,
                    obj["width"], obj["height"])
                if g is None:
                    print(f"[skip] {row['id']} box contact failed")
                    continue
                X_fit, Y_fit = float(g[0]), float(g[1])
                pose_source = "vp_box_contact"
            else:
                def objective(p):
                    ff, xx, yy, yr = (float(p[0]), float(p[1]),
                                      float(p[2]), float(p[3]))
                    iou = vp_box_iou(
                        ff, vp, dims, calib, crop, 256, obs,
                        xx, yy, yr, roll, obj["width"], obj["height"])
                    return 1.0 - iou

                bounds = [(f_lo * f0, f_hi * f0),
                          (X0 - 45.0, X0 + 45.0),
                          (Y0 - 45.0, Y0 + 45.0),
                          (-math.radians(15), math.radians(15))]
                res = differential_evolution(
                    objective, bounds, seed=0, maxiter=60, popsize=12,
                    tol=1e-4, polish=True, workers=1)
                f_fit, X_fit, Y_fit, yaw_fit = [float(v) for v in res.x]
                pose_source = "vp_box"

            iou_fit = 1.0 - float(res.fun)
            results.append({
                "id": row["id"], "class": row["class"],
                "pose_source": pose_source,
                "dist_m": float(row["dist_m"]),
                "f_gt": round(f_gt, 2),
                "f_geo": round(f0, 2),
                "f_fit": round(f_fit, 2),
                "e_geo_pct": round(100.0 * (f0 - f_gt) / f_gt, 3),
                "e_f_pct": round(100.0 * (f_fit - f_gt) / f_gt, 3),
                "iou_gt_f": round(iou_gt, 4),
                "iou_fit": round(iou_fit, 4),
                "X_fit": round(X_fit, 3),
                "Y_fit": round(Y_fit, 3),
                "yaw_deg_fit": round(math.degrees(yaw_fit), 3),
                "mask_px": int(mask.sum()),
                "dims": [round(d, 3) for d in dims],
            })
            print(f"[ok] {row['id']} {pose_source} f_gt={f_gt:.1f} "
                  f"f_geo={f0:.1f} f_fit={f_fit:.1f} "
                  f"err={100*(f_fit-f_gt)/f_gt:+.2f}% "
                  f"yaw={math.degrees(yaw_fit):+.2f}deg "
                  f"IoU {iou_gt:.3f}->{iou_fit:.3f}")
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
