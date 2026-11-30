#!/usr/bin/env python
"""Multi-frame bundle: UrbanOmniDetect-2 8 corners + Avanza dimensions.

Shared camera (f, pitch, yaw, h) + per-frame box pose (X, Y, yaw).  This is the
multi-frame version of box_pnp_known_dims.py: the single-frame ambiguity should
shrink when the same car is seen at two distances.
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

# Same Avanza approaching; t=0.8 is clipped at x=0, so it is optional.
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


def bundle(frames: list[str], dims: list[float], perm: tuple[int, ...],
           max_nfev: int = 4000) -> dict | None:
    observations = []
    for name in frames:
        f = FRAMES[name]
        g = np.array(f["ground"], float)[list(perm)]
        t = np.array(f["top"], float)[list(perm)]
        observations.append(np.vstack([g, t]))
    n = len(frames)

    # x = [f, phi, theta, h, (X,Y,yaw)*n]
    def unpack(x):
        cam = x[:4]
        poses = x[4:].reshape(n, 3)
        return cam, poses

    def residual(x):
        cam, poses = unpack(x)
        out = []
        for obs, (X, Y, yaw) in zip(observations, poses):
            corners = box_corners((X, Y, 0.0), dims, float(yaw))
            uv = project(corners, cam, 512.0, 384.0)
            out.append((uv - obs).ravel())
        return np.concatenate(out)

    # Starts: a few camera/distance combinations.  Per-frame depth is tied to
    # the observed size; a broad start is enough for soft_l1.
    starts = []
    for f0 in (700.0, 1000.0, 1300.0):
        for h0 in (4.0, 6.0, 8.0):
            pose = []
            for i in range(n):
                pose += [20.0 + 6.0 * i, 0.0, 0.0]
            starts.append(np.array([f0, 0.15, 0.0, h0, *pose], float))

    best = None
    for x0 in starts:
        try:
            res = least_squares(
                residual, x0,
                bounds=(
                    [300.0, -0.6, -0.6, 1.0] + [-60.0, -60.0, -math.pi] * n,
                    [5000.0, 0.6, 0.6, 30.0] + [120.0, 60.0, math.pi] * n,
                ),
                loss="soft_l1", f_scale=2.0, max_nfev=max_nfev,
            )
        except Exception:
            continue
        rms = float(np.sqrt(np.mean(res.fun ** 2)))
        if best is None or rms < best["rms_px"]:
            cam, poses = unpack(res.x)
            best = {
                "frames": frames,
                "dims": dims,
                "perm": list(perm),
                "rms_px": rms,
                "f_px": float(cam[0]),
                "pitch_deg": math.degrees(float(cam[1])),
                "yaw_deg": math.degrees(float(cam[2])),
                "h_m": float(cam[3]),
                "poses": [
                    {"frame": name, "X_m": float(p[0]), "Y_m": float(p[1]),
                     "box_yaw_deg": math.degrees(float(p[2]))}
                    for name, p in zip(frames, poses)
                ],
            }
    return best


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--frames", default="t0,t0.4",
                    help="comma-separated subset of t0,t0.4,t0.8")
    ap.add_argument("--max-nfev", type=int, default=4000)
    ap.add_argument("--all-perms", action="store_true",
                    help="try all 24 ground permutations (default: 8)")
    args = ap.parse_args()
    frames = [f.strip() for f in args.frames.split(",") if f.strip()]

    perms = list(itertools.permutations(range(4))) if args.all_perms else [
        (0, 1, 2, 3), (1, 2, 3, 0), (2, 3, 0, 1), (3, 0, 1, 2),
        (3, 2, 1, 0), (2, 1, 0, 3), (1, 0, 3, 2), (0, 3, 2, 1),
    ]

    results = []
    for dims_name, dims in DIMS.items():
        best = None
        for perm in perms:
            r = bundle(frames, dims, perm, args.max_nfev)
            if r and (best is None or r["rms_px"] < best["rms_px"]):
                best = r
        if best:
            best["dims_name"] = dims_name
            results.append(best)
            print(
                f"{dims_name:12s} perm={best['perm']} RMS={best['rms_px']:.2f}px "
                f"f={best['f_px']:.1f} pitch={best['pitch_deg']:.2f} "
                f"yaw={best['yaw_deg']:.2f} h={best['h_m']:.2f}"
            )
            for p in best["poses"]:
                print(f"   {p['frame']}: X={p['X_m']:.2f} Y={p['Y_m']:.2f} "
                      f"yaw={p['box_yaw_deg']:.2f}")

    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "bundle_results.json").write_text(json.dumps(results, indent=2),
                                             encoding="utf-8")
    print(OUT / "bundle_results.json")


if __name__ == "__main__":
    main()
