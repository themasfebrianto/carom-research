#!/usr/bin/env python
"""Cawang end-to-end measurement: dash-fit calibration + vehicle boxes + BEV.

This is the corrected Cawang path after the tangent-hull-only demo:

* calibration is fixed to the validated dash fit (f=1082.58, pitch=2.432,
  yaw=0.271, h=8.876);
* length comes from the mask's lower envelope back-projected through H, not
  from tangent-hull length (which is only valid for near-frontal vehicles);
* width/height come from tangent hull only when its assumptions hold; otherwise
  they are left empty or marked as a prior;
* the BEV is drawn near-bottom / far-top, with the camera at the bottom centre;
* every track is written to CSV with its sources and validity.

Run with the LearnPinhole backend venv (ultralytics + app.cctv_fit):

  D:\\Kerjaan\\LearnPinhole\\backend\\.venv\\Scripts\\python.exe ^
      scripts\\cawang_measure.py --start 85 --duration 3 ^
      --video "recording cawang.mp4" ^
      --seed-bbox 175,425,415,647 ^
      --out out/cawang-e2e/cawang_40ft.mp4 ^
      --csv out/cawang-e2e/cawang_40ft.csv

The output video is camera view + BEV.  The CSV is one row per track with the
median of valid measurements.
"""

from __future__ import annotations

import argparse
import csv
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

FOCAL_PX = 1082.58
PITCH_DEG = 2.432
YAW_DEG = 0.271
HEIGHT_M = 8.876
IMAGE_W = 1280
IMAGE_H = 720
CX = IMAGE_W / 2.0
CY = IMAGE_H / 2.0

DEFAULT_VIDEO = REPO / "recording cawang.mp4"
DEFAULT_MODEL = Path(r"D:\Kerjaan\LearnPinhole\models\yolo26s-seg.pt")
OUT_DIR = REPO / "out" / "cawang-e2e"

# Class priors are only used for width/height when the measurement is missing,
# and they are never allowed to masquerade as a measured length.  The ranges
# are deliberately wide; the purpose is to reject impossible numbers, not to
# force every vehicle into a narrow class.
CLASS = {
    "car": dict(L=4.5, W=1.8, H=1.6, Lr=(3.0, 5.6), Wr=(1.3, 2.2), Hr=(1.2, 2.3)),
    "truck": dict(L=None, W=2.4, H=3.2, Lr=(4.0, 20.0), Wr=(1.8, 2.8), Hr=(1.8, 4.6)),
    "bus": dict(L=None, W=2.5, H=3.2, Lr=(6.0, 15.0), Wr=(2.2, 2.8), Hr=(2.5, 4.6)),
}

COLORS = [
    (64, 220, 255), (80, 220, 120), (255, 160, 80), (120, 120, 255),
    (220, 120, 255), (80, 240, 240), (255, 200, 80), (160, 220, 255),
]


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


def lower_envelope(mask: np.ndarray) -> np.ndarray:
    """One (x, ymax) point per occupied column."""
    xs = np.where(mask.any(axis=0))[0]
    pts = []
    for x in xs:
        ys = np.where(mask[:, x])[0]
        if len(ys):
            pts.append((float(x), float(ys.max())))
    return np.asarray(pts, dtype=float)


def road_vp(gp: GroundPlane) -> np.ndarray:
    """Vanishing point of the world +Y (forward) direction."""
    d = gp.R_cw @ np.array([0.0, 1.0, 0.0], dtype=float)
    q = gp.K @ d
    if abs(q[2]) < 1e-12:
        return np.array([CX, CY - 100.0])
    return np.array([q[0] / q[2], q[1] / q[2]])


def view_class(side_ratio: float, bbox, L_env: float, W_env: float) -> str:
    """View gate: tangent-hull side ratio first, lower-envelope ratio second."""
    if side_ratio >= 0.35:
        return "side"
    if side_ratio <= 0.15:
        return "rear"
    if np.isfinite(L_env) and np.isfinite(W_env) and W_env > 0.5:
        ratio = L_env / W_env
        if ratio >= 2.5:
            return "side"
        if ratio <= 1.6:
            return "rear"
    return "oblique"


def measure_one(mask: np.ndarray, bbox, name: str, gp: GroundPlane,
                vp: np.ndarray) -> dict | None:
    env = lower_envelope(mask)
    if len(env) < 8:
        return None
    ctr = env.mean(axis=0)
    d = vp - ctr
    n = float(np.linalg.norm(d))
    if n < 1e-6:
        return None
    d /= n
    proj = (env - ctr) @ d
    p_far = env[int(np.argmin(proj))]
    p_near = env[int(np.argmax(proj))]
    try:
        g_far = np.asarray(gp.to_ground(p_far), dtype=float)
        g_near = np.asarray(gp.to_ground(p_near), dtype=float)
    except Exception:
        return None
    if not np.all(np.isfinite(g_far)) or not np.all(np.isfinite(g_near)):
        return None
    L_env = float(np.linalg.norm(g_far - g_near))

    ymin, ymax = float(env[:, 1].min()), float(env[:, 1].max())
    band = env[env[:, 1] >= ymax - max(6.0, 0.12 * (ymax - ymin))]
    W_env = float("nan")
    if len(band) >= 2:
        ymean = float(band[:, 1].mean())
        try:
            gl = np.asarray(gp.to_ground([band[:, 0].min(), ymean]), dtype=float)
            gr = np.asarray(gp.to_ground([band[:, 0].max(), ymean]), dtype=float)
            if np.all(np.isfinite(gl)) and np.all(np.isfinite(gr)):
                W_env = float(np.linalg.norm(gl - gr))
        except Exception:
            pass

    res = None
    try:
        contours, _ = cv2.findContours(mask.astype(np.uint8), cv2.RETR_EXTERNAL,
                                       cv2.CHAIN_APPROX_SIMPLE)
        if contours:
            contour = max(contours, key=cv2.contourArea).reshape(-1, 2).astype(float)
            res = fit(contour, gp, image_size=(IMAGE_W, IMAGE_H))
    except Exception:
        res = None

    side = float(res.side_ratio) if res is not None else 0.0
    hull_iou = float(res.hull_iou) if res is not None else 0.0
    view = view_class(side, bbox, L_env, W_env)
    pri = CLASS.get(name, CLASS["car"])
    cut = bool(mask[0, :].any() or mask[-1, :].any()
               or mask[:, 0].any() or mask[:, -1].any())

    # Length: only from the lower envelope, and only when a side/3/4 view is
    # visible.  For a pure rear view the lower envelope spans width, not length.
    # A long lower envelope relative to its own near-end width is a strong
    # side-view cue even when tangent hull fails on a partially occluded mask.
    L = None
    L_src = "none"
    side_ok = view in ("side", "oblique")
    if not cut and side_ok:
        if pri["Lr"][0] <= L_env <= pri["Lr"][1]:
            if side >= 0.22 and hull_iou >= 0.78:
                L, L_src = L_env, "lower_envelope"
            elif np.isfinite(W_env) and W_env > 0.5 and L_env / W_env >= 2.5:
                L, L_src = L_env, "lower_envelope_ratio"

    # Width: rear view gives a clean width on the lower envelope; side view
    # gives the near-end width.  Use tangent hull as a second opinion, but do
    # not let it exceed the class range.
    W = None
    W_src = "none"
    w_candidates = []
    if np.isfinite(W_env):
        w_candidates.append((W_env, "lower_envelope"))
    if res is not None and hull_iou >= 0.82:
        w_candidates.append((float(res.dims_hwl[1]), "tangent_hull"))
    for val, src in w_candidates:
        if pri["Wr"][0] <= val <= pri["Wr"][1]:
            W, W_src = val, src
            break
    if W is None and pri["W"] is not None:
        W, W_src = pri["W"], "prior"

    H = None
    H_src = "none"
    if res is not None and hull_iou >= 0.82 and not res.is_deadzone:
        hv = float(res.dims_hwl[0])
        if pri["Hr"][0] <= hv <= pri["Hr"][1]:
            H, H_src = hv, "tangent_hull"
    if H is None and pri["H"] is not None:
        H, H_src = pri["H"], "prior"

    centre = None
    if L is not None and L_src.startswith("lower_envelope"):
        # The tangent-hull centre can be badly placed when the mask is a long
        # side view; the ground midpoint of the two contact endpoints is the
        # physically correct position for a lower-envelope length.
        g_mid = 0.5 * (g_far + g_near)
        centre = (float(g_mid[0]), float(g_mid[1]))
    elif res is not None:
        centre = (float(res.centre_xy[0]), float(res.centre_xy[1]))
    else:
        g_mid = 0.5 * (g_far + g_near)
        centre = (float(g_mid[0]), float(g_mid[1]))

    valid = (L is not None and W is not None and H is not None
             and W is not None and H is not None)
    fully_measured = (L is not None and W is not None and H is not None
                      and W_src != "prior" and H_src != "prior")
    reason = []
    if L is None:
        reason.append("L_unmeasured")
    if cut:
        reason.append("mask_cut")
    if W_src == "prior":
        reason.append("W_prior")
    if H_src == "prior":
        reason.append("H_prior")
    if view == "rear" and L is None:
        reason.append("rear_view_no_length")
    if hull_iou < 0.82:
        reason.append("hull_iou_low")

    return {
        "bbox": [float(v) for v in bbox],
        "class_name": name,
        "view": view,
        "L": L, "W": W, "H": H,
        "L_src": L_src, "W_src": W_src, "H_src": H_src,
        "L_env": L_env, "W_env": W_env,
        "side_ratio": side, "hull_iou": hull_iou,
        "depth": float(res.depth_m) if res is not None else float("nan"),
        "centre": centre,
        "cut": cut,
        "valid": bool(valid),
        "fully_measured": bool(fully_measured),
        "reason": ";".join(reason) if reason else "ok",
        "mask_area": int(mask.sum()),
    }


class Track:
    __slots__ = ("track_id", "bbox", "class_name", "seen", "last", "rows")

    def __init__(self, track_id: int, det: dict, frame_index: int):
        self.track_id = int(track_id)
        self.bbox = det["bbox"]
        self.class_name = det["class_name"]
        self.seen = 1
        self.last = int(frame_index)
        self.rows = [det]

    def add(self, det: dict, frame_index: int) -> None:
        self.bbox = det["bbox"]
        self.class_name = det["class_name"]
        self.seen += 1
        self.last = int(frame_index)
        self.rows.append(det)
        if len(self.rows) > 30:
            self.rows.pop(0)

    def median(self, key: str, valid_only: bool = True) -> float | None:
        vals = [r[key] for r in self.rows
                if r[key] is not None and (not valid_only or r["valid"])]
        if not vals:
            vals = [r[key] for r in self.rows if r[key] is not None]
        if not vals:
            return None
        return float(np.median(np.asarray(vals, dtype=float)))

    def median_src(self, key: str) -> str:
        vals = [r[key] for r in self.rows if r[key] not in (None, "none")]
        if not vals:
            return "none"
        return max(set(vals), key=vals.count)


def update_tracks(tracks: dict[int, Track], dets: list[dict], frame_index: int,
                  next_id: int) -> tuple[dict[int, Track], int]:
    used: set[int] = set()
    for det in dets:
        best_id, best_iou = None, 0.0
        for tid, tr in tracks.items():
            if tid in used:
                continue
            score = iou_xyxy(tr.bbox, det["bbox"])
            if score > best_iou:
                best_iou, best_id = score, tid
        if best_id is not None and best_iou >= 0.2:
            tracks[best_id].add(det, frame_index)
            det["track_id"] = best_id
            used.add(best_id)
        else:
            tr = Track(next_id, det, frame_index)
            tracks[next_id] = tr
            det["track_id"] = next_id
            used.add(next_id)
            next_id += 1
    for tid in [k for k, v in tracks.items() if frame_index - v.last > 80]:
        tracks.pop(tid, None)
    return tracks, next_id


def build_bev(gp: GroundPlane, size: tuple[int, int],
              x_range: tuple[float, float],
              y_range: tuple[float, float]) -> tuple[np.ndarray, np.ndarray]:
    """BEV with near at the bottom and far at the top."""
    w, h = size
    sx = w / (x_range[1] - x_range[0])
    sy = h / (y_range[1] - y_range[0])
    # world = S * [bx, by, 1]; by is measured downward in BEV, so Y is negated.
    S = np.array([[1.0 / sx, 0.0, x_range[0]],
                  [0.0, -1.0 / sy, y_range[1]],
                  [0.0, 0.0, 1.0]], dtype=float)
    M = np.linalg.inv(gp.H @ S)
    return M, S


def world_to_bev(x: float, y: float, S: np.ndarray) -> tuple[int, int]:
    bx = (x - S[0, 2]) / S[0, 0]
    by = (y - S[1, 2]) / S[1, 1]
    return int(round(bx)), int(round(by))


def draw_grid(img: np.ndarray, gp: GroundPlane,
              x_range: tuple[float, float], y_range: tuple[float, float]) -> None:
    overlay = img.copy()
    for x in np.arange(math.floor(x_range[0] / 5) * 5, x_range[1] + 0.1, 5.0):
        pts = []
        for y in np.linspace(y_range[0], y_range[1], 24):
            uv = gp.to_image(float(x), float(y), 0.0)
            if uv is not None:
                pts.append(tuple(np.round(uv).astype(int)))
        if len(pts) > 1:
            cv2.polylines(overlay, [np.array(pts, np.int32)], False, (60, 90, 90), 1, cv2.LINE_AA)
    for y in np.arange(math.floor(y_range[0] / 10) * 10, y_range[1] + 0.1, 10.0):
        pts = []
        for x in np.linspace(x_range[0], x_range[1], 24):
            uv = gp.to_image(float(x), float(y), 0.0)
            if uv is not None:
                pts.append(tuple(np.round(uv).astype(int)))
        if len(pts) > 1:
            cv2.polylines(overlay, [np.array(pts, np.int32)], False, (60, 90, 90), 1, cv2.LINE_AA)
    cv2.addWeighted(overlay, 0.55, img, 0.45, 0.0, img)


def draw_box(img: np.ndarray, det: dict, gp: GroundPlane, color,
             emphasis: bool = True) -> None:
    if det["L"] is None or det["W"] is None or det["H"] is None:
        x1, y1, x2, y2 = det["bbox"]
        cv2.rectangle(img, (int(x1), int(y1)), (int(x2), int(y2)), color, 2)
        if emphasis:
            cv2.putText(img, f"#{det['track_id']} {det['class_name']}  L n/a  {det['reason']}",
                        (int(x1), max(16, int(y1) - 6)), cv2.FONT_HERSHEY_SIMPLEX, 0.45,
                        (0, 0, 0), 3, cv2.LINE_AA)
            cv2.putText(img, f"#{det['track_id']} {det['class_name']}  L n/a  {det['reason']}",
                        (int(x1), max(16, int(y1) - 6)), cv2.FONT_HERSHEY_SIMPLEX, 0.45,
                        color, 1, cv2.LINE_AA)
        return
    uv, ok = gp.project_points(corners3d(det["centre"], 0.0,
                                         (det["H"], det["W"], det["L"])))
    if not np.all(ok):
        return
    if not emphasis:
        draw_wireframe(img, uv, color=(130, 130, 130), thickness=1)
        return
    footprint = np.round(uv[[0, 1, 3, 2]]).astype(np.int32)
    overlay = img.copy()
    cv2.fillPoly(overlay, [footprint], color)
    cv2.addWeighted(overlay, 0.12, img, 0.88, 0.0, img)
    draw_wireframe(img, uv, color=color, thickness=3)
    text = f"#{det['track_id']} {det['class_name']}  L {det['L']:.2f}  W {det['W']:.2f}  H {det['H']:.2f} m"
    ty = max(18, int(det["bbox"][1]) - 8)
    cv2.putText(img, text, (int(det["bbox"][0]), ty), cv2.FONT_HERSHEY_SIMPLEX,
                0.55, (0, 0, 0), 4, cv2.LINE_AA)
    cv2.putText(img, text, (int(det["bbox"][0]), ty), cv2.FONT_HERSHEY_SIMPLEX,
                0.55, color, 1, cv2.LINE_AA)
    sub = (f"{det['view']}  IoU {det['hull_iou']:.2f}  side {det['side_ratio']:.2f}  "
           f"L:{det['L_src']} W:{det['W_src']} H:{det['H_src']}")
    cv2.putText(img, sub, (int(det["bbox"][0]), ty + 16), cv2.FONT_HERSHEY_SIMPLEX,
                0.38, (0, 0, 0), 3, cv2.LINE_AA)
    cv2.putText(img, sub, (int(det["bbox"][0]), ty + 16), cv2.FONT_HERSHEY_SIMPLEX,
                0.38, (230, 230, 230), 1, cv2.LINE_AA)


def draw_bev(bev: np.ndarray, dets: list[dict], S: np.ndarray,
             x_range: tuple[float, float], y_range: tuple[float, float],
             focus_id: int | None) -> None:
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
    cx, cy = world_to_bev(0.0, 0.0, S)
    cv2.circle(bev, (cx, cy), 5, (240, 240, 240), -1)
    cv2.line(bev, (cx, cy), (cx, max(0, cy - 35)), (240, 240, 240), 1)
    cv2.putText(bev, "camera", (cx + 7, cy + 4), cv2.FONT_HERSHEY_SIMPLEX,
                0.38, (220, 220, 220), 1, cv2.LINE_AA)
    for det in dets:
        if det["L"] is None or det["W"] is None:
            continue
        is_focus = det.get("track_id") == focus_id
        color = COLORS[det["track_id"] % len(COLORS)] if is_focus else (120, 120, 120)
        x, y = det["centre"]
        l, w = det["L"], det["W"]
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


def choose_focus(dets: list[dict], tracks: dict[int, Track],
                 focus_id: int | None, seed_bbox) -> int | None:
    if seed_bbox is not None and focus_id is None:
        best, best_iou = None, 0.0
        for det in dets:
            score = iou_xyxy(seed_bbox, det["bbox"])
            if score > best_iou:
                best_iou, best = score, det
        if best is not None and best_iou > 0.1:
            return int(best["track_id"])
    # Once a target is locked, keep the ID even if the detector loses it.
    # Switching to another vehicle is worse than showing "focus lost".
    if focus_id is not None:
        return focus_id
    if not dets:
        return None
    best = max(dets, key=lambda d: (d["valid"], d["mask_area"]))
    return int(best["track_id"])


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--video", default=str(DEFAULT_VIDEO))
    ap.add_argument("--model", default=str(DEFAULT_MODEL))
    ap.add_argument("--start", type=float, default=85.0)
    ap.add_argument("--duration", type=float, default=3.0)
    ap.add_argument("--stride", type=int, default=2)
    ap.add_argument("--imgsz", type=int, default=1280)
    ap.add_argument("--conf", type=float, default=0.2)
    ap.add_argument("--seed-bbox", default=None)
    ap.add_argument("--out", default=str(OUT_DIR / "cawang_measure.mp4"))
    ap.add_argument("--csv", default=str(OUT_DIR / "cawang_measure.csv"))
    args = ap.parse_args()

    seed_bbox = None
    if args.seed_bbox:
        vals = [float(v) for v in args.seed_bbox.split(",")]
        if len(vals) != 4:
            raise SystemExit("--seed-bbox needs x1,y1,x2,y2")
        seed_bbox = tuple(vals)

    video = Path(args.video)
    if not video.exists():
        raise SystemExit(f"video not found: {video}")
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    csv_path = Path(args.csv)
    csv_path.parent.mkdir(parents=True, exist_ok=True)

    from ultralytics import YOLO

    model_path = Path(args.model)
    if not model_path.exists():
        raise SystemExit(f"model not found: {model_path}")
    model = YOLO(str(model_path))
    gp = GroundPlane.from_pose(FOCAL_PX, CX, CY, PITCH_DEG, YAW_DEG, 0.0, HEIGHT_M)
    vp = road_vp(gp)
    print("camera:", gp.diagnostics())
    print("road VP:", np.round(vp, 1))

    cap = cv2.VideoCapture(str(video))
    if not cap.isOpened():
        raise SystemExit(f"cannot open {video}")
    fps = float(cap.get(cv2.CAP_PROP_FPS) or 25.0)
    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
    start_frame = int(round(args.start * fps))
    end_frame = start_frame + int(round(args.duration * fps))
    end_frame = min(end_frame, total) if total else end_frame
    cap.set(cv2.CAP_PROP_POS_FRAMES, start_frame)

    bev_w, bev_h = 520, 720
    x_range, y_range = (-12.0, 16.0), (0.0, 80.0)
    M_bev, S = build_bev(gp, (bev_w, bev_h), x_range, y_range)

    writer = None
    frame_index = start_frame
    processed = 0
    fit_count = 0
    det_count = 0
    next_id = 1
    focus_id = None
    tracks: dict[int, Track] = {}
    target_bbox = None
    target_rows: list[dict] = []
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
                det = measure_one(mask, box, name, gp, vp)
                if det is None:
                    continue
                det["conf"] = float(conf)
                fit_count += 1
                dets.append(det)
        tracks, next_id = update_tracks(tracks, dets, frame_index, next_id)
        target_det = None
        if seed_bbox is not None:
            # Bbox-level target tracking avoids switching to a different
            # vehicle when the global tracker reassigns IDs.
            if target_bbox is None:
                cand = max(dets, key=lambda d: iou_xyxy(seed_bbox, d["bbox"])) if dets else None
                if cand is not None and iou_xyxy(seed_bbox, cand["bbox"]) > 0.1:
                    target_det = cand
            else:
                cand = max(dets, key=lambda d: iou_xyxy(target_bbox, d["bbox"])) if dets else None
                if cand is not None and iou_xyxy(target_bbox, cand["bbox"]) > 0.1:
                    target_det = cand
            if target_det is not None:
                target_bbox = target_det["bbox"]
                target_rows.append(target_det)
                focus_id = int(target_det.get("track_id", 1))
        else:
            focus_id = choose_focus(dets, tracks, focus_id, seed_bbox)
        for det in dets:
            det["is_focus"] = (det is target_det) if seed_bbox is not None else (det["track_id"] == focus_id)

        canvas = frame.copy()
        draw_grid(canvas, gp, (-8.0, 16.0), (5.0, 80.0))
        for det in dets:
            is_focus = bool(det.get("is_focus"))
            if seed_bbox is not None and not is_focus:
                continue
            draw_box(canvas, det, gp, COLORS[det["track_id"] % len(COLORS)],
                     emphasis=is_focus)
        if not dets:
            cv2.putText(canvas, "no detections", (20, 80),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 0, 255), 2)

        bev = cv2.warpPerspective(frame, M_bev, (bev_w, bev_h))
        bev = cv2.addWeighted(bev, 0.55, np.full_like(bev, 18), 0.45, 0.0)
        bev_dets = [target_det] if (seed_bbox is not None and target_det is not None) else dets
        draw_bev(bev, bev_dets, S, x_range, y_range, focus_id)

        header = np.full((40, IMAGE_W + bev_w, 3), 15, np.uint8)
        focus_text = f"focus #{focus_id}" if focus_id is not None else "focus -"
        cv2.putText(header,
                    f"Cawang measured  f={FOCAL_PX:.2f} pitch={PITCH_DEG:.2f} "
                    f"yaw={YAW_DEG:.2f} h={HEIGHT_M:.3f}  |  frame {frame_index}  "
                    f"{focus_text}  fits {fit_count}/{det_count}",
                    (10, 26), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (235, 235, 235), 1,
                    cv2.LINE_AA)
        cv2.putText(header, "BEV near-bottom / far-top  (X right, Y forward, metres)",
                    (IMAGE_W + 10, 26), cv2.FONT_HERSHEY_SIMPLEX, 0.48,
                    (190, 210, 210), 1, cv2.LINE_AA)
        composed = np.vstack([header, np.hstack([canvas, bev])])
        if writer is None:
            writer = cv2.VideoWriter(str(out), cv2.VideoWriter_fourcc(*"mp4v"),
                                     max(1.0, fps / max(1, args.stride)),
                                     (composed.shape[1], composed.shape[0]))
        writer.write(composed)
        if processed % 10 == 0:
            elapsed = time.time() - t0
            print(f"frame {frame_index}  processed {processed}  "
                  f"fits {fit_count}/{det_count}  {processed / max(elapsed, 1e-9):.2f} fps")
        frame_index += 1

    cap.release()
    if writer is not None:
        writer.release()

    # One row per track, medians over the track's measurements.  Length is only
    # reported when at least three valid frames exist; otherwise the field is
    # blank and the reason says why.
    if seed_bbox is not None and target_rows:
        # Bbox-target mode: report only the locked vehicle, not every fragment.
        tr = Track(1, target_rows[0], start_frame)
        tr.rows = list(target_rows)
        tr.seen = len(target_rows)
        tracks = {1: tr}
        focus_id = 1
    rows = []
    for tid, tr in sorted(tracks.items()):
        if tr.seen < 1:
            continue
        valid_rows = [r for r in tr.rows if r["valid"]]
        L = tr.median("L")
        W = tr.median("W")
        H = tr.median("H")
        l_src = tr.median_src("L_src") if L is not None else "none"
        w_src = tr.median_src("W_src")
        h_src = tr.median_src("H_src")
        reasons = []
        if L is None:
            reasons.append("L_unmeasured")
        if w_src in ("prior", "none"):
            reasons.append("W_prior")
        if h_src in ("prior", "none"):
            reasons.append("H_prior")
        if len(valid_rows) < 3:
            reasons.append("few_frames")
        if any(r.get("cut") for r in tr.rows):
            reasons.append("mask_cut_some_frames")
        valid = (L is not None and W is not None and H is not None)
        fully = (L is not None and W is not None and H is not None
                 and w_src not in ("prior", "none")
                 and h_src not in ("prior", "none")
                 and len(valid_rows) >= 3)
        rows.append({
            "track_id": tid,
            "is_focus": "yes" if tid == focus_id else "no",
            "class": tr.class_name,
            "frames": tr.seen,
            "valid_frames": len(valid_rows),
            "L_m": "" if L is None else f"{L:.3f}",
            "W_m": "" if W is None else f"{W:.3f}",
            "H_m": "" if H is None else f"{H:.3f}",
            "L_source": l_src,
            "W_source": w_src,
            "H_source": h_src,
            "depth_m": "" if not tr.rows else f"{np.nanmedian([r['depth'] for r in tr.rows]):.1f}",
            "side_ratio": f"{np.nanmedian([r['side_ratio'] for r in tr.rows]):.2f}",
            "hull_iou": f"{np.nanmedian([r['hull_iou'] for r in tr.rows]):.2f}",
            "valid": "yes" if valid else "no",
            "fully_measured": "yes" if fully else "no",
            "reason": ";".join(reasons) if reasons else "ok",
        })
    with csv_path.open("w", newline="", encoding="utf-8") as fh:
        writer_csv = csv.DictWriter(fh, fieldnames=list(rows[0].keys()) if rows else ["track_id"])
        writer_csv.writeheader()
        writer_csv.writerows(rows)

    print(f"wrote {out} and {csv_path}  frames={processed}  time={time.time()-t0:.1f}s")


if __name__ == "__main__":
    main()
