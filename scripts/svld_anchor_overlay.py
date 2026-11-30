#!/usr/bin/env python
"""Draw the SVLD mesh anchor (3D box wireframe) on the Higer/BYD test bus.

Panels: GT box pose, bbox-ground pose, and the two VP combo fits that drifted.
The mesh is the factory-size box 12.0 x 2.55 x 3.35 m; the mask is YOLO body.

Run:
  & "...\geoenv\Scripts\python.exe" scripts\svld_anchor_overlay.py
"""

from __future__ import annotations

import csv
import math
from pathlib import Path

import cv2
import numpy as np

from svld_f_test_fit import (
    CSV, MASK_DIR, load_scene_vp, vp_camera, iou_box,
)
from svld_fit_dims import (
    parse_annotation, fit_object, box_corners, project, backproject_ground,
)

ID = "0cam_bus_000667"
DIMS = (12.0, 2.55, 3.35)
GEO = Path("out/svld_f_test/geocalib_results.csv")
OUT = Path("reports/svld-anchor-higer/overlays/mesh_anchor_svld.jpg")

EDGES = [
    (0, 1), (1, 2), (2, 3), (3, 0),
    (4, 5), (5, 6), (6, 7), (7, 4),
    (0, 4), (1, 5), (2, 6), (3, 7),
]
BOTTOM = [(0, 1), (1, 2), (2, 3), (3, 0)]


def iou_full(pts: np.ndarray, mask: np.ndarray) -> float:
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


def panel(image, crop, title, subtitle, pts, color):
    vis = image.copy()
    contours, _ = cv2.findContours(mask_u8, cv2.RETR_EXTERNAL,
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
    f_gt = float(calib["f_px"])
    image = cv2.imread(str(Path(row["image"])))
    global mask_u8
    mask = np.load(MASK_DIR / f"{ID}.npy").astype(bool)
    mask_u8 = (mask.astype(np.uint8) * 255)

    fit = fit_object(obj["vertex2d"], calib, w, h, obj["class"])
    X, Y, yaw = [float(v) for v in fit.x[:3]]

    # Crop with enough context to see the road contact and the box depth.
    cx, cy = gt[0] + gt[2] / 2, gt[1] + gt[3] / 2
    side = min(max(gt[2], gt[3]) * 1.25, h)
    cx = min(max(cx, side / 2), w - side / 2)
    cy = min(max(cy, side / 2), h - side / 2)
    crop = (cx - side / 2, cy - side / 2, cx + side / 2, cy + side / 2)

    vp = load_scene_vp()["0cam"]
    geo = next(r for r in csv.DictReader(GEO.open(encoding="utf-8"))
               if r["id"] == ID)
    roll = float(geo["roll_deg_geo"])
    f_geo = float(geo["f_geo"])

    boxes = []

    # 1. GT box pose, camera GT.
    pts = project(box_corners([X, Y, yaw, *DIMS]), calib, w, h)
    boxes.append(panel(image, crop, "GT box pose (oracle)",
                       f"f={f_gt:.0f} GT | IoU {iou_full(pts, mask):.3f}",
                       pts, (255, 0, 255)))

    # 2. bbox-ground pose, camera GT.
    ground = backproject_ground(gt[0] + gt[2] / 2, gt[1] + gt[3],
                                calib, w, h)
    pts = project(box_corners([float(ground[0]), float(ground[1]), yaw,
                               *DIMS]), calib, w, h)
    boxes.append(panel(image, crop, "bbox-ground pose",
                       f"f={f_gt:.0f} GT | IoU {iou_full(pts, mask):.3f}",
                       pts, (255, 255, 0)))

    # 3. VP combo vp_box: f+X+Y+yaw fitted.
    f_box = 5699.8
    cam = vp_camera(f_box, vp, calib, w, h, roll)
    pts = project(box_corners([-3.303, 62.022, math.radians(1.097),
                               *DIMS]), cam, w, h)
    boxes.append(panel(image, crop, "VP combo: f+X+Y+yaw",
                       f"f={f_box:.0f} (+52.2%) | IoU {iou_full(pts, mask):.3f}",
                       pts, (255, 0, 255)))

    # 4. VP combo vp_box_contact: f+yaw, contact per f.
    f_ct = 5539.18
    cam = vp_camera(f_ct, vp, calib, w, h, roll)
    pts = project(box_corners([-3.058, 53.529, math.radians(3.378),
                               *DIMS]), cam, w, h)
    boxes.append(panel(image, crop, "VP combo: f+yaw + contact",
                       f"f={f_ct:.0f} (+48.0%) | IoU {iou_full(pts, mask):.3f}",
                       pts, (0, 165, 255)))

    top = np.hstack([boxes[0], np.full((boxes[0].shape[0], 8, 3), 255,
                                      np.uint8), boxes[1]])
    bot = np.hstack([boxes[2], np.full((boxes[2].shape[0], 8, 3), 255,
                                      np.uint8), boxes[3]])
    grid = np.vstack([top, np.full((8, top.shape[1], 3), 255, np.uint8), bot])
    OUT.parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(OUT), grid, [cv2.IMWRITE_JPEG_QUALITY, 92])
    print(f"wrote {OUT} ({grid.shape[1]}x{grid.shape[0]})")
    print(f"f_gt={f_gt:.2f} f_geo={f_geo:.2f} vp={vp} roll={roll:+.2f}")


if __name__ == "__main__":
    main()
