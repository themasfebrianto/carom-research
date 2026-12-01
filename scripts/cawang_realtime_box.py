#!/usr/bin/env python
"""Cawang realtime 3D-box homography demo.

Reads the confirmed Cawang dash-fit calibration (f, pitch, yaw, h), runs
YOLO-seg + tangent hull on every Nth frame, and draws:
  - the 8-corner 3D box on the camera image,
  - the ground grid and box footprints on a bird's-eye view built from H.

The camera is static, so the dash-fit pose is fixed for the whole clip.  This
is the measurement path from LearnPinhole's ``deteksi`` mode with the manual
"pose from two widths" block replaced by the Cawang dash fit.

Run with the LearnPinhole backend venv (it has ultralytics + cv2):

  D:\\Kerjaan\\LearnPinhole\\backend\\.venv\\Scripts\\python.exe ^
      scripts\\cawang_realtime_box.py --start 0 --duration 15 --stride 4

Output: out/cawang-realtime/box_homography.mp4
"""

from __future__ import annotations

import argparse
import math
import sys
import time
from pathlib import Path

import cv2
import numpy as np

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "scripts"))
sys.path.insert(0, r"D:\Kerjaan\LearnPinhole\backend")

from app.cctv_fit.box3d import corners3d, draw_wireframe  # noqa: E402
from app.cctv_fit.groundplane import GroundPlane  # noqa: E402
from app.cctv_fit.tangent_hull import fit  # noqa: E402

# Confirmed Cawang dash fit (reports/cctv-dash-test-2026-12-01 and
# reports/vehicle-anchor-ordinary: f=1082.58, pitch=2.432, yaw=0.271, h=8.876).
FOCAL_PX = 1082.58
PITCH_DEG = 2.432
YAW_DEG = 0.271
HEIGHT_M = 8.876
IMAGE_W = 1280
IMAGE_H = 720
CX = IMAGE_W / 2.0
CY = IMAGE_H / 2.0

MODEL_PATH = REPO / "out/keypoint/yolo11n-seg.pt"
DEFAULT_VIDEO = REPO / "recording cawang.mp4"
OUT_DIR = REPO / "out/cawang-realtime"

COLORS = [
    (64, 220, 255),   # amber
    (80, 220, 120),   # green
    (255, 160, 80),   # blue-ish
    (120, 120, 255),  # rose
    (220, 120, 255),  # violet
    (80, 240, 240),   # yellow
    (255, 200, 80),   # cyan
]

EDGES = (
    (0, 1), (1, 3), (3, 2), (2, 0),
    (4, 5), (5, 7), (7, 6), (6, 4),
    (0, 4), (1, 5), (2, 6), (3, 7),
)


def iou_xyxy(a, b) -> float:
    ax1, ay1, ax2, ay2 = a
    bx1, by1, bx2, by2 = b
    ix1, iy1 = max(ax1, bx1), max(ay1, by1)
    ix2, iy2 = min(ax2, bx2), min(ay2, by2)
    iw, ih = max(0.0, ix2 - ix1), max(0.0, iy2 - iy1)
    inter = iw * ih
    area_a = max(0.0, ax2 - ax1) * max(0.0, ay2 - ay1)
    area_b = max(0.0, bx2 - bx1) * max(0.0, by2 - by1)
    return inter / (area_a + area_b - inter + 1e-9)


class Track:
    __slots__ = ("track_id", "bbox", "seen", "last", "dims", "hull_iou")

    def __init__(self, track_id: int, bbox, frame_index: int):
        self.track_id = int(track_id)
        self.bbox = bbox
        self.seen = 1
        self.last = int(frame_index)
        self.dims: list[tuple[float, float, float]] = []
        self.hull_iou = 0.0


def update_tracks(tracks: dict[int, Track], detections: list[dict], frame_index: int,
                  next_id: int) -> tuple[dict[int, Track], int]:
    """Greedy IoU association, enough for a short static-camera demo."""
    used: set[int] = set()
    for det in detections:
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
            if len(track.dims) > 15:
                track.dims.pop(0)
            track.hull_iou = det["hull_iou"]
            det["track_id"] = best_id
            used.add(best_id)
        else:
            track = Track(next_id, det["bbox"], frame_index)
            track.dims.append(det["dims"])
            tracks[next_id] = track
            det["track_id"] = next_id
            used.add(next_id)
            next_id += 1
    # Expire old tracks so IDs do not leak across long occlusions.
    for track_id in [k for k, v in tracks.items() if frame_index - v.last > 12]:
        tracks.pop(track_id, None)
    return tracks, next_id


def median_dims(track: Track) -> tuple[float, float, float]:
    if not track.dims:
        return (0.0, 0.0, 0.0)
    arr = np.asarray(track.dims, dtype=float)
    return tuple(float(v) for v in np.median(arr, axis=0))


def build_bev_transform(gp: GroundPlane, size: tuple[int, int],
                        x_range: tuple[float, float],
                        y_range: tuple[float, float]) -> tuple[np.ndarray, np.ndarray]:
    """Return (M_img_to_bev, S_bev_to_world) for cv2.warpPerspective."""
    w, h = size
    sx = w / (x_range[1] - x_range[0])
    sy = h / (y_range[1] - y_range[0])
    # world = S * [bx, by, 1]
    S = np.array([[1.0 / sx, 0.0, x_range[0]],
                  [0.0, 1.0 / sy, y_range[0]],
                  [0.0, 0.0, 1.0]], dtype=float)
    # BEV -> image = H @ S; image -> BEV is its inverse.
    M = np.linalg.inv(gp.H @ S)
    return M, S


def world_to_bev(x: float, y: float, S: np.ndarray) -> tuple[int, int]:
    # Inverse of the S above, kept explicit so the drawing code cannot drift.
    bx = (x - S[0, 2]) / S[0, 0]
    by = (y - S[1, 2]) / S[1, 1]
    return int(round(bx)), int(round(by))


def draw_ground_grid(img: np.ndarray, gp: GroundPlane,
                     x_min: float, x_max: float,
                     y_min: float, y_max: float) -> None:
    """Faint 5 m / 10 m road grid in the camera view, to show H is alive."""
    overlay = img.copy()
    for x in np.arange(math.floor(x_min / 5) * 5, x_max + 0.1, 5.0):
        pts = []
        for y in np.linspace(y_min, y_max, 24):
            uv = gp.to_image(float(x), float(y), 0.0)
            if uv is not None:
                pts.append(tuple(np.round(uv).astype(int)))
        if len(pts) > 1:
            cv2.polylines(overlay, [np.array(pts, np.int32)], False, (60, 90, 90), 1, cv2.LINE_AA)
    for y in np.arange(math.floor(y_min / 10) * 10, y_max + 0.1, 10.0):
        pts = []
        for x in np.linspace(x_min, x_max, 24):
            uv = gp.to_image(float(x), float(y), 0.0)
            if uv is not None:
                pts.append(tuple(np.round(uv).astype(int)))
        if len(pts) > 1:
            cv2.polylines(overlay, [np.array(pts, np.int32)], False, (60, 90, 90), 1, cv2.LINE_AA)
    cv2.addWeighted(overlay, 0.55, img, 0.45, 0.0, img)


def draw_camera_box(img: np.ndarray, det: dict, color, emphasis: bool = True) -> None:
    uv = np.asarray(det["corners"], dtype=float)
    if uv.shape != (8, 2):
        return
    if not emphasis:
        draw_wireframe(img, uv, color=(130, 130, 130), thickness=1)
        return
    # Ground footprint, filled very lightly.
    footprint = np.round(uv[[0, 1, 3, 2]]).astype(np.int32)
    overlay = img.copy()
    cv2.fillPoly(overlay, [footprint], color)
    cv2.addWeighted(overlay, 0.12, img, 0.88, 0.0, img)
    draw_wireframe(img, uv, color=color, thickness=3)
    # A short vertical tick at the near-bottom centre.
    x1, y1, x2, y2 = det["bbox"]
    cx = int(round((x1 + x2) / 2))
    cv2.line(img, (cx, int(y2)), (cx, int(y2) - 12), color, 2, cv2.LINE_AA)
    dims = det["dims"]  # H, W, L
    text = f"#{det['track_id']} {det['class_name']}  L {dims[2]:.2f}  W {dims[1]:.2f}  H {dims[0]:.2f} m"
    ty = max(18, int(y1) - 8)
    cv2.putText(img, text, (int(x1), ty), cv2.FONT_HERSHEY_SIMPLEX, 0.55,
                (0, 0, 0), 4, cv2.LINE_AA)
    cv2.putText(img, text, (int(x1), ty), cv2.FONT_HERSHEY_SIMPLEX, 0.55,
                color, 1, cv2.LINE_AA)
    q = f"IoU {det['hull_iou']:.2f}  side {det['side_ratio']:.2f}  {det['length_source']}  z {det['depth']:.0f} m"
    cv2.putText(img, q, (int(x1), ty + 16), cv2.FONT_HERSHEY_SIMPLEX, 0.39,
                (0, 0, 0), 3, cv2.LINE_AA)
    cv2.putText(img, q, (int(x1), ty + 16), cv2.FONT_HERSHEY_SIMPLEX, 0.39,
                (230, 230, 230), 1, cv2.LINE_AA)


def choose_focus(dets: list[dict], tracks: dict[int, Track],
                 focus_id: int | None, seed_bbox) -> int | None:
    """Lock one track: a seed bbox, then the best stable car, then nearest."""
    if seed_bbox is not None and focus_id is None:
        best, best_iou = None, 0.0
        for det in dets:
            score = iou_xyxy(seed_bbox, det["bbox"])
            if score > best_iou:
                best_iou, best = score, det
        if best is not None and best_iou > 0.1:
            return int(best["track_id"])
    if focus_id is not None and focus_id in tracks:
        if any(det["track_id"] == focus_id for det in dets):
            return focus_id
        return None

    def score(det: dict) -> float:
        track = tracks.get(det["track_id"])
        seen = track.seen if track else 1
        car_bonus = 0.25 if det["class_name"] == "car" else 0.0
        width_fit = 0.25 if 1.5 <= det["dims"][1] <= 2.05 else 0.0
        depth_fit = max(0.0, 0.15 - 0.002 * abs(det["depth"] - 38.0))
        return (det["hull_iou"] + car_bonus + width_fit + depth_fit
                + 0.01 * min(seen, 10))

    candidates = [d for d in dets if d["hull_iou"] >= 0.80
                  and 20.0 <= d["depth"] <= 60.0]
    if not candidates:
        candidates = dets
    if not candidates:
        return None
    return int(max(candidates, key=score)["track_id"])


def draw_focus_panel(img: np.ndarray, det: dict, color) -> None:
    h, w, l = det["dims"]
    lines = [
        f"#{det['track_id']}  {det['class_name']}  conf {det['conf']:.2f}",
        f"L {l:.2f} m   W {w:.2f} m   H {h:.2f} m",
        f"depth {det['depth']:.1f} m   IoU {det['hull_iou']:.2f}   side {det['side_ratio']:.2f}",
        f"length source: {det['length_source']}",
    ]
    x0, y0 = 14, img.shape[0] - 112
    x1, y1 = 430, img.shape[0] - 14
    overlay = img.copy()
    cv2.rectangle(overlay, (x0, y0), (x1, y1), (10, 10, 10), -1)
    cv2.addWeighted(overlay, 0.78, img, 0.22, 0.0, img)
    cv2.rectangle(img, (x0, y0), (x1, y1), color, 2)
    for i, line in enumerate(lines):
        cv2.putText(img, line, (x0 + 10, y0 + 24 + i * 21),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.48, (240, 240, 240), 1,
                    cv2.LINE_AA)


def draw_bev(bev: np.ndarray, dets: list[dict], S: np.ndarray,
             x_range: tuple[float, float], y_range: tuple[float, float],
             focus_id: int | None = None) -> None:
    # Grid and labels.
    for x in np.arange(math.floor(x_range[0] / 5) * 5, x_range[1] + 0.1, 5.0):
        bx, _ = world_to_bev(float(x), y_range[0], S)
        cv2.line(bev, (bx, 0), (bx, bev.shape[0] - 1), (40, 60, 60), 1)
        cv2.putText(bev, f"{x:.0f}", (bx + 2, bev.shape[0] - 6),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.35, (150, 170, 170), 1, cv2.LINE_AA)
    for y in np.arange(math.floor(y_range[0] / 10) * 10, y_range[1] + 0.1, 10.0):
        _, by = world_to_bev(x_range[0], float(y), S)
        cv2.line(bev, (0, by), (bev.shape[1] - 1, by), (40, 60, 60), 1)
        cv2.putText(bev, f"{y:.0f} m", (4, by - 4),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.35, (150, 170, 170), 1, cv2.LINE_AA)
    # Camera position and viewing direction.
    cx, cy = world_to_bev(0.0, 0.0, S)
    cv2.circle(bev, (cx, cy), 5, (240, 240, 240), -1)
    cv2.line(bev, (cx, cy), (cx, max(0, cy - 35)), (240, 240, 240), 1)
    cv2.putText(bev, "camera", (cx + 7, cy + 4),
                cv2.FONT_HERSHEY_SIMPLEX, 0.38, (220, 220, 220), 1, cv2.LINE_AA)
    for det in dets:
        is_focus = det["track_id"] == focus_id
        color = COLORS[det["track_id"] % len(COLORS)] if is_focus else (120, 120, 120)
        h, w, l = det["dims"]
        x, y = det["centre"]
        # tangent hull assumes heading 0 (along +Y); footprint is axis-aligned.
        quad = np.array([
            world_to_bev(x - w / 2, y - l / 2, S),
            world_to_bev(x + w / 2, y - l / 2, S),
            world_to_bev(x + w / 2, y + l / 2, S),
            world_to_bev(x - w / 2, y + l / 2, S),
        ], np.int32)
        if is_focus:
            overlay = bev.copy()
            cv2.fillPoly(overlay, [quad], color)
            cv2.addWeighted(overlay, 0.24, bev, 0.76, 0.0, bev)
            cv2.polylines(bev, [quad], True, color, 3, cv2.LINE_AA)
            tx, ty = int(quad[:, 0].mean()), int(quad[:, 1].mean())
            cv2.putText(bev, f"#{det['track_id']}", (tx - 14, ty),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.48, (0, 0, 0), 3, cv2.LINE_AA)
            cv2.putText(bev, f"#{det['track_id']}", (tx - 14, ty),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.48, color, 1, cv2.LINE_AA)
        else:
            cv2.polylines(bev, [quad], True, color, 1, cv2.LINE_AA)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--video", default=str(DEFAULT_VIDEO))
    ap.add_argument("--model", default=str(MODEL_PATH),
                    help="YOLO-seg weights; yolo26s-seg.pt is available in LearnPinhole/models.")
    ap.add_argument("--start", type=float, default=0.0)
    ap.add_argument("--duration", type=float, default=15.0)
    ap.add_argument("--stride", type=int, default=4)
    ap.add_argument("--imgsz", type=int, default=960)
    ap.add_argument("--conf", type=float, default=0.25)
    ap.add_argument("--out", default=str(OUT_DIR / "box_homography.mp4"))
    ap.add_argument("--show", action="store_true",
                    help="Open a live OpenCV window while writing the video.")
    ap.add_argument("--focus", choices=("auto", "all"), default="auto",
                    help="auto = one tracked vehicle, all = every valid fit.")
    ap.add_argument("--seed-bbox", default=None,
                    help="x1,y1,x2,y2 of the vehicle to lock onto in the first frame.")
    args = ap.parse_args()
    seed_bbox = None
    if args.seed_bbox:
        values = [float(v) for v in args.seed_bbox.split(",")]
        if len(values) != 4:
            raise SystemExit("--seed-bbox needs x1,y1,x2,y2")
        seed_bbox = tuple(values)

    video = Path(args.video)
    if not video.exists():
        raise SystemExit(f"video not found: {video}")
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)

    from ultralytics import YOLO

    model_path = Path(args.model)
    if not model_path.exists():
        fallback = Path(r"D:\Kerjaan\LearnPinhole\models") / model_path.name
        model_path = fallback if fallback.exists() else model_path
    model = YOLO(str(model_path))
    gp = GroundPlane.from_pose(FOCAL_PX, CX, CY, PITCH_DEG, YAW_DEG, 0.0, HEIGHT_M)
    print("camera:", gp.diagnostics())

    cap = cv2.VideoCapture(str(video))
    if not cap.isOpened():
        raise SystemExit(f"cannot open {video}")
    fps = float(cap.get(cv2.CAP_PROP_FPS) or 25.0)
    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
    start_frame = int(round(args.start * fps))
    end_frame = start_frame + int(round(args.duration * fps))
    end_frame = min(end_frame, total) if total else end_frame
    cap.set(cv2.CAP_PROP_POS_FRAMES, start_frame)

    bev_w, bev_h = 480, 720
    x_range, y_range = (-2.0, 14.0), (0.0, 60.0)
    M_bev, S = build_bev_transform(gp, (bev_w, bev_h), x_range, y_range)

    writer = None
    frame_index = start_frame
    processed = 0
    det_count = 0
    fit_count = 0
    next_id = 1
    focus_id = None
    tracks: dict[int, Track] = {}
    t0 = time.time()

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
                det_count += 1
                mask = cv2.resize(result.masks.data[i].cpu().numpy(),
                                  (IMAGE_W, IMAGE_H),
                                  interpolation=cv2.INTER_NEAREST) > 0.5
                contours, _ = cv2.findContours(mask.astype(np.uint8),
                                               cv2.RETR_EXTERNAL,
                                               cv2.CHAIN_APPROX_SIMPLE)
                if not contours:
                    continue
                contour = max(contours, key=cv2.contourArea).reshape(-1, 2).astype(float)
                res = fit(contour, gp, image_size=(IMAGE_W, IMAGE_H))
                if res is None:
                    continue
                h, w, l = res.dims_hwl
                if res.is_deadzone or res.hull_iou < 0.75:
                    continue
                if not (1.2 <= w <= 3.2 and 1.0 <= h <= 4.6 and 1.5 <= l <= 22.0):
                    continue
                if not (10.0 <= res.depth_m <= 75.0):
                    continue
                fit_count += 1
                dets.append({
                    "bbox": [float(v) for v in box],
                    "class_name": name,
                    "conf": float(conf),
                    "dims": (float(h), float(w), float(l)),
                    "centre": (float(res.centre_xy[0]), float(res.centre_xy[1])),
                    "corners": np.asarray(res.corners_uv, dtype=float),
                    "hull_iou": float(res.hull_iou),
                    "side_ratio": float(res.side_ratio),
                    "length_source": res.length_source,
                    "depth": float(res.depth_m),
                })

        tracks, next_id = update_tracks(tracks, dets, frame_index, next_id)
        for det in dets:
            track = tracks.get(det["track_id"])
            if track is not None and len(track.dims) >= 3:
                det["dims"] = median_dims(track)
        if args.focus == "auto":
            focus_id = choose_focus(dets, tracks, focus_id, seed_bbox)
        else:
            focus_id = None

        canvas = frame.copy()
        draw_ground_grid(canvas, gp, -8.0, 14.0, 5.0, 60.0)
        focus_det = None
        for det in dets:
            is_focus = args.focus == "all" or det["track_id"] == focus_id
            if is_focus and focus_det is None:
                focus_det = det
            color = COLORS[det["track_id"] % len(COLORS)]
            draw_camera_box(canvas, det, color, emphasis=is_focus)
        if focus_det is not None:
            draw_focus_panel(canvas, focus_det, COLORS[focus_det["track_id"] % len(COLORS)])

        bev = cv2.warpPerspective(frame, M_bev, (bev_w, bev_h))
        bev = cv2.addWeighted(bev, 0.55, np.full_like(bev, 18), 0.45, 0.0)
        draw_bev(bev, dets, S, x_range, y_range, focus_id)

        header = np.full((40, IMAGE_W + bev_w, 3), 15, np.uint8)
        focus_text = f"focus #{focus_id}" if focus_id is not None else "focus -"
        cv2.putText(header,
                    f"Cawang dashfit  f={FOCAL_PX:.2f}  pitch={PITCH_DEG:.2f}  "
                    f"yaw={YAW_DEG:.2f}  h={HEIGHT_M:.3f} m   |   "
                    f"frame {frame_index}  {focus_text}  fits {fit_count}/{det_count}",
                    (10, 26), cv2.FONT_HERSHEY_SIMPLEX, 0.55,
                    (235, 235, 235), 1, cv2.LINE_AA)
        cv2.putText(header, "BEV via H^-1  (X right, Y forward, metres)",
                    (IMAGE_W + 10, 26), cv2.FONT_HERSHEY_SIMPLEX, 0.48,
                    (190, 210, 210), 1, cv2.LINE_AA)
        composed = np.hstack([canvas, bev])
        composed = np.vstack([header, composed])

        if writer is None:
            fourcc = cv2.VideoWriter_fourcc(*"mp4v")
            out_fps = max(1.0, fps / max(1, args.stride))
            writer = cv2.VideoWriter(str(out), fourcc, out_fps,
                                     (composed.shape[1], composed.shape[0]))
        writer.write(composed)

        if args.show:
            try:
                cv2.imshow("Cawang box homography", composed)
                if cv2.waitKey(1) & 0xFF == 27:
                    break
            except cv2.error:
                args.show = False
                print("no display; continuing headless")
        if processed % 10 == 0:
            elapsed = time.time() - t0
            print(f"frame {frame_index}  processed {processed}  "
                  f"fits {fit_count}/{det_count}  {processed / max(elapsed, 1e-9):.2f} fps")

        frame_index += 1

    cap.release()
    if writer is not None:
        writer.release()
    if args.show:
        try:
            cv2.destroyAllWindows()
        except cv2.error:
            pass
    elapsed = time.time() - t0
    print(f"wrote {out}  frames={processed}  time={elapsed:.1f}s  "
          f"fits={fit_count}/{det_count}")


if __name__ == "__main__":
    main()
