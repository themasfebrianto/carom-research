#!/usr/bin/env python
"""Grid search camera f/h for UrbanOmniDetect-2 corners, per-frame pose free.

For each camera candidate, fit X/Y/yaw per frame with the camera fixed.  This
avoids the local minima of the full 10-parameter bundle.
"""

from __future__ import annotations

import argparse
import itertools
import json
import math
from pathlib import Path

import numpy as np
from scipy.optimize import least_squares

from box_pnp_known_dims import box_corners
from svld_box_calib import project

OUT = Path(__file__).resolve().parents[1] / "out" / "vehicle_anchor_scan" / "urbanomnidetect"

FRAMES = {
    "t0": {
        "ground": [[301.9, 410.3], [348.3, 381.4], [397.1, 385.3], [363.5, 415.5]],
        "top": [[301.8, 347.5], [347.9, 331.7], [397.3, 332.0], [364.3, 349.1]],
    },
    "t0.4": {
        "ground": [[176.1, 519.8], [239.7, 471.1], [308.4, 476.2], [260.2, 526.7]],
        "top": [[173.7, 432.0], [238.6, 405.0], [308.1, 408.9], [259.0, 437.5]],
    },
    "t0.8": {
        "ground": [[0.0, 733.5], [66.2, 633.6], [146.7, 641.1], [45.7, 745.9]],
        "top": [[0.0, 620.1], [65.1, 549.1], [147.6, 556.9], [45.8, 632.6]],
    },
}

DIMS = {
    "avanza_gen2": [4.190, 1.660, 1.695],
    "avanza_gen3": [4.395, 1.730, 1.700],
}


def fit_pose(obs: np.ndarray, cam: np.ndarray, dims: list[float],
             max_nfev: int = 1000) -> tuple[np.ndarray, float]:
    def residual(p):
        X, Y, yaw = p
        corners = box_corners((X, Y, 0.0), dims, float(yaw))
        return (project(corners, cam, 512.0, 384.0) - obs).ravel()

    best = None
    for X0 in (12.0, 20.0, 30.0, 45.0):
        for yaw0 in (0.0, math.pi):
            x0 = np.array([X0, 0.0, yaw0])
            try:
                res = least_squares(
                    residual, x0,
                    bounds=([2.0, -60.0, -math.pi], [120.0, 60.0, math.pi]),
                    loss="soft_l1", f_scale=2.0, max_nfev=max_nfev,
                )
            except Exception:
                continue
            rms = float(np.sqrt(np.mean(res.fun ** 2)))
            if best is None or rms < best[1]:
                best = (res.x, rms)
    if best is None:
        return np.zeros(3), 1e9
    return best


def run(frames: list[str], dims: list[float], perm: tuple[int, ...],
        f_values: np.ndarray, h_values: np.ndarray,
        pitch_deg: float, yaw_deg: float) -> list[dict]:
    observations = []
    for name in frames:
        f = FRAMES[name]
        g = np.array(f["ground"], float)[list(perm)]
        t = np.array(f["top"], float)[list(perm)]
        observations.append(np.vstack([g, t]))

    rows = []
    for f_px in f_values:
        for h_m in h_values:
            cam = np.array([f_px, math.radians(pitch_deg),
                            math.radians(yaw_deg), h_m], float)
            poses, rms_list = [], []
            for obs in observations:
                p, rms = fit_pose(obs, cam, dims)
                poses.append(p)
                rms_list.append(rms)
            total = float(np.sqrt(np.mean(np.square(rms_list))))
            rows.append({
                "f_px": float(f_px), "h_m": float(h_m),
                "pitch_deg": pitch_deg, "yaw_deg": yaw_deg,
                "rms_px": total,
                "poses": [{"X_m": float(p[0]), "Y_m": float(p[1]),
                           "yaw_deg": math.degrees(float(p[2]))} for p in poses],
            })
    rows.sort(key=lambda r: r["rms_px"])
    return rows


def refine(frames: list[str], dims: list[float], perm: tuple[int, ...],
           best: dict) -> dict:
    observations = []
    for name in frames:
        f = FRAMES[name]
        g = np.array(f["ground"], float)[list(perm)]
        t = np.array(f["top"], float)[list(perm)]
        observations.append(np.vstack([g, t]))
    n = len(frames)

    def residual(x):
        cam = x[:4]
        poses = x[4:].reshape(n, 3)
        out = []
        for obs, (X, Y, yaw) in zip(observations, poses):
            corners = box_corners((X, Y, 0.0), dims, float(yaw))
            out.append((project(corners, cam, 512.0, 384.0) - obs).ravel())
        return np.concatenate(out)

    x0 = [best["f_px"], math.radians(best["pitch_deg"]),
          math.radians(best["yaw_deg"]), best["h_m"]]
    for p in best["poses"]:
        x0 += [p["X_m"], p["Y_m"], math.radians(p["yaw_deg"])]
    res = least_squares(
        residual, np.array(x0, float),
        bounds=(
            [300.0, -0.6, -0.6, 1.0] + [-60.0, -60.0, -math.pi] * n,
            [5000.0, 0.6, 0.6, 30.0] + [120.0, 60.0, math.pi] * n,
        ),
        loss="soft_l1", f_scale=2.0, max_nfev=5000,
    )
    cam = res.x[:4]
    poses = res.x[4:].reshape(n, 3)
    return {
        "frames": frames,
        "dims": dims,
        "perm": list(perm),
        "rms_px": float(np.sqrt(np.mean(res.fun ** 2))),
        "f_px": float(cam[0]),
        "pitch_deg": math.degrees(float(cam[1])),
        "yaw_deg": math.degrees(float(cam[2])),
        "h_m": float(cam[3]),
        "poses": [{"frame": name, "X_m": float(p[0]), "Y_m": float(p[1]),
                   "yaw_deg": math.degrees(float(p[2]))}
                  for name, p in zip(frames, poses)],
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--frames", default="t0,t0.4")
    ap.add_argument("--pitch", type=float, default=11.242)
    ap.add_argument("--yaw", type=float, default=6.006)
    ap.add_argument("--fmin", type=float, default=600.0)
    ap.add_argument("--fmax", type=float, default=1500.0)
    ap.add_argument("--fstep", type=float, default=100.0)
    ap.add_argument("--hmin", type=float, default=3.0)
    ap.add_argument("--hmax", type=float, default=9.0)
    ap.add_argument("--hstep", type=float, default=1.0)
    args = ap.parse_args()

    frames = [f.strip() for f in args.frames.split(",") if f.strip()]
    f_values = np.arange(args.fmin, args.fmax + 1e-6, args.fstep)
    h_values = np.arange(args.hmin, args.hmax + 1e-6, args.hstep)
    perms = [(0, 1, 2, 3), (1, 2, 3, 0), (2, 3, 0, 1), (3, 0, 1, 2),
             (3, 2, 1, 0), (2, 1, 0, 3), (1, 0, 3, 2), (0, 3, 2, 1)]

    all_rows = []
    for dims_name, dims in DIMS.items():
        for perm in perms:
            rows = run(frames, dims, perm, f_values, h_values,
                       args.pitch, args.yaw)
            best = rows[0]
            refined = refine(frames, dims, perm, best)
            refined["dims_name"] = dims_name
            all_rows.append(refined)
            print(
                f"{dims_name:12s} perm={perm} gridRMS={best['rms_px']:.2f} "
                f"-> refine RMS={refined['rms_px']:.2f} f={refined['f_px']:.1f} "
                f"h={refined['h_m']:.2f} pitch={refined['pitch_deg']:.2f} "
                f"yaw={refined['yaw_deg']:.2f}"
            )

    all_rows.sort(key=lambda r: r["rms_px"])
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "grid_results.json").write_text(json.dumps(all_rows, indent=2),
                                           encoding="utf-8")
    print("\nTOP 5")
    for r in all_rows[:5]:
        print(f"{r['dims_name']:12s} perm={r['perm']} RMS={r['rms_px']:.2f} "
              f"f={r['f_px']:.1f} h={r['h_m']:.2f} "
              f"pitch={r['pitch_deg']:.2f} yaw={r['yaw_deg']:.2f}")
    print(OUT / "grid_results.json")


if __name__ == "__main__":
    main()
