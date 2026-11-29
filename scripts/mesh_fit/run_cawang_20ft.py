#!/usr/bin/env python
"""Find f from GeoCalib + median VP + a fixed-size mesh template.

Target: ISO 20 ft TEMA container in Cawang, L=6.058 m, W=2.438 m, H=2.591 m.
Input pose: GeoCalib focal length f0 and the Cawang median VP
(651.4814, 312.4081).  The container template is fixed; the fit solves f,
X, Y, Z0 (and optionally delta).  The dash fit is used only as the external
reference/GT comparison, never as the input focal length.

Pipeline:
  GeoCalib f0 -> VP pitch/yaw -> fixed ISO template -> fit f + pose
  -> compare f_mesh with dash fit f=1082.58.

The camera height h is a nuisance parameter.  The main run uses h=8.876 m
(site prior / dash fit height); the h-sensitivity loop shows how f moves when
h changes.  f is not taken from the dash fit.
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

# GeoCalib on the same frame (out/mesh_fit/cawang_20ft/geocalib_t247.json).
GEOCALIB_F0 = 989.405
GEOCALIB_PITCH = 1.979
GEOCALIB_ROLL = -0.245
GEOCALIB_UNC_PX = 216.294
GEOCALIB_JSON = "out/mesh_fit/cawang_20ft/geocalib_t247.json"


def load_geocalib(path: str = GEOCALIB_JSON) -> dict:
    """Read the GeoCalib JSON; fall back to the recorded values."""
    p = Path(path)
    if p.exists():
        raw = json.loads(p.read_text(encoding="utf-8"))
        return {
            "f_px": float(raw["fx"]),
            "pitch_deg": float(raw.get("pitch_deg_down_positive",
                                       GEOCALIB_PITCH)),
            "roll_deg": float(raw.get("roll_deg", GEOCALIB_ROLL)),
            "uncertainty_px": float(raw.get("focal_uncertainty_px",
                                            GEOCALIB_UNC_PX)),
            "json": path,
        }
    return {
        "f_px": GEOCALIB_F0,
        "pitch_deg": GEOCALIB_PITCH,
        "roll_deg": GEOCALIB_ROLL,
        "uncertainty_px": GEOCALIB_UNC_PX,
        "json": path,
    }

# Cawang dash fit reference (KALIBRASI-CCTV-CAWANG-REV2.md).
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


def pct_error(value: float, reference: float) -> float:
    return 100.0 * (value - reference) / reference


def run_case(name: str, cam: dict, data: dict, out_root: Path,
             fix_delta: bool, free_f: bool = False,
             free_h: bool = False,
             z0_bounds: tuple[float, float] = (1.0, 2.2),
             y_bounds: tuple[float, float] = (2.0, 15.0),
             maxiter: int = 80, popsize: int = 12) -> dict:
    out, _, ev = vf.fit_case(
        data, cam, DIMS, CROP, 256,
        fix_delta=fix_delta, free_f=free_f, free_h=free_h,
        delta_prior_deg=3.0, y_bounds=y_bounds,
        z0_bounds=z0_bounds,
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
    X, Y, Z0, delta, _, _ = ev["params"]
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
            label="mesh fit IoU (fixed template)")
    ax.axvline(GEOCALIB_F0, color="#9467bd", ls="-.", lw=1.2,
               label=f"GeoCalib f={GEOCALIB_F0:.1f}")
    ax.axvline(F_DASH, color="#d62728", ls="--", lw=1.2,
               label=f"dash fit f={F_DASH:.1f}")
    ax.axvline(best["f_px"], color="#2ca02c", ls=":", lw=1.2,
               label=f"mesh best f={best['f_px']:.1f}")
    ax.set_xlabel("focal length f (px)")
    ax.set_ylabel("silhouette IoU")
    ax.set_title("Cawang 20 ft TEMA: f from GeoCalib + VP + mesh")
    ax.grid(alpha=0.25)
    ax.legend(fontsize=7)
    fig.tight_layout()
    fig.savefig(out_root / "f_profile.png")
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(7.2, 3.6), dpi=150)
    ax.plot(fs, cham, "o-", color="#ff7f0e", lw=1.6, ms=4)
    ax.axvline(GEOCALIB_F0, color="#9467bd", ls="-.", lw=1.2)
    ax.axvline(F_DASH, color="#d62728", ls="--", lw=1.2)
    ax.axvline(best["f_px"], color="#2ca02c", ls=":", lw=1.2)
    ax.set_xlabel("focal length f (px)")
    ax.set_ylabel("symmetric contour Chamfer (px)")
    ax.set_title("Contour residual vs f")
    ax.grid(alpha=0.25)
    fig.tight_layout()
    fig.savefig(out_root / "f_profile_chamfer.png")
    plt.close(fig)


def run_h_sensitivity(data: dict, out_root: Path,
                      h_values: list[float]) -> list[dict]:
    rows = []
    for h in h_values:
        cam = vf.make_camera_from_vp(GEOCALIB_F0, VP[0], VP[1], h)
        out, _, _ = vf.fit_case(
            data, cam, DIMS, CROP, 256,
            fix_delta=True, free_f=True,
            delta_prior_deg=3.0, y_bounds=(2.0, 15.0),
            seed=0, maxiter=80, popsize=12)
        rows.append({
            "h_m": round(float(h), 3),
            "f_px": out["f_px"],
            "e_f_vs_dash_pct": round(pct_error(out["f_px"], F_DASH), 3),
            "iou": out["iou"],
            "chamfer_px": out["chamfer_px"],
            "Z0_m": out["Z0_m"],
            "pitch_deg": out["pitch_deg"],
            "camera_yaw_deg": out["camera_yaw_deg"],
        })
        print(f"  h={h:5.3f}  f={out['f_px']:8.2f}  "
              f"IoU={out['iou']:.5f}  Z0={out['Z0_m']:.2f}")
    return rows


def run_z0_profile(data: dict, out_root: Path,
                   z_values: list[float]) -> list[dict]:
    rows = []
    for z in z_values:
        out, _, _ = vf.fit_case(
            data, vf.make_camera_from_vp(GEOCALIB_F0, VP[0], VP[1], H_CAM),
            DIMS, CROP, 256,
            fix_delta=True, free_f=True, free_h=True,
            delta_prior_deg=3.0, y_bounds=(2.0, 15.0),
            z0_bounds=(z, z + 0.002),
            seed=0, maxiter=80, popsize=12)
        rows.append({
            "Z0_m": round(float(z), 3),
            "f_px": out["f_px"],
            "h_m": out["h_m"],
            "e_f_vs_dash_pct": round(pct_error(out["f_px"], F_DASH), 3),
            "e_h_vs_dash_pct": round(pct_error(out["h_m"], H_CAM), 3),
            "iou": out["iou"],
            "chamfer_px": out["chamfer_px"],
            "pitch_deg": out["pitch_deg"],
            "camera_yaw_deg": out["camera_yaw_deg"],
        })
        print(f"  Z0={z:5.3f}  f={out['f_px']:8.2f}  h={out['h_m']:6.3f}  "
              f"IoU={out['iou']:.5f}")
    return rows


def write_z0_profile(rows: list[dict], out_root: Path) -> None:
    if not rows:
        return
    with (out_root / "z0_profile.csv").open("w", newline="",
                                            encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except Exception:
        return
    zs = [r["Z0_m"] for r in rows]
    fs = [r["f_px"] for r in rows]
    hs = [r["h_m"] for r in rows]
    fig, ax = plt.subplots(figsize=(6.8, 4.0), dpi=150)
    ax.plot(zs, fs, "o-", color="#1f77b4", lw=1.6, label="f mesh")
    ax.axhline(F_DASH, color="#d62728", ls="--", lw=1.2,
               label=f"dash f={F_DASH:.1f}")
    ax.set_xlabel("Z0, container floor above road (m)")
    ax.set_ylabel("mesh-estimated f (px)")
    ax.grid(alpha=0.25)
    ax.legend(fontsize=8)
    ax2 = ax.twinx()
    ax2.plot(zs, hs, "s--", color="#2ca02c", lw=1.2, ms=4, label="h mesh")
    ax2.axhline(H_CAM, color="#7f7f7f", ls=":", lw=1.2)
    ax2.set_ylabel("mesh-estimated h (m)", color="#2ca02c")
    ax.set_title("f and h vs assumed/measured Z0")
    fig.tight_layout()
    fig.savefig(out_root / "z0_profile.png")
    plt.close(fig)


def write_h_sensitivity(rows: list[dict], out_root: Path) -> None:
    if not rows:
        return
    with (out_root / "h_sensitivity.csv").open("w", newline="",
                                               encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except Exception:
        return
    hs = [r["h_m"] for r in rows]
    fs = [r["f_px"] for r in rows]
    fig, ax = plt.subplots(figsize=(6.4, 3.6), dpi=150)
    ax.plot(hs, fs, "o-", color="#1f77b4", lw=1.6)
    ax.axhline(F_DASH, color="#d62728", ls="--", lw=1.2,
               label=f"dash fit f={F_DASH:.1f}")
    ax.axvline(H_CAM, color="#7f7f7f", ls=":", lw=1.2,
               label=f"h={H_CAM:.3f} m")
    ax.set_xlabel("camera height h (m)")
    ax.set_ylabel("mesh-estimated f (px)")
    ax.set_title("f vs camera height h (GeoCalib + VP + mesh)")
    ax.grid(alpha=0.25)
    ax.legend(fontsize=8)
    fig.tight_layout()
    fig.savefig(out_root / "h_sensitivity.png")
    plt.close(fig)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="out/mesh_fit/cawang_20ft")
    ap.add_argument("--skip-profile", action="store_true")
    ap.add_argument("--skip-h-sens", action="store_true")
    ap.add_argument("--skip-z0-profile", action="store_true")
    args = ap.parse_args()
    out_root = Path(args.out)
    out_root.mkdir(parents=True, exist_ok=True)

    global GEOCALIB_F0, GEOCALIB_PITCH, GEOCALIB_ROLL, GEOCALIB_UNC_PX
    geo_input = load_geocalib()
    GEOCALIB_F0 = geo_input["f_px"]
    GEOCALIB_PITCH = geo_input["pitch_deg"]
    GEOCALIB_ROLL = geo_input["roll_deg"]
    GEOCALIB_UNC_PX = geo_input["uncertainty_px"]
    print(f"[geocalib] f0={GEOCALIB_F0:.3f} px  "
          f"pitch={GEOCALIB_PITCH:.3f} deg  "
          f"unc={GEOCALIB_UNC_PX:.1f} px")

    data = vf.prepare(IMAGE, MASK, CROP, 256)

    geo = vf.make_camera_from_vp(GEOCALIB_F0, VP[0], VP[1], H_CAM)
    dash = vf.make_camera(F_DASH, PITCH_DASH, YAW_DASH, H_CAM)
    vp_dash = vf.make_camera_from_vp(F_DASH, VP[0], VP[1], H_CAM)

    cases = [
        ("geocalib_fixed", geo, True, False, False, (1.0, 2.2)),
        ("geocalib_free_f", geo, True, True, False, (1.0, 2.2)),
        ("geocalib_free_f_delta", geo, False, True, False, (1.0, 2.2)),
        ("joint_f_h", geo, True, True, True, (1.0, 2.2)),
        ("joint_f_h_z0prior", geo, True, True, True, (1.55, 1.9)),
        ("joint_f_h_z0_tight", geo, True, True, True, (1.65, 1.8)),
        ("dash_free", dash, False, False, False, (1.0, 2.2)),
        ("dash_delta0", dash, True, False, False, (1.0, 2.2)),
        ("vp_delta0", vp_dash, True, False, False, (1.0, 2.2)),
    ]
    results = {}
    for name, cam, fix_delta, free_f, free_h, z0b in cases:
        print(f"[case] {name}")
        results[name] = run_case(name, cam, data, out_root,
                                 fix_delta=fix_delta, free_f=free_f,
                                 free_h=free_h, z0_bounds=z0b)

    profile = []
    if not args.skip_profile:
        print("[profile] f 900..1300 px")
        profile = run_profile(data, out_root,
                              np.arange(900.0, 1301.0, 20.0))
        write_profile(profile, out_root)

    h_rows = []
    if not args.skip_h_sens:
        print("[sensitivity] h 8.0..9.5 m")
        h_rows = run_h_sensitivity(
            data, out_root, [8.0, 8.5, 8.876, 9.0, 9.5])
        write_h_sensitivity(h_rows, out_root)

    z0_rows = []
    if not args.skip_z0_profile:
        print("[profile] Z0 1.55..1.90 m, f and h free")
        z0_rows = run_z0_profile(
            data, out_root, [1.55, 1.60, 1.65, 1.70, 1.73,
                             1.75, 1.80, 1.85, 1.90])
        write_z0_profile(z0_rows, out_root)

    f_geo = GEOCALIB_F0
    f_mesh = results["geocalib_free_f"]["f_px"]
    f_mesh_delta = results["geocalib_free_f_delta"]["f_px"]
    f_joint = results["joint_f_h"]["f_px"]
    f_joint_z0 = results["joint_f_h_z0prior"]["f_px"]
    f_joint_tight = results["joint_f_h_z0_tight"]["f_px"]
    f_comp = {
        "f_dash": F_DASH,
        "f_geocalib": f_geo,
        "e_geocalib_pct": round(pct_error(f_geo, F_DASH), 3),
        "f_mesh_delta0": f_mesh,
        "e_mesh_delta0_pct": round(pct_error(f_mesh, F_DASH), 3),
        "f_mesh_delta_free": f_mesh_delta,
        "e_mesh_delta_free_pct": round(pct_error(f_mesh_delta, F_DASH), 3),
        "f_joint_f_h": f_joint,
        "e_joint_f_h_pct": round(pct_error(f_joint, F_DASH), 3),
        "h_joint_f_h": results["joint_f_h"]["h_m"],
        "f_joint_f_h_z0prior": f_joint_z0,
        "e_joint_f_h_z0prior_pct": round(pct_error(f_joint_z0, F_DASH), 3),
        "h_joint_f_h_z0prior": results["joint_f_h_z0prior"]["h_m"],
        "f_joint_f_h_z0_tight": f_joint_tight,
        "e_joint_f_h_z0_tight_pct": round(pct_error(f_joint_tight, F_DASH), 3),
        "h_joint_f_h_z0_tight": results["joint_f_h_z0_tight"]["h_m"],
        "z0_joint_f_h_z0_tight": results["joint_f_h_z0_tight"]["Z0_m"],
        "iou_geocalib_fixed": results["geocalib_fixed"]["iou"],
        "iou_mesh_delta0": results["geocalib_free_f"]["iou"],
        "chamfer_geocalib_fixed": results["geocalib_fixed"]["chamfer_px"],
        "chamfer_mesh_delta0": results["geocalib_free_f"]["chamfer_px"],
        "pitch_geocalib_vp": results["geocalib_fixed"]["pitch_deg"],
        "pitch_mesh_delta0": results["geocalib_free_f"]["pitch_deg"],
        "yaw_geocalib_vp": results["geocalib_fixed"]["camera_yaw_deg"],
        "yaw_mesh_delta0": results["geocalib_free_f"]["camera_yaw_deg"],
    }

    summary = {
        "goal": "find f from GeoCalib + median VP + fixed-size mesh; dash fit is reference only",
        "geocalib_input": {
            "f_px": GEOCALIB_F0,
            "pitch_deg": GEOCALIB_PITCH,
            "roll_deg": GEOCALIB_ROLL,
            "focal_uncertainty_px": GEOCALIB_UNC_PX,
            "json": geo_input["json"],
            "image": IMAGE,
        },
        "reference_dash_fit": {
            "f_px": F_DASH, "pitch_deg": PITCH_DASH,
            "yaw_deg": YAW_DASH, "h_m": H_CAM,
            "anchor_lane_width_m": 3.6,
            "note": "Cawang dash fit; external reference, not an input f",
        },
        "median_vp": {"u": VP[0], "v": VP[1]},
        "template_m": DIMS,
        "old_free_box_fit": OLD_FIT,
        "f_comparison": f_comp,
        "cases": results,
        "f_profile": profile,
        "h_sensitivity": h_rows,
        "z0_profile": z0_rows,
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
            "h_m": r["h_m"],
            "iou": r["iou"],
            "chamfer_px": r["chamfer_px"],
        })
    with (out_root / "cases.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)

    print(json.dumps({
        "f_comparison": f_comp,
        "f_profile_best": max(profile, key=lambda r: r["iou"]) if profile else None,
        "h_sensitivity": h_rows,
        "z0_profile": z0_rows,
    }, indent=2))


if __name__ == "__main__":
    main()
