#!/usr/bin/env python
"""Interactive refinement of the 8 projected corners of a 3D vehicle box.

The 2D detector box from UrbanOmni is usually good; the 8 corners are not.
This tool starts from UrbanOmni's 8 corners and lets you drag them on the
image.  The saved corners are the 2D projection of the 3D box, ready for:

* the height ruler (rear-face ground/roof points),
* the multi-vehicle bundle (f + pose),
* vertical-VP experiments.

Controls:
  drag       move nearest corner
  a          snap all corners to nearby Canny edges (small radius)
  r          reset to the initial UrbanOmni corners
  s          save JSON and quit
  q / Esc    quit without saving

Run:
  py scripts/calib_compare/refine_urbanomni_box.py \
      --image path/to/frame.jpg --gt-bbox x1,y1,x2,y2

The GT bbox is optional; it only selects which detection to refine when the
image contains several vehicles.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "out" / "svld_vehicle_anchor" / "refined"
DEFAULT_WEIGHTS = Path(
    r"C:\Users\omega\AppData\Local\Temp\opencode\urbanomnidetect"
    r"\checkpoints\urbanomnidetect_v2_s_640.pt"
)
DEFAULT_URBAN = Path(r"C:\Users\omega\AppData\Local\Temp\opencode\urbanomnidetect")


def iou(a, b) -> float:
    ax1, ay1, ax2, ay2 = a
    bx1, by1, bx2, by2 = b
    ix1, iy1 = max(ax1, bx1), max(ay1, by1)
    ix2, iy2 = min(ax2, bx2), min(ay2, by2)
    iw, ih = max(0.0, ix2 - ix1), max(0.0, iy2 - iy1)
    inter = iw * ih
    union = (ax2 - ax1) * (ay2 - ay1) + (bx2 - bx1) * (by2 - by1) - inter
    return inter / union if union > 0 else 0.0


def run_urbanomni(image_path: Path, weights: Path, urban_root: Path,
                  imgsz: int, conf: float):
    sys.path.insert(0, str(urban_root))
    from ultralytics import YOLO

    model = YOLO(str(weights))
    image = cv2.imread(str(image_path))
    if image is None:
        raise FileNotFoundError(image_path)
    result = model.predict(
        str(image_path), imgsz=imgsz, conf=conf, iou=0.5,
        agnostic_nms=True, device="cpu", verbose=False, save=False,
    )[0]
    dets = []
    for i, box in enumerate(result.boxes):
        cls_name = model.names[int(box.cls)]
        if cls_name not in {"car", "truck", "bus"}:
            continue
        kp = result.keypoints.data[i].cpu().numpy() if result.keypoints is not None else None
        dets.append({
            "bbox": [float(v) for v in box.xyxy[0].tolist()],
            "conf": float(box.conf),
            "class": cls_name,
            "kp": kp,
        })
    return image, dets


def choose_det(dets: list[dict], gt_bbox: list[float] | None):
    if not dets:
        return None
    if gt_bbox is not None:
        return max(dets, key=lambda d: iou(d["bbox"], gt_bbox))
    # No GT: use the largest vehicle detection.
    return max(dets, key=lambda d: (d["bbox"][2] - d["bbox"][0]) *
               (d["bbox"][3] - d["bbox"][1]))


def scale_to_fit(image: np.ndarray, max_w: int = 1400, max_h: int = 850):
    h, w = image.shape[:2]
    scale = min(max_w / w, max_h / h, 1.0)
    return cv2.resize(image, (int(round(w * scale)), int(round(h * scale))),
                      interpolation=cv2.INTER_AREA), scale


def snap_to_edges(gray: np.ndarray, corners: np.ndarray, radius: int = 4) -> np.ndarray:
    edges = cv2.Canny(gray, 60, 160)
    ys, xs = np.where(edges > 0)
    if len(xs) == 0:
        return corners
    pts = np.column_stack([xs, ys]).astype(float)
    out = corners.copy()
    for i, (u, v) in enumerate(corners):
        d = np.linalg.norm(pts - np.array([u, v]), axis=1)
        j = int(np.argmin(d))
        if d[j] <= radius:
            out[i] = pts[j]
    return out


def draw(image: np.ndarray, corners: np.ndarray, initial: np.ndarray,
         scale: float, selected: int) -> np.ndarray:
    vis = image.copy()
    pts = np.round(corners * scale).astype(int)
    init = np.round(initial * scale).astype(int)
    # initial ghost
    for i, j in ((0, 1), (1, 2), (2, 3), (3, 0),
                 (4, 5), (5, 6), (6, 7), (7, 4),
                 (0, 4), (1, 5), (2, 6), (3, 7)):
        cv2.line(vis, tuple(init[i]), tuple(init[j]), (150, 150, 150), 1, cv2.LINE_AA)
    for i, j in ((0, 1), (1, 2), (2, 3), (3, 0),
                 (4, 5), (5, 6), (6, 7), (7, 4),
                 (0, 4), (1, 5), (2, 6), (3, 7)):
        cv2.line(vis, tuple(pts[i]), tuple(pts[j]), (0, 220, 255), 1, cv2.LINE_AA)
    for idx, (x, y) in enumerate(pts):
        color = (0, 220, 0) if idx < 4 else (0, 200, 255)
        radius = 6 if idx == selected else 4
        cv2.circle(vis, (int(x), int(y)), radius, color, -1, cv2.LINE_AA)
        cv2.circle(vis, (int(x), int(y)), radius + 1, (0, 0, 0), 1, cv2.LINE_AA)
        cv2.putText(vis, str(idx), (int(x) + 6, int(y) - 5),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.45, color, 1, cv2.LINE_AA)
    return vis


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--image", required=True)
    ap.add_argument("--gt-bbox", default="",
                    help="x1,y1,x2,y2 to select the target detection")
    ap.add_argument("--corners", default="",
                    help="optional JSON with 8 [u,v] corners")
    ap.add_argument("--weights", default=str(DEFAULT_WEIGHTS))
    ap.add_argument("--urban-root", default=str(DEFAULT_URBAN))
    ap.add_argument("--imgsz", type=int, default=1280)
    ap.add_argument("--conf", type=float, default=0.10)
    ap.add_argument("--out", default=str(OUT))
    ap.add_argument("--no-gui", action="store_true",
                    help="Run detection and save the initial corners only")
    args = ap.parse_args()

    image_path = Path(args.image)
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    gt_bbox = None
    if args.gt_bbox.strip():
        gt_bbox = [float(x) for x in args.gt_bbox.split(",")]
        if len(gt_bbox) != 4:
            raise SystemExit("--gt-bbox must be x1,y1,x2,y2")

    if args.corners:
        data = json.loads(Path(args.corners).read_text(encoding="utf-8"))
        corners = np.asarray(data["corners"], dtype=float)
        bbox = data.get("bbox")
        det_class = data.get("det_class", "manual")
        det_conf = data.get("det_conf", None)
        image = cv2.imread(str(image_path))
        if image is None:
            raise FileNotFoundError(image_path)
    else:
        image, dets = run_urbanomni(image_path, Path(args.weights),
                                    Path(args.urban_root), args.imgsz, args.conf)
        det = choose_det(dets, gt_bbox)
        if det is None or det["kp"] is None:
            raise SystemExit("no vehicle detection with keypoints")
        corners = det["kp"][:, :2].copy()
        bbox = det["bbox"]
        det_class = det["class"]
        det_conf = det["conf"]

    initial = corners.copy()
    selected = -1
    dragging = False
    vis, scale = scale_to_fit(image)

    if args.no_gui:
        stem = image_path.stem
        payload = {
            "image": str(image_path),
            "bbox": [round(float(v), 2) for v in bbox] if bbox else None,
            "corners": [[round(float(u), 2), round(float(v), 2)] for u, v in corners],
            "source": "urbanomni_initial",
            "det_class": det_class,
            "det_conf": round(float(det_conf), 4) if det_conf is not None else None,
        }
        path = out_dir / f"{stem}_initial.json"
        path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        print(f"wrote {path}")
        return

    cv2.namedWindow("refine 8 corners", cv2.WINDOW_NORMAL)

    def on_mouse(event, x, y, flags, param):
        nonlocal corners, selected, dragging
        if event == cv2.EVENT_LBUTTONDOWN:
            pts = corners * scale
            d = np.linalg.norm(pts - np.array([x, y]), axis=1)
            idx = int(np.argmin(d))
            if d[idx] <= 10:
                selected = idx
                dragging = True
        elif event == cv2.EVENT_MOUSEMOVE and dragging and selected >= 0:
            corners[selected] = np.array([x / scale, y / scale])
        elif event == cv2.EVENT_LBUTTONUP:
            dragging = False

    cv2.setMouseCallback("refine 8 corners", on_mouse)
    while True:
        vis = draw(image, corners, initial, scale, selected)
        cv2.imshow("refine 8 corners", vis)
        key = cv2.waitKey(20) & 0xFF
        if key in (13, ord("s")):
            break
        if key in (27, ord("q")):
            cv2.destroyAllWindows()
            return
        if key == ord("r"):
            corners = initial.copy()
            selected = -1
        if key == ord("a"):
            gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
            corners = snap_to_edges(gray, corners, radius=4)

    stem = image_path.stem
    payload = {
        "image": str(image_path),
        "bbox": [round(float(v), 2) for v in bbox] if bbox else None,
        "corners": [[round(float(u), 2), round(float(v), 2)] for u, v in corners],
        "source": "urbanomni_manual",
        "det_class": det_class,
        "det_conf": round(float(det_conf), 4) if det_conf is not None else None,
    }
    path = out_dir / f"{stem}_refined.json"
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    cv2.destroyAllWindows()
    print(f"wrote {path}")


if __name__ == "__main__":
    main()
