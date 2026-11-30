#!/usr/bin/env python
"""Cawang: brand-free vehicle anchors from body-class height priors.

No make/model identification.  Each detected vehicle gets a body-class height
prior (MPV, SUV, sedan, hatchback, pickup, van); the camera height is the
weighted median of ``h_i`` over several vehicles/frames.  The per-vehicle
ruler is the semantic rear face (kp1/kp2 ground, kp5/kp6 roof), which is the
face under the roof peak.

Run:
  py scripts/calib_compare/cawang_bodyclass_anchor.py
"""
from __future__ import annotations

import json
import math
import statistics
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "out" / "vehicle_anchor_scan" / "autocalib_vehicle"
GT_H = 8.876
V_HORIZON = 312.4081       # median VP8, static Cawang camera
GENERIC_H = 1.70           # fallback when the body class is unknown

PRIORS = {
    "MPV": 1.695,
    "MPV besar": 1.795,
    "SUV": 1.70,
    "sedan": 1.45,
    "hatchback": 1.50,
    "pickup": 1.80,
    "van": 1.90,
    "truk": 2.60,
    "bus": 3.20,
    "unknown": GENERIC_H,
}
# Class uncertainty: split the prior.
COMBINED = {
    "MPV/SUV": 1.70,
    "MPV/MPV besar": 1.745,
    "sedan/hatchback": 1.475,
    "SUV/MPV": 1.70,
    "MPV besar/SUV": 1.745,
    "hatchback/MPV kecil": 1.50,
}


def prior_for(label: str) -> float:
    label = (label or "unknown").strip()
    if label in PRIORS:
        return PRIORS[label]
    if label in COMBINED:
        return COMBINED[label]
    # A label like "MPV (mungkin SUV)" still contains a usable class.  Check
    # longer names first so "MPV besar" is not shadowed by "MPV".
    for key in sorted(PRIORS, key=len, reverse=True):
        if key != "unknown" and key in label:
            return PRIORS[key]
    return GENERIC_H


def car_h(car: dict, H: float) -> dict | None:
    x1, y1, x2, y2 = car["bbox"]
    if car["conf"] < 0.40 or car["hpx"] < 40:
        return None
    if x1 < 8 or x2 > 1272 or y1 < 8 or y2 > 712:
        return None
    kp = car["kp"]
    vb = (float(kp[1][1]) + float(kp[2][1])) / 2.0
    vt = (float(kp[5][1]) + float(kp[6][1])) / 2.0
    h_px = vb - vt
    if h_px < 22 or vb <= V_HORIZON:
        return None
    h = H * (vb - V_HORIZON) / h_px
    if not 5.0 <= h <= 12.0:
        return None
    return {
        "h_m": h,
        "h_px": h_px,
        "vb": vb,
        "vt": vt,
        "weight": min(max((car["hpx"] / 60.0) ** 2, 0.5), 4.0),
    }


def weighted_median(values: list[float], weights: list[float]) -> float:
    order = np.argsort(values)
    v = np.asarray(values)[order]
    w = np.asarray(weights)[order]
    c = np.cumsum(w)
    return float(v[np.searchsorted(c, 0.5 * c[-1])])


def main() -> None:
    det = json.loads((OUT / "urbanomni_probe6.json").read_text(encoding="utf-8"))
    labels_path = OUT / "bodyclass_labels.json"
    labels = json.loads(labels_path.read_text(encoding="utf-8")) if labels_path.exists() else {}

    rows = []
    for frame, cars in det.items():
        for car in cars:
            spec = labels.get(frame, {}).get(f"car{car['idx']}")
            label = spec.get("class", "unknown") if spec else "unknown"
            class_conf = spec.get("confidence", "unknown") if spec else "unknown"
            H = prior_for(label)
            res = car_h(car, H)
            if res is None:
                continue
            res_generic = car_h(car, GENERIC_H)
            rows.append({
                "frame": frame,
                "car": f"car{car['idx']}",
                "class": label,
                "class_conf": class_conf,
                "H_class_m": H,
                "conf": car["conf"],
                "bbox_hpx": car["hpx"],
                "h_m": round(res["h_m"], 3),
                "h_generic_m": round(res_generic["h_m"], 3) if res_generic else None,
                "h_px": round(res["h_px"], 2),
                "weight": round(res["weight"], 3),
            })

    # Generic prior on the same rows, for the "no class information" baseline.
    generic = []
    for frame, cars in det.items():
        for car in cars:
            res = car_h(car, GENERIC_H)
            if res is not None:
                generic.append(res["h_m"])

    # Robust rejection: keep within 2.5 MAD of the class-prior median.
    hs = [r["h_m"] for r in rows]
    med = statistics.median(hs) if hs else float("nan")
    mad = statistics.median([abs(h - med) for h in hs]) if hs else 0.0
    keep = [r for r in rows if abs(r["h_m"] - med) <= 2.5 * max(mad, 1e-6)]
    for r in rows:
        r["robust_keep"] = r in keep

    # Per-frame weighted median on the robust rows.
    per_frame = {}
    for frame in det:
        sub = [r for r in keep if r["frame"] == frame]
        if sub:
            per_frame[frame] = round(
                weighted_median([r["h_m"] for r in sub],
                                [r["weight"] for r in sub]), 3)

    final_h = weighted_median([r["h_m"] for r in keep],
                              [r["weight"] for r in keep]) if keep else float("nan")
    generic_h = weighted_median(
        generic, [min(max((h / 1.0) ** 0, 0.5), 1.0) for h in generic]
    ) if generic else float("nan")
    frame_medians = list(per_frame.values())
    h_frame_med = statistics.median(frame_medians) if frame_medians else float("nan")
    hi = [r for r in keep if r["class_conf"] in ("high", "medium")]
    h_hi = weighted_median([r["h_m"] for r in hi],
                           [r["weight"] for r in hi]) if hi else float("nan")
    gen_keep = [r for r in keep if r["h_generic_m"] is not None]
    h_generic_kept = weighted_median(
        [r["h_generic_m"] for r in gen_keep],
        [r["weight"] for r in gen_keep]) if gen_keep else float("nan")

    # Fully class-free pipeline: H=1.70 for every vehicle, its own robust filter.
    gen_all = [r for r in rows if r["h_generic_m"] is not None]
    gen_med = statistics.median([r["h_generic_m"] for r in gen_all])
    gen_mad = statistics.median([abs(r["h_generic_m"] - gen_med) for r in gen_all])
    gen_robust = [r for r in gen_all
                  if abs(r["h_generic_m"] - gen_med) <= 2.5 * max(gen_mad, 1e-6)]
    h_generic_pipe = weighted_median(
        [r["h_generic_m"] for r in gen_robust],
        [r["weight"] for r in gen_robust]) if gen_robust else float("nan")

    def class_stats(subset: list[dict]) -> dict:
        """Aggregate h within each body class, then across classes."""
        groups: dict[str, list[float]] = {}
        for r in subset:
            groups.setdefault(r["class"], []).append(r["h_m"])
        means = [statistics.mean(v) for v in groups.values()]
        medians = [statistics.median(v) for v in groups.values()]
        counts = [len(v) for v in groups.values()]
        return {
            "n_classes": len(groups),
            "mean_of_class_means": round(statistics.mean(means), 3),
            "median_of_class_medians": round(statistics.median(medians), 3),
            "count_weighted_mean": round(
                sum(m * c for m, c in zip(means, counts)) / sum(counts), 3),
            "classes": {k: round(statistics.median(v), 3) for k, v in groups.items()},
        }

    class_all = class_stats(rows)
    class_robust = class_stats(keep)

    summary = {
        "reference_h_m": GT_H,
        "horizon_v_px": V_HORIZON,
        "n_detections_used": len(rows),
        "n_after_robust": len(keep),
        "h_class_weighted_median_m": round(final_h, 3),
        "dh_class_pct": round(100 * (final_h - GT_H) / GT_H, 2),
        "h_median_of_frame_medians_m": round(h_frame_med, 3),
        "dh_frame_med_pct": round(100 * (h_frame_med - GT_H) / GT_H, 2),
        "h_high_medium_conf_m": round(h_hi, 3),
        "dh_high_medium_pct": round(100 * (h_hi - GT_H) / GT_H, 2),
        "n_high_medium": len(hi),
        "h_generic_weighted_median_m": round(generic_h, 3),
        "dh_generic_pct": round(100 * (generic_h - GT_H) / GT_H, 2),
        "h_generic_kept_m": round(h_generic_kept, 3),
        "dh_generic_kept_pct": round(100 * (h_generic_kept - GT_H) / GT_H, 2),
        "h_generic_pipeline_m": round(h_generic_pipe, 3),
        "dh_generic_pipeline_pct": round(100 * (h_generic_pipe - GT_H) / GT_H, 2),
        "n_generic_robust": len(gen_robust),
        "class_all": {
            **class_all,
            "dh_median_of_medians_pct": round(
                100 * (class_all["median_of_class_medians"] - GT_H) / GT_H, 2),
            "dh_count_weighted_pct": round(
                100 * (class_all["count_weighted_mean"] - GT_H) / GT_H, 2),
        },
        "class_robust": {
            **class_robust,
            "dh_median_of_medians_pct": round(
                100 * (class_robust["median_of_class_medians"] - GT_H) / GT_H, 2),
            "dh_count_weighted_pct": round(
                100 * (class_robust["count_weighted_mean"] - GT_H) / GT_H, 2),
        },
        "median_raw_m": round(med, 3),
        "mad_raw_m": round(mad, 3),
        "per_frame": per_frame,
        "rows": rows,
    }
    (OUT / "bodyclass_anchor_summary.json").write_text(
        json.dumps(summary, indent=2), encoding="utf-8")

    print(f"GT h={GT_H:.3f}")
    print(f"used {len(rows)} detections, {len(keep)} after robust filter")
    print(f"class-prior weighted median h={final_h:.3f} "
          f"({summary['dh_class_pct']:+.2f}%)")
    print(f"median of per-frame medians h={h_frame_med:.3f} "
          f"({summary['dh_frame_med_pct']:+.2f}%)")
    print(f"high/medium-confidence weighted median h={h_hi:.3f} "
          f"({summary['dh_high_medium_pct']:+.2f}%, n={len(hi)})")
    print(f"generic H=1.70 weighted median h={generic_h:.3f} "
          f"({summary['dh_generic_pct']:+.2f}%)")
    print(f"generic H=1.70 on the same robust rows h={h_generic_kept:.3f} "
          f"({summary['dh_generic_kept_pct']:+.2f}%)")
    print(f"fully class-free pipeline (generic H, own robust filter) h={h_generic_pipe:.3f} "
          f"({summary['dh_generic_pipeline_pct']:+.2f}%, n={len(gen_robust)})")
    print(f"class-wise (all): median of class medians h={class_all['median_of_class_medians']:.3f} "
          f"({summary['class_all']['dh_median_of_medians_pct']:+.2f}%), "
          f"count-weighted mean {class_all['count_weighted_mean']:.3f} "
          f"({summary['class_all']['dh_count_weighted_pct']:+.2f}%)")
    print(f"class-wise (robust): median of class medians h={class_robust['median_of_class_medians']:.3f} "
          f"({summary['class_robust']['dh_median_of_medians_pct']:+.2f}%), "
          f"count-weighted mean {class_robust['count_weighted_mean']:.3f} "
          f"({summary['class_robust']['dh_count_weighted_pct']:+.2f}%)")
    print(f"per-frame: {per_frame}")
    print()
    for r in rows:
        flag = "" if r["robust_keep"] else "  (rejected)"
        print(f"{r['frame']:5s} {r['car']:6s} {r['class']:14s} "
              f"H={r['H_class_m']:.3f} h={r['h_m']:.3f} "
              f"edge={r['h_px']:.1f}px w={r['weight']:.2f}{flag}")

    # Plot: every h_i, per-frame median, GT.
    fig, ax = plt.subplots(figsize=(8.0, 4.2), dpi=140)
    frames = list(det)
    xmap = {f: i for i, f in enumerate(frames)}
    for r in rows:
        color = "#2563eb" if r["robust_keep"] else "#dc2626"
        ax.scatter(xmap[r["frame"]], r["h_m"], s=28, c=color,
                   alpha=0.85, zorder=3)
        ax.annotate(r["car"].replace("car", ""), (xmap[r["frame"]], r["h_m"]),
                    textcoords="offset points", xytext=(4, 3), fontsize=7,
                    color=color)
    for frame, h in per_frame.items():
        ax.scatter(xmap[frame], h, s=90, marker="D", c="#111827",
                   zorder=4, label="per-frame median" if frame == frames[0] else None)
    ax.axhline(GT_H, color="#16a34a", lw=1.5, ls="--", label=f"GT {GT_H:.3f} m")
    ax.axhline(final_h, color="#f59e0b", lw=1.2, ls=":", label=f"class median {final_h:.3f} m")
    ax.axhline(h_frame_med, color="#7c3aed", lw=1.2, ls="-.",
               label=f"frame-median {h_frame_med:.3f} m")
    ax.set_xticks(range(len(frames)))
    ax.set_xticklabels(frames)
    ax.set_ylabel("camera height h (m)")
    ax.set_title("Cawang: brand-free vehicle anchors (body-class height priors)")
    ax.grid(True, alpha=0.25)
    ax.legend(fontsize=8, loc="best")
    fig.tight_layout()
    plot = OUT / "bodyclass_anchor.png"
    fig.savefig(plot)
    print(f"wrote {plot}")


if __name__ == "__main__":
    main()
