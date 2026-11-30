#!/usr/bin/env python
"""Evaluate a UVH-26 detector as a body-class source on Cawang vehicles.

The 20 Cawang vehicles already have manual/VLM body-class labels in
``bodyclass_labels.json`` and UrbanOmniDetect 8-corner boxes in
``urbanomni_probe6.json``.  This script runs a UVH-26 detector on the six
probe frames, matches each detector box to the UrbanOmni box by IoU, and
reports height-group agreement.

Height groups are the ones used by the camera-height anchor:
  low   = sedan / hatchback
  mid   = MPV / SUV / MUV / crossover
  high  = van / LCV / pickup
  heavy = truck / bus / minibus / tempo-traveller

Run:
  py scripts/calib_compare/test_uvh26_bodyclass.py \
      --weights C:/path/UVH-26-MV-YOLOv11-X.pt --name yolo11x_1280
"""
from __future__ import annotations

import argparse
import csv
import json
import statistics
from pathlib import Path

import cv2
from ultralytics import YOLO

ROOT = Path(__file__).resolve().parents[2]
AUTOCALIB = ROOT / "out" / "vehicle_anchor_scan" / "autocalib_vehicle"
FRAMES = ROOT / "out" / "vehicle_anchor_scan" / "cawang_probe"
OUT = ROOT / "out" / "vehicle_anchor_scan" / "uvh26_bodyclass"


def iou(a: list[float], b: list[float]) -> float:
    ax1, ay1, ax2, ay2 = a
    bx1, by1, bx2, by2 = b
    ix1, iy1 = max(ax1, bx1), max(ay1, by1)
    ix2, iy2 = min(ax2, bx2), min(ay2, by2)
    iw, ih = max(0.0, ix2 - ix1), max(0.0, iy2 - iy1)
    inter = iw * ih
    union = (ax2 - ax1) * (ay2 - ay1) + (bx2 - bx1) * (by2 - by1) - inter
    return inter / union if union > 0 else 0.0


def manual_group(label: str) -> str | None:
    label = (label or "").lower()
    if "hatchback" in label or "sedan" in label:
        return "low"
    if "mpv" in label or "suv" in label:
        return "mid"
    return None


def uvh_group(label: str) -> str | None:
    label = (label or "").lower()
    if label in ("hatchback", "sedan"):
        return "low"
    if label in ("suv", "muv"):
        return "mid"
    if label in ("van", "lcv"):
        return "high"
    if label in ("truck", "bus", "mini-bus", "tempo-traveller"):
        return "heavy"
    return None


def draw_overlay(image, cars, rows, path: Path) -> None:
    for car in cars:
        x1, y1, x2, y2 = [int(round(v)) for v in car["bbox"]]
        cv2.rectangle(image, (x1, y1), (x2, y2), (0, 200, 0), 2)
        key = f"car{car['idx']}"
        cv2.putText(image, key, (x1 + 2, max(14, y1 - 5)),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.45, (0, 200, 0), 1, cv2.LINE_AA)
    for row in rows:
        if not row["matched"]:
            continue
        x1, y1, x2, y2 = [int(round(v)) for v in row["pred_bbox"]]
        cv2.rectangle(image, (x1, y1), (x2, y2), (0, 0, 220), 2)
        text = f'{row["pred_class"]} {row["pred_conf"]:.2f}'
        cv2.putText(image, text, (x1 + 2, min(y2 - 5, 710)),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.45, (0, 0, 220), 1, cv2.LINE_AA)
    cv2.imwrite(str(path), image)


def threshold_table(rows: list[dict]) -> list[dict]:
    thresholds = [0.10, 0.20, 0.30, 0.40, 0.50, 0.60, 0.70]
    total = len(rows)
    out = []
    for th in thresholds:
        selected = [r for r in rows if r["matched"] and r["pred_conf"] >= th]
        correct = [r for r in selected if r["group_ok"]]
        out.append({
            "conf_threshold": th,
            "coverage": round(len(selected) / total, 3) if total else 0.0,
            "accuracy": round(len(correct) / len(selected), 3) if selected else None,
            "n_selected": len(selected),
            "n_correct": len(correct),
        })
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--weights", required=True)
    ap.add_argument("--name", required=True)
    ap.add_argument("--imgsz", type=int, default=1280)
    ap.add_argument("--conf", type=float, default=0.05)
    ap.add_argument("--iou", type=float, default=0.5)
    ap.add_argument("--device", default="cpu")
    ap.add_argument("--crop-margin", type=float, default=0.0,
                    help="If >0, crop each vehicle with this margin (fraction "
                         "of bbox size) and run the detector on the crop.")
    ap.add_argument("--crop-imgsz", type=int, default=640)
    ap.add_argument("--no-overlay", action="store_true")
    args = ap.parse_args()

    detections = json.loads((AUTOCALIB / "urbanomni_probe6.json").read_text(encoding="utf-8"))
    labels = json.loads((AUTOCALIB / "bodyclass_labels.json").read_text(encoding="utf-8"))
    OUT.mkdir(parents=True, exist_ok=True)
    overlay_dir = OUT / "overlays"
    if not args.no_overlay:
        overlay_dir.mkdir(parents=True, exist_ok=True)

    model = YOLO(args.weights)
    rows: list[dict] = []

    def run_predict(source, imgsz: int) -> list[dict]:
        result = model.predict(
            source, imgsz=imgsz, conf=args.conf, iou=args.iou,
            agnostic_nms=True, device=args.device, verbose=False, save=False,
        )[0]
        return [
            {
                "class": model.names[int(box.cls)],
                "conf": float(box.conf),
                "bbox": [float(v) for v in box.xyxy[0].tolist()],
            }
            for box in result.boxes
        ]

    for frame in sorted(detections):
        image_path = FRAMES / f"{frame}.png"
        image = cv2.imread(str(image_path))
        if image is None:
            raise FileNotFoundError(image_path)
        frame_preds = None if args.crop_margin > 0 else run_predict(
            str(image_path), args.imgsz)
        frame_rows: list[dict] = []
        for car in detections[frame]:
            key = f"car{car['idx']}"
            spec = labels.get(frame, {}).get(key)
            if not spec:
                continue
            m_group = manual_group(spec["class"])
            if m_group is None:
                continue
            if args.crop_margin > 0:
                x1, y1, x2, y2 = car["bbox"]
                mx, my = args.crop_margin * (x2 - x1), args.crop_margin * (y2 - y1)
                cx1 = max(0, int(round(x1 - mx)))
                cy1 = max(0, int(round(y1 - my)))
                cx2 = min(image.shape[1], int(round(x2 + mx)))
                cy2 = min(image.shape[0], int(round(y2 + my)))
                crop = image[cy1:cy2, cx1:cx2]
                local = run_predict(crop, args.crop_imgsz) if crop.size else []
                preds = [
                    {
                        **p,
                        "bbox": [p["bbox"][0] + cx1, p["bbox"][1] + cy1,
                                 p["bbox"][2] + cx1, p["bbox"][3] + cy1],
                    }
                    for p in local
                ]
            else:
                preds = frame_preds or []
            best = max(preds, key=lambda p: iou(p["bbox"], car["bbox"]), default=None)
            best_iou = iou(best["bbox"], car["bbox"]) if best else 0.0
            matched = best is not None and best_iou >= 0.25
            pred_class = best["class"] if matched else None
            pred_group = uvh_group(pred_class) if matched else None
            group_ok = matched and pred_group == m_group
            row = {
                "frame": frame,
                "car": key,
                "manual_class": spec["class"],
                "manual_conf": spec.get("confidence", "unknown"),
                "manual_group": m_group,
                "hpx": car["hpx"],
                "pred_class": pred_class,
                "pred_group": pred_group,
                "pred_conf": round(best["conf"], 4) if matched else None,
                "pred_bbox": best["bbox"] if matched else None,
                "iou": round(best_iou, 4),
                "matched": matched,
                "group_ok": group_ok,
            }
            rows.append(row)
            frame_rows.append(row)

        print(f"=== {frame} ===")
        for row in frame_rows:
            status = "OK" if row["group_ok"] else "WRONG"
            pred = row["pred_class"] or "-"
            conf = f'{row["pred_conf"]:.3f}' if row["pred_conf"] is not None else "-"
            print(f'{row["car"]:6s} manual={row["manual_class"]:20s} '
                  f'pred={pred:14s} conf={conf:6s} '
                  f'IoU={row["iou"]:.3f} {status}')

        if not args.no_overlay:
            draw_overlay(image, detections[frame], frame_rows,
                         overlay_dir / f"{args.name}_{frame}.jpg")

    matched = [r for r in rows if r["matched"]]
    correct = [r for r in matched if r["group_ok"]]
    binary = [
        r for r in rows
        if r["manual_group"] in ("low", "mid")
    ]
    binary_ok = [
        r for r in binary
        if r["matched"] and (r["pred_group"] == "low") == (r["manual_group"] == "low")
    ]
    summary = {
        "model": args.name,
        "weights": args.weights,
        "imgsz": args.imgsz,
        "crop_margin": args.crop_margin,
        "crop_imgsz": args.crop_imgsz if args.crop_margin > 0 else None,
        "conf": args.conf,
        "n_labeled": len(rows),
        "n_matched": len(matched),
        "match_rate": round(len(matched) / len(rows), 3) if rows else 0.0,
        "n_correct": len(correct),
        "group_accuracy": round(len(correct) / len(matched), 3) if matched else None,
        "mean_iou": round(statistics.mean([r["iou"] for r in matched]), 3) if matched else None,
        "critical_low_vs_mid_n": len(binary),
        "critical_low_vs_mid_correct": len(binary_ok),
        "critical_low_vs_mid_accuracy": round(len(binary_ok) / len(binary), 3) if binary else None,
        "conf_thresholds": threshold_table(rows),
        "rows": rows,
    }
    (OUT / f"uvh26_{args.name}.json").write_text(
        json.dumps(summary, indent=2), encoding="utf-8")

    csv_path = OUT / f"uvh26_{args.name}.csv"
    fields = ["frame", "car", "manual_class", "manual_conf", "manual_group",
              "pred_class", "pred_group", "pred_conf", "iou", "matched", "group_ok"]
    with csv_path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=fields)
        writer.writeheader()
        for row in rows:
            writer.writerow({key: row[key] for key in fields})

    print()
    print(f"model={args.name} imgsz={args.imgsz}")
    print(f"matched {len(matched)}/{len(rows)}  IoU mean "
          f"{summary['mean_iou']}")
    print(f"height-group accuracy {len(correct)}/{len(matched)} = "
          f"{100 * summary['group_accuracy']:.1f}%")
    print(f"critical low-vs-mid {len(binary_ok)}/{len(binary)} = "
          f"{100 * summary['critical_low_vs_mid_accuracy']:.1f}%")
    print("conf  coverage  accuracy  n")
    for item in summary["conf_thresholds"]:
        acc = "-" if item["accuracy"] is None else f'{100 * item["accuracy"]:.1f}%'
        print(f'{item["conf_threshold"]:.2f}  {100 * item["coverage"]:6.1f}%  '
              f'{acc:>7s}  {item["n_selected"]}')
    print(f"wrote {OUT / f'uvh26_{args.name}.json'}")


if __name__ == "__main__":
    main()
