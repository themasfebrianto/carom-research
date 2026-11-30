#!/usr/bin/env python
"""Find SVLD vehicles with a side/oblique view (not head-on).

The 3D annotation corners give the vehicle long axis (PCA).  The angle
between that axis and the camera-to-object ray is the view angle:
  0/180 deg = head-on/rear, 90 deg = pure side.
Annotated 3D boxes are projected on the crop as a sanity check.

Run:
  & "...\geoenv\Scripts\python.exe" scripts\svld_find_sideview.py
"""

from __future__ import annotations

import argparse
import csv
import math
from pathlib import Path

import cv2
import numpy as np

from svld_fit_dims import parse_annotation, project

ROOTS = [
    Path("SVLD-3D-TRAINVAL-SCENE-D/DATA2021"),
    Path("SVLD-3D-TRAINVAL-SCENE-E/DATA2021"),
    Path("SVLD-3D-TRAINVAL-SCENE-A-C/DATA2021"),
    Path("data/svld/TESTDATA2021/TESTDATA2021"),
]
EDGES = [
    (0, 1), (1, 2), (2, 3), (3, 0),
    (4, 5), (5, 6), (6, 7), (7, 4),
    (0, 4), (1, 5), (2, 6), (3, 7),
]


def view_angle(v3: np.ndarray, h_m: float) -> float:
    center = v3.mean(axis=0)
    view = center - np.array([0.0, 0.0, h_m])
    view[2] = 0.0
    nv = np.linalg.norm(view)
    if nv < 1e-6:
        return 0.0
    view /= nv
    # The first four corners are the ground rectangle.  The longest bottom
    # edge is the vehicle length L for Bus/Truck (L > W); do not use PCA,
    # because some car annotations swap L/W.
    bottom = v3[:4]
    edges = [(0, 1), (1, 2), (2, 3), (3, 0)]
    lengths = [float(np.linalg.norm(bottom[a] - bottom[b])) for a, b in edges]
    a, b = edges[int(np.argmax(lengths))]
    axis = bottom[b] - bottom[a]
    axis[2] = 0.0
    na = np.linalg.norm(axis)
    if na < 1e-6:
        return 0.0
    axis /= na
    c = float(np.clip(abs(np.dot(axis, view)), 0.0, 1.0))
    return math.degrees(math.acos(c))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--classes", default="Bus,Truck,Car")
    ap.add_argument("--min-side", type=float, default=50.0)
    ap.add_argument("--max-dist", type=float, default=70.0)
    ap.add_argument("--min-area", type=float, default=12000.0)
    ap.add_argument("--top", type=int, default=24)
    ap.add_argument("--out", default="reports/svld-sideview")
    args = ap.parse_args()

    classes = set(c.strip() for c in args.classes.split(","))
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)

    rows = []
    for root in ROOTS:
        ann_dir = root / "Annotations"
        calib_dir = root / "Calib"
        if not ann_dir.exists():
            continue
        anns = sorted(ann_dir.glob("*.xml"))
        print(f"{root}: {len(anns)} annotations", flush=True)
        for i, ann in enumerate(anns, 1):
            for obj in parse_annotation(ann, calib_dir) or []:
                if obj["class"] not in classes:
                    continue
                x, y, w, h = obj["bbox2d"]
                W, H = obj["width"], obj["height"]
                if w < 50 or h < 50 or x < 2 or y < 2:
                    continue
                if x + w > W - 2 or y + h > H - 2:
                    continue
                if obj["distance_m"] > args.max_dist:
                    continue
                area = w * h
                if area < args.min_area:
                    continue
                ang = view_angle(np.asarray(obj["vertex3d"]), obj["calib_data"]["h_m"])
                side = math.sin(math.radians(ang))
                if ang < args.min_side or ang > 180 - args.min_side:
                    continue
                scene = Path(obj["calib"]).stem
                scene = scene.replace("_calibParams", "").replace(
                    "_ManualCamCalibResult", "")
                rows.append({
                    "id": f"{obj['image']}",
                    "scene": scene,
                    "class": obj["class"],
                    "angle_deg": round(ang, 2),
                    "side_score": round(side, 4),
                    "dist_m": round(obj["distance_m"], 2),
                    "bbox_x": int(x), "bbox_y": int(y),
                    "bbox_w": int(w), "bbox_h": int(h),
                    "aspect": round(w / h, 3),
                    "area_px": int(area),
                    "L": obj["L_gt"], "W": obj["W_gt"], "H": obj["H_gt"],
                    "image": obj["image_path"] if "image_path" in obj else str(
                        root / "JPEGImages" / f"{obj['image']}.jpg"),
                    "annotation": str(ann),
                    "calib": str(calib_dir / obj["calib"]),
                    "_v3": np.asarray(obj["vertex3d"]).tolist(),
                    "_calib_data": obj["calib_data"],
                    "_img_w": W, "_img_h": H,
                })
            if i % 500 == 0:
                print(f"  {i}/{len(anns)}...", flush=True)

    # Prefer larger, more side-on, fully visible objects.
    rows.sort(key=lambda r: (r["side_score"] * math.sqrt(r["area_px"])), reverse=True)
    rows = rows[:args.top]
    print(f"kept {len(rows)} side-view candidates")

    csv_path = out_dir / "candidates_sideview.csv"
    fields = [k for k in rows[0] if not k.startswith("_")] if rows else ["id"]
    with csv_path.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)

    # Contact sheet, one row per 4 candidates.
    tile_w, tile_h, text_h = 360, 270, 52
    cols = 4
    nrows = math.ceil(len(rows) / cols)
    sheet = np.full((nrows * (tile_h + text_h), cols * tile_w, 3), 245,
                    np.uint8)
    for i, r in enumerate(rows):
        img = cv2.imread(r["image"])
        if img is None:
            continue
        x, y, w, h = r["bbox_x"], r["bbox_y"], r["bbox_w"], r["bbox_h"]
        m = int(max(w, h) * 0.28)
        x1, y1 = max(0, x - m), max(0, y - m)
        x2, y2 = min(img.shape[1], x + w + m), min(img.shape[0], y + h + m)
        crop = img[y1:y2, x1:x2].copy()

        # Project the annotated 3D box for a sanity check.
        pts = project(np.asarray(r["_v3"]), r["_calib_data"],
                      r["_img_w"], r["_img_h"])
        for a, b in EDGES:
            pa = tuple(np.round(pts[a] - [x1, y1]).astype(int))
            pb = tuple(np.round(pts[b] - [x1, y1]).astype(int))
            cv2.line(crop, pa, pb, (0, 255, 0), 1, cv2.LINE_AA)
        crop = cv2.resize(crop, (tile_w, tile_h), interpolation=cv2.INTER_AREA)

        row, col = divmod(i, cols)
        top = row * (tile_h + text_h)
        sheet[top:top + tile_h, col * tile_w:(col + 1) * tile_w] = crop
        label = f"{r['id']} {r['class']} view={r['angle_deg']:.0f}deg"
        sub = f"d={r['dist_m']:.0f}m aspect={r['aspect']:.2f} {r['L']:.1f}x{r['W']:.1f}x{r['H']:.1f}"
        cv2.putText(sheet, label, (col * tile_w + 5, top + tile_h + 18),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.42, (20, 20, 20), 1, cv2.LINE_AA)
        cv2.putText(sheet, sub, (col * tile_w + 5, top + tile_h + 38),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.38, (60, 60, 60), 1, cv2.LINE_AA)

    cv2.imwrite(str(out_dir / "sideview_sheet.jpg"), sheet,
                [cv2.IMWRITE_JPEG_QUALITY, 90])
    print(f"wrote {csv_path}")
    print(f"wrote {out_dir / 'sideview_sheet.jpg'}")


if __name__ == "__main__":
    main()
