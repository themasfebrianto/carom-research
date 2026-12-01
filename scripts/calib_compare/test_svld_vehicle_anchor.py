#!/usr/bin/env python
"""Test the vehicle height anchor on SVLD-3D.

Two tests:

1. ``oracle``
   Uses SVLD's 8 GT box corners and each object's preset height H to isolate
   the rear-face height ruler. This is a geometry test, not a detector test.

2. ``urbanomni``
   Runs UrbanOmniDetect-2 on a sample of SVLD images, matches detections to GT
   boxes, and computes h from the predicted 8 corners. Each matched object uses
   either its GT preset H (oracle height) or a fixed H=1.50 m prior.

SVLD calibration GT is f, fi (pitch), theta (yaw), h. There is no roll GT; the
camera model assumes roll=0.

Run:
  py scripts/calib_compare/test_svld_vehicle_anchor.py --mode both \
      --urban-root C:/path/to/urbanomnidetect
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import random
import statistics
import sys
import xml.etree.ElementTree as ET
from collections import defaultdict
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SVLD = ROOT / "data" / "svld" / "TESTDATA2021" / "TESTDATA2021"
DEFAULT_OUT = ROOT / "out" / "svld_vehicle_anchor"
DEFAULT_WEIGHTS = Path(
    r"C:\Users\omega\AppData\Local\Temp\opencode\urbanomnidetect"
    r"\checkpoints\urbanomnidetect_v2_s_640.pt"
)

FACES = [(0, 1, 4, 5), (2, 3, 6, 7)]


def numbers(text: str) -> list[float]:
    return [float(x) for x in
            text.replace("(", "").replace(")", "").replace(",", " ").split()]


def parse_calib(path: Path) -> dict:
    root = ET.parse(path).getroot()
    raw = {child.tag: (child.text or "").strip() for child in root}
    return {
        "f_px": float(raw["f"]),
        "phi_rad": float(raw["fi"]),
        "theta_rad": float(raw["theta"]),
        "h_m": float(raw["h"]) / 1000.0,
        "vanish_points": numbers(raw.get("vanishPoints", "")),
    }


def scene_from_calib(name: str) -> str:
    for key in ("session0_centre", "session0_right", "session6_right"):
        if name.startswith(key):
            return key
    if name.startswith("0cam"):
        return "0cam"
    if name.startswith("1cam"):
        return "1cam"
    return Path(name).stem


def parse_annotation(path: Path, calib_dir: Path) -> tuple[dict, list[dict]]:
    root = ET.parse(path).getroot()
    size = root.find("size")
    width = int(size.findtext("width"))
    height = int(size.findtext("height"))
    calib_name = Path((root.findtext("calibfile") or "").replace("\\", "/")).name
    calib_path = calib_dir / calib_name
    if not calib_path.exists():
        return {}, []
    calib = parse_calib(calib_path)
    image = path.stem
    scene = scene_from_calib(calib_name)
    horizon = height / 2.0 - calib["f_px"] * math.tan(calib["phi_rad"])
    rows = []
    for obj in root.findall("object"):
        typ = (obj.findtext("type") or "").strip()
        bbox = numbers(obj.findtext("bbox2d") or "")
        v2 = numbers(obj.findtext("vertex2d") or "")
        v3 = numbers(obj.findtext("vertex3d") or "")
        dims = numbers(obj.findtext("veh_size") or "")
        if len(bbox) != 4 or len(v2) != 16 or len(v3) != 24 or len(dims) != 3:
            continue
        p2 = np.asarray(v2, dtype=float).reshape(8, 2)
        p3 = np.asarray(v3, dtype=float).reshape(8, 3) / 1000.0
        bottom = p3[:4]
        cx = float(bottom[:, 0].mean())
        cy = float(bottom[:, 1].mean())
        lx = float(bottom[3, 0] - bottom[0, 0])
        ly = float(bottom[3, 1] - bottom[0, 1])
        ln = math.hypot(lx, ly)
        rn = math.hypot(cx, cy)
        cosang = abs((lx * cx + ly * cy) / (ln * rn)) if ln > 1e-9 and rn > 1e-9 else 0.0
        angle = math.degrees(math.acos(max(-1.0, min(1.0, cosang))))
        distance = float(np.linalg.norm(bottom[:, :2], axis=1).mean())
        rows.append({
            "image": image,
            "scene": scene,
            "calib": calib_name,
            "width": width,
            "height": height,
            "class": typ,
            "bbox": bbox,
            "v2": p2,
            "v3": p3,
            "L_m": float(dims[0]),
            "W_m": float(dims[1]),
            "H_m": float(dims[2]),
            "f_px": calib["f_px"],
            "phi_rad": calib["phi_rad"],
            "theta_rad": calib["theta_rad"],
            "h_gt_m": calib["h_m"],
            "horizon_v": horizon,
            "distance_m": distance,
            "angle_deg": angle,
        })
    return calib, rows


def load_svld(root: Path) -> list[dict]:
    calib_dir = root / "Calib"
    rows = []
    for ann in sorted((root / "Annotations").glob("*.xml")):
        _, objects = parse_annotation(ann, calib_dir)
        rows.extend(objects)
    return rows


def choose_face(p2: np.ndarray, rule: str = "roofpeak") -> tuple[int, int, int, int]:
    # roof peak: the top edge that is highest in the image
    return min(FACES, key=lambda f: float(p2[list(f[2:]), 1].mean()))


def ruler_from_points(p2: np.ndarray, h_gt_m: float, H_m: float,
                      horizon_v: float, rule: str = "roofpeak") -> dict | None:
    face = choose_face(p2, rule)
    ground = p2[list(face[:2])]
    top = p2[list(face[2:])]
    vb = float(ground[:, 1].mean())
    vt = float(top[:, 1].mean())
    hpx = vb - vt
    if hpx < 20.0 or vb <= horizon_v:
        return None
    h_est = H_m * (vb - horizon_v) / hpx
    return {
        "face": list(face),
        "vb": round(vb, 2),
        "vt": round(vt, 2),
        "hpx": round(hpx, 2),
        "h_est_m": h_est,
        "err_pct": 100.0 * (h_est - h_gt_m) / h_gt_m,
    }


def stats(values: list[float]) -> dict:
    if not values:
        return {"n": 0, "median": None, "abs_median": None,
                "p90_abs": None, "pass5": 0}
    absv = [abs(v) for v in values]
    return {
        "n": len(values),
        "median": round(statistics.median(values), 3),
        "abs_median": round(statistics.median(absv), 3),
        "p90_abs": round(float(np.percentile(absv, 90)), 3),
        "pass5": int(sum(1 for v in absv if v < 5.0)),
    }


def run_oracle(objects: list[dict], out_dir: Path) -> dict:
    rows = []
    for obj in objects:
        if obj["class"] != "Car":
            continue
        x, y, w, h = obj["bbox"]
        if h < 40 or w < 20:
            continue
        if x < 0 or y < 0 or x + w > obj["width"] or y + h > obj["height"]:
            continue
        ruler = ruler_from_points(obj["v2"], obj["h_gt_m"], obj["H_m"],
                                  obj["horizon_v"], rule="roofpeak")
        if ruler is None:
            continue
        rows.append({
            "image": obj["image"],
            "scene": obj["scene"],
            "class": obj["class"],
            "bbox_h": round(h, 2),
            "distance_m": round(obj["distance_m"], 2),
            "angle_deg": round(obj["angle_deg"], 2),
            "H_m": round(obj["H_m"], 3),
            "h_gt_m": round(obj["h_gt_m"], 3),
            "horizon_v": round(obj["horizon_v"], 2),
            **ruler,
        })

    by_scene = defaultdict(list)
    for row in rows:
        by_scene[row["scene"]].append(row)

    summary = {"n": len(rows), "overall": stats([r["err_pct"] for r in rows]),
               "scenes": {}, "distance_bins": {}, "angle_bins": {}}
    for scene, rs in sorted(by_scene.items()):
        errs = [r["err_pct"] for r in rs]
        h_est = statistics.median([r["h_est_m"] for r in rs])
        h_gt = rs[0]["h_gt_m"]
        summary["scenes"][scene] = {
            **stats(errs),
            "h_gt_m": h_gt,
            "h_estimate_m": round(h_est, 3),
            "h_error_pct": round(100.0 * (h_est - h_gt) / h_gt, 3),
        }

    for lo, hi in ((0, 20), (20, 35), (35, 50), (50, 80), (80, 1000)):
        errs = [r["err_pct"] for r in rows if lo <= r["distance_m"] < hi]
        summary["distance_bins"][f"{lo}-{hi}"] = stats(errs)
    for lo, hi in ((0, 3), (3, 6), (6, 10), (10, 15), (15, 90)):
        errs = [r["err_pct"] for r in rows if lo <= r["angle_deg"] < hi]
        summary["angle_bins"][f"{lo}-{hi}"] = stats(errs)

    out_dir.mkdir(parents=True, exist_ok=True)
    csv_path = out_dir / "oracle_rows.csv"
    fields = ["image", "scene", "class", "bbox_h", "distance_m", "angle_deg",
              "H_m", "h_gt_m", "horizon_v", "face", "vb", "vt", "hpx",
              "h_est_m", "err_pct"]
    with csv_path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=fields)
        writer.writeheader()
        for row in rows:
            writer.writerow({key: row.get(key) for key in fields})
    (out_dir / "oracle_summary.json").write_text(
        json.dumps(summary, indent=2), encoding="utf-8")
    return summary


def box_area(b) -> float:
    return max(0.0, b[2] - b[0]) * max(0.0, b[3] - b[1])


def iou(a, b) -> float:
    ax1, ay1, ax2, ay2 = a
    bx1, by1, bx2, by2 = b
    ix1, iy1 = max(ax1, bx1), max(ay1, by1)
    ix2, iy2 = min(ax2, bx2), min(ay2, by2)
    iw, ih = max(0.0, ix2 - ix1), max(0.0, iy2 - iy1)
    inter = iw * ih
    union = (ax2 - ax1) * (ay2 - ay1) + (bx2 - bx1) * (by2 - by1) - inter
    return inter / union if union > 0 else 0.0


def top_v_from_kp(kp: np.ndarray) -> tuple[float, list[int]]:
    face = choose_face(kp[:, :2], "roofpeak")
    top = kp[list(face[2:])]
    return float(top[:, 1].mean()), list(face)


def kp_ruler(kp: np.ndarray, h_gt_m: float, H_m: float,
             horizon_v: float) -> dict | None:
    if kp.shape != (8, 3):
        return None
    if np.any(kp[:, 2] < 0.25):
        return None
    p2 = kp[:, :2]
    face = choose_face(p2, "roofpeak")
    ground = p2[list(face[:2])]
    top = p2[list(face[2:])]
    vb = float(ground[:, 1].mean())
    vt = float(top[:, 1].mean())
    hpx = vb - vt
    if hpx < 20.0 or vb <= horizon_v:
        return None
    h_est = H_m * (vb - horizon_v) / hpx
    return {
        "face": list(face),
        "hp_conf": round(float(kp[:, 2].min()), 3),
        "vb": round(vb, 2),
        "vt": round(vt, 2),
        "hpx": round(hpx, 2),
        "h_est_m": h_est,
        "err_pct": 100.0 * (h_est - h_gt_m) / h_gt_m,
    }


def run_urbanomni(objects: list[dict], root: Path, out_dir: Path,
                  weights: Path, urban_root: Path, images_per_scene: int,
                  imgsz: int, conf: float, iou_thr: float, seed: int,
                  H_fixed: float, max_area_ratio: float = 2.0) -> dict:
    sys.path.insert(0, str(urban_root))
    from ultralytics import YOLO

    by_scene_images = defaultdict(list)
    by_image = defaultdict(list)
    for obj in objects:
        if obj["class"] != "Car":
            continue
        by_image[obj["image"]].append(obj)
        if obj["bbox"][3] >= 40:
            by_scene_images[obj["scene"]].append(obj["image"])
    for scene in by_scene_images:
        by_scene_images[scene] = sorted(set(by_scene_images[scene]))

    rng = random.Random(seed)
    selected = []
    for scene in sorted(by_scene_images):
        pool = by_scene_images[scene]
        rng.shuffle(pool)
        selected.extend((scene, image) for image in pool[:images_per_scene])

    model = YOLO(str(weights))
    vehicle_classes = {"car", "truck", "bus"}
    out_dir.mkdir(parents=True, exist_ok=True)
    overlay_dir = out_dir / "overlays"
    overlay_dir.mkdir(parents=True, exist_ok=True)

    rows = []
    for scene, image in selected:
        image_path = root / "JPEGImages" / f"{image}.jpg"
        image_bgr = cv2.imread(str(image_path))
        if image_bgr is None:
            print(f"missing {image_path}")
            continue
        result = model.predict(
            str(image_path), imgsz=imgsz, conf=conf, iou=iou_thr,
            agnostic_nms=True, device="cpu", verbose=False, save=False,
        )[0]
        dets = []
        for i, box in enumerate(result.boxes):
            cls_name = model.names[int(box.cls)]
            if cls_name not in vehicle_classes:
                continue
            kp = result.keypoints.data[i].cpu().numpy() if result.keypoints is not None else None
            dets.append({
                "class": cls_name,
                "conf": float(box.conf),
                "bbox": [float(v) for v in box.xyxy[0].tolist()],
                "kp": kp,
            })

        vis = image_bgr.copy()
        for gt in by_image.get(image, []):
            h_gt = gt["h_gt_m"]
            x, y, w, h = gt["bbox"]
            if h < 40:
                continue
            gt_box = [x, y, x + w, y + h]
            cv2.rectangle(vis, (int(x), int(y)), (int(x + w), int(y + h)),
                          (0, 200, 0), 1)
            gt_area = box_area(gt_box)
            candidates = [
                d for d in dets
                if gt_area > 0 and 0.5 <= box_area(d["bbox"]) / gt_area <= max_area_ratio
            ]
            best = max(candidates, key=lambda d: iou(d["bbox"], gt_box), default=None)
            best_iou = iou(best["bbox"], gt_box) if best else 0.0
            area_ratio = box_area(best["bbox"]) / gt_area if best and gt_area > 0 else None
            row = {
                "scene": scene,
                "image": image,
                "gt_bbox": [round(v, 2) for v in gt_box],
                "gt_bbox_h": round(h, 2),
                "distance_m": round(gt["distance_m"], 2),
                "angle_deg": round(gt["angle_deg"], 2),
                "H_gt_m": round(gt["H_m"], 3),
                "h_gt_m": round(h_gt, 3),
                "det_class": None,
                "det_conf": None,
                "iou": round(best_iou, 3),
                "area_ratio": round(area_ratio, 3) if area_ratio is not None else None,
                "matched": best_iou >= iou_thr,
                "hpx": None,
                "hp_conf": None,
                "h_est_oracleH_m": None,
                "err_oracleH_pct": None,
                "h_est_fixedH_m": None,
                "err_fixedH_pct": None,
                "h_est_detbbox_oracleH_m": None,
                "err_detbbox_oracleH_pct": None,
                "h_est_gtbbox_oracleH_m": None,
                "err_gtbbox_oracleH_pct": None,
            }
            if best is not None and best_iou >= iou_thr:
                row["det_class"] = best["class"]
                row["det_conf"] = round(best["conf"], 3)
                if best["kp"] is not None:
                    kp = kp_ruler(best["kp"], h_gt, gt["H_m"], gt["horizon_v"])
                    if kp is not None:
                        row["hpx"] = kp["hpx"]
                        row["hp_conf"] = kp["hp_conf"]
                        row["h_est_oracleH_m"] = round(kp["h_est_m"], 3)
                        row["err_oracleH_pct"] = round(kp["err_pct"], 3)
                        kp_fixed = kp_ruler(best["kp"], h_gt, H_fixed, gt["horizon_v"])
                        if kp_fixed is not None:
                            row["h_est_fixedH_m"] = round(kp_fixed["h_est_m"], 3)
                            row["err_fixedH_pct"] = round(kp_fixed["err_pct"], 3)
                        vt, _ = top_v_from_kp(best["kp"])
                        for label, vb in (("detbbox", best["bbox"][3]),
                                          ("gtbbox", gt_box[3])):
                            hpx = vb - vt
                            if hpx >= 20.0 and vb > gt["horizon_v"]:
                                h_est = gt["H_m"] * (vb - gt["horizon_v"]) / hpx
                                row[f"h_est_{label}_oracleH_m"] = round(h_est, 3)
                                row[f"err_{label}_oracleH_pct"] = round(
                                    100.0 * (h_est - h_gt) / h_gt, 3)
                        # draw chosen keypoints
                        face = kp["face"]
                        for idx in face:
                            kx, ky, kc = best["kp"][idx]
                            if kc >= 0.25:
                                cv2.circle(vis, (int(kx), int(ky)), 3,
                                           (0, 255, 255), -1)
                cv2.rectangle(vis, tuple(int(v) for v in best["bbox"]),
                              (0, 0, 255), 2)
                cv2.putText(vis, f'{best["class"]} {best["conf"]:.2f}',
                            (int(best["bbox"][0]) + 2, max(12, int(best["bbox"][1]) - 4)),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.45, (0, 0, 255), 1, cv2.LINE_AA)
            rows.append(row)
        cv2.imwrite(str(overlay_dir / f"{scene}_{image}.jpg"), vis)

    matched = [r for r in rows if r["matched"]]
    kp_rows = [r for r in matched if r["h_est_oracleH_m"] is not None]
    summary = {
        "images": len(selected),
        "gt_objects": len(rows),
        "matched": len(matched),
        "match_rate": round(len(matched) / len(rows), 3) if rows else 0.0,
        "kp_valid": len(kp_rows),
        "kp_valid_rate": round(len(kp_rows) / len(matched), 3) if matched else 0.0,
        "oracleH": stats([r["err_oracleH_pct"] for r in kp_rows]),
        "fixedH": stats([r["err_fixedH_pct"] for r in kp_rows]),
        "detbbox_oracleH": stats([r["err_detbbox_oracleH_pct"] for r in kp_rows
                                  if r["err_detbbox_oracleH_pct"] is not None]),
        "gtbbox_oracleH": stats([r["err_gtbbox_oracleH_pct"] for r in kp_rows
                                 if r["err_gtbbox_oracleH_pct"] is not None]),
        "scenes": {},
    }
    for scene in sorted({r["scene"] for r in rows}):
        srows = [r for r in rows if r["scene"] == scene]
        sm = [r for r in srows if r["matched"]]
        sk = [r for r in sm if r["h_est_oracleH_m"] is not None]
        h_gt_vals = [r["h_gt_m"] for r in srows]
        h_gt = statistics.median(h_gt_vals) if h_gt_vals else None
        h_est = statistics.median([r["h_est_oracleH_m"] for r in sk]) if sk else None
        summary["scenes"][scene] = {
            "gt": len(srows),
            "matched": len(sm),
            "match_rate": round(len(sm) / len(srows), 3) if srows else 0.0,
            "kp_valid": len(sk),
            "oracleH": stats([r["err_oracleH_pct"] for r in sk]),
            "fixedH": stats([r["err_fixedH_pct"] for r in sk]),
            "detbbox_oracleH": stats([r["err_detbbox_oracleH_pct"] for r in sk
                                      if r["err_detbbox_oracleH_pct"] is not None]),
            "gtbbox_oracleH": stats([r["err_gtbbox_oracleH_pct"] for r in sk
                                     if r["err_gtbbox_oracleH_pct"] is not None]),
            "h_gt_m": round(h_gt, 3) if h_gt is not None else None,
            "h_estimate_m": round(h_est, 3) if h_est is not None else None,
            "h_error_pct": round(100.0 * (h_est - h_gt) / h_gt, 3)
            if h_est is not None and h_gt else None,
        }

    csv_path = out_dir / "urbanomni_rows.csv"
    fields = ["scene", "image", "gt_bbox", "gt_bbox_h", "distance_m", "angle_deg",
              "H_gt_m", "h_gt_m", "det_class", "det_conf", "iou", "area_ratio",
              "matched", "hpx", "hp_conf", "h_est_oracleH_m", "err_oracleH_pct",
              "h_est_fixedH_m", "err_fixedH_pct",
              "h_est_detbbox_oracleH_m", "err_detbbox_oracleH_pct",
              "h_est_gtbbox_oracleH_m", "err_gtbbox_oracleH_pct"]
    with csv_path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=fields)
        writer.writeheader()
        for row in rows:
            writer.writerow({key: row.get(key) for key in fields})
    (out_dir / "urbanomni_summary.json").write_text(
        json.dumps(summary, indent=2), encoding="utf-8")
    return summary


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=["oracle", "urbanomni", "both"], default="both")
    ap.add_argument("--root", default=str(DEFAULT_SVLD))
    ap.add_argument("--out", default=str(DEFAULT_OUT))
    ap.add_argument("--weights", default=str(DEFAULT_WEIGHTS))
    ap.add_argument("--urban-root",
                    default=r"C:\Users\omega\AppData\Local\Temp\opencode\urbanomnidetect")
    ap.add_argument("--images-per-scene", type=int, default=10)
    ap.add_argument("--imgsz", type=int, default=1280)
    ap.add_argument("--conf", type=float, default=0.10)
    ap.add_argument("--iou", type=float, default=0.5)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--fixed-H", type=float, default=1.50)
    ap.add_argument("--max-area-ratio", type=float, default=2.0)
    args = ap.parse_args()

    root = Path(args.root)
    out_dir = Path(args.out)
    objects = load_svld(root)
    print(f"loaded {len(objects)} objects from {root}")

    if args.mode in ("oracle", "both"):
        summary = run_oracle(objects, out_dir)
        print("\n== oracle: GT corners + per-object H ==")
        print(json.dumps({k: summary[k] for k in ("n", "overall")}, indent=2))
        for scene, item in summary["scenes"].items():
            print(f"{scene:18s} n={item['n']:4d} med={item['median']:+6.2f}% "
                  f"p90={item['p90_abs']:5.2f}% pass5={item['pass5']}/{item['n']} "
                  f"h={item['h_estimate_m']:.3f} vs {item['h_gt_m']:.3f} "
                  f"({item['h_error_pct']:+.2f}%)")
        print("distance bins:")
        for key, item in summary["distance_bins"].items():
            print(f"  {key:10s} n={item['n']:4d} med={item['median']:+6.2f}% "
                  f"p90={item['p90_abs']:5.2f}% pass5={item['pass5']}/{item['n']}")

    if args.mode in ("urbanomni", "both"):
        summary = run_urbanomni(
            objects, root, out_dir, Path(args.weights), Path(args.urban_root),
            args.images_per_scene, args.imgsz, args.conf, args.iou,
            args.seed, args.fixed_H, args.max_area_ratio,
        )
        print("\n== urbanomni perception ==")
        print(json.dumps({k: summary[k] for k in
                          ("images", "gt_objects", "matched", "match_rate",
                           "kp_valid", "kp_valid_rate", "oracleH", "fixedH",
                           "detbbox_oracleH", "gtbbox_oracleH")},
                         indent=2))
        for scene, item in summary["scenes"].items():
            print(f"{scene:18s} gt={item['gt']:3d} match={item['matched']:3d} "
                  f"kp={item['kp_valid']:3d} h={item['h_estimate_m']} vs {item['h_gt_m']} "
                  f"({item['h_error_pct']}%)")

    print(f"\nwrote to {out_dir}")


if __name__ == "__main__":
    main()
