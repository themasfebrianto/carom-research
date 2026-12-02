#!/usr/bin/env python
"""Dump the Cawang dash-fit camera for a sweep of lane-width candidates.

This uses the calibration engine's dash fit (the same code path as
``python -m app.calibrate``) so the research test and the production engine
share the camera model.

Run with a Python that has the engine dependencies (numpy/scipy/opencv):

    py scripts\\dash_cameras_by_w.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import cv2

ENGINE = Path(r"D:\Kerjaan\pantau-overdimension\engine")
FRAME = ENGINE / "tests/fixtures/cawang_median.png"
OUT = Path(__file__).resolve().parents[1] / "out/vehicle_height_anchor/cameras_by_w.json"

sys.path.insert(0, str(ENGINE))

from app.calibrate.core import _lane_groups, _pairs  # noqa: E402
from app.calibrate.dash import detect_dashes  # noqa: E402
from app.calibrate.fit import fit_dash  # noqa: E402

WIDTHS = [3.0, 3.2, 3.3, 3.4, 3.5, 3.6, 3.7, 3.8, 3.9]


def main() -> None:
    image = cv2.imread(str(FRAME))
    if image is None:
        raise SystemExit(f"cannot read {FRAME}")
    gray = (
        image
        if image.ndim == 2
        else 0.299 * image[:, :, 2] + 0.587 * image[:, :, 1] + 0.114 * image[:, :, 0]
    )
    height, width = gray.shape[:2]
    detection = detect_dashes(gray)
    groups = _lane_groups(detection)
    pairs = _pairs(groups)
    # The best Cawang pair is the one with the most dashes; use it for every W.
    pair = max(pairs, key=len)
    print(f"lanes={len(groups)} dashes={len(detection.dashes)} pair_dashes={len(pair)}")

    records = []
    for lane_width in WIDTHS:
        fit = fit_dash(
            pair,
            width=width,
            height=height,
            lane_width_m=lane_width,
            period_m=13.0,
            dash_length_m=5.0,
        )
        if fit is None:
            records.append({"lane_width_m": lane_width, "ok": False})
            continue
        camera = fit.camera
        records.append(
            {
                "lane_width_m": lane_width,
                "ok": True,
                "f": camera.f,
                "cx": camera.cx,
                "cy": camera.cy,
                "pitch_deg": camera.pitch_deg,
                "yaw_deg": camera.yaw_deg,
                "roll_deg": camera.roll_deg,
                "height_m": camera.height_m,
                "rms_px": fit.rms_px,
                "dof": fit.dof,
                "f_sigma_pct": fit.f_sigma_pct,
                "lane_width_fit_m": fit.lane_width_m,
                "lane_offset_m": fit.lane_offset_m,
                "x_phase_m": fit.x_phase_m,
                "dash_count": fit.dash_count,
                "lane_count": fit.lane_count,
            }
        )

    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(records, indent=2), encoding="utf-8")
    for record in records:
        if record["ok"]:
            print(
                f"W={record['lane_width_m']:.2f}  f={record['f']:.1f}  "
                f"h={record['height_m']:.2f}  rms={record['rms_px']:.3f}  "
                f"f_sigma={record['f_sigma_pct']:.3f}%"
            )
        else:
            print(f"W={record['lane_width_m']:.2f}  fit failed")
    print(f"wrote {OUT}")


if __name__ == "__main__":
    main()
