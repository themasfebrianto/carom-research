#!/usr/bin/env python
"""Reproducible W/H-only validation on Cawang.

Cases
  container : 20 ft TEMA mask, ISO L and chassis height fixed; fit W/H.
  car_h     : Cawang t=0 car mask, W fixed 1.73 m; fit H (L free).
  car_w     : same mask, H fixed 1.695 m; fit W (L free).

Run with the geoenv Python (scipy + cv2):

  py scripts\\wh_validate.py

Outputs:
  out/wh_validate/wh_validate.json
  out/wh_validate/wh_validate.csv
"""

from __future__ import annotations

import csv
import json
import math
import sys
from pathlib import Path

import cv2
import numpy as np
from scipy.optimize import differential_evolution

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "scripts"))
sys.path.insert(0, r"D:\Kerjaan\LearnPinhole\backend")

from app.cctv_fit.groundplane import GroundPlane  # noqa: E402

# Cawang dash-fit camera.
F, CX, CY, PITCH, YAW, CAM_H = 1082.58, 640.0, 360.0, 2.432, 0.271, 8.876

CONTAINER = dict(
    mask=REPO / "out/timepass/gsam2_20ft/container_mask_0.npy",
    crop=(230, 450, 430, 680),
    L=6.058, Z0=1.772, W_gt=2.438, H_gt=2.591,
)
CAR = dict(
    mask=REPO / "out/vehicle_anchor_scan/cawang_vehicle/masks/cawang_t0_car0_mask.npy",
    offset=(750, 523),
    L=None,  # free in the car fits
    W_gt=1.73, H_gt=1.695,
)

GP = GroundPlane.from_pose(F, CX, CY, PITCH, YAW, 0.0, CAM_H)


# ---------- container projection (X forward, Y lateral) ----------
S, C = math.sin(math.radians(PITCH)), math.cos(math.radians(PITCH))


def project_container(X, Y, Z0, yaw, L, W, H, crop, size=256):
    x1, y1, x2, y2 = crop
    local = np.array([[-L / 2, -W / 2], [L / 2, -W / 2],
                      [L / 2, W / 2], [-L / 2, W / 2]])
    c, s = math.cos(yaw), math.sin(yaw)
    xy = local @ np.array([[c, s], [-s, c]])
    xy[:, 0] += X
    xy[:, 1] += Y
    out = []
    for z in (Z0, Z0 + H):
        for xw, yw in xy:
            zc = xw * C + (CAM_H - z) * S
            yc = -xw * S + (CAM_H - z) * C
            out.append((CX + F * yw / zc, CY + F * yc / zc))
    out = np.array(out, dtype=float)
    out[:, 0] = (out[:, 0] - x1) * size / (x2 - x1)
    out[:, 1] = (out[:, 1] - y1) * size / (y2 - y1)
    return out


# ---------- car projection (GroundPlane) ----------
def project_car(X, Y, Z0, yaw, L, W, H, offset):
    local = np.array([[-W / 2, -L / 2], [W / 2, -L / 2],
                      [W / 2, L / 2], [-W / 2, L / 2]])
    c, s = math.cos(yaw), math.sin(yaw)
    xy = local @ np.array([[c, s], [-s, c]])
    xy[:, 0] += X
    xy[:, 1] += Y
    bottom = np.column_stack([xy, np.full(4, Z0)])
    top = np.column_stack([xy, np.full(4, Z0 + H)])
    uv, ok = GP.project_points(np.vstack([bottom, top]))
    if not np.all(ok):
        return None
    uv[:, 0] -= offset[0]
    uv[:, 1] -= offset[1]
    return uv


def iou(pred, obs):
    inter = np.logical_and(pred, obs).sum()
    union = np.logical_or(pred, obs).sum()
    return 1.0 - (inter / union if union else 0.0)


def fit_container(seeds=5):
    case = CONTAINER
    mask = np.load(case["mask"]).astype(bool)
    x1, y1, x2, y2 = case["crop"]
    obs = cv2.resize(mask[y1:y2, x1:x2].astype(np.uint8), (256, 256),
                     interpolation=cv2.INTER_NEAREST) > 0

    def obj(p):
        X, Y, yaw, W, H = p
        pts = project_container(X, Y, case["Z0"], yaw, case["L"], W, H,
                                case["crop"])
        poly = cv2.convexHull(pts.astype(np.float32)).astype(np.int32)
        pred = np.zeros((256, 256), np.uint8)
        cv2.fillPoly(pred, [poly], 1)
        return iou(pred > 0, obs)

    bounds = [(10, 50), (-20, -3), (-0.3, 0.3), (1.8, 3.2), (1.8, 3.4)]
    rows = []
    for seed in range(seeds):
        r = differential_evolution(obj, bounds, seed=seed, maxiter=120,
                                   popsize=16, tol=1e-3, polish=True, workers=1)
        X, Y, yaw, W, H = r.x
        rows.append(dict(seed=seed, W=float(W), H=float(H),
                         yaw_deg=math.degrees(float(yaw)),
                         iou=float(1 - r.fun)))
    return rows


def fit_car(fixed: str, seeds=3):
    case = CAR
    mask = np.load(case["mask"]).astype(bool)
    h, w = mask.shape

    def obj(p):
        X, Y, yaw, L, W, H = p
        if fixed == "W":
            W = case["W_gt"]
        if fixed == "H":
            H = case["H_gt"]
        uv = project_car(X, Y, 0.0, yaw, L, W, H, case["offset"])
        if uv is None:
            return 1.0
        poly = cv2.convexHull(uv.astype(np.float32)).astype(np.int32)
        pred = np.zeros((h, w), np.uint8)
        cv2.fillPoly(pred, [poly], 1)
        return iou(pred > 0, mask)

    bounds = [(0, 10), (24, 34), (-0.3, 0.3), (3.5, 5.0), (1.4, 2.0), (1.4, 2.2)]
    rows = []
    for seed in range(seeds):
        r = differential_evolution(obj, bounds, seed=seed, maxiter=80,
                                   popsize=14, tol=1e-3, polish=True, workers=1)
        X, Y, yaw, L, W, H = r.x
        if fixed == "W":
            W = case["W_gt"]
        if fixed == "H":
            H = case["H_gt"]
        rows.append(dict(seed=seed, L=float(L), W=float(W), H=float(H),
                         yaw_deg=math.degrees(float(yaw)),
                         iou=float(1 - r.fun)))
    return rows


def summarize(name, rows, w_gt, h_gt, pass_dims=("W", "H"), pass_pct=2.0):
    W = [r["W"] for r in rows]
    H = [r["H"] for r in rows]
    w_med, h_med = float(np.median(W)), float(np.median(H))
    w_err = (w_med / w_gt - 1) * 100
    h_err = (h_med / h_gt - 1) * 100
    spread_w = (max(W) - min(W))
    spread_h = (max(H) - min(H))
    errs = {"W": w_err, "H": h_err}
    passed = all(abs(errs[d]) <= pass_pct for d in pass_dims)
    return dict(
        case=name,
        seeds=len(rows),
        W_median=w_med, H_median=h_med,
        W_min=min(W), W_max=max(W), H_min=min(H), H_max=max(H),
        W_error_pct=w_err, H_error_pct=h_err,
        W_spread_m=spread_w, H_spread_m=spread_h,
        IoU_median=float(np.median([r["iou"] for r in rows])),
        pass_2pct=bool(passed),
        pass_dims="+".join(pass_dims),
        rows=rows,
    )


def main():
    out_dir = REPO / "out/wh_validate"
    out_dir.mkdir(parents=True, exist_ok=True)

    c = summarize("20ft_container_L_Z0_fixed", fit_container(5),
                  CONTAINER["W_gt"], CONTAINER["H_gt"],
                  pass_dims=("W", "H"), pass_pct=2.0)
    ch = summarize("car_W_fixed_1.73", fit_car("W", 3),
                   CAR["W_gt"], CAR["H_gt"],
                   pass_dims=("H",), pass_pct=2.0)
    cw = summarize("car_H_fixed_1.695", fit_car("H", 3),
                   CAR["W_gt"], CAR["H_gt"],
                   pass_dims=("W",), pass_pct=2.0)

    all_cases = [c, ch, cw]
    payload = {x["case"]: {k: v for k, v in x.items() if k != "rows"}
               for x in all_cases}
    payload["rows"] = {x["case"]: x["rows"] for x in all_cases}
    (out_dir / "wh_validate.json").write_text(json.dumps(payload, indent=2),
                                              encoding="utf-8")

    fields = ["case", "seeds", "W_median", "H_median", "W_error_pct",
              "H_error_pct", "W_spread_m", "H_spread_m", "IoU_median",
              "pass_2pct", "pass_dims"]
    with (out_dir / "wh_validate.csv").open("w", newline="", encoding="utf-8") as fh:
        wr = csv.DictWriter(fh, fieldnames=fields)
        wr.writeheader()
        for x in all_cases:
            wr.writerow({k: x[k] for k in fields})

    print(f"{'case':30s} {'W med':>7s} {'W err':>7s} {'H med':>7s} "
          f"{'H err':>7s} {'spread W/H':>11s} {'IoU':>6s} pass")
    for x in all_cases:
        print(f"{x['case']:30s} {x['W_median']:7.3f} "
              f"{x['W_error_pct']:+7.2f}% {x['H_median']:7.3f} "
              f"{x['H_error_pct']:+7.2f}% "
              f"{x['W_spread_m']:.3f}/{x['H_spread_m']:.3f} "
              f"{x['IoU_median']:6.3f} {x['pass_2pct']} "
              f"({x['pass_dims']})")
    print(f"\nwrote {out_dir / 'wh_validate.json'}")
    print(f"wrote {out_dir / 'wh_validate.csv'}")


if __name__ == "__main__":
    main()
