#!/usr/bin/env python
"""Run the VP-oriented fixed-template experiment on the Cawang 20 ft TEMA.

Target: ISO 20 ft container, L=6.058 m, W=2.438 m, H=2.591 m.
Camera: Cawang dash fit GT (f=1082.58, pitch=2.432 deg, yaw=0.271 deg,
h=8.876 m) and the Cawang median VP (651.4814, 312.4081).

The container is a fixed-size box. We fit only X, Y, Z0 and (optionally)
delta. The ISO dimensions are never fitted. The comparison against the dash
fit is a consistency check, not an independent ground truth.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
from pathlib import Path

import cv2
import numpy as np

import vp_template_fit as vf

D2R = math.pi / 180.0

IMAGE = "out/timepass/t247.jpg"
MASK = "out/timepass/gsam2_20ft/container_mask_0.npy"
CROP = (230, 450, 430, 680)
DIMS = {"L": 6.058, "W": 2.438, "H": 2.591}

# Cawang dash fit GT (KALIBRASI-CCTV-CAWANG-REV2.md).
F_DASH = 1082.58
PITCH_DASH = 2.432
YAW_DASH = 0.271
H_CAM = 8.876
VP = (651.4814, 312.4081)

OLD_FIT = {
    "L_m": 6.046,
    "W_m": 2.437,
    "Z0_m": 1.772,
    "yaw_deg": -0.01,
    "X_m": 27.47,
    "Y_m": -7.54,   # old code: +Y is image-right
    "iou": 0.9719,
}


def run_case(name: str, cam: dict, data: dict, out_root: Path,
             fix_delta: bool, free_f: bool = False,
             y_bounds: tuple[float, float] = (2.0, 15.0),
             maxiter: int = 80, popsize: int = 12) -> dict:
    out, _, ev = vf.fit_case(
        data, cam, DIMS, CROP, 256,
        fix_delta=fix_delta, free_f=free_f,
        delta_prior_deg=3.0, y_bounds=y_bounds,
        seed=0, maxiter=maxiter, popsize=popsize)
    case_dir = out_root / name
    case_dir.mkdir(parents=True, exist_ok=True)
    out.update({
        "case": name,
        "image": IMAGE,
        "mask": MASK,
        "crop": list(CROP),
        "template_m": DIMS,
        "vp": list(cam["vp"]) if cam.get("vp") else None,
    })
    (case_dir / "fit.json").write_text(json.dumps(out, indent=2),
                                       encoding="utf-8")
    X, Y, Z0, delta, _ = ev["params"]
    vf.write_box_obj(case_dir / "template.obj", X, Y, Z0, delta, DIMS)
    vp = cam.get("vp")
    vf.draw_overlay(data, ev, cam, DIMS, CROP, 256,
                    case_dir / "overlay.png", name, vp, MASK)
    return out


def run_profile(data: dict, out_root: Path,
                f_values: np.ndarray) -> list[dict]:
    rows = []
    prev = None
    for f in f_values:
        cam = vf.make_camera_from_vp(float(f), VP[0], VP[1], H_CAM)
        out, x, ev = vf.fit_case(
            data, cam, DIMS, CROP, 256,
            fix_delta=True, free_f=False,
            delta_prior_deg=3.0, y_bounds=(2.0, 15.0),
            seed=0, maxiter=40, popsize=8, init=prev)
        prev = np.asarray(x, dtype=float)
        rows.append({
            "f_px": round(float(f), 2),
            "iou": out["iou"],
            "chamfer_px": out["chamfer_px"],
            "X_m": out["X_m"],
            "Y_m": out["Y_m"],
            "Z0_m": out["Z0_m"],
            "camera_pitch_deg": out["pitch_deg"],
            "camera_yaw_deg": out["camera_yaw_deg"],
            "loss": out["loss"],
        })
        print(f"  f={f:7.1f}  IoU={out['iou']:.5f}  "
              f"chamfer={out['chamfer_px']:.3f}  "
              f"X={out['X_m']:.2f} Y={out['Y_m']:.2f} Z0={out['Z0_m']:.2f}")
    return rows


def write_profile(rows: list[dict], out_root: Path) -> None:
    out_root.mkdir(parents=True, exist_ok=True)
    with (out_root / "f_profile.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)

    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except Exception:
        return

    fs = [r["f_px"] for r in rows]
    ious = [r["iou"] for r in rows]
    cham = [r["chamfer_px"] for r in rows]
    best = max(rows, key=lambda r: r["iou"])
    fig, ax = plt.subplots(figsize=(7.2, 4.2), dpi=150)
    ax.plot(fs, ious, "o-", color="#1f77b4", lw=1.6, ms=4,
            label="IoU (fixed template)")
    ax.axvline(F_DASH, color="#d62728", ls="--", lw=1.2,
               label=f"dash fit f={F_DASH:.1f}")
    ax.axvline(best["f_px"], color="#2ca02c", ls=":", lw=1.2,
               label=f"best f={best['f_px']:.1f}")
    ax.set_xlabel("focal length f (px)")
    ax.set_ylabel("silhouette IoU")
    ax.set_title("Cawang 20 ft TEMA: fixed ISO template, VP-oriented")
    ax.grid(alpha=0.25)
    ax.legend(fontsize=8)
    fig.tight_layout()
    fig.savefig(out_root / "f_profile.png")
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(7.2, 3.6), dpi=150)
    ax.plot(fs, cham, "o-", color="#ff7f0e", lw=1.6, ms=4)
    ax.axvline(F_DASH, color="#d62728", ls="--", lw=1.2)
    ax.axvline(best["f_px"], color="#2ca02c", ls=":", lw=1.2)
    ax.set_xlabel("focal length f (px)")
    ax.set_ylabel("symmetric contour Chamfer (px)")
    ax.set_title("Contour residual vs f")
    ax.grid(alpha=0.25)
    fig.tight_layout()
    fig.savefig(out_root / "f_profile_chamfer.png")
    plt.close(fig)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="out/mesh_fit/cawang_20ft")
    ap.add_argument("--skip-profile", action="store_true")
    args = ap.parse_args()
    out_root = Path(args.out)
    out_root.mkdir(parents=True, exist_ok=True)

    data = vf.prepare(IMAGE, MASK, CROP, 256)

    dash = vf.make_camera(F_DASH, PITCH_DASH, YAW_DASH, H_CAM)
    vp = vf.make_camera_from_vp(F_DASH, VP[0], VP[1], H_CAM)

    cases = [
        ("dash_free", dash, False, False),
        ("dash_delta0", dash, True, False),
        ("vp_free", vp, False, False),
        ("vp_delta0", vp, True, False),
        ("vp_free_f", vp, True, True),
    ]
    results = {}
    for name, cam, fix_delta, free_f in cases:
        print(f"[case] {name}")
        results[name] = run_case(name, cam, data, out_root,
                                 fix_delta=fix_delta, free_f=free_f)

    profile = []
    if not args.skip_profile:
        print("[profile] f 900..1300 px")
        profile = run_profile(data, out_root,
                              np.arange(900.0, 1301.0, 20.0))
        write_profile(profile, out_root)

    summary = {
        "reference_dash_fit": {
            "f_px": F_DASH, "pitch_deg": PITCH_DASH,
            "yaw_deg": YAW_DASH, "h_m": H_CAM,
            "anchor_lane_width_m": 3.6,
            "note": "Cawang dash fit; not independent ground truth",
        },
        "median_vp": {"u": VP[0], "v": VP[1]},
        "template_m": DIMS,
        "old_free_box_fit": OLD_FIT,
        "cases": results,
        "f_profile": profile,
    }
    (out_root / "summary.json").write_text(json.dumps(summary, indent=2),
                                           encoding="utf-8")

    rows = []
    for name, r in results.items():
        rows.append({
            "case": name,
            "f_px": r["f_px"],
            "pitch_deg": r["pitch_deg"],
            "camera_yaw_deg": r["camera_yaw_deg"],
            "delta_deg": r["delta_deg"],
            "image_yaw_deg": r["image_yaw_deg"],
            "X_m": r["X_m"],
            "Y_m": r["Y_m"],
            "Z0_m": r["Z0_m"],
            "iou": r["iou"],
            "chamfer_px": r["chamfer_px"],
        })
    with (out_root / "cases.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)

    print(json.dumps({
        "cases": rows,
        "f_profile_best": max(profile, key=lambda r: r["iou"]) if profile else None,
        "f_profile_at_dash": min(profile, key=lambda r: abs(r["f_px"] - F_DASH))
        if profile else None,
    }, indent=2))


if __name__ == "__main__":
    main()
