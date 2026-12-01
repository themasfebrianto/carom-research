#!/usr/bin/env python
"""Group dash candidates into straight lane lines and draw an overlay.

The dash fitter needs dashes grouped by lane and ordered by row.  Automatic
connected-component detection returns many blobs (dashes, solid fragments,
roadside objects).  This script finds collinear groups of at least ``--min-n``
dash-like candidates in the image (``u = a*v + b``) and writes:

* an overlay PNG with each group in a different colour, and
* a JSON file with the groups, their line parameters, and candidate ids.

It is a screening aid, not a replacement for visual checking.  A group can be
a lane line, an edge line, or a chance alignment; inspect the overlay before
using it in ``fit_dash_line.mjs``.

Example:
  py scripts/calib_compare/group_dashes.py \
     videos/frames/pluit_dashes_candidates.csv \
     videos/frames/pluit_tm150_001.png \
     --out out/videos-dash-test/pluit_groups.png
"""
from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

import cv2

COLORS = [
    (0, 0, 255), (0, 255, 0), (255, 0, 0), (0, 255, 255),
    (255, 0, 255), (255, 255, 0), (128, 0, 255), (0, 128, 255),
]


def load_candidates(path: Path) -> list[dict]:
    rows: list[dict] = []
    with path.open(encoding="utf-8-sig", newline="") as fh:
        for r in csv.DictReader(fh):
            try:
                d = {
                    "id": int(r["id"]),
                    "cx": float(r["cx"]),
                    "cy": float(r["cy"]),
                    "length": float(r["length"]),
                    "width": float(r["width"]),
                    "angle": float(r["angle_deg"]),
                    "area": int(r["area"]),
                }
            except (KeyError, ValueError):
                continue
            rows.append(d)
    return rows


def dash_like(rows: list[dict], max_width: float, max_length: float) -> list[dict]:
    out = []
    for d in rows:
        a = abs(d["angle"]) % 180
        if 75 <= a <= 105:          # near-vertical solid / pole
            continue
        if a < 12 or a > 168:       # near-horizontal marking / stop line
            continue
        if d["length"] < 8 or d["length"] > max_length:
            continue
        if d["width"] > max_width or d["area"] < 25:
            continue
        out.append(d)
    return out


def line_through(p: dict, q: dict) -> tuple[float, float] | None:
    if abs(p["cy"] - q["cy"]) < 1e-6:
        return None
    a = (p["cx"] - q["cx"]) / (p["cy"] - q["cy"])
    b = p["cx"] - a * p["cy"]
    return a, b


def find_groups(rows: list[dict], tol: float, min_n: int, min_sep: float,
                min_spread: float, max_slope: float) -> list[dict]:
    candidates = []
    for i in range(len(rows)):
        for j in range(i + 1, len(rows)):
            if abs(rows[i]["cy"] - rows[j]["cy"]) < min_sep:
                continue
            line = line_through(rows[i], rows[j])
            if line is None:
                continue
            a, b = line
            if abs(a) > max_slope:
                continue
            inliers = [r for r in rows if abs(r["cx"] - (a * r["cy"] + b)) <= tol]
            if len(inliers) < min_n:
                continue
            vs = sorted(r["cy"] for r in inliers)
            if vs[-1] - vs[0] < min_spread:
                continue
            candidates.append((len(inliers), abs(a), a, b,
                               tuple(sorted(r["id"] for r in inliers))))
    candidates.sort(key=lambda x: (-x[0], x[1]))

    groups: list[dict] = []
    used: set[int] = set()
    for n, _, a, b, ids in candidates:
        ids_set = set(ids)
        if ids_set & used:
            continue
        used |= ids_set
        members = sorted([r for r in rows if r["id"] in ids_set],
                         key=lambda r: r["cy"])
        groups.append({"n": n, "a": a, "b": b, "ids": list(ids),
                       "members": members})
    return groups


def draw(image_path: Path, groups: list[dict], out_path: Path) -> None:
    img = cv2.imread(str(image_path))
    if img is None:
        raise SystemExit(f"cannot read {image_path}")
    h, w = img.shape[:2]
    for gi, g in enumerate(groups):
        col = COLORS[gi % len(COLORS)]
        a, b = g["a"], g["b"]
        cv2.line(img, (int(a * 0 + b), 0), (int(a * (h - 1) + b), h - 1), col, 1)
        for r in g["members"]:
            cv2.circle(img, (int(r["cx"]), int(r["cy"])), 4, col, -1)
            cv2.putText(img, str(r["id"]), (int(r["cx"]) + 5, int(r["cy"]) - 4),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.45, col, 1, cv2.LINE_AA)
        cv2.putText(img, f"G{gi}", (int(a * (h // 2) + b) + 4, h // 2),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.7, col, 2, cv2.LINE_AA)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(out_path), img)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("candidates", help="dash candidates CSV from detect_dashes.py")
    ap.add_argument("image", help="image the candidates came from")
    ap.add_argument("--out", required=True, help="overlay PNG")
    ap.add_argument("--json", default=None, help="groups JSON (default: next to overlay)")
    ap.add_argument("--tol", type=float, default=2.5, help="collinearity tolerance (px)")
    ap.add_argument("--min-n", type=int, default=3, help="minimum dashes per group")
    ap.add_argument("--min-sep", type=float, default=8.0,
                    help="minimum vertical separation between paired points (px)")
    ap.add_argument("--min-spread", type=float, default=20.0,
                    help="minimum vertical spread of a group (px)")
    ap.add_argument("--max-slope", type=float, default=8.0,
                    help="maximum |du/dv| of a lane line")
    ap.add_argument("--max-width", type=float, default=25.0,
                    help="maximum candidate width (px)")
    ap.add_argument("--max-length", type=float, default=220.0,
                    help="maximum candidate length (px)")
    args = ap.parse_args()

    cand_path = Path(args.candidates)
    rows = dash_like(load_candidates(cand_path), args.max_width, args.max_length)
    groups = find_groups(rows, args.tol, args.min_n, args.min_sep,
                         args.min_spread, args.max_slope)

    print(f"candidates kept: {len(rows)}; groups: {len(groups)}")
    for gi, g in enumerate(groups):
        print(f"group {gi}: n={g['n']} a={g['a']:.3f} b={g['b']:.1f} "
              f"ids={[r['id'] for r in g['members']]}")
        for r in g["members"]:
            print(f"   id={r['id']:3d} u={r['cx']:7.1f} v={r['cy']:7.1f} "
                  f"L={r['length']:5.1f} W={r['width']:4.1f}")

    draw(Path(args.image), groups, Path(args.out))
    json_path = Path(args.json) if args.json else Path(args.out).with_suffix(".json")
    payload = []
    for gi, g in enumerate(groups):
        payload.append({
            "group": gi,
            "n": g["n"],
            "u_per_v": g["a"],
            "u_at_v0": g["b"],
            "ids": [r["id"] for r in g["members"]],
            "points": [{"id": r["id"], "u": r["cx"], "v": r["cy"],
                        "length": r["length"], "width": r["width"]}
                       for r in g["members"]],
        })
    json_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print(f"wrote {args.out} and {json_path}")


if __name__ == "__main__":
    main()
