"""ViewGate: accept only face-consistent vehicle views for W measurement.

Two stages:
  1. visual gate  : reject true side views (aspect, symmetry, profile,
                    camera-ray angle)
  2. consistency  : accept only when the 3-seed W fit agrees with the
                    factory body width (0.96 <= W/W_gt <= 1.04)

The second stage is the decisive one: on Cawang, mask shape alone cannot
separate a face view from a 3/4 view (e.g. Xpander t180 and t255 have nearly
the same mask aspect/symmetry), but their W fits differ by 15%.

Usage:
  python scripts\\view_gate.py
  python scripts\\view_gate.py --validate
"""

from __future__ import annotations

import argparse
import csv
import json
import math
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parents[1]
DATA = REPO / "out/suv-w-test"
RESULTS = DATA / "suv_w_results.json"
OUT_CSV = DATA / "view_gate.csv"
OUT_JSON = DATA / "view_gate.json"

# gate thresholds
ASPECT_SIDE = 1.40       # a true side view is much wider than tall
SYM_MIN = 0.75
R_TB_MAX = 1.10
FACE_GEO_MIN = 0.85
W_RATIO_LO = 0.96
W_RATIO_HI = 1.04
IOU_MIN = 0.89
SPREAD_MAX = 0.08        # 8 cm across seeds


def mask_features(mask: np.ndarray):
    h, w = mask.shape
    left = np.full(h, np.nan)
    right = np.full(h, np.nan)
    for y in range(h):
        xs = np.where(mask[y])[0]
        if len(xs):
            left[y] = xs.min()
            right[y] = xs.max()
    valid = ~np.isnan(left)
    if valid.sum() < 5:
        return None
    width = right - left + 1
    aspect = w / h
    fill = mask.sum() / (w * h)
    c = (w - 1) / 2.0
    sym = 1.0 - float(np.nanmean(np.abs(left + right - 2 * c))
                      / max(1.0, np.nanmean(width)))
    rows = np.where(valid)[0]
    n = len(rows)
    top = width[rows[:max(1, n // 5)]]
    bottom = width[rows[-max(1, n // 5):]]
    r_tb = float(np.nanmedian(top) / max(1.0, np.nanmedian(bottom)))
    return dict(aspect=float(aspect), fill=float(fill), sym=float(sym),
                r_tb=r_tb, w=int(w), h=int(h))


def camera_angle(bbox, gp):
    g = gp.to_ground(((bbox[0] + bbox[2]) / 2, bbox[3]))
    if g is None:
        return None
    X, Y = float(g[0]), float(g[1])
    norm = math.hypot(X, Y)
    return abs(Y) / max(1e-6, norm), abs(X) / max(1e-6, norm)


def classify(feats, face_geo, w_ratio, iou, spread_robust):
    """Return view, measurable, reason."""
    visual_ok = (feats["aspect"] < ASPECT_SIDE
                 and feats["sym"] >= SYM_MIN
                 and feats["r_tb"] <= R_TB_MAX
                 and face_geo >= FACE_GEO_MIN)
    if feats["aspect"] >= ASPECT_SIDE:
        return "SIDE", False, "aspect >= 1.40"
    if not visual_ok:
        return "THREE_QUARTER", False, "visual gate failed"
    if not (W_RATIO_LO <= w_ratio <= W_RATIO_HI):
        return "THREE_QUARTER", False, "W ratio outside 0.96-1.04"
    if iou < IOU_MIN:
        return "UNKNOWN", False, f"IoU {iou:.3f} < {IOU_MIN}"
    if spread_robust > SPREAD_MAX:
        return "UNKNOWN", False, f"robust seed spread {spread_robust*100:.1f} cm"
    return "FACE", True, "face-consistent"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--validate", action="store_true")
    args = ap.parse_args()

    vehicles = {v["tag"]: v for v in json.loads(
        (DATA / "vehicles.json").read_text(encoding="utf-8"))}
    dets = {r["tag"]: r for r in json.loads(
        (DATA / "detections.json").read_text(encoding="utf-8"))}
    results = {r["tag"]: r for r in json.loads(
        RESULTS.read_text(encoding="utf-8"))}

    import sys
    sys.path.insert(0, r"D:\Kerjaan\LearnPinhole\backend")
    from app.cctv_fit.groundplane import GroundPlane  # noqa: E402
    gp = GroundPlane.from_pose(1082.58, 640, 360, 2.432, 0.271, 0.0, 8.876)

    rows = []
    for tag, v in vehicles.items():
        if tag not in results or tag not in dets:
            continue
        r = dets[tag]
        mask = np.load(DATA / "masks" / f"{tag}.npy").astype(bool)
        feats = mask_features(mask)
        ang = camera_angle(r["bbox"], gp)
        if feats is None or ang is None:
            continue
        face_geo, side_geo = ang
        res = results[tag]
        w_ratio = res["W_median"] / v["W_gt"]
        ws = np.array([x["W"] for x in res.get("seeds", [])])
        spread_robust = float(np.median(np.abs(ws - np.median(ws)))) if len(ws) else res["spread_m"]
        view, measurable, reason = classify(
            feats, face_geo, w_ratio, res["IoU_median"], spread_robust)
        row = dict(tag=tag, model=v["model"], W_gt=v["W_gt"],
                   W_fit=res["W_median"], W_ratio=w_ratio,
                   error_pct=100 * (w_ratio - 1),
                   view=view, measurable=bool(measurable), reason=reason,
                   IoU=res["IoU_median"], spread=res["spread_m"],
                   spread_robust=spread_robust,
                   aspect=feats["aspect"], sym=feats["sym"],
                   r_tb=feats["r_tb"], fill=feats["fill"],
                   face_geo=face_geo, side_geo=side_geo)
        rows.append(row)

    rows.sort(key=lambda x: x["tag"])
    with OUT_CSV.open("w", newline="", encoding="utf-8") as fh:
        wr = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        wr.writeheader()
        wr.writerows(rows)
    OUT_JSON.write_text(json.dumps(rows, indent=2), encoding="utf-8")

    for row in rows:
        flag = "OK " if row["measurable"] else "   "
        print(f"{flag}{row['tag']:9s} {row['model']:22s} "
              f"W={row['W_fit']:.3f} ratio={row['W_ratio']:.3f} "
              f"({row['error_pct']:+6.2f}%)  {row['view']:13s} "
              f"aspect={row['aspect']:.2f} sym={row['sym']:.2f} "
              f"r_tb={row['r_tb']:.2f} sym_geo={row['face_geo']:.2f} "
              f"IoU={row['IoU']:.3f}")

    if args.validate:
        acc = [r for r in rows if r["measurable"]]
        rej = [r for r in rows if not r["measurable"]]
        rej_good = [r for r in rej if abs(r["error_pct"]) <= 4.0]
        rej_bad = [r for r in rej if abs(r["error_pct"]) > 4.0]
        err = np.array([r["error_pct"] for r in acc])
        print(f"\naccepted {len(acc)}/{len(rows)}")
        print(f"  bias   {err.mean():+.2f}% "
              f"({err.mean()*0.01*np.mean([r['W_gt'] for r in acc])*100:+.2f} cm)")
        print(f"  MAE    {np.abs(err).mean():.2f}%")
        print(f"  max    {np.abs(err).max():.2f}%")
        print(f"  spread median {np.median([r['spread'] for r in acc])*100:.1f} cm")
        print(f"  robust spread median {np.median([r['spread_robust'] for r in acc])*100:.1f} cm")
        print(f"  rejected good (<=4%): "
              f"{[r['tag'] for r in rej_good]}")
        print(f"  rejected bad  (>4%) : "
              f"{[r['tag'] for r in rej_bad]}")
    print(f"\nwrote {OUT_CSV}")


if __name__ == "__main__":
    main()
