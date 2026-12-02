#!/usr/bin/env python
"""Test: dash/solid lane geometry + tall-car (SUV/MPV) height as a scale anchor.

This uses the already-validated 3D-box-to-mask height method (the same projection
as ``out/suv-w-test/fit_suv.py`` and ``scripts/wh_validate.py``) and compares two
lane-width measurements:

1. ``image``   -- lane width in pixels read from the detected dash lines at the
   vehicle's centre row.
2. ``aligned`` -- lane width in pixels projected at the vehicle's fitted forward
   distance using the reference lane width W=3.6 m (Cawang).  This is a
   *reference* branch, not an independent measurement; it shows what the ratio
   gives when the lane width is measured at exactly the box's depth.

The anchor estimate is ``W_lane = H_vehicle * lane_px / height_px``.

Run with the geoenv Python:

    py scripts\\vehicle_height_anchor_test.py

Outputs:
    out/vehicle_height_anchor/vehicle_height_anchor.csv
    out/vehicle_height_anchor/vehicle_height_anchor.json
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

# Cawang dash-fit camera (same numbers as scripts/wh_validate.py).
F, CX, CY, PITCH, YAW, CAM_H = 1082.58, 640.0, 360.0, 2.432, 0.271, 8.876
GP = GroundPlane.from_pose(F, CX, CY, PITCH, YAW, 0.0, CAM_H)

# Lane lines from the engine's dash detection on engine/tests/fixtures/cawang_median.png.
# These are the dash-line equations used by the Cawang fit; they are static for the
# camera.  The VP is the dash vanishing point.
VPX, VPY = 648.1749680178148, 307.5769889754848
LANE_BASES = [212.16, 371.2, 534.79, 723.3, 965.59, 1260.59]
Y0_REF = 9.501  # fitted lateral offset of lane 0 (Cawang dash fit)
W_REF = 3.6     # Cawang reference lane width, for the aligned branch only

BASE = REPO / "out/suv-w-test"
OUT = REPO / "out/vehicle_height_anchor"


def x_at_lane_base(base_x: float, row: float, height: int = 720) -> float:
    """x of a dash line through the vanishing point at image row ``row``."""

    return VPX + (base_x - VPX) * (row - VPY) / ((height - 1) - VPY)


def project_box(
    X: float,
    Y: float,
    yaw: float,
    L: float,
    W: float,
    H: float,
    offset: tuple[float, float],
) -> np.ndarray | None:
    """Project an 8-corner 3D box with H fixed; same convention as fit_suv.py."""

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
    uv, ok = GP.project_points(np.vstack([bottom, top]))
    if not np.all(ok):
        return None
    uv[:, 0] -= offset[0]
    uv[:, 1] -= offset[1]
    return uv


def fit_box(
    mask: np.ndarray,
    bbox: list[float],
    height_m: float,
    *,
    seed: int = 0,
    maxiter: int = 60,
) -> dict[str, float] | None:
    """Fit X/Y/yaw/L/W with the vehicle height fixed (the accurate-height method)."""

    h, w = mask.shape
    x1, y1, x2, y2 = bbox
    ground = GP.to_ground(((x1 + x2) / 2.0, y2))
    if ground is None:
        return None
    gx, gy = float(ground[0]), float(ground[1])

    def objective(parameters: np.ndarray) -> float:
        X, Y, yaw, L, W = parameters
        uv = project_box(X, Y, yaw, L, W, height_m, (x1, y1))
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
        (-0.4, 0.4),
        (3.2, 5.5),
        (1.35, 2.25),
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
        "yaw": yaw,
        "L": L,
        "W": W,
        "iou": 1.0 - float(result.fun),
    }


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    vehicles = {
        item["tag"]: item
        for item in json.loads((BASE / "vehicles.json").read_text(encoding="utf-8"))
    }
    detections = {
        item["tag"]: item
        for item in json.loads((BASE / "detections.json").read_text(encoding="utf-8"))
    }
    gate = {
        item["tag"]: item
        for item in csv.DictReader((BASE / "view_gate.csv").open(encoding="utf-8"))
    }

    rows: list[dict[str, object]] = []
    for tag, view in gate.items():
        if view["measurable"] != "True":
            continue
        if tag not in vehicles or tag not in detections:
            continue
        vehicle = vehicles[tag]
        detection = detections[tag]
        bbox = detection["bbox"]
        mask = np.load(BASE / "masks" / f"{tag}.npy").astype(bool)
        box = fit_box(mask, bbox, vehicle["H_gt"])
        if box is None:
            continue

        x1, y1, _, _ = bbox
        uv = project_box(
            box["X"], box["Y"], box["yaw"], box["L"], box["W"], vehicle["H_gt"], (x1, y1)
        )
        if uv is None:
            continue
        bottom_center = uv[:4].mean(axis=0)
        top_center = uv[4:].mean(axis=0)
        height_px = abs(float(bottom_center[1] - top_center[1]))
        center_row = float(y1 + bottom_center[1])
        center_x = float(x1 + bottom_center[0])

        # 1) image-only lane width at the vehicle's centre row
        xs = sorted(x_at_lane_base(base, center_row) for base in LANE_BASES)
        pairs = list(zip(xs, xs[1:]))
        pair = min(pairs, key=lambda item: abs((item[0] + item[1]) / 2.0 - center_x))
        lane_px_image = pair[1] - pair[0]

        # 2) aligned branch: lane width projected at the box's forward distance.
        # Research convention in fit_suv.py: X is lateral, Y is forward.
        lane_index = math.floor((box["X"] - Y0_REF) / W_REF)
        left = Y0_REF + lane_index * W_REF
        right = left + W_REF
        projected, ok = GP.project_points(
            np.array([[left, box["Y"], 0.0], [right, box["Y"], 0.0]])
        )
        if not np.all(ok):
            continue
        lane_px_aligned = abs(float(projected[0, 0] - projected[1, 0]))

        W_image = vehicle["H_gt"] * lane_px_image / height_px
        W_aligned = vehicle["H_gt"] * lane_px_aligned / height_px
        rows.append(
            {
                "tag": tag,
                "model": vehicle["model"],
                "view": view["view"],
                "H_gt": vehicle["H_gt"],
                "height_px": round(height_px, 2),
                "lane_px_image": round(lane_px_image, 2),
                "lane_px_aligned": round(lane_px_aligned, 2),
                "W_image": round(W_image, 4),
                "W_aligned": round(W_aligned, 4),
                "car_W_fit": round(box["W"], 4),
                "car_L_fit": round(box["L"], 4),
                "iou": round(box["iou"], 4),
                "box_X_lateral": round(box["X"], 3),
                "box_Y_forward": round(box["Y"], 3),
                "box_center_row": round(center_row, 1),
                "box_center_x": round(center_x, 1),
            }
        )

    if not rows:
        raise SystemExit("no measurable vehicle produced a box fit")

    fields = list(rows[0].keys())
    with (OUT / "vehicle_height_anchor.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)

    W_image = [float(row["W_image"]) for row in rows]
    W_aligned = [float(row["W_aligned"]) for row in rows]
    summary = {
        "n": len(rows),
        "reference_W_m": W_REF,
        "median_W_image": round(float(np.median(W_image)), 4),
        "min_W_image": round(float(min(W_image)), 4),
        "max_W_image": round(float(max(W_image)), 4),
        "median_W_aligned": round(float(np.median(W_aligned)), 4),
        "min_W_aligned": round(float(min(W_aligned)), 4),
        "max_W_aligned": round(float(max(W_aligned)), 4),
        "rows": rows,
    }
    (OUT / "vehicle_height_anchor.json").write_text(
        json.dumps(summary, indent=2), encoding="utf-8"
    )

    print(
        "tag             model                          H     height  lane_img  W_img   lane_align  W_align"
    )
    for row in rows:
        print(
            f"{row['tag']:15s} {str(row['model'])[:30]:30s} "
            f"{row['H_gt']:5.3f} {row['height_px']:7.1f} "
            f"{row['lane_px_image']:8.1f} {row['W_image']:6.3f} "
            f"{row['lane_px_aligned']:10.1f} {row['W_aligned']:7.3f}"
        )
    print(
        f"\nmedian image   W = {summary['median_W_image']:.3f} m "
        f"(range {summary['min_W_image']:.3f}-{summary['max_W_image']:.3f})"
    )
    print(
        f"median aligned W = {summary['median_W_aligned']:.3f} m "
        f"(range {summary['min_W_aligned']:.3f}-{summary['max_W_aligned']:.3f})"
    )


if __name__ == "__main__":
    main()
