#!/usr/bin/env python
"""VP-oriented fixed-template fit for a calibrated CCTV frame.

The template is a 3D box with fixed metric dimensions. The camera is fixed
(focal length, pitch, yaw, height). Only the object pose is fitted:

    X, Y, Z0, delta

where ``delta`` is the object yaw relative to the road. When ``--vp`` is
given, the camera yaw and pitch are derived from the vanishing point, so
``delta=0`` means "aligned with the road".

The objective combines silhouette IoU with a symmetric contour Chamfer
distance. The box is rasterized from its 8 projected corners, which is exact
for a convex box (and a good approximation for a container).

Example:
  python scripts/mesh_fit/vp_template_fit.py ^
    --image out/timepass/t247.jpg ^
    --mask out/timepass/gsam2_20ft/container_mask_0.npy ^
    --crop 230,450,430,680 ^
    --L 6.058 --W 2.438 --H 2.591 ^
    --f 1082.58 --pitch 2.432 --yaw 0.271 --h 8.876 ^
    --out out/mesh_fit/cawang_20ft/dash_free
"""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

import cv2
import numpy as np
from scipy.optimize import differential_evolution

D2R = math.pi / 180.0


def parse_crop(text: str) -> tuple[int, int, int, int]:
    x1, y1, x2, y2 = [int(v) for v in text.split(",")]
    return x1, y1, x2, y2


def load_mask(path: str, crop: tuple[int, int, int, int], size: int) -> np.ndarray:
    if path.lower().endswith(".npy"):
        mask = np.load(path)
    else:
        mask = cv2.imread(path, cv2.IMREAD_GRAYSCALE)
        if mask is None:
            raise FileNotFoundError(path)
        mask = mask > 127
    mask = np.asarray(mask).astype(bool)
    x1, y1, x2, y2 = crop
    mask = mask[y1:y2, x1:x2]
    mask = cv2.resize(mask.astype(np.uint8), (size, size),
                      interpolation=cv2.INTER_NEAREST) > 0

    # Keep the largest component; SAM2 masks can have a few specks.
    n, labels, stats, _ = cv2.connectedComponentsWithStats(
        mask.astype(np.uint8), 8)
    if n > 1:
        idx = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))
        mask = labels == idx
    return mask


def resample_polygon(poly: np.ndarray, n: int) -> np.ndarray:
    """Resample a closed polygon to n points along its perimeter."""
    p = np.vstack([poly, poly[0]])
    seg = np.linalg.norm(np.diff(p, axis=0), axis=1)
    s = np.concatenate([[0.0], np.cumsum(seg)])
    if s[-1] <= 0:
        return np.repeat(poly[:1], n, axis=0)
    t = np.linspace(0.0, s[-1], n)
    x = np.interp(t, s, p[:, 0])
    y = np.interp(t, s, p[:, 1])
    return np.stack([x, y], axis=1)


def contour_points(mask: np.ndarray, n: int = 400) -> np.ndarray:
    cnts, _ = cv2.findContours(mask.astype(np.uint8), cv2.RETR_EXTERNAL,
                               cv2.CHAIN_APPROX_NONE)
    if not cnts:
        raise ValueError("empty mask")
    c = max(cnts, key=cv2.contourArea).reshape(-1, 2).astype(np.float64)
    return resample_polygon(c, n)


def make_camera(f: float, pitch_deg: float, yaw_deg: float, h: float,
                cx: float = 640.0, cy: float = 360.0,
                vp: tuple[float, float] | None = None) -> dict:
    return {
        "f": float(f),
        "theta": float(pitch_deg) * D2R,
        "psi": float(yaw_deg) * D2R,
        "h": float(h),
        "cx": float(cx),
        "cy": float(cy),
        "vp": vp,
    }


def make_camera_from_vp(f: float, u: float, v: float, h: float,
                       cx: float = 640.0, cy: float = 360.0) -> dict:
    psi = math.atan((u - cx) / f)
    theta = math.atan((cy - v) / f)
    cam = make_camera(f, theta / D2R, psi / D2R, h, cx, cy)
    cam["vp"] = (float(u), float(v))
    return cam


def camera_angles(cam: dict, f: float) -> tuple[float, float]:
    """Return (theta, psi), recomputed from the VP when one is supplied."""
    vp = cam.get("vp")
    if vp is None:
        return cam["theta"], cam["psi"]
    u, v = vp
    psi = math.atan((u - cam["cx"]) / f)
    theta = math.atan((cam["cy"] - v) / f)
    return theta, psi


def project_box(X: float, Y: float, Z0: float, delta: float, f: float,
                cam: dict, dims: dict,
                crop: tuple[int, int, int, int], size: int,
                h: float | None = None):
    L, W, H = dims["L"], dims["W"], dims["H"]
    xs = (-L / 2.0, L / 2.0)
    ys = (-W / 2.0, W / 2.0)
    zs = (Z0, Z0 + H)
    local = np.array([[x, y, z] for x in xs for y in ys for z in zs],
                     dtype=np.float64)
    cd, sd = math.cos(delta), math.sin(delta)
    Xw = X + local[:, 0] * cd - local[:, 1] * sd
    Yw = Y + local[:, 0] * sd + local[:, 1] * cd
    Zw = local[:, 2]

    theta, psi = camera_angles(cam, f)
    ct, st = math.cos(theta), math.sin(theta)
    cp, sp = math.cos(psi), math.sin(psi)
    fw = np.array([ct * cp, ct * sp, -st])
    rw = np.array([sp, -cp, 0.0])
    dw = np.cross(fw, rw)
    h_eff = cam["h"] if h is None else h
    d = np.stack([Xw, Yw, Zw - h_eff], axis=1)
    xc = d @ rw
    yc = d @ dw
    zc = d @ fw
    if np.any(zc <= 0.1):
        return None
    u = cam["cx"] + f * xc / zc
    v = cam["cy"] + f * yc / zc
    x1, y1, x2, y2 = crop
    u = (u - x1) * size / (x2 - x1)
    v = (v - y1) * size / (y2 - y1)
    return np.stack([u, v], axis=1)


def rasterize_hull(pts: np.ndarray, size: int) -> tuple[np.ndarray, np.ndarray]:
    hull = cv2.convexHull(pts.astype(np.float32)).reshape(-1, 2)
    pred = np.zeros((size, size), np.uint8)
    cv2.fillPoly(pred, [np.round(hull).astype(np.int32)], 1)
    return pred.astype(bool), hull.astype(np.float64)


def sample_distance(dist: np.ndarray, pts: np.ndarray, size: int) -> float:
    xs = np.clip(np.round(pts[:, 0]).astype(int), 0, size - 1)
    ys = np.clip(np.round(pts[:, 1]).astype(int), 0, size - 1)
    return float(dist[ys, xs].mean())


def prepare(image_path: str, mask_path: str,
            crop: tuple[int, int, int, int], size: int) -> dict:
    image = cv2.imread(image_path)
    if image is None:
        raise FileNotFoundError(image_path)
    obs = load_mask(mask_path, crop, size)
    obs_pts = contour_points(obs, 400)
    d_obs = cv2.distanceTransform((~obs).astype(np.uint8), cv2.DIST_L2, 5)
    ys, xs = np.where(obs)
    obs_w = float(xs.max() - xs.min() + 1)
    obs_h = float(ys.max() - ys.min() + 1)
    norm = max(obs_w, obs_h, 1.0)
    return {
        "image": image,
        "obs": obs,
        "obs_pts": obs_pts,
        "d_obs": d_obs,
        "norm": norm,
        "obs_w": obs_w,
        "obs_h": obs_h,
    }


def unpack_params(p: np.ndarray, fix_delta: bool, free_f: bool,
                  free_h: bool, cam: dict
                  ) -> tuple[float, float, float, float, float, float]:
    i = 0
    X = float(p[i]); i += 1
    Y = float(p[i]); i += 1
    Z0 = float(p[i]); i += 1
    if fix_delta:
        delta = 0.0
    else:
        delta = float(p[i])
        i += 1
    if free_f:
        f = float(p[i])
        i += 1
    else:
        f = float(cam["f"])
    h = float(p[i]) if free_h else float(cam["h"])
    return X, Y, Z0, delta, f, h


def evaluate(p: np.ndarray, data: dict, cam: dict, dims: dict,
             crop: tuple[int, int, int, int], size: int,
             fix_delta: bool, free_f: bool, free_h: bool = False) -> dict:
    X, Y, Z0, delta, f, h = unpack_params(p, fix_delta, free_f, free_h, cam)
    pts = project_box(X, Y, Z0, delta, f, cam, dims, crop, size, h=h)
    if pts is None:
        return {"loss": 10.0, "iou": 0.0, "chamfer": 1e3, "pts": None,
                "hull": None, "pred": None,
                "params": (X, Y, Z0, delta, f, h)}
    pred, hull = rasterize_hull(pts, size)
    obs = data["obs"]
    inter = np.logical_and(pred, obs).sum()
    union = np.logical_or(pred, obs).sum()
    iou = float(inter / union) if union else 0.0

    d_pred = cv2.distanceTransform((~pred).astype(np.uint8), cv2.DIST_L2, 5)
    pred_pts = resample_polygon(hull, 400)
    c_out = sample_distance(data["d_obs"], pred_pts, size)
    c_in = sample_distance(d_pred, data["obs_pts"], size)
    chamfer = c_out + c_in
    loss = (1.0 - iou) + 0.03 * chamfer / data["norm"]

    # Keep the box inside the crop; the optimizer otherwise has no penalty.
    margin = 12.0
    outside = max(0.0, -pts[:, 0].min(), pts[:, 0].max() - size,
                  -pts[:, 1].min(), pts[:, 1].max() - size)
    if outside > margin:
        loss += 0.2 * (outside - margin) / size
    return {"loss": float(loss), "iou": iou, "chamfer": float(chamfer),
            "pts": pts, "hull": hull, "pred": pred,
            "params": (X, Y, Z0, delta, f, h),
            "c_out": c_out, "c_in": c_in}


def fit_case(data: dict, cam: dict, dims: dict,
             crop: tuple[int, int, int, int], size: int,
             fix_delta: bool = False, free_f: bool = False,
             free_h: bool = False,
             delta_prior_deg: float = 3.0,
             f_bounds: tuple[float, float] = (800.0, 1400.0),
             h_bounds: tuple[float, float] = (6.0, 12.0),
             z0_bounds: tuple[float, float] = (1.0, 2.2),
             y_bounds: tuple[float, float] = (-15.0, -2.0),
             seed: int = 0, maxiter: int = 80, popsize: int = 12,
             init: np.ndarray | None = None) -> tuple[dict, np.ndarray, dict]:
    bounds = [(15.0, 45.0), (float(y_bounds[0]), float(y_bounds[1])),
              (float(z0_bounds[0]), float(z0_bounds[1]))]
    if not fix_delta:
        bounds.append((-delta_prior_deg * D2R, delta_prior_deg * D2R))
    if free_f:
        bounds.append((float(f_bounds[0]), float(f_bounds[1])))
    if free_h:
        bounds.append((float(h_bounds[0]), float(h_bounds[1])))

    def objective(p):
        return evaluate(p, data, cam, dims, crop, size,
                        fix_delta, free_f, free_h)["loss"]

    kwargs = {}
    if init is not None:
        kwargs["x0"] = np.asarray(init, dtype=float)
    result = differential_evolution(
        objective, bounds, seed=seed, maxiter=maxiter, popsize=popsize,
        tol=1e-6, polish=True, workers=1, updating="immediate", **kwargs)

    ev = evaluate(result.x, data, cam, dims, crop, size,
                  fix_delta, free_f, free_h)
    X, Y, Z0, delta, f, h = ev["params"]
    theta, psi = camera_angles(cam, f)
    out = {
        "X_m": round(X, 3),
        "Y_m": round(Y, 3),
        "Z0_m": round(Z0, 3),
        "delta_deg": round(math.degrees(delta), 3),
        # Object X-axis angle relative to the camera optical axis.  With
        # psi=0 this is -delta; it is the angle of the object's road-direction
        # VP, not a world heading.
        "image_yaw_deg": round(math.degrees(psi - delta), 3),
        "f_px": round(f, 2),
        "pitch_deg": round(math.degrees(theta), 3),
        "camera_yaw_deg": round(math.degrees(psi), 3),
        "h_m": round(h, 3),
        "iou": round(ev["iou"], 5),
        "chamfer_px": round(ev["chamfer"], 3),
        "chamfer_crop_pct": round(100.0 * ev["chamfer"] / data["norm"], 3),
        "loss": round(ev["loss"], 6),
        "fix_delta": fix_delta,
        "free_f": free_f,
        "free_h": free_h,
        "delta_prior_deg": delta_prior_deg,
    }
    return out, result.x, ev


def write_box_obj(path: Path, X: float, Y: float, Z0: float, delta: float,
                  dims: dict) -> None:
    """Write the fitted box as a simple OBJ in world coordinates.

    Frame: X forward along the road, Y lateral (image-left positive in this
    model), Z up. This is the template at the fitted pose, not a vehicle CAD.
    """
    L, W, H = dims["L"], dims["W"], dims["H"]
    local = [
        (-L / 2.0, -W / 2.0, Z0), (-L / 2.0, -W / 2.0, Z0 + H),
        (-L / 2.0, W / 2.0, Z0), (-L / 2.0, W / 2.0, Z0 + H),
        (L / 2.0, -W / 2.0, Z0), (L / 2.0, -W / 2.0, Z0 + H),
        (L / 2.0, W / 2.0, Z0), (L / 2.0, W / 2.0, Z0 + H),
    ]
    cd, sd = math.cos(delta), math.sin(delta)
    verts = []
    for x, y, z in local:
        verts.append((X + x * cd - y * sd, Y + x * sd + y * cd, z))
    faces = [
        (1, 5, 7, 3), (2, 4, 8, 6),
        (1, 3, 4, 2), (5, 6, 8, 7),
        (1, 2, 6, 5), (3, 7, 8, 4),
    ]
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as fh:
        fh.write("# fixed template, fitted pose; X forward, Y lateral, Z up\n")
        for v in verts:
            fh.write(f"v {v[0]:.6f} {v[1]:.6f} {v[2]:.6f}\n")
        for face in faces:
            fh.write("f " + " ".join(str(i) for i in face) + "\n")


def draw_overlay(data: dict, ev: dict, cam: dict, dims: dict,
                 crop: tuple[int, int, int, int], size: int,
                 out_path: Path, title: str, vp: tuple[float, float] | None,
                 mask_path: str) -> None:
    image = data["image"].copy()
    x1, y1, x2, y2 = crop
    sxx = (x2 - x1) / size
    syy = (y2 - y1) / size
    hull = ev["hull"]
    if hull is not None:
        full = np.empty_like(hull)
        full[:, 0] = hull[:, 0] * sxx + x1
        full[:, 1] = hull[:, 1] * syy + y1
        cv2.polylines(image, [np.round(full).astype(np.int32)], True,
                      (255, 255, 0), 2, cv2.LINE_AA)
        # Longitudinal centerline at mid-height, and its convergence to VP.
        L, W, H = dims["L"], dims["W"], dims["H"]
        X, Y, Z0, delta, f, h = ev["params"]
        cam_used = dict(cam)
        cam_used["h"] = h
        ends = [
            project_local_point(x, 0.0, Z0 + H / 2.0, X, Y, delta, f,
                                cam_used, crop, size)
            for x in (-L / 2.0, L / 2.0)
        ]
        if all(pt is not None for pt in ends):
            a = np.array([ends[0][0] * sxx + x1, ends[0][1] * syy + y1])
            b = np.array([ends[1][0] * sxx + x1, ends[1][1] * syy + y1])
            cv2.line(image, tuple(np.round(a).astype(int)),
                     tuple(np.round(b).astype(int)), (0, 255, 0), 2,
                     cv2.LINE_AA)
            if vp is not None:
                cv2.line(image, tuple(np.round(b).astype(int)),
                         (int(round(vp[0])), int(round(vp[1]))),
                         (0, 255, 0), 1, cv2.LINE_AA)

    # Observed mask contour, full-frame.
    if mask_path.lower().endswith(".npy"):
        m = np.load(mask_path).astype(np.uint8)
    else:
        m = cv2.imread(mask_path, cv2.IMREAD_GRAYSCALE)
        m = (m > 127).astype(np.uint8)
    cnts, _ = cv2.findContours(m, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    if cnts:
        c = max(cnts, key=cv2.contourArea)
        cv2.polylines(image, [c], True, (255, 0, 255), 2, cv2.LINE_AA)

    if vp is not None:
        u, v = vp
        cv2.circle(image, (int(round(u)), int(round(v))), 6, (0, 255, 255), -1)
        cv2.putText(image, "VP", (int(round(u)) + 8, int(round(v)) - 6),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 255, 255), 1,
                    cv2.LINE_AA)

    lines = [
        title,
        f"IoU {ev['iou']:.4f}  Chamfer {ev['chamfer']:.2f}px",
        f"X {ev['params'][0]:.2f}  Y {ev['params'][1]:.2f}  Z0 {ev['params'][2]:.2f}",
        f"delta {math.degrees(ev['params'][3]):+.2f} deg  f {ev['params'][4]:.1f}"
        f"  h {ev['params'][5]:.2f}",
    ]
    y0 = 22
    cv2.rectangle(image, (0, 0), (560, 12 + 22 * len(lines)), (0, 0, 0), -1)
    y = y0
    for line in lines:
        cv2.putText(image, line, (12, y), cv2.FONT_HERSHEY_SIMPLEX, 0.55,
                    (0, 0, 0), 3, cv2.LINE_AA)
        cv2.putText(image, line, (12, y), cv2.FONT_HERSHEY_SIMPLEX, 0.55,
                    (255, 255, 255), 1, cv2.LINE_AA)
        y += 22
    out_path.parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(out_path), image)


def project_local_point(x: float, y: float, z: float,
                        X: float, Y: float, delta: float, f: float,
                        cam: dict, crop: tuple[int, int, int, int],
                        size: int) -> tuple[float, float] | None:
    """Project a local point (x,y,z) after yaw and translation."""
    cd, sd = math.cos(delta), math.sin(delta)
    Xw = X + x * cd - y * sd
    Yw = Y + x * sd + y * cd
    theta, psi = camera_angles(cam, f)
    ct, st = math.cos(theta), math.sin(theta)
    cp, sp = math.cos(psi), math.sin(psi)
    fw = np.array([ct * cp, ct * sp, -st])
    rw = np.array([sp, -cp, 0.0])
    dw = np.cross(fw, rw)
    d = np.array([Xw, Yw, z - cam["h"]])
    zc = float(d @ fw)
    if zc <= 0.1:
        return None
    u = cam["cx"] + f * float(d @ rw) / zc
    v = cam["cy"] + f * float(d @ dw) / zc
    x1, y1, x2, y2 = crop
    return ((u - x1) * size / (x2 - x1),
            (v - y1) * size / (y2 - y1))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--image", required=True)
    ap.add_argument("--mask", required=True)
    ap.add_argument("--crop", required=True)
    ap.add_argument("--L", type=float, required=True)
    ap.add_argument("--W", type=float, required=True)
    ap.add_argument("--H", type=float, required=True)
    ap.add_argument("--f", type=float, required=True)
    ap.add_argument("--pitch", type=float, default=0.0)
    ap.add_argument("--yaw", type=float, default=0.0)
    ap.add_argument("--h", type=float, required=True)
    ap.add_argument("--cx", type=float, default=640.0)
    ap.add_argument("--cy", type=float, default=360.0)
    ap.add_argument("--vp", default="", help="u,v; overrides pitch/yaw")
    ap.add_argument("--fix-delta", action="store_true")
    ap.add_argument("--free-f", action="store_true")
    ap.add_argument("--free-h", action="store_true")
    ap.add_argument("--delta-prior", type=float, default=3.0)
    ap.add_argument("--h-bounds", default="6,12")
    ap.add_argument("--z0-bounds", default="1.0,2.2")
    ap.add_argument("--y-bounds", default="-15,-2",
                    help="lateral search range; +Y is image-left in this model")
    ap.add_argument("--size", type=int, default=256)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--maxiter", type=int, default=80)
    ap.add_argument("--popsize", type=int, default=12)
    ap.add_argument("--out", required=True)
    ap.add_argument("--title", default="VP-oriented fixed template")
    args = ap.parse_args()

    crop = parse_crop(args.crop)
    dims = {"L": args.L, "W": args.W, "H": args.H}
    data = prepare(args.image, args.mask, crop, args.size)
    vp = None
    if args.vp:
        u, v = [float(x) for x in args.vp.split(",")]
        vp = (u, v)
        cam = make_camera_from_vp(args.f, u, v, args.h, args.cx, args.cy)
    else:
        cam = make_camera(args.f, args.pitch, args.yaw, args.h,
                          args.cx, args.cy)

    y1b, y2b = [float(v) for v in args.y_bounds.split(",")]
    h1b, h2b = [float(v) for v in args.h_bounds.split(",")]
    z1b, z2b = [float(v) for v in args.z0_bounds.split(",")]
    out, _, ev = fit_case(
        data, cam, dims, crop, args.size,
        fix_delta=args.fix_delta, free_f=args.free_f,
        free_h=args.free_h,
        delta_prior_deg=args.delta_prior,
        h_bounds=(h1b, h2b), z0_bounds=(z1b, z2b),
        y_bounds=(y1b, y2b), seed=args.seed,
        maxiter=args.maxiter, popsize=args.popsize)

    out.update({
        "image": args.image,
        "mask": args.mask,
        "crop": list(crop),
        "template_m": dims,
        "vp": list(vp) if vp else None,
        "method": "vp_oriented_fixed_template",
    })
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "fit.json").write_text(json.dumps(out, indent=2),
                                      encoding="utf-8")
    X, Y, Z0, delta, _, _ = ev["params"]
    write_box_obj(out_dir / "template.obj", X, Y, Z0, delta, dims)
    draw_overlay(data, ev, cam, dims, crop, args.size,
                 out_dir / "overlay.png", args.title, vp, args.mask)
    print(json.dumps(out, indent=2))
    print(f"wrote {out_dir / 'fit.json'}")


if __name__ == "__main__":
    main()
