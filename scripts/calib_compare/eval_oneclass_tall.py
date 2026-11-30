#!/usr/bin/env python
"""Evaluate a one-class "tall passenger car" anchor from UVH-26 predictions.

Instead of classifying every vehicle into MPV/SUV/sedan/hatchback, accept only
high-confidence SUV/MUV predictions as tall-car anchors.  Every accepted car
uses the same height prior (H=1.70 m), so the camera height is a robust weighted
median over tall cars only.  Everything else falls back to the generic anchor.

Run:
  py scripts/calib_compare/eval_oneclass_tall.py
"""
from __future__ import annotations

import argparse
import json
import statistics
from collections import Counter
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
AUTOCALIB = ROOT / "out" / "vehicle_anchor_scan" / "autocalib_vehicle"
UVH_DIR = ROOT / "out" / "vehicle_anchor_scan" / "uvh26_bodyclass"
TALL_H = 1.70


def manual_group(label: str) -> str | None:
    label = (label or "").lower()
    if "hatchback" in label or "sedan" in label:
        return "low"
    if "mpv" in label or "suv" in label:
        return "mid"
    return None


def weighted_median(values: list[float], weights: list[float]) -> float:
    order = np.argsort(values)
    v = np.asarray(values)[order]
    w = np.asarray(weights)[order]
    c = np.cumsum(w)
    return float(v[np.searchsorted(c, 0.5 * c[-1])])


def robust_median(rows: list[tuple[float, float]]) -> tuple[float, float, int]:
    values = [r[0] for r in rows]
    weights = [r[1] for r in rows]
    med = statistics.median(values)
    mad = statistics.median([abs(v - med) for v in values])
    keep = [r for r in rows if abs(r[0] - med) <= 2.5 * max(mad, 1e-6)]
    h = weighted_median([r[0] for r in keep], [r[1] for r in keep])
    h_all = weighted_median(values, weights)
    return h_all, h, len(keep)


def evaluate(base: dict, uvh: dict, classes: tuple[str, ...], threshold: float) -> dict:
    pred = {(r["frame"], r["car"]): r for r in uvh["rows"]}
    accepted = []
    rows = []
    for r in base["rows"]:
        p = pred.get((r["frame"], r["car"]))
        if not p or not p.get("matched"):
            continue
        if p["pred_class"] not in classes or p["pred_conf"] < threshold:
            continue
        accepted.append((r, p))
        rows.append((r["h_m"] * TALL_H / r["H_class_m"], r["weight"]))
    if not rows:
        return {
            "classes": list(classes), "threshold": threshold,
            "n_accepted": 0, "coverage": 0.0, "precision": None,
            "h_all": None, "h_robust": None,
        }
    correct = sum(1 for r, _ in accepted if manual_group(r["class"]) == "mid")
    h_all, h_robust, keep = robust_median(rows)
    return {
        "classes": list(classes),
        "threshold": threshold,
        "n_accepted": len(rows),
        "coverage": round(len(rows) / len(base["rows"]), 3),
        "precision": round(correct / len(rows), 3),
        "n_correct": correct,
        "h_all": round(h_all, 3),
        "h_robust": round(h_robust, 3),
        "dh_robust_pct": round(100 * (h_robust - base["reference_h_m"]) / base["reference_h_m"], 2),
        "n_after_robust": keep,
        "frames": dict(Counter(r["frame"] for r, _ in accepted)),
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default=str(AUTOCALIB / "bodyclass_anchor_summary.json"))
    ap.add_argument("--uvh", default=str(UVH_DIR / "uvh26_yolo11x_1920.json"))
    ap.add_argument("--host", default="SUV+MUV")
    args = ap.parse_args()

    base = json.loads(Path(args.base).read_text(encoding="utf-8"))
    uvh = json.loads(Path(args.uvh).read_text(encoding="utf-8"))
    thresholds = [0.3, 0.4, 0.5, 0.6, 0.7]
    variants = [("SUV",), ("SUV", "MUV")]

    results = []
    for classes in variants:
        for threshold in thresholds:
            results.append(evaluate(base, uvh, classes, threshold))

    # Manual tall-only baseline: all 15 mid-group vehicles with H=1.70.
    manual_rows = [
        (r["h_m"] * TALL_H / r["H_class_m"], r["weight"])
        for r in base["rows"] if manual_group(r["class"]) == "mid"
    ]
    h_all, h_robust, keep = robust_median(manual_rows)
    manual = {
        "classes": ["manual tall (MPV/SUV)"],
        "threshold": None,
        "n_accepted": len(manual_rows),
        "coverage": round(len(manual_rows) / len(base["rows"]), 3),
        "precision": 1.0,
        "n_correct": len(manual_rows),
        "h_all": round(h_all, 3),
        "h_robust": round(h_robust, 3),
        "dh_robust_pct": round(100 * (h_robust - base["reference_h_m"]) / base["reference_h_m"], 2),
        "n_after_robust": keep,
        "frames": dict(Counter(r["frame"] for r in base["rows"]
                               if manual_group(r["class"]) == "mid")),
    }

    payload = {
        "reference_h_m": base["reference_h_m"],
        "tall_h_m": TALL_H,
        "manual_tall": manual,
        "selectors": results,
    }
    out = UVH_DIR / "oneclass_tall_summary.json"
    out.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    print(f"GT h={base['reference_h_m']:.3f}")
    print(f"{'selector':12s} {'th':>4s} {'n':>2s} {'cov':>6s} {'prec':>6s} {'h_all':>6s} {'h_robust':>8s} {'err':>7s}")
    for r in [manual, *results]:
        th = "-" if r["threshold"] is None else f'{r["threshold"]:.1f}'
        prec = "-" if r["precision"] is None else f'{100 * r["precision"]:.0f}%'
        print(f"{'+'.join(r['classes']):12s} {th:>4s} {r['n_accepted']:2d} "
              f"{100 * r['coverage']:5.0f}% {prec:>6s} "
              f"{r['h_all']:6.3f} {r['h_robust']:8.3f} {r['dh_robust_pct']:+6.2f}%")
    print(f"wrote {out}")


if __name__ == "__main__":
    main()
