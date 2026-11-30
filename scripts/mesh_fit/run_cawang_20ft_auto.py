#!/usr/bin/env python
"""Cross-check the auto camera on the Cawang 20 ft container.

The vehicle anchor fixes h but not f.  The container is a large 3D box with a
visible side, so it is the independent object that can say whether the auto
f/h is metrically right.  Fit the same fixed ISO template with:
  * the dash-fit camera (reference),
  * the auto camera (GeoCalib f + median VP + vehicle h),
  * the auto camera with the biased mean-corner h.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import run_cawang_20ft as c20  # noqa: E402
import vp_template_fit as vf  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "out" / "mesh_fit" / "cawang_20ft"


def main() -> None:
    data = vf.prepare(str(ROOT / c20.IMAGE), str(ROOT / c20.MASK),
                      c20.CROP, 256)
    cams = {
        "auto_vehicle_hpeak": vf.make_camera_from_vp(
            940.58, 651.4814, 312.4081, 8.707, 640.0, 360.0),
        "auto_vehicle_hmean": vf.make_camera_from_vp(
            940.58, 651.4814, 312.4081, 8.138, 640.0, 360.0),
        "auto_vehicle_gtf": vf.make_camera_from_vp(
            1082.58, 651.4814, 312.4081, 8.707, 640.0, 360.0),
        "auto_fusion_hpeak": vf.make_camera_from_vp(
            1076.1364, 651.4814, 312.4081, 8.707, 640.0, 360.0),
    }
    rows = []
    for name, cam in cams.items():
        out = c20.run_case(name, cam, data, OUT,
                           fix_delta=True, maxiter=60, popsize=10)
        rows.append({
            "case": name,
            "f_px": out["f_px"],
            "h_m": out["h_m"],
            "pitch_deg": out["pitch_deg"],
            "yaw_deg": out["camera_yaw_deg"],
            "X_m": out["X_m"],
            "Y_m": out["Y_m"],
            "Z0_m": out["Z0_m"],
            "iou": out["iou"],
            "chamfer_px": out["chamfer_px"],
        })
        print(f"{name:22s} IoU={out['iou']:.5f} Ch={out['chamfer_px']:.2f} "
              f"X={out['X_m']:.2f} Y={out['Y_m']:.2f} Z0={out['Z0_m']:.3f} "
              f"f={out['f_px']:.1f} h={out['h_m']:.3f}")
    (OUT / "auto_vehicle_crosscheck.json").write_text(
        json.dumps(rows, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
