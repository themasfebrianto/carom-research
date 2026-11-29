#!/usr/bin/env python
"""Simple demo: print f_est vs f_gt from the SVLD 3D box PnP run.

No model inference. Reads the cached result of `svld_box_calib.py`.

Examples:
    py reports/presentation-f-2026-11-29/demo_pnp.py
    py reports/presentation-f-2026-11-29/demo_pnp.py --scene 0cam --limit 5
"""

from __future__ import annotations

import argparse
import csv
import statistics
from pathlib import Path


def main() -> None:
    root = Path(__file__).resolve().parents[2]
    ap = argparse.ArgumentParser()
    ap.add_argument("--csv", default=str(root / "out/svld_box_calib/images.csv"))
    ap.add_argument("--scene", default=None)
    ap.add_argument("--limit", type=int, default=10)
    args = ap.parse_args()

    path = Path(args.csv)
    if not path.exists():
        raise SystemExit(f"missing {path}; run scripts/svld_box_calib.py first")

    rows = list(csv.DictReader(path.open(encoding="utf-8")))
    if args.scene:
        rows = [r for r in rows if r["scene"] == args.scene]
    rows = rows[: args.limit]
    if not rows:
        raise SystemExit("no rows")

    print(f"{'scene':18s} {'image':28s} {'f_est':>10s} {'f_gt':>10s} {'error':>8s}")
    print("-" * 78)
    errors = []
    for row in rows:
        f_est = float(row["f_est"])
        f_gt = float(row["f_gt"])
        err = abs(f_est - f_gt) / f_gt * 100.0
        errors.append(err)
        print(f"{row['scene']:18s} {row['image']:28s} {f_est:10.1f} {f_gt:10.1f} {err:7.4f}%")
    print("-" * 78)
    print(f"median error: {statistics.median(errors):.4f}%  |  n={len(errors)}")
    print("Sumber: 3D box PnP world-space, box GT SVLD.")


if __name__ == "__main__":
    main()
