#!/usr/bin/env python
"""Test whether a multi-vehicle bundle recovers SVLD focal length.

For a fixed scene camera (phi/theta/h from SVLD GT), each selected vehicle has
known L/W/H and 8 observed corners.  We solve:

    f  +  per-vehicle (X, Y, yaw)

by grid-searching f and fitting each vehicle pose at each f.  The shared-f
minimum is the bundle estimate.  Run twice:

* gt        : SVLD 8 GT corners (geometry upper bound)
* urbanomni : UrbanOmniDetect-2 8 predicted corners (real perception)

The UrbanOmni keypoint order is aligned to GT with a cyclic-shift search; this
is correspondence only, not an f hint.

Run:
  py scripts/calib_compare/test_svld_bundle_f.py --mode both
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from collections import defaultdict
from pathlib import Path

import cv2
import numpy as np
from scipy.optimize import least_squares

SCRIPTS = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPTS))
sys.path.insert(0, str(SCRIPTS.parent))
from test_svld_vehicle_anchor import (  # noqa: E402
    DEFAULT_SVLD, ROOT, box_area, iou, load_svld,
)
from svld_fit_dims import (  # noqa: E402
    backproject_ground, box_corners, project,
)

OUT = ROOT / "out" / "svld_vehicle_anchor"
DEFAULT_WEIGHTS = Path(
    r"C:\Users\omega\AppData\Local\Temp\opencode\urbanomnidetect"
    r"\checkpoints\urbanomnidetect_v2_s_640.pt"
)
F_GRID = np.linspace(800.0, 5000.0, 22)


def select_objects(objects: list[dict], scene: str, n: int = 20) -> list[dict]:
    pool = [o for o in objects
            if o["scene"] == scene and o["class"] == "Car"
            and o["bbox"][3] >= 50
            and o["bbox"][0] >= 0 and o["bbox"][1] >= 0
            and o["bbox"][0] + o["bbox"][2] <= o["width"]
            and o["bbox"][1] + o["bbox"][3] <= o["height"]]
    pool = sorted(pool, key=lambda o: o["bbox"][3])
    if len(pool) <= n:
        return pool
    idx = np.linspace(0, len(pool) - 1, n).astype(int)
    return [pool[i] for i in idx]


def fit_pose(obs: np.ndarray, f: float, obj: dict) -> tuple[float, np.ndarray] | None:
    calib = {
        "f_px": f,
        "phi_rad": obj["phi_rad"],
        "theta_rad": obj["theta_rad"],
        "h_m": obj["h_gt_m"],
    }
    ground = backproject_ground(
        float(np.mean(obs[:4, 0])), float(np.mean(obs[:4, 1])),
        calib, obj["width"], obj["height"],
    )
    if ground is None:
        return None
    dims = [obj["L_m"], obj["W_m"], obj["H_m"]]
    best = None
    for yaw0 in (0.0, math.pi / 2.0, math.pi, -math.pi / 2.0):
        p0 = np.array([ground[0], ground[1], yaw0], dtype=float)
        p0 = np.clip(p0, [-500.0, -500.0, -math.pi + 1e-6],
                     [500.0, 500.0, math.pi - 1e-6])

        def residual(p):
            corners = box_corners(np.array([p[0], p[1], p[2], *dims]))
            return (project(corners, calib, obj["width"], obj["height"]) - obs).ravel()

        try:
            result = least_squares(
                residual, p0,
                bounds=([-500.0, -500.0, -math.pi],
                        [500.0, 500.0, math.pi]),
                max_nfev=150, x_scale="jac", loss="linear",
            )
        except Exception:
            continue
        cost = float(np.mean(result.fun ** 2))
        if best is None or cost < best[0]:
            best = (cost, result.x)
    return best


def cost_at_f(objects: list[dict], f: float) -> float | None:
    costs = []
    for obj in objects:
        if obj.get("obs") is None:
            continue
        res = fit_pose(obj["obs"], f, obj)
        if res is not None:
            costs.append(res[0])
    return float(np.mean(costs)) if costs else None


def curve(objects: list[dict], f_grid: np.ndarray) -> list[float]:
    return [cost_at_f(objects, float(f)) for f in f_grid]


def refine(objects: list[dict], f0: float, half: float = 180.0,
           n: int = 9) -> tuple[float, float]:
    grid = np.linspace(f0 - half, f0 + half, n)
    costs = curve(objects, grid)
    pairs = [(f, c) for f, c in zip(grid, costs) if c is not None]
    return min(pairs, key=lambda x: x[1]) if pairs else (float("nan"), float("nan"))


def attach_gt(objects: list[dict]) -> None:
    for obj in objects:
        obj["obs"] = obj["v2"]


def attach_urbanomni(objects: list[dict], root: Path, weights: Path,
                     urban_root: Path, imgsz: int, conf: float,
                     refined_dir: Path | None = None,
                     refined_only: bool = False) -> None:
    sys.path.insert(0, str(urban_root))
    from ultralytics import YOLO

    model = None
    cache = {}
    for obj in objects:
        image_name = obj["image"]
        if refined_dir is not None:
            rp = refined_dir / f"{image_name}_refined.json"
            if not rp.exists() and not refined_only:
                rp = refined_dir / f"{image_name}_initial.json"
            if rp.exists():
                data = json.loads(rp.read_text(encoding="utf-8"))
                kp = np.asarray(data["corners"], dtype=float)
                best_perm = None
                best_dist = float("inf")
                for shift in range(4):
                    perm = [(shift + i) % 4 for i in range(4)] + \
                           [4 + (shift + i) % 4 for i in range(4)]
                    dist = float(np.mean(np.linalg.norm(kp[perm] - obj["v2"], axis=1)))
                    if dist < best_dist:
                        best_dist = dist
                        best_perm = perm
                obj["obs"] = kp[best_perm] if best_perm else None
                continue
            if refined_only:
                obj["obs"] = None
                continue
        if model is None:
            model = YOLO(str(weights))
        if image_name not in cache:
            image_path = root / "JPEGImages" / f"{image_name}.jpg"
            image = cv2.imread(str(image_path))
            if image is None:
                cache[image_name] = []
                continue
            result = model.predict(
                str(image_path), imgsz=imgsz, conf=conf, iou=0.5,
                agnostic_nms=True, device="cpu", verbose=False, save=False,
            )[0]
            dets = []
            for i, box in enumerate(result.boxes):
                if model.names[int(box.cls)] not in {"car", "truck", "bus"}:
                    continue
                kp = result.keypoints.data[i].cpu().numpy() if result.keypoints is not None else None
                dets.append({"bbox": [float(v) for v in box.xyxy[0].tolist()],
                             "kp": kp})
            cache[image_name] = dets
        x, y, w, h = obj["bbox"]
        gt_box = [x, y, x + w, y + h]
        gt_area = box_area(gt_box)
        cands = [d for d in cache[image_name]
                 if gt_area > 0 and 0.5 <= box_area(d["bbox"]) / gt_area <= 2.0]
        best = max(cands, key=lambda d: iou(d["bbox"], gt_box), default=None)
        if best is None or best["kp"] is None or np.any(best["kp"][:, 2] < 0.5):
            obj["obs"] = None
            continue
        kp = best["kp"][:, :2]
        best_perm = None
        best_dist = float("inf")
        for shift in range(4):
            perm = [(shift + i) % 4 for i in range(4)] + \
                   [4 + (shift + i) % 4 for i in range(4)]
            dist = float(np.mean(np.linalg.norm(kp[perm] - obj["v2"], axis=1)))
            if dist < best_dist:
                best_dist = dist
                best_perm = perm
        obj["obs"] = kp[best_perm] if best_perm else None


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=["gt", "urbanomni", "both"], default="both")
    ap.add_argument("--root", default=str(DEFAULT_SVLD))
    ap.add_argument("--out", default=str(OUT))
    ap.add_argument("--weights", default=str(DEFAULT_WEIGHTS))
    ap.add_argument("--urban-root",
                    default=r"C:\Users\omega\AppData\Local\Temp\opencode\urbanomnidetect")
    ap.add_argument("--imgsz", type=int, default=1280)
    ap.add_argument("--conf", type=float, default=0.10)
    ap.add_argument("--n", type=int, default=20)
    ap.add_argument("--refined-dir", default=str(OUT / "refined"),
                    help="Directory with <image>_refined.json corners")
    ap.add_argument("--refined-only", action="store_true",
                    help="Skip objects without a refined corner JSON")
    args = ap.parse_args()

    root = Path(args.root)
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    objects = load_svld(root)
    scenes = sorted({o["scene"] for o in objects})

    out_path = out_dir / "bundle_f_summary.json"
    results = json.loads(out_path.read_text(encoding="utf-8")) if out_path.exists() else {"modes": {}}
    results.setdefault("modes", {})
    for mode in (["gt", "urbanomni"] if args.mode == "both" else [args.mode]):
        mode_result = {}
        for scene in scenes:
            selected = select_objects(objects, scene, args.n)
            if mode == "gt":
                attach_gt(selected)
            else:
                attach_urbanomni(selected, root, Path(args.weights),
                                 Path(args.urban_root), args.imgsz, args.conf,
                                 Path(args.refined_dir), args.refined_only)
            f_gt = selected[0]["f_px"] if selected else None
            costs = curve(selected, F_GRID)
            pairs = [(f, c) for f, c in zip(F_GRID, costs) if c is not None]
            if not pairs:
                print(f"{mode:9s} {scene:18s} no observations")
                continue
            f_coarse, c_coarse = min(pairs, key=lambda x: x[1])
            f_best, c_best = refine(selected, f_coarse)
            mode_result[scene] = {
                "n_objects": len(selected),
                "n_obs": sum(1 for o in selected if o.get("obs") is not None),
                "f_gt_px": round(f_gt, 3),
                "f_coarse_px": round(float(f_coarse), 3),
                "f_best_px": round(float(f_best), 3),
                "df_pct": round(100 * (f_best - f_gt) / f_gt, 3),
                "cost_best": round(float(c_best), 4),
                "f_grid": [round(float(x), 1) for x in F_GRID],
                "cost_curve": [None if c is None else round(c, 4) for c in costs],
            }
            print(f"{mode:9s} {scene:18s} n={mode_result[scene]['n_obs']:2d} "
                  f"f={f_best:8.2f} gt={f_gt:8.2f} "
                  f"err={mode_result[scene]['df_pct']:+.2f}%")
        results["modes"][mode] = mode_result
    (out_dir / "bundle_f_summary.json").write_text(
        json.dumps(results, indent=2), encoding="utf-8")
    print(f"wrote {out_dir / 'bundle_f_summary.json'}")


if __name__ == "__main__":
    main()
