#!/usr/bin/env python
"""Overlay the 3D box mesh on the SVLD side-view van candidate.

Candidate: session0_center_000776 (white van, rear-right quarter view).
Panels: GT pose, bbox-ground, vp-fixed (GeoCalib+VP), vp-box (f+X+Y+yaw).

Run:
  & "...\geoenv\Scripts\python.exe" scripts\svld_sideview_overlay.py
"""

from __future__ import annotations

import csv
import math
import sys
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from svld_f_test_fit import (  # noqa: E402
    load_scene_vp, vp_camera, iou_box,
)
from svld_fit_dims import (  # noqa: E402
    parse_annotation, fit_object, box_corners, project, backproject_ground,
)

ID = "session0_center_000776"
CSV = Path("reports/svld-sideview/bus_truck/candidates_sideview.csv")
MASK = Path("out/svld_f_test/sideview/masks") / f"{ID}.npy"
OUT = Path("reports/svld-sideview/overlays/sideview_mesh_000776.jpg")
DIMS = (4.8, 2.05, 2.22)
F_GT = 2878.13134765625
F_GEO = 2834.760986328125
ROLL = -4.752059718806766

EDGES = [
    (0, 1), (1, 2), (2, 3), (3, 0),
    (4, 5), (5, 6), (6, 7), (7, 4),
    (0, 4), (1, 5), (2, 6), (3, 7),
]
BOTTOM = [(0, 1), (1, 2), (2, 3), (3, 0)]


def iou_full(pts, mask):
    h, w = mask.shape
    poly = cv2.convexHull(pts.astype(np.float32)).astype(np.int32)
    pred = np.zeros((h, w), np.uint8)
    cv2.fillPoly(pred, [poly], 1)
    pred = pred > 0
    inter = np.logical_and(pred, mask).sum()
    union = np.logical_or(pred, mask).sum()
    return float(inter / union) if union else 0.0


def draw_mesh(img, pts, color, thickness=2):
    for a, b in EDGES:
        cv2.line(img, tuple(np.round(pts[a]).astype(int)),
                 tuple(np.round(pts[b]).astype(int)), color, thickness,
                 cv2.LINE_AA)
    for a, b in BOTTOM:
        cv2.line(img, tuple(np.round(pts[a]).astype(int)),
                 tuple(np.round(pts[b]).astype(int)), (0, 255, 255),
                 thickness + 1, cv2.LINE_AA)
    for p in pts:
        cv2.circle(img, tuple(np.round(p).astype(int)), 3, (255, 255, 255),
                   -1, cv2.LINE_AA)
        cv2.circle(img, tuple(np.round(p).astype(int)), 3, color, 1,
                   cv2.LINE_AA)


def panel(image, mask, crop, title, subtitle, pts, color):
    vis = image.copy()
    contours, _ = cv2.findContours((mask.astype(np.uint8) * 255),
                                   cv2.RETR_EXTERNAL,
                                   cv2.CHAIN_APPROX_SIMPLE)
    cv2.drawContours(vis, contours, -1, (0, 255, 0), 2, cv2.LINE_AA)
    draw_mesh(vis, pts, color)
    x1, y1, x2, y2 = crop
    body = vis[int(y1):int(y2), int(x1):int(x2)].copy()
    body = cv2.resize(body, (480, 480), interpolation=cv2.INTER_AREA)
    strip = np.full((58, 480, 3), 24, np.uint8)
    cv2.putText(strip, title, (10, 23), cv2.FONT_HERSHEY_SIMPLEX, 0.52,
                (255, 255, 255), 1, cv2.LINE_AA)
    cv2.putText(strip, subtitle, (10, 45), cv2.FONT_HERSHEY_SIMPLEX, 0.46,
                (180, 220, 255), 1, cv2.LINE_AA)
    return np.vstack([strip, body])


def main() -> None:
    row = next(r for r in csv.DictReader(CSV.open(encoding="utf-8"))
               if r["id"] == ID)
    parsed = parse_annotation(Path(row["annotation"]),
                              Path(row["calib"]).parent)
    gt = [float(row["bbox_x"]), float(row["bbox_y"]),
          float(row["bbox_w"]), float(row["bbox_h"])]
    gt_xyxy = [gt[0], gt[1], gt[0] + gt[2], gt[1] + gt[3]]
    obj = min(parsed, key=lambda o: -iou_box(
        gt_xyxy, [o["bbox2d"][0], o["bbox2d"][1],
                  o["bbox2d"][0] + o["bbox2d"][2],
                  o["bbox2d"][1] + o["bbox2d"][3]]))
    calib = obj["calib_data"]
    w, h = obj["width"], obj["height"]
    image = cv2.imread(str(Path(row["image"])))
    mask = np.load(MASK).astype(bool)
    fit = fit_object(obj["vertex2d"], calib, w, h, obj["class"])
    X, Y, yaw = [float(v) for v in fit.x[:3]]

    cx, cy = gt[0] + gt[2] / 2, gt[1] + gt[3] / 2
    side = min(max(gt[2], gt[3]) * 2.0, h)
    cx = min(max(cx, side / 2), w - side / 2)
    cy = min(max(cy, side / 2), h - side / 2)
    crop = (cx - side / 2, cy - side / 2, cx + side / 2, cy + side / 2)

    vp = load_scene_vp()["session0_centre"]
    boxes = []

    # 1. GT box pose, f GT.
    pts = project(box_corners([X, Y, yaw, *DIMS]), calib, w, h)
    boxes.append(panel(image, mask, crop, "GT box pose (oracle)",
                       f"f={F_GT:.0f} GT | IoU {iou_full(pts, mask):.3f}",
                       pts, (255, 0, 255)))

    # 2. bbox-ground, f GT.
    ground = backproject_ground(gt[0] + gt[2] / 2, gt[1] + gt[3],
                                calib, w, h)
    pts = project(box_corners([float(ground[0]), float(ground[1]), yaw,
                               *DIMS]), calib, w, h)
    boxes.append(panel(image, mask, crop, "bbox-ground pose",
                       f"f={F_GT:.0f} GT | IoU {iou_full(pts, mask):.3f}",
                       pts, (255, 255, 0)))

    # 3. vp-fixed: camera pose and contact frozen at GeoCalib f0, f fitted.
    c0 = vp_camera(F_GEO, vp, calib, w, h, ROLL)
    g0 = backproject_ground(gt[0] + gt[2] / 2, gt[1] + gt[3], c0, w, h)
    cf = dict(c0)
    cf["f_px"] = 2933.27
    pts = project(box_corners([float(g0[0]), float(g0[1]), 0.0, *DIMS]),
                  cf, w, h)
    boxes.append(panel(image, mask, crop, "vp-fixed: GeoCalib+VP",
                       f"f=2933 (+1.9%) | IoU {iou_full(pts, mask):.3f}",
                       pts, (0, 165, 255)))

    # 4. vp-box: f+X+Y+yaw fitted, camera VP at that f.
    cam = vp_camera(3021.13, vp, calib, w, h, ROLL)
    pts = project(box_corners([25.956, 43.793, math.radians(2.535), *DIMS]),
                  cam, w, h)
    boxes.append(panel(image, mask, crop, "vp-box: f+X+Y+yaw",
                       f"f=3021 (+5.0%) | IoU {iou_full(pts, mask):.3f}",
                       pts, (255, 0, 255)))

    top = np.hstack([boxes[0], np.full((boxes[0].shape[0], 8, 3), 255,
                                      np.uint8), boxes[1]])
    bot = np.hstack([boxes[2], np.full((boxes[2].shape[0], 8, 3), 255,
                                      np.uint8), boxes[3]])
    grid = np.vstack([top, np.full((8, top.shape[1], 3), 255, np.uint8), bot])
    OUT.parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(OUT), grid, [cv2.IMWRITE_JPEG_QUALITY, 92])
    print(f"wrote {OUT} ({grid.shape[1]}x{grid.shape[0]})")


if __name__ == "__main__":
    main()
