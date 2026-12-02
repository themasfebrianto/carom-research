#!/usr/bin/env python
"""Build the curated tables for reports/wh-learnpinhole-2026-12-02/.

Run after scripts/learnpinhole_wh_eval.py and
scripts/learnpinhole_wh_container.py:

  py scripts\\learnpinhole_wh_report.py
"""

from __future__ import annotations

import csv
import json
import math
import shutil
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
OUT = REPO / "out/learnpinhole-wh"
REPORT = REPO / "reports/wh-learnpinhole-2026-12-02"

GT_TAGS = ("avanza_putih_t1", "avanza_gelap_t8")
W_OVERALL_GT = 1.860  # Avanza body 1.730 + mirrors ~0.130 m (Cawang body-W report)


def load():
    payload = json.loads((OUT / "instances.json").read_text(encoding="utf-8"))
    container = None
    cpath = OUT / "container/container_fit.json"
    if cpath.exists():
        container = json.loads(cpath.read_text(encoding="utf-8"))
    return payload, container


def pct(value, gt):
    return (value / gt - 1.0) * 100.0 if gt else None


def aggregate(rows, dim):
    values = [row[dim] for row in rows if row.get(dim) is not None]
    if not values:
        return None
    n = len(values)
    abs_values = [abs(v) for v in values]
    return dict(
        n=n,
        bias_pct=sum(values) / n,
        mae_pct=sum(abs_values) / n,
        mape_pct=sum(abs_values) / n,
        rmse_pct=math.sqrt(sum(v * v for v in values) / n),
        p90_pct=sorted(abs_values)[max(0, math.ceil(0.9 * n) - 1)],
        max_abs_pct=max(abs_values),
    )


def main():
    payload, container = load()
    REPORT.mkdir(parents=True, exist_ok=True)

    instances = [r for r in payload["instances"] if r["tag"] in GT_TAGS]
    anchors = {a["name"]: a for a in payload["anchors"]}

    summary_rows = []
    for r in instances:
        base = dict(
            tag=r["tag"],
            model=r["model"],
            view=r["view"],
            clean=r["clean"],
            side_ratio=round(r["side_ratio_median"], 3),
            depth_m=r["depth_m"],
            n=r["n"],
            n_raw=r["n_raw"],
            hull_iou=round(r["hull_iou_median"], 3),
            W_meas=round(r["w_median"], 3),
            H_meas=round(r["h_median"], 3),
            W_body_gt=r["w_gt"],
            W_overall_gt=W_OVERALL_GT,
            H_gt=r["h_gt"],
            W_err_body_pct=round(pct(r["w_median"], r["w_gt"]), 2),
            W_err_overall_pct=round(pct(r["w_median"], W_OVERALL_GT), 2),
            H_err_pct=round(pct(r["h_median"], r["h_gt"]), 2),
            aspect_meas=round(r["h_median"] / r["w_median"], 3),
            aspect_gt=round(r["h_gt"] / r["w_gt"], 3),
            aspect_err_pct=round(
                (r["h_median"] / r["w_median"]) / (r["h_gt"] / r["w_gt"]) * 100 - 100,
                2,
            ),
        )
        summary_rows.append(base)

    with (REPORT / "summary.csv").open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(summary_rows[0].keys()))
        writer.writeheader()
        writer.writerows(summary_rows)

    gate_rows = []
    for r in instances:
        gate_rows.append(dict(
            tag=r["tag"],
            n_raw=r["n_raw"],
            n_gated=r["n"],
            W_raw=round(r["w_raw_median"], 3),
            H_raw=round(r["h_raw_median"], 3),
            W_gated=round(r["w_median"], 3),
            H_gated=round(r["h_median"], 3),
            W_change_pct=round(
                (r["w_median"] / r["w_raw_median"] - 1) * 100, 2),
            H_change_pct=round(
                (r["h_median"] / r["h_raw_median"] - 1) * 100, 2),
            note="gate hull_iou >= 0.85",
        ))
    with (REPORT / "gate_effect.csv").open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(gate_rows[0].keys()))
        writer.writeheader()
        writer.writerows(gate_rows)

    # Anchor table: every GT instance under every scale.
    anchor_rows = []
    for name, a in anchors.items():
        row = dict(anchor=name, h_m=round(a["height"], 3), source=a["source"])
        for r in instances:
            v = r["anchors"].get(name)
            if not v:
                continue
            key = r["tag"]
            row[f"{key}_W"] = round(v["W"], 3)
            row[f"{key}_H"] = round(v["H"], 3)
            row[f"{key}_W_err_body_pct"] = round(pct(v["W"], r["w_gt"]), 2)
            row[f"{key}_H_err_pct"] = round(pct(v["H"], r["h_gt"]), 2)
        anchor_rows.append(row)
    with (REPORT / "anchors.csv").open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(anchor_rows[0].keys()))
        writer.writeheader()
        writer.writerows(anchor_rows)

    # Metrics per anchor and per view.
    metrics = {"anchors": {}, "views": {}, "notes": {}}
    for name in anchors:
        for group_name, group in (
            ("all_clean", instances),
            ("face_only", [r for r in instances if r["side_ratio_median"] < 0.20]),
            ("three_quarter", [r for r in instances if r["side_ratio_median"] >= 0.20]),
        ):
            w_err = []
            h_err = []
            for r in group:
                v = r["anchors"].get(name)
                if not v:
                    continue
                w_err.append(pct(v["W"], r["w_gt"]))
                h_err.append(pct(v["H"], r["h_gt"]))
            metrics["anchors"].setdefault(name, {})[group_name] = dict(
                W=aggregate([{"W": v} for v in w_err], "W") if w_err else None,
                H=aggregate([{"H": v} for v in h_err], "H") if h_err else None,
                note="errors are percent; W uses body GT",
            )

    # View split under the lane anchor (the app's current default).
    for group_name, group in (
        ("all_clean", instances),
        ("face_only", [r for r in instances if r["side_ratio_median"] < 0.20]),
        ("three_quarter", [r for r in instances if r["side_ratio_median"] >= 0.20]),
    ):
        points = []
        for r in group:
            points.append(dict(
                tag=r["tag"],
                view=r["view"],
                side_ratio=round(r["side_ratio_median"], 3),
                W_err_body_pct=round(pct(r["w_median"], r["w_gt"]), 2),
                W_err_overall_pct=round(pct(r["w_median"], W_OVERALL_GT), 2),
                H_err_pct=round(pct(r["h_median"], r["h_gt"]), 2),
                aspect_err_pct=round(
                    (r["h_median"] / r["w_median"])
                    / (r["h_gt"] / r["w_gt"]) * 100 - 100, 2),
            ))
        metrics["views"][group_name] = points

    # Truck sanity.
    truck_rows = []
    for r in payload.get("trucks", []):
        truck_rows.append(dict(
            tag=r["tag"],
            model=r["model"],
            view=r["view"],
            n=r["n"],
            W_meas=None if r["w_median"] is None else round(r["w_median"], 3),
            H_meas=None if r["h_median"] is None else round(r["h_median"], 3),
            W_legal_max=2.500,
            H_legal_max=4.200,
            W_over_legal=bool(r["w_median"] and r["w_median"] > 2.500),
            H_over_legal=bool(r["h_median"] and r["h_median"] > 4.200),
            note=r["note"],
        ))
    with (REPORT / "trucks.csv").open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(truck_rows[0].keys()))
        writer.writeheader()
        writer.writerows(truck_rows)

    # Container table.
    container_rows = []
    if container:
        b = container["container_w"]["best"]
        container_rows.append(dict(
            case="3D box, H fixed 2.591",
            W_m=round(b["W_m"], 3),
            H_m=2.591,
            Z0_m=round(b["Z0_m"], 3),
            L_m=round(b["L_m"], 3),
            IoU=round(b["iou"], 3),
            W_err_pct=round(pct(b["W_m"], 2.438), 2),
            H_err_pct=0.0,
            note="W 2.34-2.80 across methods; not a clean anchor",
        ))
        for case in container["face_attempt"]["cases"]:
            c = case["best"]
            container_rows.append(dict(
                case=f"rear face, {case['case']}",
                W_m=round(c["W_m"], 3),
                H_m=round(c["H_m"], 3),
                Z0_m=round(c["Z0_m"], 3),
                L_m=None,
                IoU=round(c["iou"], 3),
                W_err_pct=round(pct(c["W_m"], 2.438), 2),
                H_err_pct=round(pct(c["H_m"], 2.591), 2),
                note="physical Z0 gives low IoU; H not identifiable",
            ))
    with (REPORT / "container.csv").open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(container_rows[0].keys()))
        writer.writeheader()
        writer.writerows(container_rows)

    (REPORT / "metrics.json").write_text(json.dumps(metrics, indent=2), encoding="utf-8")
    (REPORT / "instances.json").write_text(
        json.dumps(dict(
            video=payload["video"],
            auto=payload["auto"],
            baseline=payload["baseline"],
            anchors=payload["anchors"],
            instances=instances,
            trucks=payload.get("trucks", []),
            container=container,
        ), indent=2), encoding="utf-8")

    shutil.copyfile(OUT / "per_frame.csv", REPORT / "per_frame.csv")

    print("summary")
    for row in summary_rows:
        print(
            f"  {row['tag']:16s} {row['view']:10s} "
            f"W {row['W_meas']:.3f} ({row['W_err_body_pct']:+.1f}% body, "
            f"{row['W_err_overall_pct']:+.1f}% overall)  "
            f"H {row['H_meas']:.3f} ({row['H_err_pct']:+.1f}%)  "
            f"aspect {row['aspect_err_pct']:+.1f}%"
        )
    print("\ngate effect")
    for row in gate_rows:
        print(f"  {row['tag']:16s} n {row['n_raw']}->{row['n_gated']}  "
              f"H {row['H_raw']:.3f}->{row['H_gated']:.3f} "
              f"({row['H_change_pct']:+.1f}%)  "
              f"W {row['W_raw']:.3f}->{row['W_gated']:.3f} "
              f"({row['W_change_pct']:+.1f}%)")
    print("\nanchors")
    for row in anchor_rows:
        print(f"  {row['anchor']:15s} h={row['h_m']:.3f}")
    print("\ntrucks")
    for row in truck_rows:
        print(f"  {row['tag']:16s} W={row['W_meas']} H={row['H_meas']}")
    print(f"\nwrote {REPORT}")


if __name__ == "__main__":
    main()
