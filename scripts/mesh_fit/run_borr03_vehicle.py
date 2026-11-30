#!/usr/bin/env python
"""Fit a fixed 3D box template to ordinary-vehicle crops from BORR03.

The camera is calibrated with the BORR03 dash fit (f, pitch, yaw, h).  The
vehicle dimensions are fixed from the manufacturer table.  The fitter solves
the vehicle pose (X, Y, Z0, delta) and optionally f/h, using the GrabCut mask
as the silhouette.  No manual points are used.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import cv2
import numpy as np

import vp_template_fit as vf

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "out" / "vehicle_anchor_scan" / "mesh_fit"

# BORR03 dash fit: f=1156.45 px, pitch=11.242 deg, yaw=6.006 deg, h=6.297 m.
CAM = {
    "f": 1156.45,
    "pitch": 11.242,
    "yaw": 6.006,
    "h": 6.297,
    "cx": 512.0,
    "cy": 384.0,
}

CASES = {
    "1411_innova": {
        "crop": ROOT / "out/vehicle_anchor_scan/borr03_full/crops/car_01411.jpg",
        "mask": OUT / "masks/grabcut_1411_mask.npy",
        "offset": (794, 398),
        "dims": {"L": 4.735, "W": 1.830, "H": 1.795},
        "label": "Innova (L=4.735 W=1.830 H=1.795)",
    },
    "0002_avanza": {
        "crop": ROOT / "out/vehicle_anchor_scan/borr03_full/crops/car_00002.jpg",
        "mask": OUT / "masks/grabcut_2_mask.npy",
        "offset": (240, 353),
        "dims": {"L": 4.190, "W": 1.660, "H": 1.695},
        "label": "Avanza gen-2 (L=4.190 W=1.660 H=1.695)",
    },
    "1666_avanza": {
        "crop": ROOT / "out/vehicle_anchor_scan/borr03_full/crops/car_01666.jpg",
        "mask": OUT / "masks/grabcut_1666_mask.npy",
        "offset": (743, 336),
        "dims": {"L": 4.395, "W": 1.730, "H": 1.700},
        "label": "Avanza gen-3 (L=4.395 W=1.730 H=1.700)",
    },
    "avanza_t0_full": {
        "crop": OUT / "crops/avanza_t0_full.jpg",
        "mask": OUT / "masks/grabcut_avanza_t0_full.npy",
        "offset": (281, 306),
        "dims": {"L": 4.190, "W": 1.660, "H": 1.695},
        "label": "Avanza gen-2 full crop (UrbanOmniDetect box)",
    },
}


def make_cam(cx: float, cy: float, h: float | None = None,
             f: float | None = None) -> dict:
    return vf.make_camera(
        CAM["f"] if f is None else f, CAM["pitch"], CAM["yaw"],
        CAM["h"] if h is None else h, cx, cy,
    )


def run_case(name: str, *, free_f: bool, free_h: bool,
             fix_delta: bool = True, maxiter: int = 60,
             popsize: int = 10, tag: str = "",
             f_override: float | None = None,
             h_override: float | None = None) -> dict:
    spec = CASES[name]
    crop_img = cv2.imread(str(spec["crop"]))
    if crop_img is None:
        raise FileNotFoundError(spec["crop"])
    h, w = crop_img.shape[:2]
    crop = (0, 0, w, h)
    data = vf.prepare(str(spec["crop"]), str(spec["mask"]), crop, 256)

    ox, oy = spec["offset"]
    # The crop is a window into the full frame; shift the principal point.
    cam = make_cam(CAM["cx"] - ox, CAM["cy"] - oy,
                   f=f_override, h=h_override)

    out, x, ev = vf.fit_case(
        data, cam, spec["dims"], crop, 256,
        fix_delta=fix_delta, free_f=free_f, free_h=free_h,
        delta_prior_deg=12.0,
        f_bounds=(800.0, 1800.0), h_bounds=(3.0, 12.0),
        z0_bounds=(0.0, 0.25),
        y_bounds=(-30.0, 30.0),
        seed=0, maxiter=maxiter, popsize=popsize,
    )

    case_dir = OUT / "borr03" / (name + (f"_{tag}" if tag else ""))
    case_dir.mkdir(parents=True, exist_ok=True)
    out.update({
        "case": name,
        "label": spec["label"],
        "crop": list(crop),
        "offset": [ox, oy],
        "dims": spec["dims"],
        "camera": cam,
        "image": str(spec["crop"]),
        "mask": str(spec["mask"]),
    })
    (case_dir / "fit.json").write_text(json.dumps(out, indent=2), encoding="utf-8")
    vf.write_box_obj(case_dir / "template.obj", *ev["params"][:4], spec["dims"])

    # Draw on the crop, then upscale 4x for visual inspection.
    vf.draw_overlay(data, ev, cam, spec["dims"], crop, 256,
                    case_dir / "overlay_crop.png", name, None, str(spec["mask"]))
    ov = cv2.imread(str(case_dir / "overlay_crop.png"))
    ov = cv2.resize(ov, None, fx=4, fy=4, interpolation=cv2.INTER_NEAREST)
    cv2.imwrite(str(case_dir / "overlay.png"), ov, [cv2.IMWRITE_JPEG_QUALITY, 95])

    print(f"[{name}] iou={out['iou']:.4f} chamfer={out['chamfer_px']:.2f}px "
          f"f={out['f_px']:.1f} h={out['h_m']:.3f} "
          f"X={out['X_m']:.2f} Y={out['Y_m']:.2f} Z0={out['Z0_m']:.2f} "
          f"delta={out['delta_deg']:.2f}")
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--case", default="all", choices=["all", *CASES])
    ap.add_argument("--free-f", action="store_true")
    ap.add_argument("--free-h", action="store_true")
    ap.add_argument("--free-delta", action="store_true")
    ap.add_argument("--maxiter", type=int, default=60)
    ap.add_argument("--popsize", type=int, default=10)
    ap.add_argument("--tag", default="",
                    help="suffix for the output directory, e.g. pose/freef")
    ap.add_argument("--f", type=float, default=None,
                    help="override focal length (fixed)")
    ap.add_argument("--h", type=float, default=None,
                    help="override camera height (fixed)")
    args = ap.parse_args()

    names = list(CASES) if args.case == "all" else [args.case]
    for name in names:
        run_case(name, free_f=args.free_f, free_h=args.free_h,
                 fix_delta=not args.free_delta, maxiter=args.maxiter,
                 popsize=args.popsize, tag=args.tag,
                 f_override=args.f, h_override=args.h)


if __name__ == "__main__":
    main()
