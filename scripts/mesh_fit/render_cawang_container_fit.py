#!/usr/bin/env python
"""Clean overlay for a Cawang 20 ft container fit case."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import vp_template_fit as vf  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / "out" / "mesh_fit" / "cawang_20ft"


def render(case_dir: Path, scale: int = 4) -> Path:
    fit = json.loads((case_dir / "fit.json").read_text(encoding="utf-8"))
    image_path = Path(fit["image"])
    if not image_path.is_absolute():
        image_path = ROOT / image_path
    image = cv2.imread(str(image_path))
    if image is None:
        raise FileNotFoundError(image_path)
    mask = np.load(ROOT / fit["mask"]).astype(np.uint8)
    crop = tuple(fit["crop"])
    dims = dict(fit["template_m"])
    cam = vf.make_camera(float(fit["f_px"]), float(fit["pitch_deg"]),
                         float(fit["camera_yaw_deg"]), float(fit["h_m"]),
                         640.0, 360.0)
    if fit.get("vp"):
        cam["vp"] = tuple(fit["vp"])
    x1, y1, x2, y2 = crop
    canvas = image[y1:y2, x1:x2].copy()
    h, w = canvas.shape[:2]

    cnts, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    if cnts:
        c = max(cnts, key=cv2.contourArea)
        c = c - np.array([[x1, y1]], dtype=c.dtype)
        cv2.polylines(canvas, [c], True, (255, 0, 255), 1, cv2.LINE_AA)

    pts = vf.project_box(float(fit["X_m"]), float(fit["Y_m"]),
                         float(fit["Z0_m"]), np.deg2rad(float(fit["delta_deg"])),
                         float(fit["f_px"]), cam, dims, crop, 256)
    if pts is not None:
        hull = cv2.convexHull(pts.astype(np.float32)).reshape(-1, 2)
        hull[:, 0] *= w / 256
        hull[:, 1] *= h / 256
        cv2.polylines(canvas, [np.round(hull).astype(np.int32)], True,
                      (255, 255, 0), 1, cv2.LINE_AA)

    footer = 46
    out = np.full((h + footer, w, 3), 255, np.uint8)
    out[:h] = canvas
    lines = [
        case_dir.name,
        f"IoU {fit['iou']:.3f}  f {fit['f_px']:.0f}  h {fit['h_m']:.2f}  "
        f"X {fit['X_m']:.2f}  Z0 {fit['Z0_m']:.2f}",
    ]
    for i, line in enumerate(lines):
        cv2.putText(out, line, (2, h + 16 + i * 16),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.36, (20, 20, 20), 1,
                    cv2.LINE_AA)
    big = cv2.resize(out, None, fx=scale, fy=scale,
                     interpolation=cv2.INTER_NEAREST)
    path = case_dir / "overlay_clean_x4.png"
    cv2.imwrite(str(path), big)
    return path


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--case", required=True)
    ap.add_argument("--scale", type=int, default=4)
    args = ap.parse_args()
    print(render(BASE / args.case, args.scale))


if __name__ == "__main__":
    main()
