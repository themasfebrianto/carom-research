#!/usr/bin/env python
"""BELMERA test: dash + solid line + known vehicle height/width as a W selector.

The BELMERA solid-line fit already gives a camera for each lane-width candidate
(3.0/3.3/3.6/3.9 m).  This script uses the same 3D-box-to-mask height method as
``out/suv-w-test/fit_suv.py`` and checks which camera makes the known vehicle's
fitted body width/length closest to the factory dimensions.

Vehicle in the t=30 frame (bbox 405,523-518,639) is the black Toyota Fortuner
used in the BELMERA vehicle-identification work.  Factory body dimensions:
W=1.855 m, H=1.835 m, L=4.795 m.

Run:

    py scripts\\vehicle_height_anchor_belmera.py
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
sys.path.insert(0, str(REPO))
sys.path.insert(0, r"D:\Kerjaan\LearnPinhole\backend")

from app.cctv_fit.groundplane import GroundPlane  # noqa: E402

FRAME = REPO / "out/vehicle_id/belmera_frames/t30.png"
FULL_MASK = REPO / "out/vehicle_id/yolo/mask_0_car_0.86.png"
OUT = REPO / "out/vehicle_height_anchor"

# Toyota Fortuner, body dimensions (suv-w-test/vehicles.json).
VEHICLE = {
    "model": "Toyota Fortuner",
    "W_gt": 1.855,
    "H_gt": 1.835,
    "L_gt": 4.795,
}
WIDTHS = ["3.0", "3.3", "3.6", "3.9"]

# solid-fit cameras: videos/frames/belmera_solid_w{W}.json
CAMERA_FILES = {
    w: REPO / f"videos/frames/belmera_solid_w{w}.json" for w in WIDTHS
}


def project_box(
    gp: GroundPlane,
    X: float,
    Y: float,
    yaw: float,
    L: float,
    W: float,
    H: float,
    offset: tuple[float, float],
) -> np.ndarray | None:
    local = np.array(
        [
            [-W / 2, -L / 2],
            [W / 2, -L / 2],
            [W / 2, L / 2],
            [-W / 2, L / 2],
        ]
    )
    c, s = math.cos(yaw), math.sin(yaw)
    xy = local @ np.array([[c, s], [-s, c]])
    xy[:, 0] += X
    xy[:, 1] += Y
    bottom = np.column_stack([xy, np.zeros(4)])
    top = np.column_stack([xy, np.full(4, H)])
    uv, ok = gp.project_points(np.vstack([bottom, top]))
    if not np.all(ok):
        return None
    uv[:, 0] -= offset[0]
    uv[:, 1] -= offset[1]
    return uv


def fit_box(
    gp: GroundPlane,
    mask: np.ndarray,
    bbox: tuple[int, int, int, int],
    height_m: float,
    *,
    seed: int = 0,
    maxiter: int = 70,
) -> dict[str, float] | None:
    h, w = mask.shape
    x1, y1, x2, y2 = bbox
    ground = gp.to_ground(((x1 + x2) / 2.0, y2))
    if ground is None:
        return None
    gx, gy = float(ground[0]), float(ground[1])

    def objective(parameters: np.ndarray) -> float:
        X, Y, yaw, L, W = parameters
        uv = project_box(gp, X, Y, yaw, L, W, height_m, (x1, y1))
        if uv is None:
            return 1.0
        polygon = cv2.convexHull(uv.astype(np.float32)).astype(np.int32)
        predicted = np.zeros((h, w), np.uint8)
        cv2.fillPoly(predicted, [polygon], 1)
        predicted = predicted > 0
        intersection = np.logical_and(predicted, mask).sum()
        union = np.logical_or(predicted, mask).sum()
        return 1.0 - (intersection / union if union else 0.0)

    bounds = [
        (gx - 15.0, gx + 15.0),
        (gy - 15.0, gy + 15.0),
        (-0.5, 0.5),
        (3.8, 5.8),
        (1.5, 2.3),
    ]
    result = differential_evolution(
        objective,
        bounds,
        seed=seed,
        maxiter=maxiter,
        popsize=12,
        tol=1e-3,
        polish=True,
        workers=1,
    )
    X, Y, yaw, L, W = (float(value) for value in result.x)
    return {
        "X": X,
        "Y": Y,
        "yaw_deg": math.degrees(yaw),
        "L": L,
        "W": W,
        "iou": 1.0 - float(result.fun),
    }


def main() -> None:
    frame = cv2.imread(str(FRAME))
    full_mask = cv2.imread(str(FULL_MASK), cv2.IMREAD_GRAYSCALE)
    if frame is None or full_mask is None:
        raise SystemExit("cannot read BELMERA frame/mask")
    full_mask = full_mask > 127
    ys, xs = np.nonzero(full_mask)
    x1, y1, x2, y2 = int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1
    mask = full_mask[y1:y2, x1:x2].copy()
    bbox = (x1, y1, x2, y2)
    print(f"vehicle bbox={bbox} mask={mask.shape} frame={frame.shape[1]}x{frame.shape[0]}")

    rows: list[dict[str, object]] = []
    for width_key in WIDTHS:
        camera = json.loads(CAMERA_FILES[width_key].read_text(encoding="utf-8"))
        gp = GroundPlane.from_pose(
            float(camera["f"]),
            frame.shape[1] / 2.0,
            frame.shape[0] / 2.0,
            float(camera["pitch_deg"]),
            float(camera["yaw_deg"]),
            0.0,
            float(camera["h_m"]),
        )
        box = fit_box(gp, mask, bbox, VEHICLE["H_gt"])
        if box is None:
            print(f"W={width_key}: fit failed")
            continue
        w_err = 100.0 * (box["W"] - VEHICLE["W_gt"]) / VEHICLE["W_gt"]
        l_err = 100.0 * (box["L"] - VEHICLE["L_gt"]) / VEHICLE["L_gt"]
        rows.append(
            {
                "lane_width_m": float(camera["anchor_w_m"]),
                "camera_f": round(float(camera["f"]), 2),
                "camera_h": round(float(camera["h_m"]), 3),
                "dash_solid_rms_px": round(float(camera["rms_px"]), 4),
                "car_W_fit": round(box["W"], 4),
                "car_L_fit": round(box["L"], 4),
                "car_W_error_pct": round(w_err, 3),
                "car_L_error_pct": round(l_err, 3),
                "iou": round(box["iou"], 4),
                "mean_abs_dim_error_pct": round((abs(w_err) + abs(l_err)) / 2.0, 3),
                "box_X": round(box["X"], 3),
                "box_Y": round(box["Y"], 3),
                "yaw_deg": round(box["yaw_deg"], 3),
            }
        )
        print(
            f"W={width_key}  f={camera['f']:.1f}  carW={box['W']:.3f} "
            f"({w_err:+.2f}%)  carL={box['L']:.3f} ({l_err:+.2f}%)  "
            f"IoU={box['iou']:.4f}"
        )

    if not rows:
        raise SystemExit("no box fits")

    OUT.mkdir(parents=True, exist_ok=True)
    fields = list(rows[0].keys())
    with (OUT / "belmera_vehicle_height_anchor.csv").open(
        "w", newline="", encoding="utf-8"
    ) as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)
    (OUT / "belmera_vehicle_height_anchor.json").write_text(
        json.dumps(
            {
                "vehicle": VEHICLE,
                "bbox": bbox,
                "widths": WIDTHS,
                "rows": rows,
                "best_by_dim_error": min(
                    rows, key=lambda row: row["mean_abs_dim_error_pct"]
                ),
            },
            indent=2,
        ),
        encoding="utf-8",
    )

    print("\nW      carW      W err    carL      L err    IoU     mean dim err")
    for row in rows:
        print(
            f"{row['lane_width_m']:.2f}   {row['car_W_fit']:.3f}   "
            f"{row['car_W_error_pct']:+.2f}%  {row['car_L_fit']:.3f}   "
            f"{row['car_L_error_pct']:+.2f}%  {row['iou']:.4f}  "
            f"{row['mean_abs_dim_error_pct']:.2f}%"
        )
    best = min(rows, key=lambda row: row["mean_abs_dim_error_pct"])
    print(
        f"\nbest W by mean |W/L| error: {best['lane_width_m']:.2f} m "
        f"({best['mean_abs_dim_error_pct']:.2f}%)"
    )


if __name__ == "__main__":
    main()
