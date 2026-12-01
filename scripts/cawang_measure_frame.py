#!/usr/bin/env python
"""Single-frame Cawang measurement and overlay (validation tool).

This is the deterministic companion to ``cawang_measure.py``: one image, one
seed box, one measurement.  It is used to validate the geometry before the
video/tracking layer is trusted.

Run with the LearnPinhole backend venv:

  D:\\Kerjaan\\LearnPinhole\\backend\\.venv\\Scripts\\python.exe ^
    scripts\\cawang_measure_frame.py ^
    --image out/cawang-e2e/probe/full_t86.2.png ^
    --seed-bbox 175,425,415,647 ^
    --out out/cawang-e2e/frame_40ft.png ^
    --json out/cawang-e2e/frame_40ft.json
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import cv2
import numpy as np

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "scripts"))
sys.path.insert(0, r"D:\Kerjaan\LearnPinhole\backend")

import cawang_measure as cm  # noqa: E402
from app.cctv_fit.box3d import corners3d, draw_wireframe  # noqa: E402
from app.cctv_fit.groundplane import GroundPlane  # noqa: E402
from ultralytics import YOLO  # noqa: E402


def pick_detection(result, seed):
    boxes = result.boxes.xyxy.cpu().numpy()
    classes = result.boxes.cls.cpu().numpy()
    confs = result.boxes.conf.cpu().numpy()
    best = None
    for i, (box, cls, conf) in enumerate(zip(boxes, classes, confs)):
        name = result.names[int(cls)]
        if name not in ("car", "truck", "bus"):
            continue
        score = cm.iou_xyxy(tuple(seed), tuple(box))
        if best is None or score > best[0]:
            best = (score, i, box, name, float(conf))
    if best is None or best[0] < 0.1:
        return None
    return best


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--image", required=True)
    ap.add_argument("--seed-bbox", required=True)
    ap.add_argument("--model", default=str(cm.DEFAULT_MODEL))
    ap.add_argument("--imgsz", type=int, default=1280)
    ap.add_argument("--conf", type=float, default=0.2)
    ap.add_argument("--out", required=True)
    ap.add_argument("--json", required=True)
    args = ap.parse_args()

    seed = [float(v) for v in args.seed_bbox.split(",")]
    img = cv2.imread(args.image)
    if img is None:
        raise SystemExit(f"cannot read {args.image}")
    gp = GroundPlane.from_pose(cm.FOCAL_PX, cm.CX, cm.CY,
                               cm.PITCH_DEG, cm.YAW_DEG, 0.0, cm.HEIGHT_M)
    vp = cm.road_vp(gp)
    model = YOLO(args.model)
    result = model.predict(img, imgsz=args.imgsz, conf=args.conf,
                           verbose=False, retina_masks=True)[0]
    pick = pick_detection(result, seed)
    if pick is None:
        raise SystemExit("no detection matched the seed bbox")

    iou, idx, box, name, conf = pick
    mask = cv2.resize(result.masks.data[idx].cpu().numpy(),
                      (cm.IMAGE_W, cm.IMAGE_H),
                      interpolation=cv2.INTER_NEAREST) > 0.5
    det = cm.measure_one(mask, box, name, gp, vp)
    if det is None:
        raise SystemExit("measurement failed")

    det["conf"] = conf
    det["seed_iou"] = float(iou)
    det["track_id"] = 1

    canvas = img.copy()
    cm.draw_grid(canvas, gp, (-8.0, 16.0), (5.0, 80.0))
    cm.draw_box(canvas, det, gp, (64, 220, 255), emphasis=True)

    # Show the mask outline and lower-envelope points used for length.
    contours, _ = cv2.findContours(mask.astype(np.uint8), cv2.RETR_EXTERNAL,
                                   cv2.CHAIN_APPROX_SIMPLE)
    if contours:
        cv2.drawContours(canvas, contours, -1, (0, 200, 255), 1, cv2.LINE_AA)
    env = cm.lower_envelope(mask)
    for x, y in env[::max(1, len(env) // 60)]:
        cv2.circle(canvas, (int(x), int(y)), 2, (0, 0, 255), -1)

    x_range, y_range = (-12.0, 16.0), (0.0, 80.0)
    bev_w, bev_h = 520, 720
    M, S = cm.build_bev(gp, (bev_w, bev_h), x_range, y_range)
    bev = cv2.warpPerspective(img, M, (bev_w, bev_h))
    bev = cv2.addWeighted(bev, 0.55, np.full_like(bev, 18), 0.45, 0.0)
    cm.draw_bev(bev, [det], S, x_range, y_range, 1)

    header = np.full((40, cm.IMAGE_W + bev_w, 3), 15, np.uint8)
    cv2.putText(header,
                f"Cawang single-frame  f={cm.FOCAL_PX:.2f} pitch={cm.PITCH_DEG:.2f} "
                f"yaw={cm.YAW_DEG:.2f} h={cm.HEIGHT_M:.3f}  |  {name} conf={conf:.2f} "
                f"view={det['view']}",
                (10, 26), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (235, 235, 235), 1,
                cv2.LINE_AA)
    cv2.putText(header, "BEV near-bottom / far-top  (X right, Y forward, metres)",
                (cm.IMAGE_W + 10, 26), cv2.FONT_HERSHEY_SIMPLEX, 0.48,
                (190, 210, 210), 1, cv2.LINE_AA)
    composed = np.vstack([header, np.hstack([canvas, bev])])
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(out), composed)

    payload = {k: v for k, v in det.items() if k != "bbox"}
    payload["bbox"] = [float(v) for v in det["bbox"]]
    Path(args.json).write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print(json.dumps(payload, indent=2))
    print("wrote", out)


if __name__ == "__main__":
    main()
