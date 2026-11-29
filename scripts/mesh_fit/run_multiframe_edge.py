#!/usr/bin/env python
"""Multi-frame edge-based mesh fitting for the Cawang 20 ft container.

Segmentation of the small t=247.5 container is poor.  Instead of a mask, fit
the projected 3D box edges to the image edge map (Canny distance transform).
The t=247 frame also contributes its verified SAM2 mask; the t=247.5 frame is
edge-only.  f, h, Z0 are shared; each frame has its own X, Y; delta=0 from the
median VP.

This is the "mesh fitting instead of segmentation" variant requested for the
multi-frame test.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import cv2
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
        "use_mask": True,
    },
    {
        "name": "t247p5",
        "image": "out/timepass/c20b_247.5.jpg",
        "mask": "out/timepass/c20b_247.5_red_trim.npy",
        "crop": (390, 400, 520, 535),
        "x_bounds": (30.0, 70.0),
        "y_bounds": (2.0, 15.0),
        "use_mask": False,
    },
]


def prepare_edge(image: np.ndarray, crop, size: int) -> dict:
    x1, y1, x2, y2 = crop
    roi = image[y1:y2, x1:x2]
    gray = cv2.cvtColor(roi, cv2.COLOR_BGR2GRAY)
    gray = cv2.resize(gray, (size, size), interpolation=cv2.INTER_AREA)
    gray = cv2.GaussianBlur(gray, (3, 3), 0)
    edges = cv2.Canny(gray, 40, 120)
    # Distance to the nearest edge pixel (edge=0 in the inverted map).
    dist = cv2.distanceTransform((edges == 0).astype(np.uint8),
                                 cv2.DIST_L2, 5)
    return {"edges": edges, "dist": dist}


def edge_loss(X, Y, Z0, f, h, cam, edge: dict, crop, size: int) -> float:
    pts = vf.project_box(X, Y, Z0, 0.0, f, cam, DIMS, crop, size, h=h)
    if pts is None:
        return 1.0
    pred, hull = vf.rasterize_hull(pts, size)
    hull_pts = vf.resample_polygon(hull, 400)
    xs = np.clip(np.round(hull_pts[:, 0]).astype(int), 0, size - 1)
    ys = np.clip(np.round(hull_pts[:, 1]).astype(int), 0, size - 1)
    d = edge["dist"][ys, xs]
    # Robust: cap occluded/outlier points, then mean.
    return float(np.minimum(d, 8.0).mean() / 50.0)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--edge-only", action="store_true",
                    help="ignore both masks; use edges for both frames")
    ap.add_argument("--out", default="out/mesh_fit/multiframe_edge")
    args = ap.parse_args()
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)

    if args.edge_only:
        for fr in FRAMES:
            fr["use_mask"] = False

    data = []
    edges = []
    for fr in FRAMES:
        d = vf.prepare(fr["image"], fr["mask"], fr["crop"], SIZE)
        data.append(d)
        edges.append(prepare_edge(d["image"], fr["crop"], SIZE))
        print(f"[frame] {fr['name']} mask px={int(d['obs'].sum())}")

    def unpack(p):
        f, h, z0, x1, y1, x2, y2 = p
        return f, h, z0, [(x1, y1), (x2, y2)]

    def evaluate_multi(p):
        f, h, z0, xy = unpack(p)
        cam = vf.make_camera_from_vp(f, VP[0], VP[1], h)
        losses = []
        for fr, d, e, (X, Y) in zip(FRAMES, data, edges, xy):
            el = edge_loss(X, Y, z0, f, h, cam, e, fr["crop"], SIZE)
            if fr["use_mask"]:
                ev = vf.evaluate([X, Y, z0], d, cam, DIMS, fr["crop"], SIZE,
                                 fix_delta=True, free_f=False,
                                 free_h=False)
                losses.append(ev["loss"] + 0.5 * el)
            else:
                losses.append(el)
        return float(np.mean(losses))

    bounds = [
        (800.0, 1400.0), (6.0, 12.0), (1.0, 2.2),
        FRAMES[0]["x_bounds"], FRAMES[0]["y_bounds"],
        FRAMES[1]["x_bounds"], FRAMES[1]["y_bounds"],
    ]
    print("[fit] 7-parameter DE, edge + mask")
    result = differential_evolution(
        evaluate_multi, bounds, seed=0, maxiter=200, popsize=20,
        tol=1e-6, polish=True, workers=1, updating="immediate")
    f, h, z0, xy = unpack(result.x)
    cam = vf.make_camera_from_vp(f, VP[0], VP[1], h)

    per_frame = []
    for fr, d, e, (X, Y) in zip(FRAMES, data, edges, xy):
        el = edge_loss(X, Y, z0, f, h, cam, e, fr["crop"], SIZE)
        ev = vf.evaluate([X, Y, z0], d, cam, DIMS, fr["crop"], SIZE,
                         fix_delta=True, free_f=False, free_h=False)
        rec = {
            "name": fr["name"],
            "image": fr["image"],
            "mask": fr["mask"],
            "X_m": round(X, 3),
            "Y_m": round(Y, 3),
            "iou_mask": round(ev["iou"], 5),
            "chamfer_mask_px": round(ev["chamfer"], 3),
            "edge_loss": round(el, 5),
            "use_mask": fr["use_mask"],
        }
        per_frame.append(rec)
        vf.draw_overlay(d, ev, cam, DIMS, fr["crop"], SIZE,
                        out_dir / f"overlay_{fr['name']}.jpg",
                        f"multi-frame edge {fr['name']}", VP, fr["mask"])
        print(f"  {fr['name']}: X={X:.2f} Y={Y:.2f} "
              f"IoU={ev['iou']:.5f} edge={el:.5f}")

    out = {
        "method": "multiframe_edge_mesh_fit",
        "frames": per_frame,
        "f_px": round(f, 2),
        "h_m": round(h, 3),
        "Z0_m": round(z0, 3),
        "e_f_vs_dash_pct": round(100.0 * (f - F_DASH) / F_DASH, 3),
        "e_h_vs_dash_pct": round(100.0 * (h - H_CAM) / H_CAM, 3),
        "delta_deg": 0.0,
        "template_m": DIMS,
        "vp": list(VP),
        "loss": round(float(result.fun), 6),
        "note": ("edge Canny distance for both frames; t247 also uses SAM2 "
                 "mask; t247.5 edge-only"),
    }
    (out_dir / "fit.json").write_text(json.dumps(out, indent=2),
                                      encoding="utf-8")
    print(json.dumps(out, indent=2))
    print(f"wrote {out_dir / 'fit.json'}")


if __name__ == "__main__":
    main()
