"""Automatic pane layout + pane role/orientation from the combined video only.

Step 1  grid split        : boundary edge energy picks the N x M layout (no fixed quadrants).
Step 2  modality          : circular-fisheye (dark corner ratio) vs rectilinear.
Step 3  cabin             : large near-field person + mostly-static interior while the scene moves.
Step 4  orientation       : flow-field fit d = s*(p - e) + r  (expansion s, FoE e, common pan r),
                            interpreted with the signed ego direction from radar (reverse-safe):
                            FoE inside pane -> facing travel direction, FoC inside -> facing away,
                            neither -> side camera, sign of lateral flow gives left/right,
                            horizontal FoE offset gives the mount yaw (angled / corner mounts).
Step 5  per-frame signals : background flow magnitude, expansion and common horizontal pan,
                            used by sync_engine as the video half of the ego-motion fingerprint.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field, asdict

import cv2
import numpy as np

HFOV_DEG = {'rectilinear': 110.0, 'fisheye': 190.0}     # assumed; refined by the matcher's bearing fit


@dataclass
class Pane:
    index: int
    box: tuple                    # x, y, w, h in full-frame pixels
    modality: str = 'rectilinear'
    fisheye_ratio: float = 0.0
    cabin_score: float = 0.0
    role: str = 'EXTERIOR'        # EXTERIOR | NON_EXTERIOR (cabin)
    label: str = 'UNKNOWN'        # FRONT/REAR/LEFT/RIGHT/FL/FR/RL/RR/CABIN/UNKNOWN
    yaw_deg: float | None = None  # camera axis yaw, + = left of travel direction (vehicle frame)
    confidence: float = 0.0
    evidence: dict = field(default_factory=dict)

    def to_dict(self):
        return asdict(self)


# ----------------------------------------------------------------------------- layout
def detect_grid(frames: np.ndarray) -> list[tuple]:
    """Return pane boxes. frames: [N,H,W] gray, any size; boxes in that frame's pixels."""
    H, W = frames.shape[1:3]
    f = frames[:: max(1, len(frames) // 12)].astype(np.float32)
    gx = np.abs(np.diff(f, axis=2)).mean((0, 1))          # [W-1]
    gy = np.abs(np.diff(f, axis=1)).mean((0, 2))          # [H-1]

    def best_split(g, n):
        cands = {1: [], 2: [n // 2], 3: [n // 3, 2 * n // 3]}
        base = np.median(g) + 1e-6
        scores = {}
        for k, cuts in cands.items():
            if not cuts:
                scores[k] = 1.0
                continue
            vals = [g[max(c - 3, 0): c + 3].max() / base for c in cuts]
            scores[k] = min(vals)
        k = max(scores, key=lambda q: (scores[q] > 3.0, q if scores[q] > 3.0 else -q))
        return [0] + cands[k] + [n]

    xs, ys = best_split(gx, W), best_split(gy, H)
    return [(xs[i], ys[j], xs[i + 1] - xs[i], ys[j + 1] - ys[j]) for j in range(len(ys) - 1) for i in range(len(xs) - 1)]


def fisheye_ratio(pane_frames: np.ndarray) -> float:
    """Fraction of the four corner regions (outside the inscribed ellipse) that stay black."""
    med = np.median(pane_frames[:: max(1, len(pane_frames) // 10)], 0)
    h, w = med.shape
    yy, xx = np.mgrid[0:h, 0:w]
    outside = ((xx - w / 2) / (w / 2)) ** 2 + ((yy - h / 2) / (h / 2)) ** 2 > 1.15
    corner = outside & ((xx < w * 0.2) | (xx > w * 0.8))
    return float((med[corner] < 30).mean()) if corner.any() else 0.0


def valid_mask(pane: Pane, shape: tuple) -> np.ndarray:
    """Pixels that can contain scene content (inside the fisheye circle)."""
    h, w = shape
    if pane.modality != 'fisheye':
        return np.ones((h, w), bool)
    yy, xx = np.mgrid[0:h, 0:w]
    # the disc in these panes is ~0.47 W wide and slightly clipped top/bottom
    return ((xx - w / 2) / (w * 0.46)) ** 2 + ((yy - h / 2) / (h * 0.53)) ** 2 < 1


# ----------------------------------------------------------------------------- flow
def flow_signals(pane_frames: np.ndarray, mask: np.ndarray, step: int = 1) -> dict:
    """Sparse LK flow per frame pair, then fit d = s*(p - c) + (a, b) robustly.

    Returns per-pair arrays: mag (median |d|), s (expansion), a, b (translation terms),
    plus foe_x (normalised [-1,1] horizontal FoE estimate where |s| is significant).
    """
    N, h, w = pane_frames.shape
    c = np.array([w / 2, h / 2])
    out = {k: np.full(N, np.nan) for k in ('mag', 's', 'a', 'b', 'npts')}
    lk = dict(winSize=(21, 21), maxLevel=3, criteria=(cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, 20, 0.03))
    m8 = mask.astype(np.uint8) * 255
    for i in range(0, N - step):
        a0, a1 = pane_frames[i], pane_frames[i + step]
        p0 = cv2.goodFeaturesToTrack(a0, 300, 0.01, 8, mask=m8)
        if p0 is None or len(p0) < 15:
            continue
        p1, st, _ = cv2.calcOpticalFlowPyrLK(a0, a1, p0, None, **lk)
        pb, _, _ = cv2.calcOpticalFlowPyrLK(a1, a0, p1, None, **lk)
        fb = np.linalg.norm((pb - p0).reshape(-1, 2), axis=1)
        ok = (st.ravel() == 1) & (fb < 1.0)
        if ok.sum() < 15:
            continue
        p = p0.reshape(-1, 2)[ok] - c
        d = (p1 - p0).reshape(-1, 2)[ok] / step
        # least squares for d_x = s*x + a, d_y = s*y + b, two IRLS passes
        A = np.zeros((2 * len(p), 3))
        A[0::2, 0], A[0::2, 1] = p[:, 0], 1
        A[1::2, 0], A[1::2, 2] = p[:, 1], 1
        y = d.reshape(-1)
        wts = np.ones_like(y)
        for _ in range(3):
            sol, *_ = np.linalg.lstsq(A * wts[:, None], y * wts, rcond=None)
            res = np.abs(A @ sol - y)
            sc = np.median(res) * 1.5 + 1e-3
            wts = 1.0 / np.maximum(1.0, res / sc)
        out['s'][i], out['a'][i], out['b'][i] = sol
        out['mag'][i] = float(np.median(np.linalg.norm(d, axis=1)))
        out['npts'][i] = ok.sum()
    return out


def static_body_mask(pane_frames: np.ndarray, valid: np.ndarray, moving: bool) -> np.ndarray | None:
    """Ego hood/roof/pillars: pixels whose intensity barely changes while the scene moves."""
    if not moving:
        return None
    sub = pane_frames[:: max(1, len(pane_frames) // 40)].astype(np.float32)
    std = sub.std(0)
    std = cv2.GaussianBlur(std, (0, 0), 3)
    thr = max(4.0, np.percentile(std[valid], 25))
    m = (std < thr) & valid
    m = cv2.morphologyEx(m.astype(np.uint8), cv2.MORPH_OPEN, np.ones((9, 9), np.uint8))
    n, lab, st, _ = cv2.connectedComponentsWithStats(m)
    keep = np.zeros_like(m, bool)
    for k in range(1, n):     # keep only large blobs touching the bottom or side edges (body parts)
        x, y, ww, hh, area = st[k]
        if area > 0.01 * m.size and (y + hh >= m.shape[0] - 3 or x <= 2 or x + ww >= m.shape[1] - 2):
            keep |= lab == k
    return keep


# ----------------------------------------------------------------------------- orientation
def classify_orientation(sig: dict, pane: Pane, w: int, ego_sign: float) -> None:
    """Interpret the flow fit. ego_sign = +1 forward, -1 reverse, 0 unknown/stationary."""
    s, a, mag = sig['s'], sig['a'], sig['mag']
    good = np.isfinite(s) & (mag > 0.6)
    pane.evidence['moving_pairs'] = int(good.sum())
    if good.sum() < 8 or ego_sign == 0:
        pane.evidence['orientation'] = 'abstain: not enough ego motion'
        return
    s_g, a_g, m_g = s[good], a[good], mag[good]
    s_med = float(np.median(s_g))
    div_strength = abs(s_med) * w / 2 / float(np.median(m_g))     # expansion vs total flow
    lat = float(np.median(a_g)) / float(np.median(m_g))             # signed lateral flow fraction
    hfov = math.radians(HFOV_DEG[pane.modality])
    f_px = (w / 2) / (math.tan(hfov / 2) if pane.modality == 'rectilinear' else hfov / 2)
    s_dir = s_med * ego_sign                                        # >0 expansion relative to travel
    pane.evidence.update({'expansion_med': s_med, 'div_strength': div_strength, 'lateral_frac': lat})
    if div_strength > 0.35:
        # FoE/FoC horizontal position: e_x = -a/s (relative to centre), robust median over strong pairs
        strong = np.abs(s_g) > np.percentile(np.abs(s_g), 50)
        ex = float(np.median(-a_g[strong] / s_g[strong]))
        ex = float(np.clip(ex, -1.5 * w, 1.5 * w))
        ang = math.degrees(math.atan(ex / f_px) if pane.modality == 'rectilinear' else ex / f_px)
        yaw = ang if s_dir > 0 else 180.0 + ang
        pane.evidence['foe_x_norm'] = ex / (w / 2)
        conf = min(1.0, div_strength) * min(1.0, good.sum() / 30)
    else:
        # side camera: travel-induced flow points backwards (towards rear of vehicle)
        yaw = 90.0 if lat * ego_sign < 0 else -90.0
        conf = min(1.0, abs(lat)) * min(1.0, good.sum() / 30)
    yaw = (yaw + 180) % 360 - 180
    pane.yaw_deg, pane.confidence = yaw, round(conf, 3)
    pane.label = yaw_label(yaw)


def yaw_label(yaw: float) -> str:
    sectors = [(0, 'FRONT'), (45, 'FL'), (90, 'LEFT'), (135, 'RL'), (180, 'REAR'), (-135, 'RR'), (-90, 'RIGHT'), (-45, 'FR')]
    return min(sectors, key=lambda q: abs((yaw - q[0] + 180) % 360 - 180))[1]


def cabin_score(person_area_frac: list[float], static_frac: float | None) -> float:
    """Cabin evidence: a person box filling >6 % of the pane in most sampled frames,
    plus (when moving) a large static interior. Returns 0..1."""
    big = float(np.mean([a > 0.06 for a in person_area_frac])) if person_area_frac else 0.0
    st = 0.0 if static_frac is None else float(np.clip((static_frac - 0.25) / 0.35, 0, 1))
    return float(np.clip(0.75 * big + 0.25 * st + (0.15 if big > 0.5 and st > 0.5 else 0), 0, 1))


def ground_band_speed(pane_frames: np.ndarray, valid: np.ndarray, body: np.ndarray | None,
                      band=(0.55, 0.85)) -> np.ndarray:
    """Speed proxy: dense flow magnitude in a horizontal band just above the ego body / image bottom.
    At a fixed image row the ground is at a fixed distance, so flow there scales with ego speed.
    Duplicate frames (zero flow) are bridged with a running max over 3 frames."""
    N, h, w = pane_frames.shape
    m = valid.copy()
    if body is not None:
        m &= ~cv2.dilate(body.astype(np.uint8), np.ones((15, 15), np.uint8)).astype(bool)
    rows = np.zeros((h, w), bool)
    rows[int(band[0] * h):int(band[1] * h)] = True
    m &= rows
    if m.sum() < 200:
        m = valid & rows
    out = np.full(N, np.nan)
    for i in range(N - 1):
        fl = cv2.calcOpticalFlowFarneback(pane_frames[i], pane_frames[i + 1], None, 0.5, 3, 15, 3, 5, 1.2, 0)
        mag = np.hypot(fl[..., 0], fl[..., 1])[m]
        out[i] = float(np.median(mag))
    out[-1] = out[-2] if N > 1 else 0
    k = 3
    pad = np.pad(np.nan_to_num(out), (k // 2, k // 2), mode='edge')
    return np.array([pad[i:i + k].max() for i in range(N)])
