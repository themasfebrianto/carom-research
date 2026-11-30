"""Summarize within-model dimension variation from data/vehicle_dimensions_id.csv."""

from __future__ import annotations

import csv
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "data" / "vehicle_dimensions_id.csv"


def range_pct(values: list[float]) -> float:
    mid = sum(values) / len(values)
    return 100.0 * (max(values) - min(values)) / mid


def main() -> None:
    rows = list(csv.DictReader(SRC.open(encoding="utf-8")))
    groups: dict[str, list[dict]] = defaultdict(list)
    for row in rows:
        groups[row["model"]].append(row)

    print(f"{'model':12s} {'n':>2s} {'L range%':>9s} {'W range%':>9s} {'H range%':>9s}")
    for model, items in groups.items():
        lengths = [float(r["length_mm"]) for r in items]
        widths = [float(r["width_mm"]) for r in items]
        heights = [float(r["height_mm"]) for r in items]
        print(
            f"{model:12s} {len(items):2d} "
            f"{range_pct(lengths):9.1f} {range_pct(widths):9.1f} {range_pct(heights):9.1f}"
        )


if __name__ == "__main__":
    main()
