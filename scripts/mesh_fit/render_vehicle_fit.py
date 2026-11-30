#!/usr/bin/env python
"""Render a clean mesh-fit overlay for a vehicle crop.

The stock ``draw_overlay`` writes a 560-px banner over a 100-px crop, which
hides the car.  This renderer keeps the crop clean: box hull in cyan, mask
contour in magenta, centerline in green, and a small footer with the metrics.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import cv2
import numpy as np

import vp_template_fit as vf

ROOT = Path(__file__).resolve().parents[2]
MESH = ROOT / "out" / "vehicle_anchor_scan" / "mesh_fit"


def load_case(case_dir: Path) -> tuple[dict, dict, np.ndarray, np.ndarray]:
    fit = json.loads((case_dir / "fit.json").read_text(encoding="utf-8"))
    image = cv2.imread(fit["image"])
    if image is None:
        raise FileNotFoundError(fit["image"])
    mask = np.load(fit["mask"]).astype(np.uint8)
    cam = dict(fit["camera"])
    cam["f"] = float(fit["f_px"])
    cam["h"] = float(fit["h_m"])
    return fit, cam, image, mask


def render(case_dir: Path, scale: int = 4) -> Path:
    fit, cam, image, mask = load_case(case_dir)
    h, w = image.shape[:2]
    size = 256
    crop = (0, 0, w, h)
    dims = fit["dims"]
    X, Y, Z0 = float(fit["X_m"]), float(fit["Y_m"]), float(fit["Z0_m"])
    delta = np.deg2rad(float(fit["delta_deg"]))
    f = float(fit["f_px"])

    canvas = image.copy()

    # Observed GrabCut mask contour.
    cnts, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    if cnts:
        c = max(cnts, key=cv2.contourArea)
        cv2.polylines(canvas, [c], True, (255, 0, 255), 1, cv2.LINE_AA)
        tint = canvas.copy()
        cv2.drawContours(tint, [c], -1, (0, 220, 0), -1)
        canvas = cv2.addWeighted(tint, 0.18, canvas, 0.82, 0)

    # Fitted 3D box hull.
    pts = vf.project_box(X, Y, Z0, delta, f, cam, dims, crop, size)
    if pts is not None:
        hull = cv2.convexHull(pts.astype(np.float32)).reshape(-1, 2)
        hull[:, 0] *= w / size
        hull[:, 1] *= h / size
        cv2.polylines(canvas, [np.round(hull).astype(np.int32)], True,
                      (255, 255, 0), 1, cv2.LINE_AA)

        # Centerline at mid-height, along the vehicle length.
        L = dims["L"]
        ends = [
            vf.project_local_point(x, 0.0, Z0 + dims["H"] / 2.0,
                                   X, Y, delta, f, cam, crop, size)
            for x in (-L / 2.0, L / 2.0)
        ]
        if all(p is not None for p in ends):
            a = np.array([ends[0][0] * w / size, ends[0][1] * h / size])
            b = np.array([ends[1][0] * w / size, ends[1][1] * h / size])
            cv2.line(canvas, tuple(np.round(a).astype(int)),
                     tuple(np.round(b).astype(int)), (0, 255, 0), 1,
                     cv2.LINE_AA)

    # Footer outside the image so it never covers the car.
    footer_h = 46
    out = np.full((h + footer_h, w, 3), 255, np.uint8)
    out[:h] = canvas
    lines = [
        f"{case_dir.parent.name}/{case_dir.name}",
        f"IoU {fit['iou']:.3f}  Chamfer {fit['chamfer_px']:.1f}px  "
        f"f {fit['f_px']:.1f}px  h {fit['h_m']:.2f}m",
    ]
    for i, line in enumerate(lines):
        cv2.putText(out, line, (3, h + 16 + i * 16),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.38, (20, 20, 20), 1,
                    cv2.LINE_AA)

    big = cv2.resize(out, None, fx=scale, fy=scale,
                     interpolation=cv2.INTER_NEAREST)
    path = case_dir / "overlay_clean_x4.png"
    cv2.imwrite(str(path), big)
    return path


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--case", default=None,
                    help="case directory under out/.../mesh_fit/borr03")
    ap.add_argument("--case-dir", default=None,
                    help="absolute case directory (for Cawang/Priok cases)")
    ap.add_argument("--scale", type=int, default=4)
    args = ap.parse_args()
    if args.case_dir:
        case_dir = Path(args.case_dir)
    elif args.case:
        case_dir = MESH / "borr03" / args.case
    else:
        raise SystemExit("need --case or --case-dir")
    print(render(case_dir, args.scale))


if __name__ == "__main__":
    main()
