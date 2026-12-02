#!/usr/bin/env python
"""Select the lane width W by fitting a known-height vehicle box to its mask.

For every W candidate, the dash fit (scripts/dash_cameras_by_w.py) gives a
camera.  That camera projects a 3D vehicle box whose height is fixed to the
factory body height; the box pose/size are fitted to the YOLO-seg mask.  If the
dash+vehicle combo carries scale information, the correct W should give the
best mask IoU (or at least a clear interior optimum).

Run:

    py scripts\\vehicle_box_iou_by_w.py

Requires:
    out/vehicle_height_anchor/cameras_by_w.json  (dash_cameras_by_w.py)
    out/suv-w-test/{vehicles.json,detections.json,view_gate.csv,masks/*.npy}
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

BASE = REPO / "out/suv-w-test"
CAMERAS = REPO / "out/vehicle_height_anchor/cameras_by_w.json"
OUT = REPO / "out/vehicle_height_anchor"

# Four representative views: two left-side, two right-side.
TAGS = ["t000_3", "t180_2", "t480_2", "t530_1"]
WIDTHS = [3.0, 3.3, 3.5, 3.6, 3.9]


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
    bbox: list[float],
    height_m: float,
    *,
    seed: int = 0,
    maxiter: int = 45,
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
        (-0.4, 0.4),
        (3.2, 5.5),
        (1.35, 2.25),
    ]
    result = differential_evolution(
        objective,
        bounds,
        seed=seed,
        maxiter=maxiter,
        popsize=10,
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
    cameras = {
        round(float(item["lane_width_m"]), 3): item
        for item in json.loads(CAMERAS.read_text(encoding="utf-8"))
    }
    vehicles = {
        item["tag"]: item
        for item in json.loads((BASE / "vehicles.json").read_text(encoding="utf-8"))
    }
    detections = {
        item["tag"]: item
        for item in json.loads((BASE / "detections.json").read_text(encoding="utf-8"))
    }

    rows: list[dict[str, object]] = []
    for lane_width in WIDTHS:
        camera = cameras.get(round(lane_width, 3))
        if not camera or not camera.get("ok"):
            continue
        gp = GroundPlane.from_pose(
            camera["f"],
            camera["cx"],
            camera["cy"],
            camera["pitch_deg"],
            camera["yaw_deg"],
            0.0,
            camera["height_m"],
        )
        for tag in TAGS:
            vehicle = vehicles[tag]
            bbox = detections[tag]["bbox"]
            mask = np.load(BASE / "masks" / f"{tag}.npy").astype(bool)
            box = fit_box(gp, mask, bbox, vehicle["H_gt"])
            if box is None:
                continue
            rows.append(
                {
                    "lane_width_m": lane_width,
                    "tag": tag,
                    "model": vehicle["model"],
                    "H_gt": vehicle["H_gt"],
                    "camera_f": round(camera["f"], 2),
                    "camera_h": round(camera["height_m"], 3),
                    "dash_rms": round(camera["rms_px"], 4),
                    "iou": round(box["iou"], 4),
                    "car_W": round(box["W"], 4),
                    "car_L": round(box["L"], 4),
                    "box_X": round(box["X"], 3),
                    "box_Y": round(box["Y"], 3),
                }
            )
            print(
                f"W={lane_width:.2f} {tag:8s} iou={box['iou']:.4f} "
                f"carW={box['W']:.3f} carL={box['L']:.3f} "
                f"X={box['X']:.1f} Y={box['Y']:.1f}"
            )

    if not rows:
        raise SystemExit("no box fits")

    fields = list(rows[0].keys())
    with (OUT / "vehicle_box_iou_by_w.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)

    summary = []
    for lane_width in WIDTHS:
        group = [row for row in rows if row["lane_width_m"] == lane_width]
        if not group:
            continue
        summary.append(
            {
                "lane_width_m": lane_width,
                "mean_iou": round(float(np.mean([row["iou"] for row in group])), 4),
                "median_iou": round(float(np.median([row["iou"] for row in group])), 4),
                "n": len(group),
                "dash_rms": group[0]["dash_rms"],
                "camera_f": group[0]["camera_f"],
            }
        )
    (OUT / "vehicle_box_iou_by_w.json").write_text(
        json.dumps({"widths": WIDTHS, "tags": TAGS, "summary": summary, "rows": rows}, indent=2),
        encoding="utf-8",
    )
    print("\nW      mean_iou  median_iou  n  dash_rms  camera_f")
    for item in summary:
        print(
            f"{item['lane_width_m']:.2f}   {item['mean_iou']:.4f}    "
            f"{item['median_iou']:.4f}   {item['n']}  {item['dash_rms']:.4f}   {item['camera_f']:.1f}"
        )
    best = max(summary, key=lambda item: item["mean_iou"])
    print(
        f"\nbest W by mean vehicle IoU: {best['lane_width_m']:.2f} "
        f"(mean {best['mean_iou']:.4f})"
    )


if __name__ == "__main__":
    main()
