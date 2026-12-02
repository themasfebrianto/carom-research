#!/usr/bin/env python
"""Measure H/W on LearnPinhole's clip-test-pengukuran.mp4.

The LearnPinhole video mode already returns H (dims[0]) and W (dims[1]) per
track.  This script does three things the endpoint does not:

1. runs the same tracker with stride=1 requested (the tracker caps the 300-frame
   clip at 150 samples, stride 2) and stores every per-sample box,
2. measures a short list of manually identified vehicles on their clean
   frames and writes an overlay for each,
3. reports the same H/W under three metric anchors (lane 3.5 m, the white
   Avanza's body width, the blue container's ISO width).

Run with the LearnPinhole backend venv (ultralytics + cv2):

  D:\\Kerjaan\\LearnPinhole\\backend\\.venv\\Scripts\\python.exe ^
      scripts\\learnpinhole_wh_eval.py

Outputs under out/learnpinhole-wh/:
  track.json          full tracker response (tracks + per-frame boxes)
  instances.json      per-instance H/W, spread, anchor values
  per_frame.csv       every frame used by an instance
  overlays/*.png      mask + fitted box + numbers
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import sys
from pathlib import Path

import cv2
import numpy as np

REPO = Path(__file__).resolve().parents[1]
BACKEND = Path(r"D:\Kerjaan\LearnPinhole\backend")
sys.path.insert(0, str(BACKEND))

from app.cctv_fit.box3d import draw_wireframe  # noqa: E402
from app.segmentation import segment_array  # noqa: E402
from app.video_track import bbox_iou, track_video  # noqa: E402

VIDEO = Path(r"D:\Kerjaan\LearnPinhole\frontend\public\videos\clip-test-pengukuran.mp4")
OUT = REPO / "out/learnpinhole-wh"

# Auto calibration returned by POST /api/video-autocalib on this clip.
AUTO = dict(
    fx=501.814,
    fy=501.814,
    cx=240.0,
    cy=180.0,
    height=6.6763,
    pitch=4.8992,
    yaw=-1.6345,
    roll=0.2736,
)

# Legacy baseline in docs (reference-vehicle scale), kept for comparison only.
BASELINE = dict(
    fx=502.0,
    fy=502.0,
    cx=240.0,
    cy=180.0,
    height=6.26,
    pitch=4.86,
    yaw=-1.75,
    roll=0.0,
)

# Manually identified instances.  bbox is the detection at `time`; track_id
# and window come from the 150-sample tracker.  clean=False means the mask is
# suspected to include an adjacent object or a clipped edge.
INSTANCES = [
    dict(
        tag="avanza_putih_t1",
        nice="Avanza putih",
        time=1.0,
        bbox=(389, 263, 463, 337),
        track_id=4,
        window=(0.70, 1.10),
        model="Toyota Avanza gen3 (visual)",
        w_gt=1.730,
        h_gt=1.700,
        view="depan 3/4",
        clean=True,
        note="lajur kanan (lawan arah), mask utuh; side_ratio ~0,29",
    ),
    dict(
        tag="avanza_gelap_t8",
        nice="Avanza gelap",
        time=8.0,
        bbox=(306, 267, 376, 342),
        track_id=12,
        window=(7.70, 8.10),
        model="Toyota Avanza gen3 (visual)",
        w_gt=1.730,
        h_gt=1.700,
        view="depan",
        clean=True,
        note="lajur kanan, dekat tepi bawah frame; side_ratio ~0,13",
    ),
    dict(
        tag="mpv_t56",
        nice="MPV abu-abu",
        time=5.6,
        bbox=(297, 257, 366, 332),
        track_id=7,
        window=(5.30, 5.70),
        model="Honda Mobilio? (tentatif)",
        w_gt=1.730,
        h_gt=1.700,
        view="depan 3/4",
        clean=False,
        note="truk hijau di belakang; mask bisa tercampur",
    ),
    dict(
        tag="suv_t43",
        nice="MPV gelap 3/4",
        time=4.3,
        bbox=(401, 261, 467, 325),
        track_id=6,
        window=(4.00, 4.40),
        model="tidak pasti",
        w_gt=None,
        h_gt=None,
        view="3/4",
        clean=False,
        note="tanpa GT; hanya sanity",
    ),
]

# Truck sanity cases: no GT, only legal-limit comparison.
TRUCKS = [
    dict(
        tag="truk_merah_t5",
        nice="Truk terpal merah",
        time=5.0,
        bbox=(0, 203, 130, 322),
        track_id=10,
        window=(4.80, 5.20),
        model="truk medium (tidak pasti)",
        view="belakang",
        note="dekat kamera, sisi kiri terpotong",
    ),
    dict(
        tag="truk_box_t14",
        nice="Truk box putih",
        time=14.0,
        bbox=(5, 164, 128, 264),
        track_id=16,
        window=(13.90, 14.30),
        model="truk box (tidak pasti)",
        view="belakang",
        note="dekat kamera; W/H bisa outlier",
    ),
]


def _bbox_from_corners(corners: list[list[float]]) -> tuple[float, float, float, float] | None:
    if not corners:
        return None
    xs = [p[0] for p in corners]
    ys = [p[1] for p in corners]
    return (min(xs), min(ys), max(xs), max(ys))


def _frame_at(video: Path, time_s: float) -> np.ndarray:
    cap = cv2.VideoCapture(str(video))
    fps = float(cap.get(cv2.CAP_PROP_FPS) or 20.0)
    cap.set(cv2.CAP_PROP_POS_FRAMES, int(round(time_s * fps)))
    ok, frame = cap.read()
    cap.release()
    if not ok:
        raise ValueError(f"frame at {time_s:.2f}s tidak terbaca")
    return frame


def _pick_detection(detections, bbox):
    best = None
    best_iou = 0.0
    for det in detections:
        iou = bbox_iou(bbox, det.box)
        if iou > best_iou:
            best, best_iou = det, iou
    if best is None or best_iou < 0.05:
        # Fallback: nearest centre, still restricted to a sane distance.
        cx = 0.5 * (bbox[0] + bbox[2])
        cy = 0.5 * (bbox[1] + bbox[3])
        for det in detections:
            dx = 0.5 * (det.box[0] + det.box[2]) - cx
            dy = 0.5 * (det.box[1] + det.box[3]) - cy
            dist = math.hypot(dx, dy)
            if best is None or dist < best[0]:
                best = (dist, det)
        if best is None or best[0] > 40.0:
            return None, 0.0
        return best[1], 0.0
    return best, best_iou


def _collect_track_boxes(track_payload, track_id: int, window: tuple[float, float]):
    rows = []
    for frame in track_payload.get("frames", []):
        t = float(frame["time"])
        if t < window[0] or t > window[1]:
            continue
        for box in frame.get("boxes", []):
            if int(box.get("track_id", -1)) != track_id:
                continue
            corners = box.get("corners") or []
            bb = _bbox_from_corners(corners)
            if bb is None:
                continue
            rows.append(
                dict(
                    time=t,
                    frame=int(frame["frame"]),
                    bbox=bb,
                    w=float(box["dims"][1]),
                    h=float(box["dims"][0]),
                    length=float(box["dims"][2]),
                    hull_iou=float(box["hull_iou"]),
                    side_ratio=float(box["side_ratio"]),
                    length_source=box.get("length_source"),
                    class_name=box.get("class_name"),
                    centre=box.get("centre"),
                    corners=corners,
                )
            )
    return rows


def _median(values):
    if not values:
        return None
    return float(np.median(np.asarray(values, dtype=float)))


def _spread(values):
    if len(values) < 2:
        return 0.0
    arr = np.asarray(values, dtype=float)
    return float(np.median(np.abs(arr - np.median(arr))))


def _process_instance(video, pose, track_payload, inst, out_dir):
    frame = _frame_at(video, inst["time"])
    seg = segment_array(frame, conf=0.25, imgsz=640)
    det, det_iou = _pick_detection(seg.detections, inst["bbox"])

    rows = _collect_track_boxes(track_payload, inst["track_id"], inst["window"])
    # Keep only rows whose corner box still overlaps the base bbox; this
    # catches tracker ID switches at the window edges.
    filtered = []
    for row in rows:
        if bbox_iou(inst["bbox"], row["bbox"]) >= 0.03:
            filtered.append(row)
    if filtered:
        rows = filtered

    # Quality gate from the plan: a hull IoU below 0.85 is not a clean
    # silhouette.  Keep the raw count/medians so the report can show the
    # effect of the gate instead of only the post-gate number.
    n_raw = len(rows)
    w_raw_median = _median([r["w"] for r in rows])
    h_raw_median = _median([r["h"] for r in rows])
    gated = [r for r in rows if r["hull_iou"] >= 0.85]
    if gated:
        rows = gated

    base = None
    if rows:
        base = min(rows, key=lambda r: abs(r["time"] - inst["time"]))

    # Direct fit is the fallback and also gives us the mask for the overlay.
    direct = None
    if det is not None:
        from app.tangent_box import fit_tangent_box

        direct = fit_tangent_box(
            [list(p) for p in det.polygon],
            pose["fx"],
            pose["fy"],
            pose["cx"],
            pose["cy"],
            pose["height"],
            pose["pitch"],
            pose["yaw"],
            pose["roll"],
            frame.shape[1],
            frame.shape[0],
        )

    w_values = [r["w"] for r in rows]
    h_values = [r["h"] for r in rows]
    centre = base.get("centre") if base is not None else None
    if centre is None and direct is not None:
        centre = direct.get("centre")
    record = dict(
        tag=inst["tag"],
        nice=inst["nice"],
        time=inst["time"],
        bbox=list(inst["bbox"]),
        track_id=inst["track_id"],
        window=list(inst["window"]),
        model=inst["model"],
        view=inst["view"],
        clean=bool(inst["clean"]),
        note=inst["note"],
        w_gt=inst["w_gt"],
        h_gt=inst["h_gt"],
        detection_iou=round(float(det_iou), 3),
        detection_class=None if det is None else det.class_name,
        direct=direct,
        frames=rows,
        n=int(len(rows)),
        n_raw=int(n_raw),
        w_raw_median=w_raw_median,
        h_raw_median=h_raw_median,
        w_median=_median(w_values),
        h_median=_median(h_values),
        w_spread=_spread(w_values),
        h_spread=_spread(h_values),
        w_min=None if not w_values else min(w_values),
        w_max=None if not w_values else max(w_values),
        h_min=None if not h_values else min(h_values),
        h_max=None if not h_values else max(h_values),
        hull_iou_median=_median([r["hull_iou"] for r in rows]),
        side_ratio_median=_median([r["side_ratio"] for r in rows]),
        centre=None if centre is None else [round(float(centre[0]), 3),
                                            round(float(centre[1]), 3)],
        depth_m=None if centre is None else round(float(centre[1]), 3),
    )

    # Overlay: mask + tracker box (or direct fit) + numbers.
    canvas = cv2.resize(frame, None, fx=2.0, fy=2.0, interpolation=cv2.INTER_NEAREST)
    if det is not None:
        poly = (np.asarray(det.polygon, dtype=float) * 2.0).astype(np.int32)
        cv2.polylines(canvas, [poly], True, (80, 220, 80), 1, cv2.LINE_AA)
        bb = (np.asarray(inst["bbox"], dtype=float) * 2.0).astype(int)
        cv2.rectangle(canvas, (bb[0], bb[1]), (bb[2], bb[3]), (255, 180, 60), 1)
    uv = None
    if base is not None and base.get("corners"):
        uv = np.asarray(base["corners"], dtype=float) * 2.0
    elif direct is not None and direct.get("ok"):
        uv = np.asarray(direct["corners"], dtype=float) * 2.0
    if uv is not None and len(uv) == 8:
        canvas = draw_wireframe(canvas, uv, (0, 220, 255), 2)
    w_txt = "—" if record["w_median"] is None else f"{record['w_median']:.2f}"
    h_txt = "—" if record["h_median"] is None else f"{record['h_median']:.2f}"
    lines = [
        f"{inst['tag']}  t={inst['time']:.1f}s",
        f"{inst['model']}  {inst['view']}",
        f"W {w_txt} m   H {h_txt} m   n={record['n']}",
        f"IoU {record['hull_iou_median'] if record['hull_iou_median'] is not None else 0:.2f}"
        f"  side {record['side_ratio_median'] if record['side_ratio_median'] is not None else 0:.2f}",
    ]
    y = 18
    for line in lines:
        cv2.putText(canvas, line, (8, y), cv2.FONT_HERSHEY_SIMPLEX, 0.5,
                    (0, 0, 0), 3, cv2.LINE_AA)
        cv2.putText(canvas, line, (8, y), cv2.FONT_HERSHEY_SIMPLEX, 0.5,
                    (255, 255, 255), 1, cv2.LINE_AA)
        y += 18
    overlay = out_dir / "overlays" / f"{inst['tag']}.png"
    overlay.parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(overlay), canvas)
    record["overlay"] = str(overlay.relative_to(REPO))
    return record


def _process_truck(video, pose, track_payload, truck, out_dir):
    frame = _frame_at(video, truck["time"])
    seg = segment_array(frame, conf=0.25, imgsz=640)
    det, det_iou = _pick_detection(seg.detections, truck["bbox"])
    rows = _collect_track_boxes(track_payload, truck["track_id"], truck["window"])
    filtered = [r for r in rows if bbox_iou(truck["bbox"], r["bbox"]) >= 0.03]
    if filtered:
        rows = filtered
    record = dict(
        tag=truck["tag"],
        nice=truck["nice"],
        time=truck["time"],
        bbox=list(truck["bbox"]),
        track_id=truck["track_id"],
        window=list(truck["window"]),
        model=truck["model"],
        view=truck["view"],
        note=truck["note"],
        detection_iou=round(float(det_iou), 3),
        detection_class=None if det is None else det.class_name,
        frames=rows,
        n=len(rows),
        w_median=_median([r["w"] for r in rows]),
        h_median=_median([r["h"] for r in rows]),
        w_spread=_spread([r["w"] for r in rows]),
        h_spread=_spread([r["h"] for r in rows]),
        hull_iou_median=_median([r["hull_iou"] for r in rows]),
        side_ratio_median=_median([r["side_ratio"] for r in rows]),
    )
    canvas = cv2.resize(frame, None, fx=2.0, fy=2.0, interpolation=cv2.INTER_NEAREST)
    if det is not None:
        poly = (np.asarray(det.polygon, dtype=float) * 2.0).astype(np.int32)
        cv2.polylines(canvas, [poly], True, (80, 220, 80), 1, cv2.LINE_AA)
    if rows:
        base = min(rows, key=lambda r: abs(r["time"] - truck["time"]))
        uv = np.asarray(base["corners"], dtype=float) * 2.0
        if len(uv) == 8:
            canvas = draw_wireframe(canvas, uv, (0, 220, 255), 2)
    w_txt = "—" if record["w_median"] is None else f"{record['w_median']:.2f}"
    h_txt = "—" if record["h_median"] is None else f"{record['h_median']:.2f}"
    text = f"{truck['tag']}  W {w_txt}  H {h_txt}  n={record['n']}"
    cv2.putText(canvas, text, (8, 18), cv2.FONT_HERSHEY_SIMPLEX, 0.5,
                (0, 0, 0), 3, cv2.LINE_AA)
    cv2.putText(canvas, text, (8, 18), cv2.FONT_HERSHEY_SIMPLEX, 0.5,
                (255, 255, 255), 1, cv2.LINE_AA)
    overlay = out_dir / "overlays" / f"{truck['tag']}.png"
    overlay.parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(overlay), canvas)
    record["overlay"] = str(overlay.relative_to(REPO))
    return record


def _del_pose(record):
    """JSON-safe direct fit, without numpy arrays."""
    direct = record.get("direct")
    if not direct:
        return None
    return {
        "ok": bool(direct.get("ok")),
        "reason": direct.get("reason"),
        "dims_hwl": [round(float(v), 4) for v in direct.get("dims", [])],
        "hull_iou": round(float(direct.get("hull_iou", 0.0)), 4),
        "side_ratio": round(float(direct.get("side_ratio", 0.0)), 4),
        "length_source": direct.get("length_source"),
    }


def _anchor(name, height, source):
    return dict(name=name, height=round(float(height), 4), source=source)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--stride", type=int, default=1)
    ap.add_argument("--skip-track", action="store_true")
    args = ap.parse_args()

    OUT.mkdir(parents=True, exist_ok=True)
    data = VIDEO.read_bytes()

    track_path = OUT / "track.json"
    if args.skip_track and track_path.exists():
        track_payload = json.loads(track_path.read_text(encoding="utf-8"))
    else:
        track_payload = track_video(
            data,
            image_width=480,
            image_height=360,
            stride=args.stride,
            **AUTO,
        )
        track_path.write_text(json.dumps(track_payload, indent=2), encoding="utf-8")

    records = []
    for inst in INSTANCES:
        record = _process_instance(VIDEO, AUTO, track_payload, inst, OUT)
        records.append(record)
        print(
            f"{inst['tag']:16s} n={record['n']:2d} "
            f"W={record['w_median']} H={record['h_median']} "
            f"iou={record['hull_iou_median']}"
        )

    trucks = []
    for truck in TRUCKS:
        record = _process_truck(VIDEO, AUTO, track_payload, truck, OUT)
        trucks.append(record)
        print(
            f"{truck['tag']:16s} n={record['n']:2d} "
            f"W={record['w_median']} H={record['h_median']}"
        )

    white = next(r for r in records if r["tag"] == "avanza_putih_t1")
    w_white = white["w_median"] or white["direct"]["dims"][1]
    h_white_anchor = AUTO["height"] * 1.730 / float(w_white)
    anchors = [
        _anchor("lane_3.5m", AUTO["height"], "auto: lebar lajur 3,5 m"),
        _anchor("avanza_putih", h_white_anchor, "W putih 1,730 m"),
        _anchor("baseline_lama", BASELINE["height"], "legacy h=6,26 m"),
    ]

    # The container is kept as a soft check only.  On this clip its W jumps
    # between 2.34 and 2.80 m depending on the box parameterisation, so it is
    # not used as a scale anchor.
    container_payload = None
    container_path = OUT / "container" / "container_fit.json"
    if container_path.exists():
        container_payload = json.loads(container_path.read_text(encoding="utf-8"))

    # Scale H/W from the auto height to every anchor.  The fit's pixel box is
    # unchanged by a uniform world scale, so this is exact for H and W.
    for record in records + trucks:
        if record["w_median"] is None or record["h_median"] is None:
            continue
        record["anchors"] = {}
        for anchor in anchors:
            factor = anchor["height"] / AUTO["height"]
            record["anchors"][anchor["name"]] = {
                "W": round(record["w_median"] * factor, 3),
                "H": round(record["h_median"] * factor, 3),
                "h": anchor["height"],
            }

    # JSON-safe copies
    out_records = []
    for record in records:
        copy = dict(record)
        copy["direct"] = _del_pose(record)
        copy["frames"] = [
            {
                "time": round(r["time"], 3),
                "frame": r["frame"],
                "bbox": [round(float(v), 1) for v in r["bbox"]],
                "W": round(r["w"], 3),
                "H": round(r["h"], 3),
                "L": round(r["length"], 3),
                "hull_iou": round(r["hull_iou"], 3),
                "side_ratio": round(r["side_ratio"], 3),
                "length_source": r["length_source"],
                "centre": None if r.get("centre") is None else [
                    round(float(r["centre"][0]), 3),
                    round(float(r["centre"][1]), 3),
                ],
            }
            for r in record["frames"]
        ]
        for key in ("w_min", "w_max", "h_min", "h_max", "w_median",
                    "h_median", "w_spread", "h_spread",
                    "w_raw_median", "h_raw_median",
                    "hull_iou_median", "side_ratio_median"):
            if copy.get(key) is not None:
                copy[key] = round(float(copy[key]), 3)
        out_records.append(copy)

    out_trucks = []
    for record in trucks:
        copy = dict(record)
        copy["frames"] = [
            {
                "time": round(r["time"], 3),
                "frame": r["frame"],
                "bbox": [round(float(v), 1) for v in r["bbox"]],
                "W": round(r["w"], 3),
                "H": round(r["h"], 3),
                "L": round(r["length"], 3),
                "hull_iou": round(r["hull_iou"], 3),
                "side_ratio": round(r["side_ratio"], 3),
                "length_source": r["length_source"],
            }
            for r in record["frames"]
        ]
        for key in ("w_median", "h_median", "w_spread", "h_spread",
                    "hull_iou_median", "side_ratio_median"):
            if copy.get(key) is not None:
                copy[key] = round(float(copy[key]), 3)
        out_trucks.append(copy)

    payload = dict(
        video=str(VIDEO),
        image_width=480,
        image_height=360,
        fps=20.0,
        auto=AUTO,
        baseline=BASELINE,
        anchors=anchors,
        container=container_payload,
        instances=out_records,
        trucks=out_trucks,
    )
    (OUT / "instances.json").write_text(json.dumps(payload, indent=2), encoding="utf-8")

    fields = [
        "tag", "model", "view", "clean", "time", "n",
        "W_gt", "W_median", "W_err_pct", "H_gt", "H_median", "H_err_pct",
        "W_spread", "H_spread", "hull_iou", "side_ratio", "note",
    ]
    with (OUT / "per_frame.csv").open("w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow(["tag", "frame", "time", "W", "H", "L", "hull_iou",
                         "side_ratio", "length_source"])
        for record in records + trucks:
            for r in record["frames"]:
                writer.writerow([
                    record["tag"], r["frame"], round(r["time"], 3),
                    round(r["w"], 3), round(r["h"], 3), round(r["length"], 3),
                    round(r["hull_iou"], 3), round(r["side_ratio"], 3),
                    r["length_source"],
                ])

    print("\nanchors:")
    for anchor in anchors:
        print(f"  {anchor['name']:18s} h={anchor['height']:.3f} m  {anchor['source']}")
    print(f"\nwrote {OUT / 'instances.json'}")
    print(f"wrote {OUT / 'per_frame.csv'}")


if __name__ == "__main__":
    main()
