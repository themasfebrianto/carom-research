#!/usr/bin/env python
"""Sweep f with a 3D box (factory L/W/H) re-fitted at each f.

Camera orientation comes from the scene median VP at the tested f; GeoCalib
supplies f0 and roll.  Box X/Y/yaw are re-optimised against the YOLO mask at
every f, so the curve shows whether the mesh itself has an interior optimum
for f or whether f/distance are degenerate.

Run:
  & "...\geoenv\Scripts\python.exe" scripts\svld_vp_box_sweep.py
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

from svld_f_test_fit import (
    CSV, MASK_DIR, load_scene_vp, vp_camera, vp_box_iou,
    make_crop, iou_box,
)
from svld_fit_dims import parse_annotation, backproject_ground

DEFAULT_ID = "0cam_bus_000667"
DEFAULT_DIMS = "12.0,2.55,3.35"
DEFAULT_FS = "2863,3200,3500,3744,4000,4500,5000,5300,5500,5700,6000,6500"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--id", default=DEFAULT_ID)
    ap.add_argument("--dims", default=DEFAULT_DIMS)
    ap.add_argument("--fs", default=DEFAULT_FS)
    ap.add_argument("--out", default=r"reports\svld-anchor-higer\vp_box_sweep.csv")
    ap.add_argument("--maxiter", type=int, default=45)
    args = ap.parse_args()

    row = next(r for r in csv.DictReader(CSV.open(encoding="utf-8"))
               if r["id"] == args.id)
    ann = Path(row["annotation"])
    parsed = parse_annotation(ann, Path(row["calib"]).parent)
    gt = [float(row["bbox_x"]), float(row["bbox_y"]),
          float(row["bbox_w"]), float(row["bbox_h"])]
    gt_xyxy = [gt[0], gt[1], gt[0] + gt[2], gt[1] + gt[3]]
    obj = min(parsed, key=lambda o: -iou_box(
        gt_xyxy, [o["bbox2d"][0], o["bbox2d"][1],
                  o["bbox2d"][0] + o["bbox2d"][2],
                  o["bbox2d"][1] + o["bbox2d"][3]]))
    calib = obj["calib_data"]
    W, H = obj["width"], obj["height"]
    dims = tuple(float(x) for x in args.dims.split(","))
    vp = load_scene_vp()[row["scene"]]
    geo = next(r for r in csv.DictReader(
        Path("out/svld_f_test/geocalib_results.csv").open(encoding="utf-8"))
        if r["id"] == args.id)
    f0, roll = float(geo["f_geo"]), float(geo["roll_deg_geo"])
    f_gt = float(calib["f_px"])

    mask = np.load(MASK_DIR / f"{args.id}.npy").astype(bool)
    crop = make_crop(gt, W, H, 0.25, 256)
    x1, y1, x2, y2 = [int(round(v)) for v in crop]
    obs = cv2.resize(mask[y1:y2, x1:x2].astype(np.uint8), (256, 256),
                     interpolation=cv2.INTER_NEAREST) > 0

    rows = []
    print(f"id={args.id} f_gt={f_gt:.2f} f_geo={f0:.2f} roll={roll:+.3f}")
    print("f      X       Y       yaw     IoU     e_f_pct")
    for f in [float(x) for x in args.fs.split(",")]:
        c = vp_camera(f, vp, calib, W, H, roll)
        g = backproject_ground(gt[0] + gt[2] / 2, gt[1] + gt[3], c, W, H)
        if g is None:
            continue
        X0, Y0 = float(g[0]), float(g[1])

        def objective(p):
            xx, yy, yr = float(p[0]), float(p[1]), float(p[2])
            iou = vp_box_iou(f, vp, dims, calib, crop, 256, obs,
                             xx, yy, yr, roll, W, H)
            return 1.0 - iou

        res = differential_evolution(
            objective, [(X0 - 45, X0 + 45), (Y0 - 45, Y0 + 45),
                        (-math.radians(15), math.radians(15))],
            seed=0, maxiter=args.maxiter, popsize=10, tol=1e-4, polish=True)
        iou = 1.0 - float(res.fun)
        rows.append({
            "id": args.id,
            "f_px": round(f, 2),
            "e_f_pct": round(100.0 * (f - f_gt) / f_gt, 3),
            "X_fit": round(float(res.x[0]), 3),
            "Y_fit": round(float(res.x[1]), 3),
            "yaw_deg_fit": round(math.degrees(float(res.x[2])), 3),
            "iou": round(iou, 4),
        })
        print(f"{f:6.0f} {res.x[0]:8.2f} {res.x[1]:8.2f} "
              f"{math.degrees(res.x[2]):+7.2f} {iou:7.4f} "
              f"{rows[-1]['e_f_pct']:+8.2f}")

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    (out.parent / "vp_box_sweep.json").write_text(
        json.dumps({"id": args.id, "dims": list(dims), "f_gt": f_gt,
                    "f_geo": f0, "rows": rows}, indent=2), encoding="utf-8")
    print(f"\nwrote {out}")


if __name__ == "__main__":
    main()
