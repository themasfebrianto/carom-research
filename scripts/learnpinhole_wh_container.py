#!/usr/bin/env python
"""W/H check for the blue container in LearnPinhole's test clip.

Two measurements, because the container is not a clean box at 480p:

* container W: 3D box fit with the ISO height fixed (2.591 m), the method
  already used in docs/uji-video/container-learnpinhole.  This reproduces the
  stable W ~2.48 m reading.
* container H: a rear-face rectangle fit with no length.  It is reported as a
  negative/ambiguous result: a physically plausible chassis height (1.1-1.2 m)
  gives a poor mask IoU, while a free chassis height runs to 2.2 m.  The left
  carriageway therefore is not on the same ground plane as the calibration.

Run with the geoenv Python (scipy + cv2):

  C:\\Users\\omega\\AppData\\Local\\Temp\\opencode\\geoenv\\Scripts\\python.exe ^
      scripts\\learnpinhole_wh_container.py

Outputs:
  out/learnpinhole-wh/container/container_fit.json
  out/learnpinhole-wh/container/container_w_overlay.png
  out/learnpinhole-wh/container/container_h_overlay.png
"""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import cv2
import numpy as np
from scipy.optimize import differential_evolution

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, r"D:\Kerjaan\LearnPinhole\backend")

from app.cctv_fit.box3d import corners3d  # noqa: E402
from app.cctv_fit.groundplane import GroundPlane  # noqa: E402

VIDEO = Path(r"D:\Kerjaan\LearnPinhole\frontend\public\videos\clip-test-pengukuran.mp4")
OUT = REPO / "out/learnpinhole-wh/container"

F, CX, CY = 501.814, 240.0, 180.0
PITCH, YAW, ROLL, CAM_H = 4.8992, -1.6345, 0.2736, 6.6763
FRAME_TIME = 7.5
IMAGE_W, IMAGE_H = 480, 360

# Same quad used by the earlier container-learnpinhole fit (blue box only).
QUAD_BLUE = np.array([[58, 176], [137, 180], [137, 222], [58, 224]], dtype=np.float32)
# Rear/side rectangle of the blue box, measured on the 480x360 frame.  Used
# only for the H attempt; it is not a clean container-only boundary.
QUAD_FACE = np.array([[75, 164], [130, 168], [130, 221], [75, 222]], dtype=np.float32)

GP = GroundPlane.from_pose(F, CX, CY, PITCH, YAW, ROLL, CAM_H)


def mask_from_quad(quad: np.ndarray) -> np.ndarray:
    mask = np.zeros((IMAGE_H, IMAGE_W), np.uint8)
    cv2.fillPoly(mask, [quad.astype(np.int32)], 1)
    return mask.astype(bool)


def project_box(X, Y, Z0, yaw_deg, L, W, H) -> np.ndarray | None:
    corners = corners3d((float(X), float(Y)), float(yaw_deg),
                        (float(H), float(W), float(L)))
    corners[:, 2] += float(Z0)
    uv, ok = GP.project_points(corners)
    if not np.all(ok):
        return None
    return uv


def project_face(X, Y, Z0, yaw_deg, W, H) -> np.ndarray | None:
    yaw = math.radians(float(yaw_deg))
    half = 0.5 * float(W)
    pts = []
    for dz in (0.0, float(H)):
        for sx in (-1.0, 1.0):
            pts.append([
                float(X) + sx * half * math.cos(yaw),
                float(Y) + sx * half * math.sin(yaw),
                float(Z0) + dz,
            ])
    uv, ok = GP.project_points(np.asarray(pts, dtype=float))
    if not np.all(ok):
        return None
    return uv


def mask_iou(pred: np.ndarray, obs: np.ndarray) -> float:
    inter = np.logical_and(pred, obs).sum()
    union = np.logical_or(pred, obs).sum()
    return float(inter / union) if union else 0.0


def fill_hull(uv: np.ndarray) -> np.ndarray:
    pred = np.zeros((IMAGE_H, IMAGE_W), np.uint8)
    cv2.fillPoly(pred, [cv2.convexHull(uv.astype(np.float32)).astype(np.int32)], 1)
    return pred > 0


def fit_box_h_fixed(obs, h_fixed=2.591, seeds=5):
    def objective(p):
        X, Y, Z0, yaw, L, W = p
        uv = project_box(X, Y, Z0, math.degrees(yaw), L, W, h_fixed)
        if uv is None:
            return 1.0
        return 1.0 - mask_iou(fill_hull(uv), obs)

    bounds = [
        (-20.0, 0.0),
        (20.0, 50.0),
        (0.8, 1.6),
        (-0.4, 0.4),
        (4.0, 13.0),
        (2.1, 2.8),
    ]
    rows = []
    for seed in range(seeds):
        res = differential_evolution(
            objective, bounds, seed=seed, maxiter=140, popsize=16,
            tol=1e-3, polish=True, workers=1,
        )
        X, Y, Z0, yaw, L, W = res.x
        uv = project_box(X, Y, Z0, math.degrees(yaw), L, W, h_fixed)
        rows.append(dict(
            seed=seed, X_m=float(X), Y_m=float(Y), Z0_m=float(Z0),
            yaw_deg=math.degrees(float(yaw)), L_m=float(L), W_m=float(W),
            H_m=float(h_fixed), iou=float(mask_iou(fill_hull(uv), obs)),
        ))
    rows.sort(key=lambda r: r["iou"], reverse=True)
    return dict(best=rows[0], runs=rows)


def fit_face(obs, z0_fixed=None, seeds=5):
    def objective(p):
        if z0_fixed is None:
            X, Y, Z0, yaw, W, H = p
        else:
            X, Y, yaw, W, H = p
            Z0 = z0_fixed
        uv = project_face(X, Y, Z0, math.degrees(yaw), W, H)
        if uv is None:
            return 1.0
        return 1.0 - mask_iou(fill_hull(uv), obs)

    bounds = [
        (-20.0, 0.0),
        (15.0, 40.0),
        (-0.30, 0.30),
        (2.1, 2.8),
        (2.3, 3.0),
    ]
    if z0_fixed is None:
        bounds.insert(2, (0.9, 1.4))
    rows = []
    for seed in range(seeds):
        res = differential_evolution(
            objective, bounds, seed=seed, maxiter=140, popsize=18,
            tol=1e-3, polish=True, workers=1,
        )
        if z0_fixed is None:
            X, Y, Z0, yaw, W, H = res.x
        else:
            X, Y, yaw, W, H = res.x
            Z0 = z0_fixed
        uv = project_face(X, Y, Z0, math.degrees(yaw), W, H)
        rows.append(dict(
            seed=seed, X_m=float(X), Y_m=float(Y), Z0_m=float(Z0),
            yaw_deg=math.degrees(float(yaw)), W_m=float(W), H_m=float(H),
            iou=float(mask_iou(fill_hull(uv), obs)),
        ))
    rows.sort(key=lambda r: r["iou"], reverse=True)
    return dict(best=rows[0], runs=rows)


def read_frame():
    cap = cv2.VideoCapture(str(VIDEO))
    fps = float(cap.get(cv2.CAP_PROP_FPS) or 20.0)
    cap.set(cv2.CAP_PROP_POS_FRAMES, int(round(FRAME_TIME * fps)))
    ok, frame = cap.read()
    cap.release()
    if not ok:
        raise ValueError("frame container tidak terbaca")
    return frame


def draw(frame, obs_quad, uv, text, path):
    canvas = frame.copy()
    cv2.polylines(canvas, [obs_quad.astype(np.int32)], True, (80, 220, 80), 1, cv2.LINE_AA)
    if uv is not None:
        cv2.polylines(canvas, [cv2.convexHull(uv.astype(np.float32)).astype(np.int32)],
                      True, (0, 220, 255), 1, cv2.LINE_AA)
    cv2.putText(canvas, text, (8, 18), cv2.FONT_HERSHEY_SIMPLEX, 0.45,
                (0, 0, 0), 3, cv2.LINE_AA)
    cv2.putText(canvas, text, (8, 18), cv2.FONT_HERSHEY_SIMPLEX, 0.45,
                (255, 255, 255), 1, cv2.LINE_AA)
    cv2.imwrite(str(path), cv2.resize(canvas, None, fx=4.0, fy=4.0,
                                      interpolation=cv2.INTER_NEAREST))


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    frame = read_frame()

    # W: reproduce the 3D-box reading with ISO height fixed.
    obs_box = mask_from_quad(QUAD_BLUE)
    box = fit_box_h_fixed(obs_box)
    b = box["best"]
    uv_box = project_box(b["X_m"], b["Y_m"], b["Z0_m"], b["yaw_deg"],
                         b["L_m"], b["W_m"], b["H_m"])
    draw(frame, QUAD_BLUE, uv_box,
         f"3D box H fixed  W {b['W_m']:.2f}  L {b['L_m']:.2f}  IoU {b['iou']:.3f}",
         OUT / "container_w_overlay.png")

    # H attempt: rear-face rectangle, no length.  Report the physical-Z0 and
    # free-Z0 variants; the gap is the point.
    obs_face = mask_from_quad(QUAD_FACE)
    faces = [
        dict(case="z0_free_0.9_1.4", result=fit_face(obs_face, z0_fixed=None)),
        dict(case="z0_1.10", result=fit_face(obs_face, z0_fixed=1.10)),
        dict(case="z0_1.15", result=fit_face(obs_face, z0_fixed=1.15)),
        dict(case="z0_1.20", result=fit_face(obs_face, z0_fixed=1.20)),
    ]
    face_primary = next(c for c in faces if c["case"] == "z0_1.15")["result"]["best"]
    uv_face = project_face(face_primary["X_m"], face_primary["Y_m"],
                           face_primary["Z0_m"], face_primary["yaw_deg"],
                           face_primary["W_m"], face_primary["H_m"])
    draw(frame, QUAD_FACE, uv_face,
         f"rear face Z0=1.15  W {face_primary['W_m']:.2f}  H {face_primary['H_m']:.2f}  "
         f"IoU {face_primary['iou']:.3f}",
         OUT / "container_h_overlay.png")

    payload = dict(
        video=str(VIDEO),
        frame_time=FRAME_TIME,
        pose=dict(f=F, cx=CX, cy=CY, pitch=PITCH, yaw=YAW, roll=ROLL, height=CAM_H),
        quads=dict(blue=QUAD_BLUE.astype(int).tolist(),
                   face=QUAD_FACE.astype(int).tolist()),
        iso_20ft=dict(W=2.438, H=2.591),
        container_w=dict(
            method="3D box, H=2.591 fixed",
            best=box["best"],
            runs=box["runs"],
        ),
        face_attempt=dict(
            method="rear-face rectangle, no length",
            cases=[dict(case=c["case"], best=c["result"]["best"],
                        runs=c["result"]["runs"]) for c in faces],
        ),
    )
    (OUT / "container_fit.json").write_text(json.dumps(payload, indent=2),
                                            encoding="utf-8")

    print(f"container W (H fixed): W={b['W_m']:.3f} L={b['L_m']:.3f} "
          f"Z0={b['Z0_m']:.3f} IoU={b['iou']:.3f}")
    for case in faces:
        f = case["result"]["best"]
        print(f"face {case['case']:16s} W={f['W_m']:.3f} H={f['H_m']:.3f} "
              f"Z0={f['Z0_m']:.3f} IoU={f['iou']:.3f}")
    print(f"wrote {OUT / 'container_fit.json'}")


if __name__ == "__main__":
    main()
