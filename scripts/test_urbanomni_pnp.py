#!/usr/bin/env python
"""PnP test: UrbanOmniDetect-2 8 corners + Avanza dimensions -> f/h.

The model gives 8 projected cuboid corners (0-3 ground, 4-7 top).  Try the
cyclic/reversed ground orderings, solve the single-cuboid calibration, and
report the best RMS for Avanza gen-2 and gen-3 dimensions.
"""

from __future__ import annotations

import itertools
import json
import math
from pathlib import Path

import numpy as np

from box_pnp_known_dims import solve_cuboid

OUT = Path(__file__).resolve().parents[1] / "out" / "vehicle_anchor_scan" / "urbanomnidetect"

# t=0 and t=0.4 are the same Avanza approaching the camera.
CASES = {
    "t0": {
        "ground": [[301.9, 410.3], [348.3, 381.4], [397.1, 385.3], [363.5, 415.5]],
        "top": [[301.8, 347.5], [347.9, 331.7], [397.3, 332.0], [364.3, 349.1]],
    },
    "t0.4": {
        "ground": [[176.1, 519.8], [239.7, 471.1], [308.4, 476.2], [260.2, 526.7]],
        "top": [[173.7, 432.0], [238.6, 405.0], [308.1, 408.9], [259.0, 437.5]],
    },
}

DIMS = {
    "avanza_gen2": [4.190, 1.660, 1.695],
    "avanza_gen3": [4.395, 1.730, 1.700],
}


def main() -> None:
    results = []
    for case_name, case in CASES.items():
        ground = np.array(case["ground"], float)
        top = np.array(case["top"], float)
        for dims_name, dims in DIMS.items():
            best = None
            for perm in itertools.permutations(range(4)):
                # Keep top corner i paired with ground corner i.
                pts = np.vstack([ground[list(perm)], top[list(perm)]])
                try:
                    sol, cost, rms = solve_cuboid(pts, dims, 512.0, 384.0, 1024, 768)
                except Exception as exc:  # pragma: no cover - defensive
                    print(f"{case_name} {dims_name} {perm}: {exc}")
                    continue
                if best is None or rms < best["rms_px"]:
                    f, phi, theta, h, X, Y, yaw = [float(v) for v in sol]
                    best = {
                        "case": case_name,
                        "dims": dims_name,
                        "perm": list(perm),
                        "rms_px": float(rms),
                        "f_px": f,
                        "pitch_deg": math.degrees(phi),
                        "yaw_deg": math.degrees(theta),
                        "h_m": h,
                        "X_m": X,
                        "Y_m": Y,
                        "box_yaw_deg": math.degrees(yaw),
                    }
            if best:
                results.append(best)
                print(
                    f"{case_name:5s} {dims_name:12s} perm={best['perm']} "
                    f"RMS={best['rms_px']:.2f}px f={best['f_px']:.1f} "
                    f"pitch={best['pitch_deg']:.2f} yaw={best['yaw_deg']:.2f} "
                    f"h={best['h_m']:.2f} X={best['X_m']:.2f} Y={best['Y_m']:.2f} "
                    f"box_yaw={best['box_yaw_deg']:.2f}"
                )
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "pnp_results.json").write_text(json.dumps(results, indent=2), encoding="utf-8")
    print(OUT / "pnp_results.json")


if __name__ == "__main__":
    main()
