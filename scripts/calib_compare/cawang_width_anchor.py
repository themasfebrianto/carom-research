#!/usr/bin/env python
"""Cawang: width-based camera-height estimate from class-median widths.

This is the width analogue of ``cawang_bodyclass_anchor.py``.  For each vehicle
it measures the visible face width at the ground row (kp1-kp2) and converts it
to a camera-height estimate with a class-median width:

    h = W_class * (v_ground - v_horizon) / W_px

Width is more sensitive to yaw/oblique views than height, so this is intended
as a cross-check, not as a replacement for the height ruler.

Run:
  py scripts/calib_compare/cawang_width_anchor.py
"""
from __future__ import annotations

import json
import math
import statistics
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "out" / "vehicle_anchor_scan" / "autocalib_vehicle"
GT_H = 8.876
V_HORIZON = 312.4081

W_PRIORS = {
    "MPV": 1.730,
    "MPV besar": 1.830,
    "SUV": 1.735,
    "sedan": 1.697,
    "hatchback": 1.665,
    "unknown": 1.720,
}
COMBINED = {
    "MPV/SUV": 1.733,
    "MPV/MPV besar": 1.780,
    "MPV besar/SUV": 1.783,
    "hatchback/MPV kecil": 1.698,
}


def width_for(label: str) -> float:
    label = (label or "unknown").strip()
    if label in W_PRIORS:
        return W_PRIORS[label]
    if label in COMBINED:
        return COMBINED[label]
    for key in sorted(W_PRIORS, key=len, reverse=True):
        if key != "unknown" and key in label:
            return W_PRIORS[key]
    return W_PRIORS["unknown"]


def weighted_median(values: list[float], weights: list[float]) -> float:
    order = np.argsort(values)
    v = np.asarray(values)[order]
    w = np.asarray(weights)[order]
    c = np.cumsum(w)
    return float(v[np.searchsorted(c, 0.5 * c[-1])])


def car_width(car: dict, W: float) -> dict | None:
    if car["conf"] < 0.40 or car["hpx"] < 40:
        return None
    x1, y1, x2, y2 = car["bbox"]
    if x1 < 8 or x2 > 1272 or y1 < 8 or y2 > 712:
        return None
    kp = car["kp"]
    vb = (float(kp[1][1]) + float(kp[2][1])) / 2.0
    if vb <= V_HORIZON:
        return None
    w_px = math.hypot(float(kp[2][0]) - float(kp[1][0]),
                      float(kp[2][1]) - float(kp[1][1]))
    if w_px < 15.0:
        return None
    h = W * (vb - V_HORIZON) / w_px
    if not 5.0 <= h <= 12.0:
        return None
    return {
        "h_m": h,
        "w_px": w_px,
        "vb": vb,
        "weight": min(max((car["hpx"] / 60.0) ** 2, 0.5), 4.0),
    }


def main() -> None:
    det = json.loads((OUT / "urbanomni_probe6.json").read_text(encoding="utf-8"))
    labels = json.loads((OUT / "bodyclass_labels.json").read_text(encoding="utf-8"))
    rows = []
    for frame, cars in det.items():
        for car in cars:
            key = f"car{car['idx']}"
            spec = labels.get(frame, {}).get(key)
            if not spec:
                continue
            W = width_for(spec["class"])
            res = car_width(car, W)
            if res is None:
                continue
            rows.append({
                "frame": frame,
                "car": key,
                "class": spec["class"],
                "W_m": round(W, 3),
                "h_m": round(res["h_m"], 3),
                "w_px": round(res["w_px"], 2),
                "vb": round(res["vb"], 2),
                "weight": round(res["weight"], 3),
            })

    if not rows:
        raise SystemExit("no width rows")

    med = statistics.median([r["h_m"] for r in rows])
    mad = statistics.median([abs(r["h_m"] - med) for r in rows])
    keep = [r for r in rows if abs(r["h_m"] - med) <= 2.5 * max(mad, 1e-6)]
    h_all = weighted_median([r["h_m"] for r in rows], [r["weight"] for r in rows])
    h_robust = weighted_median([r["h_m"] for r in keep], [r["weight"] for r in keep])

    groups: dict[str, list[float]] = {}
    for r in keep:
        groups.setdefault(r["class"], []).append(r["h_m"])
    class_medians = {k: statistics.median(v) for k, v in groups.items()}
    h_class = statistics.median(class_medians.values())
    per_frame = {}
    for frame in sorted({r["frame"] for r in rows}):
        rs = [r for r in rows if r["frame"] == frame]
        per_frame[frame] = round(weighted_median(
            [r["h_m"] for r in rs], [r["weight"] for r in rs]), 3)

    baseline = json.loads((OUT / "bodyclass_anchor_summary.json").read_text(encoding="utf-8"))
    summary = {
        "reference_h_m": GT_H,
        "n_used": len(rows),
        "n_after_robust": len(keep),
        "h_width_weighted_median_m": round(h_all, 3),
        "dh_width_pct": round(100 * (h_all - GT_H) / GT_H, 2),
        "h_width_robust_m": round(h_robust, 3),
        "dh_width_robust_pct": round(100 * (h_robust - GT_H) / GT_H, 2),
        "h_width_classwise_m": round(h_class, 3),
        "dh_width_classwise_pct": round(100 * (h_class - GT_H) / GT_H, 2),
        "per_frame": per_frame,
        "class_medians_m": {k: round(v, 3) for k, v in class_medians.items()},
        "height_reference": {
            "h_class_weighted_median_m": baseline["h_class_weighted_median_m"],
            "dh_class_pct": baseline["dh_class_pct"],
            "class_median_of_medians_m": baseline["class_robust"]["median_of_class_medians"],
            "dh_class_median_of_medians_pct": baseline["class_robust"]["dh_median_of_medians_pct"],
        },
        "rows": rows,
    }
    (OUT / "width_anchor_summary.json").write_text(
        json.dumps(summary, indent=2), encoding="utf-8")

    print(f"GT h={GT_H}")
    print(f"used {len(rows)} width detections, {len(keep)} after robust filter")
    print(f"width weighted median h={h_all:.3f} "
          f"({summary['dh_width_pct']:+.2f}%)")
    print(f"width robust median h={h_robust:.3f} "
          f"({summary['dh_width_robust_pct']:+.2f}%)")
    print(f"width class-wise median h={h_class:.3f} "
          f"({summary['dh_width_classwise_pct']:+.2f}%)")
    print(f"height class-wise median h="
          f"{baseline['class_robust']['median_of_class_medians']:.3f} "
          f"({baseline['class_robust']['dh_median_of_medians_pct']:+.2f}%)")
    print(f"per-frame: {per_frame}")
    for row in rows:
        print(f'{row["frame"]:4s} {row["car"]:6s} {row["class"]:20s} '
              f'W={row["W_m"]:.3f} wpx={row["w_px"]:.1f} h={row["h_m"]:.3f}')

    fig, ax = plt.subplots(figsize=(9, 4.2), dpi=160)
    labels_x = [f'{r["frame"]}\n{r["car"]}' for r in rows]
    ax.scatter(range(len(rows)), [r["h_m"] for r in rows], s=28, color="#2563eb",
               label="width h per vehicle")
    ax.axhline(GT_H, color="#16a34a", lw=1.5, ls="--", label=f"GT {GT_H:.3f} m")
    ax.axhline(h_robust, color="#f59e0b", lw=1.2, ls=":",
               label=f"width robust {h_robust:.3f} m")
    ax.axhline(baseline["class_robust"]["median_of_class_medians"], color="#7c3aed",
               lw=1.2, ls="-.", label="height class-wise")
    ax.set_xticks(range(len(rows)))
    ax.set_xticklabels(labels_x, rotation=90, fontsize=6)
    ax.set_ylabel("camera height h (m)")
    ax.set_title("Cawang: width-based h from class-median widths")
    ax.legend(frameon=False, fontsize=7)
    fig.tight_layout()
    fig.savefig(OUT / "width_anchor.png")
    print(f"wrote {OUT / 'width_anchor_summary.json'}")
    print(f"wrote {OUT / 'width_anchor.png'}")


if __name__ == "__main__":
    main()
