"""Remove side-mirror lobes from a vehicle mask with a width-profile filter.

The mask is processed row by row: left/right extents are smoothed with a
median filter; a row whose extent protrudes more than `thresh` pixels beyond
the smooth profile is clipped back to the profile.  This targets the small
mirror lobes while leaving the gradual body widening intact.
"""

from __future__ import annotations

import numpy as np


def _profiles(mask: np.ndarray):
    h = mask.shape[0]
    left = np.full(h, np.nan)
    right = np.full(h, np.nan)
    for y in range(h):
        xs = np.where(mask[y])[0]
        if len(xs):
            left[y] = xs.min()
            right[y] = xs.max()
    return left, right


def _fill_nan(a: np.ndarray) -> np.ndarray:
    idx = np.where(~np.isnan(a))[0]
    if len(idx) == 0:
        return a
    return np.interp(np.arange(len(a)), idx, a[idx])


def clip_mirror_steps(mask: np.ndarray, thresh: float = 4.0,
                      run: int = 15) -> np.ndarray:
    """Clip sharp one-sided steps in the left/right profile.

    A side mirror appears as a sudden outward jump that persists for a while;
    the body itself widens gradually.  At a jump, extrapolate the pre-jump
    slope for `run` rows and clip anything beyond it.
    """
    mask = mask.astype(bool)
    left, right = _profiles(mask)
    if np.all(np.isnan(left)):
        return mask.copy()
    left = _fill_nan(left)
    right = _fill_nan(right)
    out = mask.copy()
    h = mask.shape[0]

    def clip_side(prof, is_right):
        y = 2
        while y < h:
            d = prof[y] - prof[y - 1]
            jump = d > thresh if is_right else d < -thresh
            if not jump:
                y += 1
                continue
            prev = prof[y - 1]
            # local slope from the five rows before the jump
            lo = max(0, y - 5)
            slope = float(np.median(np.diff(prof[lo:y]))) if y - lo >= 2 else 0.0
            for k in range(run):
                yy = y + k
                if yy >= h:
                    break
                target = prev + slope * (k + 1)
                if is_right:
                    cut = int(np.ceil(target))
                    if 0 <= cut + 1 < out.shape[1]:
                        out[yy, cut + 1:] = False
                else:
                    cut = int(np.floor(target))
                    if 0 < cut < out.shape[1]:
                        out[yy, :cut] = False
            y += run
    clip_side(right, True)
    clip_side(left, False)
    return out


def clean_body_mask(mask: np.ndarray, thresh: float = 3.0,
                    window: int = 7, min_run: int = 2) -> np.ndarray:
    """Return a copy with mirror-like left/right protrusions removed."""
    mask = mask.astype(bool)
    left, right = _profiles(mask)
    if np.all(np.isnan(left)):
        return mask.copy()
    left_f = _fill_nan(left)
    right_f = _fill_nan(right)
    k = max(3, int(window) | 1)
    pad = k // 2
    left_pad = np.pad(left_f, pad, mode="edge")
    right_pad = np.pad(right_f, pad, mode="edge")
    left_s = np.array([np.median(left_pad[i:i + k]) for i in range(len(left_f))])
    right_s = np.array([np.median(right_pad[i:i + k]) for i in range(len(right_f))])

    out = mask.copy()
    # Right protrusion: raw right is to the right of the smoothed profile.
    over = right_f - right_s
    bad = over > thresh
    # Require a short run, so a genuine gradual widening is not clipped.
    run = 0
    for y in range(len(bad)):
        if bad[y]:
            run += 1
        else:
            run = 0
        if run >= min_run and over[y] > thresh:
            cut = int(np.ceil(right_s[y]))
            if cut + 1 < out.shape[1]:
                out[y, cut + 1:] = False

    # Left protrusion: raw left is to the left of the smoothed profile.
    under = left_s - left_f
    bad = under > thresh
    run = 0
    for y in range(len(bad)):
        if bad[y]:
            run += 1
        else:
            run = 0
        if run >= min_run and under[y] > thresh:
            cut = int(np.floor(left_s[y]))
            if cut > 0:
                out[y, :cut] = False
    return out
