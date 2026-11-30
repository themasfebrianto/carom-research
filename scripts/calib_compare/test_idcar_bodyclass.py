#!/usr/bin/env python
"""Evaluate the Indonesian 8-class car-body classifier on Cawang vehicles.

The checkpoint is the EfficientNetB4-CBAM model from
``luthfiarifin/hybrid-envit-car-retrieval`` (8 classes: crossover, hatchback,
mpv, offroad, pickup, sedan, truck, van).  It was trained on Indonesian car
listing photos, not CCTV crops, so this is a domain-transfer test.

Download the model directory first:
  model.py
  class_names.txt
  car_classifier_model_20250624_014531_best_acc.pth

Run:
  py scripts/calib_compare/test_idcar_bodyclass.py \
      --model-dir C:/path/to/idcar_cls --weights C:/path/to/model.pth
"""
from __future__ import annotations

import argparse
import json
import statistics
import sys
from pathlib import Path

import cv2
import numpy as np
import torch
from PIL import Image
from torchvision import transforms

ROOT = Path(__file__).resolve().parents[2]
AUTOCALIB = ROOT / "out" / "vehicle_anchor_scan" / "autocalib_vehicle"
FRAMES = ROOT / "out" / "vehicle_anchor_scan" / "cawang_probe"
OUT = ROOT / "out" / "vehicle_anchor_scan" / "bodyclass_models"


def manual_group(label: str) -> str | None:
    label = (label or "").lower()
    if "hatchback" in label or "sedan" in label:
        return "low"
    if "mpv" in label or "suv" in label:
        return "mid"
    return None


def idcar_group(label: str) -> str | None:
    label = (label or "").lower()
    if label in ("hatchback", "sedan"):
        return "low"
    if label in ("mpv", "crossover", "offroad"):
        return "mid"
    if label in ("van", "pickup"):
        return "high"
    if label == "truck":
        return "heavy"
    return None


def crop(image, bbox: list[float], margin: float):
    x1, y1, x2, y2 = bbox
    w, h = x2 - x1, y2 - y1
    mx, my = margin * w, margin * h
    cx1 = max(0, int(round(x1 - mx)))
    cy1 = max(0, int(round(y1 - my)))
    cx2 = min(image.shape[1], int(round(x2 + mx)))
    cy2 = min(image.shape[0], int(round(y2 + my)))
    return image[cy1:cy2, cx1:cx2]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model-dir", required=True,
                    help="Directory with model.py, class_names.txt and weights")
    ap.add_argument("--weights", required=True)
    ap.add_argument("--margins", default="0,0.1,0.2",
                    help="Comma-separated crop margins as a fraction of bbox size")
    ap.add_argument("--flip", action="store_true", help="Average original and h-flip")
    ap.add_argument("--device", default="cpu")
    args = ap.parse_args()

    model_dir = Path(args.model_dir)
    sys.path.insert(0, str(model_dir))
    from model import EfficientNetB4_CBAM  # noqa: E402

    classes = [line.strip() for line in
               (model_dir / "class_names.txt").read_text(encoding="utf-8").splitlines()
               if line.strip()]
    model = EfficientNetB4_CBAM(num_classes=len(classes), pretrained=False)
    state = torch.load(args.weights, map_location=args.device, weights_only=True)
    if isinstance(state, dict) and "model_state_dict" in state:
        state = state["model_state_dict"]
    model.load_state_dict(state)
    model.to(args.device).eval()

    transform = transforms.Compose([
        transforms.Resize((224, 224)),
        transforms.ToTensor(),
        transforms.Normalize([0.485, 0.456, 0.406], [0.229, 0.224, 0.225]),
    ])

    detections = json.loads((AUTOCALIB / "urbanomni_probe6.json").read_text(encoding="utf-8"))
    labels = json.loads((AUTOCALIB / "bodyclass_labels.json").read_text(encoding="utf-8"))
    OUT.mkdir(parents=True, exist_ok=True)

    def predict(image_bgr):
        rgb = cv2.cvtColor(image_bgr, cv2.COLOR_BGR2RGB)
        tensor = transform(Image.fromarray(rgb)).unsqueeze(0).to(args.device)
        with torch.no_grad():
            probs = torch.softmax(model(tensor), dim=1)[0].cpu().numpy()
        if args.flip:
            flipped = torch.flip(tensor, dims=[3])
            with torch.no_grad():
                probs = (probs + torch.softmax(model(flipped), dim=1)[0].cpu().numpy()) / 2.0
        idx = int(probs.argmax())
        return classes[idx], float(probs[idx]), probs

    margins = [float(v) for v in args.margins.split(",") if v.strip()]
    summaries = []
    all_rows = []
    for margin in margins:
        rows = []
        for frame in sorted(detections):
            image = cv2.imread(str(FRAMES / f"{frame}.png"))
            if image is None:
                raise FileNotFoundError(FRAMES / f"{frame}.png")
            for car in detections[frame]:
                key = f"car{car['idx']}"
                spec = labels.get(frame, {}).get(key)
                if not spec:
                    continue
                m_group = manual_group(spec["class"])
                if m_group is None:
                    continue
                patch = crop(image, car["bbox"], margin)
                pred_class, pred_conf, _ = predict(patch)
                pred_group = idcar_group(pred_class)
                row = {
                    "margin": margin,
                    "frame": frame,
                    "car": key,
                    "manual_class": spec["class"],
                    "manual_conf": spec.get("confidence", "unknown"),
                    "manual_group": m_group,
                    "pred_class": pred_class,
                    "pred_group": pred_group,
                    "pred_conf": round(pred_conf, 4),
                    "group_ok": pred_group == m_group,
                }
                rows.append(row)
                all_rows.append(row)
        ok = [r for r in rows if r["group_ok"]]
        summary = {
            "margin": margin,
            "flip": args.flip,
            "n": len(rows),
            "correct": len(ok),
            "group_accuracy": round(len(ok) / len(rows), 3) if rows else None,
            "mean_confidence": round(statistics.mean([r["pred_conf"] for r in rows]), 3) if rows else None,
        }
        summaries.append(summary)
        print(f"margin={margin:.2f} flip={args.flip} "
              f"group={len(ok)}/{len(rows)} = {100 * summary['group_accuracy']:.1f}% "
              f"mean_conf={summary['mean_confidence']:.3f}")
        if margin == margins[0]:
            for row in rows:
                print(f"  {row['frame']:4s} {row['car']:6s} "
                      f"manual={row['manual_class']:20s} pred={row['pred_class']:12s} "
                      f"conf={row['pred_conf']:.3f} {row['pred_group']} "
                      f"{'OK' if row['group_ok'] else 'WRONG'}")

    name = "idcar8" + ("_flip" if args.flip else "")
    (OUT / f"{name}_summary.json").write_text(
        json.dumps({"model": "idcar8_efficientnetb4_cbam", "flip": args.flip,
                    "margins": summaries, "rows": all_rows}, indent=2),
        encoding="utf-8")
    print(f"wrote {OUT / f'{name}_summary.json'}")


if __name__ == "__main__":
    main()
