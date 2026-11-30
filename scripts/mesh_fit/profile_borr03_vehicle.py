#!/usr/bin/env python
"""Sweep f for a BORR03 vehicle mesh fit, keeping pose free.

This shows whether the silhouette has an interior f optimum or whether f and
distance trade off monotonically (the known degeneracy).
"""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

import cv2
import numpy as np

import vp_template_fit as vf
from run_borr03_vehicle import CAM, CASES, OUT, make_cam


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--case", required=True, choices=list(CASES))
    ap.add_argument("--f", default="700,800,860,900,1000,1100,1156,1250,1400")
    ap.add_argument("--maxiter", type=int, default=30)
    ap.add_argument("--popsize", type=int, default=8)
    args = ap.parse_args()

    spec = CASES[args.case]
    crop_img = cv2.imread(str(spec["crop"]))
    h, w = crop_img.shape[:2]
    crop = (0, 0, w, h)
    data = vf.prepare(str(spec["crop"]), str(spec["mask"]), crop, 256)
    ox, oy = spec["offset"]
    cam0 = make_cam(CAM["cx"] - ox, CAM["cy"] - oy)

    rows = []
    prev = None
    for f in [float(v) for v in args.f.split(",")]:
        cam = dict(cam0)
        cam["f"] = f
        out, x, ev = vf.fit_case(
            data, cam, spec["dims"], crop, 256,
            fix_delta=True, free_f=False, free_h=False,
            delta_prior_deg=12.0, z0_bounds=(0.0, 0.6),
            y_bounds=(-30.0, 30.0), seed=0,
            maxiter=args.maxiter, popsize=args.popsize, init=prev,
        )
        prev = np.asarray(x, dtype=float)
        rows.append({
            "f_px": f,
            "iou": out["iou"],
            "chamfer_px": out["chamfer_px"],
            "X_m": out["X_m"],
            "Y_m": out["Y_m"],
            "Z0_m": out["Z0_m"],
        })
        print(f"f={f:7.1f}  IoU={out['iou']:.4f}  "
              f"Chamfer={out['chamfer_px']:6.2f}  X={out['X_m']:.2f}")

    case_dir = OUT / "borr03" / f"{args.case}_fprofile"
    case_dir.mkdir(parents=True, exist_ok=True)
    with (case_dir / "f_profile.csv").open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    (case_dir / "f_profile.json").write_text(json.dumps(rows, indent=2),
                                             encoding="utf-8")
    print(case_dir / "f_profile.csv")


if __name__ == "__main__":
    main()
