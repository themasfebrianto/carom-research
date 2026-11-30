#!/usr/bin/env python
"""Cawang: auto-calibration with GeoCalib + median VP, vehicle-anchored scale.

Pipeline under test
-------------------
1. focal length from GeoCalib (single frames and multi-frame shared focal),
2. pitch/yaw from the median road vanishing point of 8 temporal-median frames,
3. metric scale (camera height) from one known vehicle, whose 8-corner box
   comes from UrbanOmniDetect-2,
4. compare f / pitch / yaw / h with the Cawang dash-fit reference.

The vehicle is the front-facing MPV at t=0, bbox 773.77,546.62-864.84,643.83
(Honda BR-V / Mobilio / Avanza class).  Its height is documented, so it acts
as the metric ruler.  The script reports several corner pairings because an
8-corner box is not a perfect cuboid: the roof front edge is lower than the
roof peak, so averaging all four vertical edges biases h low.

Run:
  py scripts/calib_compare/cawang_vehicle_autocalib.py
"""

from __future__ import annotations

import csv
import json
import math
import statistics
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "out" / "vehicle_anchor_scan" / "autocalib_vehicle"

# Cawang dash-fit reference (not an independent GT, but the best reference).
GT = {"f": 1082.58, "pitch": 2.432, "yaw": 0.271, "h": 8.876}
CX, CY = 640.0, 360.0


def pose(u: float, v: float, f: float) -> tuple[float, float]:
    """Pitch/yaw in the dash convention (positive down/right)."""
    pitch = math.degrees(math.atan2(CY - v, f))
    yaw = math.degrees(math.atan2((u - CX) * math.cos(math.radians(pitch)), f))
    return pitch, yaw


def h_ruler(h_px: float, v_bottom: float, v_top: float, horizon: float,
            H: float) -> float:
    return H * (v_bottom - horizon) / max(v_bottom - v_top, 1e-9)


def rear_face_h(kp: list[list[float]], H: float, horizon: float) -> float:
    """Height ruler on the semantic rear face (kp1/kp2 bottom, kp5/kp6 top).

    UrbanOmniDetect orders the bottom quad as front, rear, rear, front; the
    rear face is the one under the roof peak for an MPV, so it measures the
    full body height instead of the lower front roof edge.
    """
    vals = []
    for i in (1, 2):
        v_bottom = float(kp[i][1])
        v_top = float(kp[i + 4][1])
        vals.append(h_ruler(v_bottom - v_top, v_bottom, v_top, horizon, H))
    return statistics.mean(vals)


def load_vehicle() -> dict:
    data = json.loads((OUT / "urbanomni_probe6.json").read_text(encoding="utf-8"))
    car = next(c for c in data["t0"] if c["idx"] == 0)
    kp = car["kp"]
    bottom = [(p[0], p[1]) for p in kp[0:4]]
    top = [(p[0], p[1]) for p in kp[4:8]]
    # Pair i with i+4 (the UrbanOmniDetect ordering).
    edges = []
    for i in range(4):
        edges.append({
            "i": i,
            "x": round((bottom[i][0] + top[i][0]) / 2, 2),
            "v_bottom": round(bottom[i][1], 2),
            "v_top": round(top[i][1], 2),
            "h_px": round(bottom[i][1] - top[i][1], 2),
        })
    # Roof-peak face: the top edge with the smallest v.  Pair its two corners
    # with the matching bottom corners (same i).  For a front view this is the
    # rear face, whose roof edge is the highest point of the car.
    peak_i = min(range(4), key=lambda i: top[i][1])
    # The two corners on that top edge are peak_i and its horizontal partner.
    # UrbanOmniDetect top order is 0-1-2-3 around the quad: edges (0,3) and
    # (1,2).  Choose the edge (1,2) if the peak is 1 or 2, else (0,3).
    peak_edge = (1, 2) if peak_i in (1, 2) else (0, 3)
    # Front face: the bottom edge with the largest v (nearest face).
    front_i = max(range(4), key=lambda i: bottom[i][1])
    front_edge = (0, 3) if front_i in (0, 3) else (1, 2)

    def edge_h(edge: tuple[int, int], H: float, horizon: float) -> float:
        vals = []
        for i in edge:
            vals.append(h_ruler(edges[i]["h_px"], edges[i]["v_bottom"],
                                edges[i]["v_top"], horizon, H))
        return statistics.mean(vals)

    return {
        "car": car,
        "bottom": bottom,
        "top": top,
        "edges": edges,
        "peak_edge": peak_edge,
        "front_edge": front_edge,
        "mean_v_bottom": statistics.mean(p[1] for p in bottom),
        "mean_v_top": statistics.mean(p[1] for p in top),
        "mean_h_px": statistics.mean(edges[i]["h_px"] for i in range(4)),
        "bbox_h_px": car["bbox"][3] - car["bbox"][1],
        "edge_h": edge_h,
    }


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    vehicle = load_vehicle()

    # Median VP from the 8 temporal-median frames (established run).
    vp8 = json.loads((ROOT / "out/calib-compare/fusion/cawang_vp8.json")
                     .read_text(encoding="utf-8"))["median"]
    # Median VP from the 6 raw probe frames (consistency check).
    vp6 = json.loads((OUT / "vp_probe6.json").read_text(encoding="utf-8"))["median"]
    # GeoCalib: 8 temporal medians (single + multi shared), and 6 raw frames.
    geo8 = json.loads((ROOT / "out/cawang_geocalib_2026-11-29/"
                       "cawang_geocalib_summary.json").read_text(encoding="utf-8"))
    f_geo8 = float(geo8["single"]["f_median"])
    f_geo8_multi = float(geo8["multi"]["f_median"])
    raw_geo = []
    for t in (0, 120, 240, 360, 480, 570):
        p = OUT / "geocalib" / f"t{t}.json"
        if p.exists():
            raw_geo.append(json.loads(p.read_text(encoding="utf-8"))["fx"])
    f_geo6 = statistics.median(raw_geo) if raw_geo else float("nan")

    H_avanza = 1.695
    H_brv = 1.677
    H_mobilio = 1.700

    rows = []

    def add(name: str, f: float, u: float, v: float, h: float,
            note: str = "", pitch_yaw: tuple[float, float] | None = None) -> None:
        pitch, yaw = pitch_yaw if pitch_yaw is not None else pose(u, v, f)
        rows.append({
            "variant": name,
            "f_px": round(f, 2),
            "df_pct": round(100 * (f - GT["f"]) / GT["f"], 2),
            "pitch_deg": round(pitch, 3),
            "dpitch_deg": round(pitch - GT["pitch"], 3),
            "yaw_deg": round(yaw, 3),
            "dyaw_deg": round(yaw - GT["yaw"], 3),
            "h_m": round(h, 3),
            "dh_pct": round(100 * (h - GT["h"]) / GT["h"], 2),
            "f_pass_5": abs(f - GT["f"]) / GT["f"] < 0.05,
            "pose_pass_2": abs(pitch - GT["pitch"]) < 2 and abs(yaw - GT["yaw"]) < 2,
            "h_pass_5": abs(h - GT["h"]) / GT["h"] < 0.05,
            "note": note,
        })

    # h candidates, with the VP8 horizon.
    h_mean = h_ruler(vehicle["mean_h_px"], vehicle["mean_v_bottom"],
                     vehicle["mean_v_top"], vp8["v"], H_avanza)
    h_peak = vehicle["edge_h"](vehicle["peak_edge"], H_avanza, vp8["v"])
    h_front = vehicle["edge_h"](vehicle["front_edge"], H_avanza, vp8["v"])
    h_bbox = h_ruler(vehicle["bbox_h_px"], vehicle["car"]["bbox"][3],
                     vehicle["car"]["bbox"][1], vp8["v"], H_avanza)

    add("geo8 + vp8 + h_mean", f_geo8, vp8["u"], vp8["v"], h_mean,
        "mean of 4 vertical edges; biased low by the front roof edge")
    add("geo8 + vp8 + h_roofpeak", f_geo8, vp8["u"], vp8["v"], h_peak,
        "roof-peak vertical edge (rear face for a front view)")
    add("geo8 + vp8 + h_front", f_geo8, vp8["u"], vp8["v"], h_front,
        "nearest/front face; local height is below the roof peak")
    add("geo8 + vp8 + h_bbox", f_geo8, vp8["u"], vp8["v"], h_bbox,
        "raw 2D bbox; worst ruler (roof and tire contact at different depths)")
    add("geo8_multi + vp8 + h_roofpeak", f_geo8_multi, vp8["u"], vp8["v"], h_peak,
        "GeoCalib multi-frame shared focal")
    # Optional path: the 50/50 GeoCalib+AnyCalib median focal from the earlier
    # fusion run (blind, no dash reference).  Shown to separate the f problem
    # from the vehicle-h problem.
    f_fusion = 1076.1364
    add("geo+any50 + vp8 + h_roofpeak", f_fusion, vp8["u"], vp8["v"], h_peak,
        "f from 50/50 GeoCalib+AnyCalib fusion (outside the GeoCalib-only test)")
    add("geo6raw + vp6 + h_roofpeak", f_geo6, vp6["u"], vp6["v"], h_peak,
        "GeoCalib/VP on the 6 raw probe frames")
    add("gt_f + vp8 + h_roofpeak", GT["f"], vp8["u"], vp8["v"], h_peak,
        "control: perfect f, isolated VP and vehicle-anchor errors")
    add("gt_f + gt_pose + h_roofpeak", GT["f"], 0, 0, h_peak,
        "control: GT camera except h",
        pitch_yaw=(GT["pitch"], GT["yaw"]))

    # Sensitivity to the documented height of the MPV.
    sens = []
    for label, H in (("BR-V 1.677", H_brv), ("Avanza 1.695", H_avanza),
                     ("Mobilio 1.700", H_mobilio)):
        hh = vehicle["edge_h"](vehicle["peak_edge"], H, vp8["v"])
        sens.append({
            "model": label, "H_m": H, "h_m": round(hh, 3),
            "dh_pct": round(100 * (hh - GT["h"]) / GT["h"], 2),
        })

    # Second vehicle at t=120: same camera, different car and depth.  If the
    # rear-face ruler is sound, it must return the same camera height.
    probe = json.loads((OUT / "urbanomni_probe6.json").read_text(encoding="utf-8"))
    cross = []
    for key in ("t0", "t120"):
        car = next(c for c in probe[key] if c["idx"] == 0)
        hh = rear_face_h(car["kp"], H_avanza, vp8["v"])
        cross.append({
            "frame": key, "car": "car0", "bbox": car["bbox"],
            "conf": car["conf"], "h_m": round(hh, 3),
            "dh_pct": round(100 * (hh - GT["h"]) / GT["h"], 2),
        })
    cross_h = [c["h_m"] for c in cross]
    cross_spread = 100 * (max(cross_h) - min(cross_h)) / statistics.mean(cross_h)

    # Image fit vs metric distance.  The fitted X tells how far the camera
    # model places the same car; f*h is the distance scale that the image fit
    # can trade against the silhouette.
    mesh = ROOT / "out/vehicle_anchor_scan/cawang_vehicle/mesh_fit"
    mesh_cases = [
        ("cawang_t0_car0_avanza_gtcam", "GT f/h"),
        ("cawang_t0_car0_avanza_auto_geo_hpeak", "auto geo + h_roofpeak"),
        ("cawang_t0_car0_avanza_auto_geo_hmean", "auto geo + h_mean"),
        ("cawang_t0_car0_avanza_auto_freef", "auto + free f"),
        ("cawang_t0_car0_avanza_auto_freeh", "auto + free h"),
        ("cawang_t0_car0_avanza_auto_fusion_hpeak",
         "fusion 50/50 + h_roofpeak"),
    ]
    gt_fit = json.loads((mesh / "cawang_t0_car0_avanza_gtcam" / "fit.json")
                        .read_text(encoding="utf-8"))
    gt_x = float(gt_fit["X_m"])
    gt_fh = float(gt_fit["f_px"]) * float(gt_fit["h_m"])
    distance_rows = []
    for case, label in mesh_cases:
        p = mesh / case / "fit.json"
        if not p.exists():
            continue
        fit = json.loads(p.read_text(encoding="utf-8"))
        fh = float(fit["f_px"]) * float(fit["h_m"])
        distance_rows.append({
            "case": label,
            "f_px": round(float(fit["f_px"]), 2),
            "h_m": round(float(fit["h_m"]), 3),
            "f_times_h": round(fh, 1),
            "dfh_pct": round(100 * (fh - gt_fh) / gt_fh, 2),
            "X_m": round(float(fit["X_m"]), 3),
            "dX_pct": round(100 * (float(fit["X_m"]) - gt_x) / gt_x, 2),
            "iou": round(float(fit["iou"]), 4),
            "chamfer_px": round(float(fit["chamfer_px"]), 2),
        })

    # Existing LearnPinhole AutoCalib on the 15 s Cawang clip, for context.
    existing = {
        "variant": "existing AutoCalib (15 s clip)",
        "f_px": 995.483, "df_pct": round(100 * (995.483 - GT["f"]) / GT["f"], 2),
        "pitch_deg": 2.9157, "dpitch_deg": round(2.9157 - GT["pitch"], 3),
        "yaw_deg": -0.6006, "dyaw_deg": round(-0.6006 - GT["yaw"], 3),
        "h_m": 7.3885, "dh_pct": round(100 * (7.3885 - GT["h"]) / GT["h"], 2),
        "f_pass_5": False, "pose_pass_2": True, "h_pass_5": False,
        "note": "GeoCalib + lane VP + Avanza tracker bbox reference",
    }
    rows.append(existing)

    summary = {
        "reference": GT,
        "median_vp8": vp8,
        "median_vp6_raw": vp6,
        "geocalib_8": {
            "f_single_median": f_geo8,
            "f_multi": f_geo8_multi,
            "pitch_single_median": geo8["single"]["pitch_median"],
            "roll_single_median": geo8["single"]["roll_median"],
        },
        "geocalib_6_raw": {
            "f_each": [round(v, 2) for v in raw_geo],
            "f_median": round(f_geo6, 2),
        },
        "vehicle": {
            "frame": "t0",
            "bbox": vehicle["car"]["bbox"],
            "conf": vehicle["car"]["conf"],
            "H_used_m": H_avanza,
            "mean_edge_px": round(vehicle["mean_h_px"], 2),
            "peak_edge_px": round(statistics.mean(
                [vehicle["edges"][i]["h_px"] for i in vehicle["peak_edge"]]), 2),
            "front_edge_px": round(statistics.mean(
                [vehicle["edges"][i]["h_px"] for i in vehicle["front_edge"]]), 2),
            "bbox_px": round(vehicle["bbox_h_px"], 2),
            "h_mean": round(h_mean, 3),
            "h_roofpeak": round(h_peak, 3),
            "h_front": round(h_front, 3),
            "h_bbox": round(h_bbox, 3),
            "height_sensitivity": sens,
        },
        "vehicle_crosscheck": {
            "vehicles": cross,
            "spread_pct": round(cross_spread, 3),
        },
        "distance_scale": distance_rows,
        "variants": rows,
    }
    (OUT / "autocalib_vehicle_summary.json").write_text(
        json.dumps(summary, indent=2), encoding="utf-8")

    fields = list(rows[0].keys())
    with (OUT / "autocalib_vehicle_variants.csv").open(
            "w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)

    with (OUT / "autocalib_vehicle_distance.csv").open(
            "w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(distance_rows[0].keys()))
        writer.writeheader()
        writer.writerows(distance_rows)

    print(f"GT: f={GT['f']:.2f} pitch={GT['pitch']:.3f} "
          f"yaw={GT['yaw']:.3f} h={GT['h']:.3f}")
    print(f"median VP8 ({vp8['u']:.2f}, {vp8['v']:.2f})  "
          f"VP6 raw ({vp6['u']:.2f}, {vp6['v']:.2f})")
    print(f"GeoCalib f: 8-median {f_geo8:.1f}, multi {f_geo8_multi:.1f}, "
          f"6-raw {f_geo6:.1f}")
    print(f"vehicle h: mean {h_mean:.3f}  roof-peak {h_peak:.3f}  "
          f"front {h_front:.3f}  bbox {h_bbox:.3f}")
    print()
    for row in rows:
        flags = ("F" if row["f_pass_5"] else "-") + \
                ("P" if row["pose_pass_2"] else "-") + \
                ("H" if row["h_pass_5"] else "-")
        print(f"{row['variant']:36s} f={row['f_px']:7.1f} "
              f"({row['df_pct']:+6.2f}%) p={row['pitch_deg']:6.3f} "
              f"({row['dpitch_deg']:+5.3f}) y={row['yaw_deg']:6.3f} "
              f"({row['dyaw_deg']:+5.3f}) h={row['h_m']:6.3f} "
              f"({row['dh_pct']:+6.2f}%) {flags}")
    print()
    for s in sens:
        print(f"{s['model']:16s} H={s['H_m']:.3f} -> h={s['h_m']:.3f} "
              f"({s['dh_pct']:+.2f}%)")
    print()
    print("vehicle cross-check (rear-face ruler, H=1.695):")
    for c in cross:
        print(f"  {c['frame']} {c['car']}: h={c['h_m']:.3f} ({c['dh_pct']:+.2f}%)")
    print(f"  spread {cross_spread:.2f}%")
    print()
    print("image fit vs metric distance (fitted car X):")
    for d in distance_rows:
        print(f"  {d['case']:26s} f*h={d['f_times_h']:8.1f} "
              f"({d['dfh_pct']:+6.2f}%)  X={d['X_m']:6.2f} m "
              f"({d['dX_pct']:+6.2f}%)  IoU={d['iou']:.3f}")
    print(f"wrote {OUT / 'autocalib_vehicle_summary.json'}")
    print(f"wrote {OUT / 'autocalib_vehicle_variants.csv'}")


if __name__ == "__main__":
    main()
