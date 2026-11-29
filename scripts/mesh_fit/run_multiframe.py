#!/usr/bin/env python
"""Multi-frame joint fit of f, h, Z0 for the Cawang 20 ft container.

Two frames of the same container at different distances:
  t=247.0  (SAM2 container mask, large)
  t=247.5  (red-color container mask, trimmed, smaller)

The ISO 20 ft template is fixed (L/W/H).  f, h, Z0 are shared; each frame has
its own X, Y.  delta=0 (container aligned with the road from the median VP).

The apparent size change between the two frames provides the parallax that a
single frame lacks.  This is the multi-frame test for the f/h/Z0 degeneracy.
"""

from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np
from scipy.optimize import differential_evolution

import vp_template_fit as vf

DIMS = {"L": 6.058, "W": 2.438, "H": 2.591}
VP = (651.4814, 312.4081)
F_DASH = 1082.58
H_CAM = 8.876
SIZE = 256

FRAMES = [
    {
        "name": "t247",
        "image": "out/timepass/t247.jpg",
        "mask": "out/timepass/gsam2_20ft/container_mask_0.npy",
        "crop": (230, 450, 430, 680),
        "x_bounds": (15.0, 45.0),
        "y_bounds": (2.0, 15.0),
    },
    {
        "name": "t247p5",
        "image": "out/timepass/c20b_247.5.jpg",
        "mask": "out/timepass/c20b_247.5_red_trim.npy",
        "crop": (390, 400, 520, 535),
        "x_bounds": (30.0, 70.0),
        "y_bounds": (2.0, 15.0),
    },
]


def main() -> None:
    out_dir = Path("out/mesh_fit/multiframe")
    out_dir.mkdir(parents=True, exist_ok=True)

    data = []
    for fr in FRAMES:
        d = vf.prepare(fr["image"], fr["mask"], fr["crop"], SIZE)
        data.append(d)
        print(f"[frame] {fr['name']} mask px={int(d['obs'].sum())}")

    def unpack(p):
        f, h, z0, x1, y1, x2, y2 = p
        return f, h, z0, [(x1, y1), (x2, y2)]

    def evaluate_multi(p):
        f, h, z0, xy = unpack(p)
        cam = vf.make_camera_from_vp(f, VP[0], VP[1], h)
        losses = []
        for fr, d, (X, Y) in zip(FRAMES, data, xy):
            ev = vf.evaluate([X, Y, z0], d, cam, DIMS, fr["crop"],
                             SIZE, fix_delta=True, free_f=False,
                             free_h=False)
            losses.append(ev["loss"])
        return float(np.mean(losses))

    bounds = [
        (800.0, 1400.0),   # f
        (6.0, 12.0),       # h
        (1.0, 2.2),        # Z0
        FRAMES[0]["x_bounds"], FRAMES[0]["y_bounds"],
        FRAMES[1]["x_bounds"], FRAMES[1]["y_bounds"],
    ]
    print("[fit] 7-parameter DE (f,h,Z0,x1,y1,x2,y2)")
    result = differential_evolution(
        evaluate_multi, bounds, seed=0, maxiter=200, popsize=20,
        tol=1e-6, polish=True, workers=1, updating="immediate")
    f, h, z0, xy = unpack(result.x)
    cam = vf.make_camera_from_vp(f, VP[0], VP[1], h)

    per_frame = []
    for fr, d, (X, Y) in zip(FRAMES, data, xy):
        ev = vf.evaluate([X, Y, z0], d, cam, DIMS, fr["crop"],
                         SIZE, fix_delta=True, free_f=False, free_h=False)
        rec = {
            "name": fr["name"],
            "image": fr["image"],
            "mask": fr["mask"],
            "X_m": round(X, 3),
            "Y_m": round(Y, 3),
            "iou": round(ev["iou"], 5),
            "chamfer_px": round(ev["chamfer"], 3),
            "loss": round(ev["loss"], 6),
        }
        per_frame.append(rec)
        vf.draw_overlay(d, ev, cam, DIMS, fr["crop"], SIZE,
                        out_dir / f"overlay_{fr['name']}.jpg",
                        f"multi-frame {fr['name']}", VP, fr["mask"])
        print(f"  {fr['name']}: X={X:.2f} Y={Y:.2f} "
              f"IoU={ev['iou']:.5f} Chamfer={ev['chamfer']:.3f}")

    out = {
        "method": "multiframe_joint_f_h_z0",
        "frames": per_frame,
        "f_px": round(f, 2),
        "h_m": round(h, 3),
        "Z0_m": round(z0, 3),
        "e_f_vs_dash_pct": round(100.0 * (f - F_DASH) / F_DASH, 3),
        "e_h_vs_dash_pct": round(100.0 * (h - H_CAM) / H_CAM, 3),
        "delta_deg": 0.0,
        "template_m": DIMS,
        "vp": list(VP),
        "loss": round(float(np.mean(
            [r["loss"] for r in per_frame])), 6),
        "note": "shared f/h/Z0; per-frame X,Y; t247 SAM2 mask; t247.5 red mask",
    }
    (out_dir / "fit.json").write_text(json.dumps(out, indent=2),
                                      encoding="utf-8")
    print(json.dumps(out, indent=2))
    print(f"wrote {out_dir / 'fit.json'}")


if __name__ == "__main__":
    main()
