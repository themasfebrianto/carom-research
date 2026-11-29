#!/usr/bin/env python
"""Run GeoCalib on the 24 SVLD f-validation candidates and compare with the
mesh f estimate (f-only pose-GT variant) and camera GT f.

Run with the GeoCalib environment:
  & "...\geoenv\Scripts\python.exe" scripts\svld_f_test_geocalib.py
"""

from __future__ import annotations

import csv
import json
import math
from pathlib import Path

import numpy as np
import torch
from geocalib import GeoCalib

CSV = Path("reports/svld-vehicle-ruler-2026-11-27/candidates.csv")
FIT_CSV = Path("out/svld_f_test/f_only/f_results.csv")
OUT = Path("out/svld_f_test")


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "geocalib").mkdir(parents=True, exist_ok=True)
    rows = list(csv.DictReader(CSV.open(encoding="utf-8")))
    model = GeoCalib(weights="pinhole")
    results = []
    for i, row in enumerate(rows, 1):
        image_path = Path(row["image"])
        if not image_path.exists():
            print(f"[skip] {row['id']} image missing")
            continue
        image = model.load_image(str(image_path))
        out = model.calibrate(image, camera_model="pinhole")
        camera = out["camera"]
        gravity = out["gravity"]
        f = float(camera.f[0, 0].item()) if camera.f.ndim > 1 else float(camera.f[0].item())
        pitch = float(gravity.pitch[0].item())
        roll = float(gravity.roll[0].item())
        unc = out.get("focal_uncertainty")
        unc = float(unc[0].item()) if unc is not None else float("nan")
        rec = {
            "id": row["id"], "class": row["class"],
            "image": row["image"],
            "f_gt": float(row["f_px"]),
            "f_geo": round(f, 3),
            "pitch_deg_geo": round(math.degrees(pitch), 3),
            "roll_deg_geo": round(math.degrees(roll), 3),
            "unc_px": round(unc, 3) if math.isfinite(unc) else None,
        }
        results.append(rec)
        (OUT / "geocalib" / f"{row['id']}.json").write_text(
            json.dumps(rec, indent=2), encoding="utf-8")
        print(f"[{i}/{len(rows)}] {row['id']} f_gt={rec['f_gt']:.1f} "
              f"f_geo={rec['f_geo']:.1f}")

    with (OUT / "geocalib_results.csv").open("w", newline="",
                                             encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(results[0].keys()))
        w.writeheader()
        w.writerows(results)

    # Merge with mesh f (pose-GT) results.
    mesh = {r["id"]: r for r in csv.DictReader(FIT_CSV.open(encoding="utf-8"))}
    merged = []
    for r in results:
        m = mesh.get(r["id"])
        if not m:
            continue
        merged.append({
            "id": r["id"], "class": r["class"],
            "f_gt": r["f_gt"],
            "f_geo": r["f_geo"],
            "e_geo_pct": round(100.0 * (r["f_geo"] - r["f_gt"]) / r["f_gt"], 3),
            "f_mesh": float(m["f_fit"]),
            "e_mesh_pct": float(m["e_f_pct"]),
            "delta_abs_pct": round(abs(float(m["e_f_pct"])) -
                                   abs(100.0 * (r["f_geo"] - r["f_gt"]) / r["f_gt"]), 3),
        })
    with (OUT / "geocalib_compare.csv").open("w", newline="",
                                             encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(merged[0].keys()))
        w.writeheader()
        w.writerows(merged)

    def stats(key):
        vals = [abs(r[key]) for r in merged]
        return {
            "n": len(vals),
            "median": round(float(np.median(vals)), 3),
            "p90": round(float(np.percentile(vals, 90)), 3),
            "max": round(float(np.max(vals)), 3),
            "pass_5pct": int(sum(v < 5 for v in vals)),
            "pass_10pct": int(sum(v < 10 for v in vals)),
            "pass_20pct": int(sum(v < 20 for v in vals)),
        }

    summary = {
        "n": len(merged),
        "geocalib_f": stats("e_geo_pct"),
        "mesh_f_pose_gt": stats("e_mesh_pct"),
        "median_improvement_pp": round(-float(np.median(
            [r["delta_abs_pct"] for r in merged])), 3),
        "note": ("mesh f is the f-only pose-GT variant; camera f GT is "
                 "independent; GeoCalib f per image"),
    }
    (OUT / "geocalib_compare_summary.json").write_text(
        json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
