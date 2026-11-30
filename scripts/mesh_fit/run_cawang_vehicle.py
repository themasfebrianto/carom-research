#!/usr/bin/env python
"""Mesh-fit a Cawang vehicle against the known dash-fit camera.

Cawang GT: f=1082.58 px, pitch=2.432 deg, yaw=0.271 deg, h=8.876 m
(from the dash fit / 20 ft container cross-check).  We fit a fixed-dimension
box to one car crop and compare the fitted f/h with that GT.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import cv2
import numpy as np

import vp_template_fit as vf

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "out" / "vehicle_anchor_scan" / "cawang_vehicle" / "mesh_fit"

CAM = {
    "f": 1082.58,
    "pitch": 2.432,
    "yaw": 0.271,
    "h": 8.876,
    "cx": 640.0,
    "cy": 360.0,
}

CASES = {
    "cawang_t0_car0_brv": {
        "crop": ROOT / "out/vehicle_anchor_scan/cawang_vehicle/cawang_t0_car0_crop.jpg",
        "mask": ROOT / "out/vehicle_anchor_scan/cawang_vehicle/masks/cawang_t0_car0_mask.npy",
        "offset": (750, 523),
        "dims": {"L": 4.456, "W": 1.735, "H": 1.677},
        "label": "Honda BR-V gen-1 (L=4.456 W=1.735 H=1.677)",
    },
    "cawang_t0_car0_mobilio": {
        "crop": ROOT / "out/vehicle_anchor_scan/cawang_vehicle/cawang_t0_car0_crop.jpg",
        "mask": ROOT / "out/vehicle_anchor_scan/cawang_vehicle/masks/cawang_t0_car0_mask.npy",
        "offset": (750, 523),
        "dims": {"L": 4.386, "W": 1.680, "H": 1.700},
        "label": "Honda Mobilio (L=4.386 W=1.680 H=1.700)",
    },
    "cawang_t0_car0_avanza": {
        "crop": ROOT / "out/vehicle_anchor_scan/cawang_vehicle/cawang_t0_car0_crop.jpg",
        "mask": ROOT / "out/vehicle_anchor_scan/cawang_vehicle/masks/cawang_t0_car0_mask.npy",
        "offset": (750, 523),
        "dims": {"L": 4.190, "W": 1.660, "H": 1.695},
        "label": "Avanza gen-2 (L=4.190 W=1.660 H=1.695)",
    },
}


def make_cam(cx: float, cy: float, f: float | None = None,
             h: float | None = None) -> dict:
    return vf.make_camera(
        CAM["f"] if f is None else f, CAM["pitch"], CAM["yaw"],
        CAM["h"] if h is None else h, cx, cy,
    )


def build_cam(cam_params: dict, ox: float, oy: float) -> dict:
    """Build a crop-frame camera from full-frame parameters."""
    cx = CAM["cx"] - ox
    cy = CAM["cy"] - oy
    f = float(cam_params.get("f", CAM["f"]))
    h = float(cam_params.get("h", CAM["h"]))
    vp = cam_params.get("vp")
    if vp is not None:
        u, v = vp
        return vf.make_camera_from_vp(f, u - ox, v - oy, h, cx, cy)
    return vf.make_camera(
        f, float(cam_params.get("pitch", CAM["pitch"])),
        float(cam_params.get("yaw", CAM["yaw"])), h, cx, cy)


def run_case(name: str, *, free_f: bool, free_h: bool,
             tag: str = "", maxiter: int = 60,
             popsize: int = 10,
             cam_params: dict | None = None) -> dict:
    spec = CASES[name]
    crop_img = cv2.imread(str(spec["crop"]))
    if crop_img is None:
        raise FileNotFoundError(spec["crop"])
    h, w = crop_img.shape[:2]
    crop = (0, 0, w, h)
    data = vf.prepare(str(spec["crop"]), str(spec["mask"]), crop, 256)
    ox, oy = spec["offset"]
    cam = (build_cam(cam_params, ox, oy) if cam_params is not None
           else make_cam(CAM["cx"] - ox, CAM["cy"] - oy))

    out, x, ev = vf.fit_case(
        data, cam, spec["dims"], crop, 256,
        fix_delta=True, free_f=free_f, free_h=free_h,
        delta_prior_deg=10.0,
        f_bounds=(700.0, 1600.0), h_bounds=(5.0, 12.0),
        z0_bounds=(0.0, 0.35),
        y_bounds=(-40.0, 40.0),
        seed=0, maxiter=maxiter, popsize=popsize,
    )

    case_dir = OUT / (name + (f"_{tag}" if tag else ""))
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
        "gt_f_px": CAM["f"],
        "gt_h_m": CAM["h"],
    })
    (case_dir / "fit.json").write_text(json.dumps(out, indent=2), encoding="utf-8")
    vf.write_box_obj(case_dir / "template.obj", *ev["params"][:4], spec["dims"])
    vf.draw_overlay(data, ev, cam, spec["dims"], crop, 256,
                    case_dir / "overlay_crop.png", name, None, str(spec["mask"]))
    ov = cv2.imread(str(case_dir / "overlay_crop.png"))
    ov = cv2.resize(ov, None, fx=4, fy=4, interpolation=cv2.INTER_NEAREST)
    cv2.imwrite(str(case_dir / "overlay.png"), ov, [cv2.IMWRITE_JPEG_QUALITY, 95])

    print(
        f"[{name}] IoU={out['iou']:.4f} Chamfer={out['chamfer_px']:.2f}px "
        f"f={out['f_px']:.1f} h={out['h_m']:.3f} X={out['X_m']:.2f} "
        f"Y={out['Y_m']:.2f} Z0={out['Z0_m']:.2f} delta={out['delta_deg']:.2f}"
    )
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--case", default="all", choices=["all", *CASES])
    ap.add_argument("--free-f", action="store_true")
    ap.add_argument("--free-h", action="store_true")
    ap.add_argument("--tag", default="")
    ap.add_argument("--maxiter", type=int, default=60)
    ap.add_argument("--popsize", type=int, default=10)
    ap.add_argument("--f", type=float, default=None)
    ap.add_argument("--pitch", type=float, default=None)
    ap.add_argument("--yaw", type=float, default=None)
    ap.add_argument("--h", type=float, default=None)
    ap.add_argument("--vp", default="", help="u,v in full-frame pixels")
    args = ap.parse_args()

    cam_params = None
    if any(v is not None for v in (args.f, args.pitch, args.yaw, args.h)) or args.vp:
        cam_params = {}
        if args.f is not None:
            cam_params["f"] = args.f
        if args.pitch is not None:
            cam_params["pitch"] = args.pitch
        if args.yaw is not None:
            cam_params["yaw"] = args.yaw
        if args.h is not None:
            cam_params["h"] = args.h
        if args.vp:
            u, v = [float(x) for x in args.vp.split(",")]
            cam_params["vp"] = (u, v)

    names = list(CASES) if args.case == "all" else [args.case]
    for name in names:
        run_case(name, free_f=args.free_f, free_h=args.free_h,
                 tag=args.tag, maxiter=args.maxiter, popsize=args.popsize,
                 cam_params=cam_params)


if __name__ == "__main__":
    main()
