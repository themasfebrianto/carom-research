#!/usr/bin/env python
"""Render a Cawang clip with a 3D box and H/W inside a metric ROI.

The ROI is a ground-plane band (default 20-40 m ahead of the camera).  Only
vehicles inside it get an H/W label; vehicles outside get a grey box and the
reason, so the operator can see why they were skipped.  The band is drawn on
the image as a translucent green polygon.

Run with the LearnPinhole backend venv:

  D:\\Kerjaan\\LearnPinhole\\backend\\.venv\\Scripts\\python.exe ^
    scripts\\cawang_hw_demo.py --start 0 --duration 15 --stride 2 ^
    --roi-min 20 --roi-max 40 --out out\\cawang-hw\\cawang_hw_roi.mp4

Output:
  out/cawang-hw/cawang_hw_roi.mp4
  out/cawang-hw/cawang_hw_roi.csv
"""

from __future__ import annotations

import argparse
import csv
import math
from pathlib import Path

import cv2
import numpy as np

REPO = Path(__file__).resolve().parents[1]
sys_path = str(REPO / "scripts")
import sys

sys.path.insert(0, sys_path)
sys.path.insert(0, r"D:\Kerjaan\LearnPinhole\backend")

from app.cctv_fit.groundplane import GroundPlane  # noqa: E402
from app.cctv_fit.tangent_hull import fit  # noqa: E402

# Cawang dash fit (reports/cctv-dash-test-2026-12-01).
F, CX, CY = 1082.58, 640.0, 360.0
PITCH, YAW, ROLL, CAM_H = 2.432, 0.271, 0.0, 8.876
IMAGE_W, IMAGE_H = 1280, 720

VIDEO = REPO / "recording cawang.mp4"
OUT = REPO / "out/cawang-hw"
MODEL = REPO / "out/keypoint/yolo11n-seg.pt"
FALLBACK_MODEL = Path(r"D:\Kerjaan\LearnPinhole\models\yolo26s-seg.pt")

COLORS = [
    (0, 220, 255),   # amber
    (80, 220, 120),  # green
    (255, 160, 80),  # blue
    (120, 120, 255), # rose
    (220, 120, 255), # violet
    (80, 240, 240),  # yellow
]

EDGES = (
    (0, 1), (1, 3), (3, 2), (2, 0),
    (4, 5), (5, 7), (7, 6), (6, 4),
    (0, 4), (1, 5), (2, 6), (3, 7),
)

GP = GroundPlane.from_pose(F, CX, CY, PITCH, YAW, ROLL, CAM_H)


def iou_xyxy(a, b) -> float:
    ax1, ay1, ax2, ay2 = a
    bx1, by1, bx2, by2 = b
    ix1, iy1 = max(ax1, bx1), max(ay1, by1)
    ix2, iy2 = min(ax2, bx2), min(ay2, by2)
    inter = max(0.0, ix2 - ix1) * max(0.0, iy2 - iy1)
    area_a = max(0.0, ax2 - ax1) * max(0.0, ay2 - ay1)
    area_b = max(0.0, bx2 - bx1) * max(0.0, by2 - by1)
    return inter / (area_a + area_b - inter + 1e-9)


class Track:
    __slots__ = ("track_id", "bbox", "seen", "last", "dims")

    def __init__(self, track_id: int, bbox, frame_index: int):
        self.track_id = int(track_id)
        self.bbox = bbox
        self.seen = 1
        self.last = int(frame_index)
        self.dims: list[tuple[float, float, float]] = []


def update_tracks(tracks: dict[int, Track], dets: list[dict], frame_index: int,
                  next_id: int) -> tuple[dict[int, Track], int]:
    used: set[int] = set()
    for det in dets:
        best_id, best_iou = None, 0.0
        for track_id, track in tracks.items():
            if track_id in used:
                continue
            score = iou_xyxy(track.bbox, det["bbox"])
            if score > best_iou:
                best_iou, best_id = score, track_id
        if best_id is not None and best_iou >= 0.15:
            track = tracks[best_id]
            track.bbox = det["bbox"]
            track.seen += 1
            track.last = frame_index
            track.dims.append(det["dims"])
            if len(track.dims) > 8:
                track.dims.pop(0)
            det["track_id"] = best_id
            used.add(best_id)
        else:
            track = Track(next_id, det["bbox"], frame_index)
            track.dims.append(det["dims"])
            tracks[next_id] = track
            det["track_id"] = next_id
            used.add(next_id)
            next_id += 1
    for track_id in [k for k, v in tracks.items() if frame_index - v.last > 12]:
        tracks.pop(track_id, None)
    return tracks, next_id


def median_dims(track: Track) -> tuple[float, float, float]:
    if not track.dims:
        return (0.0, 0.0, 0.0)
    arr = np.asarray(track.dims, dtype=float)
    return tuple(float(v) for v in np.median(arr, axis=0))


def draw_box(img, uv, color, thickness=2):
    for a, b in EDGES:
        if np.isfinite(uv[a]).all() and np.isfinite(uv[b]).all():
            cv2.line(img, (int(uv[a][0]), int(uv[a][1])),
                     (int(uv[b][0]), int(uv[b][1])), color, thickness,
                     cv2.LINE_AA)


def roi_polygon(gp: GroundPlane, x_min: float, x_max: float,
                y_min: float, y_max: float):
    pts = []
    for x, y in ((x_min, y_min), (x_max, y_min),
                 (x_max, y_max), (x_min, y_max)):
        uv = gp.to_image(float(x), float(y), 0.0)
        if uv is None:
            return None
        pts.append([float(uv[0]), float(uv[1])])
    return np.asarray(pts, dtype=np.int32)


def draw_roi(img, poly, y_min: float, y_max: float):
    if poly is None:
        return
    overlay = img.copy()
    cv2.fillPoly(overlay, [poly], (0, 150, 0))
    cv2.addWeighted(overlay, 0.13, img, 0.87, 0.0, img)
    cv2.polylines(img, [poly], True, (0, 220, 80), 2, cv2.LINE_AA)
    tx = int(poly[:, 0].mean())
    ty = int(poly[:, 1].mean())
    cv2.putText(img, f"ROI {y_min:.0f}-{y_max:.0f} m",
                (max(8, tx - 80), max(24, ty)),
                cv2.FONT_HERSHEY_SIMPLEX, 0.62, (0, 0, 0), 3, cv2.LINE_AA)
    cv2.putText(img, f"ROI {y_min:.0f}-{y_max:.0f} m",
                (max(8, tx - 80), max(24, ty)),
                cv2.FONT_HERSHEY_SIMPLEX, 0.62, (0, 220, 80), 1, cv2.LINE_AA)


def draw_label(img, det, color, show_hw=True):
    x1, y1, x2, y2 = [int(round(v)) for v in det["bbox"]]
    h, w, _ = det["dims"]
    if show_hw:
        text = f"#{det['track_id']}  H {h:.2f} m   W {w:.2f} m"
        sub = f"{det['class_name']}  IoU {det['hull_iou']:.2f}  z {det['depth']:.0f} m"
    else:
        text = f"#{det['track_id']}  {det['class_name']}  {det['depth']:.0f} m"
        sub = "di luar ROI - tidak diukur"
    font = cv2.FONT_HERSHEY_SIMPLEX
    scale = 0.62
    thick = 2
    (tw, th), base = cv2.getTextSize(text, font, scale, thick)
    (sw, sh), _ = cv2.getTextSize(sub, font, 0.42, 1)
    pad = 6
    box_w = max(tw, sw) + 2 * pad
    box_h = th + sh + 3 * pad
    lx = min(max(8, x1), IMAGE_W - box_w - 8)
    ly = y1 - box_h - 10
    if ly < 34:
        ly = min(IMAGE_H - box_h - 8, y2 + 10)
    overlay = img.copy()
    cv2.rectangle(overlay, (lx, ly), (lx + box_w, ly + box_h), (12, 12, 12), -1)
    cv2.addWeighted(overlay, 0.80, img, 0.20, 0.0, img)
    cv2.rectangle(img, (lx, ly), (lx + box_w, ly + box_h), color, 2)
    cv2.putText(img, text, (lx + pad, ly + pad + th), font, scale, color,
                thick, cv2.LINE_AA)
    cv2.putText(img, sub, (lx + pad, ly + 2 * pad + th + sh), font, 0.42,
                (225, 225, 225), 1, cv2.LINE_AA)
    # A short leader from the label to the box.
    cv2.line(img, (lx + box_w // 2, ly + box_h),
             (min(max(x1, lx), lx + box_w), y1), color, 1, cv2.LINE_AA)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--video", default=str(VIDEO))
    ap.add_argument("--model", default=str(MODEL))
    ap.add_argument("--start", type=float, default=0.0)
    ap.add_argument("--duration", type=float, default=15.0)
    ap.add_argument("--stride", type=int, default=2)
    ap.add_argument("--imgsz", type=int, default=960)
    ap.add_argument("--conf", type=float, default=0.25)
    ap.add_argument("--min-iou", type=float, default=0.85)
    ap.add_argument("--max-vehicles", type=int, default=3)
    ap.add_argument("--roi-min", type=float, default=20.0,
                    help="Batas dekat ROI, meter di sepanjang jalan.")
    ap.add_argument("--roi-max", type=float, default=40.0,
                    help="Batas jauh ROI, meter di sepanjang jalan.")
    ap.add_argument("--roi-x-min", type=float, default=-2.0)
    ap.add_argument("--roi-x-max", type=float, default=14.0)
    ap.add_argument("--out", default=str(OUT / "cawang_hw.mp4"))
    args = ap.parse_args()
    if args.roi_min >= args.roi_max:
        raise SystemExit("--roi-min harus lebih kecil dari --roi-max")

    video = Path(args.video)
    if not video.exists():
        raise SystemExit(f"video not found: {video}")
    model_path = Path(args.model)
    if not model_path.exists():
        model_path = FALLBACK_MODEL if FALLBACK_MODEL.exists() else model_path
    if not model_path.exists():
        raise SystemExit(f"model not found: {model_path}")

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)

    from ultralytics import YOLO

    model = YOLO(str(model_path))
    cap = cv2.VideoCapture(str(video))
    if not cap.isOpened():
        raise SystemExit(f"cannot open {video}")
    fps = float(cap.get(cv2.CAP_PROP_FPS) or 25.0)
    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
    start_frame = int(round(args.start * fps))
    end_frame = start_frame + int(round(args.duration * fps))
    if total:
        end_frame = min(end_frame, total)
    cap.set(cv2.CAP_PROP_POS_FRAMES, start_frame)

    writer = None
    rows = []
    tracks: dict[int, Track] = {}
    next_id = 1
    frame_index = start_frame
    processed = 0
    roi_poly = roi_polygon(GP, args.roi_x_min, args.roi_x_max,
                           args.roi_min, args.roi_max)

    while frame_index < end_frame:
        ok, frame = cap.read()
        if not ok:
            break
        if (frame_index - start_frame) % max(1, args.stride) != 0:
            frame_index += 1
            continue
        processed += 1

        result = model.predict(source=frame, imgsz=args.imgsz, conf=args.conf,
                               verbose=False, retina_masks=True)[0]
        dets: list[dict] = []
        if result.masks is not None:
            boxes = result.boxes.xyxy.cpu().numpy()
            classes = result.boxes.cls.cpu().numpy()
            confs = result.boxes.conf.cpu().numpy()
            for i, (box, cls, conf) in enumerate(zip(boxes, classes, confs)):
                name = result.names[int(cls)]
                if name not in ("car", "truck", "bus"):
                    continue
                mask = cv2.resize(result.masks.data[i].cpu().numpy(),
                                  (IMAGE_W, IMAGE_H),
                                  interpolation=cv2.INTER_NEAREST) > 0.5
                contours, _ = cv2.findContours(mask.astype(np.uint8),
                                               cv2.RETR_EXTERNAL,
                                               cv2.CHAIN_APPROX_SIMPLE)
                if not contours:
                    continue
                contour = max(contours, key=cv2.contourArea).reshape(-1, 2).astype(float)
                res = fit(contour, GP, image_size=(IMAGE_W, IMAGE_H))
                if res is None or res.is_deadzone or res.hull_iou < args.min_iou:
                    continue
                h, w, l = res.dims_hwl
                if not (1.2 <= h <= 4.6 and 1.2 <= w <= 3.2 and 1.5 <= l <= 22.0):
                    continue
                if not (10.0 <= res.depth_m <= 65.0):
                    continue
                dets.append({
                    "bbox": [float(v) for v in box],
                    "class_name": name,
                    "conf": float(conf),
                    "dims": (float(h), float(w), float(l)),
                    "corners": np.asarray(res.corners_uv, dtype=float),
                    "hull_iou": float(res.hull_iou),
                    "depth": float(res.depth_m),
                })

        tracks, next_id = update_tracks(tracks, dets, frame_index, next_id)
        for det in dets:
            track = tracks.get(det["track_id"])
            if track is not None and len(track.dims) >= 3:
                det["dims"] = median_dims(track)

        # Only vehicles inside the metric ROI get H/W.  Outside it, show a
        # grey box and the reason, so the operator can see why it was skipped.
        dets.sort(key=lambda d: d["depth"])
        accepted = [
            d for d in dets
            if args.roi_min <= d["depth"] <= args.roi_max
        ][:max(1, args.max_vehicles)]
        rejected = [d for d in dets if not (args.roi_min <= d["depth"] <= args.roi_max)]
        rejected.sort(key=lambda d: min(
            abs(d["depth"] - args.roi_min),
            abs(d["depth"] - args.roi_max),
        ))
        rejected = rejected[:2]

        canvas = frame.copy()
        draw_roi(canvas, roi_poly, args.roi_min, args.roi_max)

        for det in rejected:
            draw_box(canvas, det["corners"], (130, 130, 130), 1)
            draw_label(canvas, det, (170, 170, 170), show_hw=False)
            rows.append({
                "frame": frame_index,
                "time_s": round(frame_index / fps, 3),
                "track_id": det["track_id"],
                "class_name": det["class_name"],
                "H_m": round(det["dims"][0], 3),
                "W_m": round(det["dims"][1], 3),
                "L_m": round(det["dims"][2], 3),
                "hull_iou": round(det["hull_iou"], 3),
                "depth_m": round(det["depth"], 2),
                "in_roi": False,
            })

        for det in accepted:
            color = COLORS[det["track_id"] % len(COLORS)]
            draw_box(canvas, det["corners"], color, 2)
            draw_label(canvas, det, color)
            rows.append({
                "frame": frame_index,
                "time_s": round(frame_index / fps, 3),
                "track_id": det["track_id"],
                "class_name": det["class_name"],
                "H_m": round(det["dims"][0], 3),
                "W_m": round(det["dims"][1], 3),
                "L_m": round(det["dims"][2], 3),
                "hull_iou": round(det["hull_iou"], 3),
                "depth_m": round(det["depth"], 2),
                "in_roi": True,
            })

        # Header + legend.
        header = np.full((40, IMAGE_W, 3), 16, np.uint8)
        cv2.putText(
            header,
            f"Cawang dash fit  f={F:.2f}  pitch={PITCH:.2f}  yaw={YAW:.2f}  "
            f"h={CAM_H:.3f} m   |   ROI {args.roi_min:.0f}-{args.roi_max:.0f} m   |   "
            f"box + H/W hanya di ROI   |   frame {frame_index}   "
            f"t={frame_index / fps:.1f}s",
            (10, 26), cv2.FONT_HERSHEY_SIMPLEX, 0.48, (235, 235, 235), 1,
            cv2.LINE_AA,
        )
        legend = ("H = tinggi atap (m)   W = lebar (m)   hijau = ROI ukur   "
                  "abu-abu = di luar ROI (tidak diukur)")
        cv2.putText(canvas, legend, (12, IMAGE_H - 14),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.52, (0, 0, 0), 3, cv2.LINE_AA)
        cv2.putText(canvas, legend, (12, IMAGE_H - 14),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.52, (240, 240, 240), 1, cv2.LINE_AA)

        composed = np.vstack([header, canvas])
        if writer is None:
            fourcc = cv2.VideoWriter_fourcc(*"mp4v")
            out_fps = max(1.0, fps / max(1, args.stride))
            writer = cv2.VideoWriter(str(out), fourcc, out_fps,
                                     (composed.shape[1], composed.shape[0]))
            if not writer.isOpened():
                raise SystemExit(f"cannot write {out}")
        writer.write(composed)
        frame_index += 1
        if processed % 20 == 0:
            print(f"frame {frame_index} processed {processed} vehicles {len(dets)}")

    cap.release()
    if writer is not None:
        writer.release()

    csv_path = out.with_suffix(".csv")
    with csv_path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=[
            "frame", "time_s", "track_id", "class_name",
            "H_m", "W_m", "L_m", "hull_iou", "depth_m", "in_roi",
        ])
        writer.writeheader()
        writer.writerows(rows)

    print(f"wrote {out}  frames={processed}  detections={len(rows)}")
    print(f"wrote {csv_path}")


if __name__ == "__main__":
    main()
