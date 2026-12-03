"""Radar ingestion behind one interface.

EagleRadarSource  - local: parses the Eagle bird's-eye-view overlay MP4 (pixels -> metres).
HdfRadarSource    - HPCC: reads Tracker_Output/AllObjects + VSE/VehicleInfo from the HDF report.

Both return the same `RadarClip`: per-scan detections/tracks in the vehicle frame
(x forward, y left, metres) plus per-scan ego motion (speed, yaw-rate, units per scan
or per second when a clock exists). Everything downstream only sees RadarClip.
"""

from __future__ import annotations

import re
import subprocess
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

import cv2
import numpy as np
from scipy.spatial import cKDTree

from .common import read_frames

GRID_M = 10.0          # Eagle grid pitch, verified at spans 192/145/93/61 m (66/88/137/209 px)


@dataclass
class RadarClip:
    source: str
    sensor: str
    scan: np.ndarray                                  # [S] scan index (Eagle frame counter / HDF scan_index)
    time_s: np.ndarray | None                         # [S] seconds if a real clock exists, else None
    dets: list = field(default_factory=list)          # S x [N,2] (x_fwd, y_left) m
    tracks: list = field(default_factory=list)        # S x [M,k] (x, y[, vx, vy, id])
    reference: list = field(default_factory=list)     # S x (x, y) or None  (Eagle green target box)
    ego_v: np.ndarray | None = None                   # [S] signed forward motion (m/scan or m/s)
    ego_w: np.ndarray | None = None                   # [S] yaw motion (rad/scan or rad/s), +left
    ego_quality: np.ndarray | None = None             # [S] 0..1 registration quality
    reverse: np.ndarray | None = None                 # [S] bool if known
    units: str = 'per_scan'
    meta: dict = field(default_factory=dict)


class RadarSource:
    def load(self) -> RadarClip:  # pragma: no cover - interface
        raise NotImplementedError


# --------------------------------------------------------------------------- Eagle
_HDR = re.compile(r'fr[a-z]*\s*(\d{3,6}).*?span\s*=?\s*(\d{1,4})\s*m', re.I)


def _ocr_headers(frames: np.ndarray) -> list[tuple[int | None, float | None]]:
    """OCR all burned-in headers in ONE tesseract call (stacked strip image)."""
    crops = [cv2.resize(f[0:34, 0:420], (840, 68), interpolation=cv2.INTER_CUBIC) for f in frames]
    pad = np.zeros((30, 840, 3), np.uint8)
    strip = np.concatenate([np.concatenate([c, pad]) for c in crops])
    gray = 255 - cv2.cvtColor(strip, cv2.COLOR_RGB2GRAY)
    with tempfile.TemporaryDirectory() as td:
        p = Path(td) / 'h.png'
        cv2.imwrite(str(p), gray)
        txt = subprocess.run(['tesseract', str(p), '-', '--psm', '6'], capture_output=True, text=True).stdout
    rows = [ln for ln in txt.splitlines() if ln.strip()]
    parsed = [(int(m[1]), float(m[2])) if (m := _HDR.search(r)) else (None, None) for r in rows]
    if len(parsed) != len(frames):           # misaligned strip -> fall back to per-frame OCR
        parsed = []
        for c in crops:
            with tempfile.TemporaryDirectory() as td:
                p = Path(td) / 'h.png'
                cv2.imwrite(str(p), 255 - cv2.cvtColor(c, cv2.COLOR_RGB2GRAY))
                t = subprocess.run(['tesseract', str(p), '-', '--psm', '7'], capture_output=True, text=True).stdout
            m = _HDR.search(t)
            parsed.append((int(m[1]), float(m[2])) if m else (None, None))
    return parsed


def _grid_pitch_px(frame: np.ndarray) -> float | None:
    """Pitch of the faint grey grid lines (pixels); independent scale check."""
    g = frame[40:].astype(np.int16)
    grey = (np.abs(g[..., 0] - g[..., 1]) < 8) & (np.abs(g[..., 1] - g[..., 2]) < 8) & (g[..., 0] > 25) & (g[..., 0] < 90)
    col = grey.mean(0)
    if col.max() < 0.3:
        return None
    lines = np.nonzero(col > 0.5 * col.max())[0]
    if len(lines) < 3:
        return None
    # collapse adjacent pixels into line centres
    groups = np.split(lines, np.nonzero(np.diff(lines) > 2)[0] + 1)
    centres = np.array([grp.mean() for grp in groups])
    if len(centres) < 3:
        return None
    d = np.diff(centres)
    pitch = float(np.median(d))
    return pitch if pitch > 4 and np.mean(np.abs(d - pitch) < 2) > 0.7 else None


def _blobs(mask: np.ndarray, min_area: int = 2) -> np.ndarray:
    n, _, stats, cents = cv2.connectedComponentsWithStats(mask.astype(np.uint8), connectivity=8)
    keep = stats[1:, cv2.CC_STAT_AREA] >= min_area
    return cents[1:][keep]


class EagleRadarSource(RadarSource):
    def __init__(self, mp4: Path, sensor: str):
        self.mp4, self.sensor = Path(mp4), sensor

    def load(self) -> RadarClip:
        frames = read_frames(self.mp4)                       # [S,1280,1280,3]
        S, H, W = frames.shape[:3]
        hdr = _ocr_headers(frames)
        scan = np.array([h[0] if h[0] is not None else -1 for h in hdr], float)
        span = np.array([h[1] if h[1] is not None else np.nan for h in hdr], float)
        # repair OCR gaps: frame counter must be +1 per frame
        idx = np.arange(S)
        good = scan >= 0
        offset = np.median(scan[good] - idx[good]) if good.any() else 0
        ocr_frame_ok = float(np.mean(scan[good] == idx[good] + offset)) if good.any() else 0.0
        scan = idx + offset
        mpp = np.full(S, np.nan)
        pitch_ok = 0
        for i in range(S):
            p = _grid_pitch_px(frames[i])
            from_span = span[i] / W if np.isfinite(span[i]) else np.nan
            if p:
                from_grid = GRID_M / p
                if not np.isfinite(from_span) or abs(from_grid / from_span - 1) < 0.08:
                    mpp[i] = from_grid
                    pitch_ok += 1
                    continue
            mpp[i] = from_span
        if np.isnan(mpp).all():
            raise ValueError('no Eagle scale could be read')
        mpp = np.interp(idx, idx[np.isfinite(mpp)], mpp[np.isfinite(mpp)])

        dets, tracks, refs, ego_px = [], [], [], []
        for i in range(S):
            f = frames[i].astype(np.int16)
            f[:40] = 0                                          # header text
            r, g, b = f[..., 0], f[..., 1], f[..., 2]
            white = (r > 200) & (g > 200) & (b > 200)
            n, lab, st, ce = cv2.connectedComponentsWithStats(white.astype(np.uint8))
            if n > 1:
                k = 1 + int(np.argmax(st[1:, cv2.CC_STAT_AREA]))
                ex, ey = st[k, cv2.CC_STAT_LEFT] + st[k, cv2.CC_STAT_WIDTH] / 2, st[k, cv2.CC_STAT_TOP] + st[k, cv2.CC_STAT_HEIGHT] / 2
            else:
                ex, ey = ego_px[-1] if ego_px else (W * 0.55, H * 0.6)
            ego_px.append((ex, ey))
            mag = (r > 150) & (b > 150) & (g < 110)
            ora = (r > 200) & (g > 90) & (g < 200) & (b < 90)
            grn = (g > 150) & (r < 120) & (b < 120)
            m = mpp[i]
            to_m = lambda c: np.stack([(ey - c[:, 1]) * m, (ex - c[:, 0]) * m], 1) if len(c) else np.zeros((0, 2))
            dets.append(to_m(_blobs(mag, 1)))
            tracks.append(to_m(_blobs(ora, 2)))
            gc = _blobs(grn, 6)
            refs.append(to_m(gc[:1])[0] if len(gc) else None)

        clip = RadarClip('eagle', self.sensor, scan.astype(int), None, dets, tracks, refs,
                         meta={'ocr_frame_counter_agreement': ocr_frame_ok,
                               'scale_from_grid_fraction': pitch_ok / S,
                               'span_m_first_last': [float(span[0]), float(span[-1])],
                               'ego_px_median': np.median(np.array(ego_px), 0).tolist(),
                               'frames': S, 'mp4': str(self.mp4)})
        _register_ego(clip)
        _link_tracks(clip)
        return clip


def _kabsch(a: np.ndarray, b: np.ndarray):
    ca, cb = a.mean(0), b.mean(0)
    u, _, vt = np.linalg.svd((a - ca).T @ (b - cb))
    d = np.sign(np.linalg.det(vt.T @ u.T))
    R = vt.T @ np.diag([1, d]) @ u.T
    return R, cb - R @ ca


def _icp(src: np.ndarray, dst: np.ndarray, iters: int = 25, trim: float = 0.6, max_r: float = 60.0):
    """Trimmed point-to-point ICP mapping src->dst. Returns R, t, inlier rmse, n_used."""
    src = src[np.hypot(*src.T) < max_r]
    dst = dst[np.hypot(*dst.T) < max_r]
    if len(src) < 12 or len(dst) < 12:
        return np.eye(2), np.zeros(2), np.inf, 0
    tree = cKDTree(dst)
    R, t = np.eye(2), np.zeros(2)
    for _ in range(iters):
        moved = src @ R.T + t
        d, j = tree.query(moved)
        keep = d <= np.quantile(d, trim)
        R2, t2 = _kabsch(src[keep], dst[j[keep]])
        if np.allclose(R2, R, atol=1e-6) and np.allclose(t2, t, atol=1e-4):
            R, t = R2, t2
            break
        R, t = R2, t2
    d, _ = tree.query(src @ R.T + t)
    keep = d <= np.quantile(d, trim)
    return R, t, float(np.sqrt(np.mean(d[keep] ** 2))), int(keep.sum())


def _register_ego(clip: RadarClip, step: int = 3) -> None:
    """Ego motion from static radar returns: p_{t+k} = R p_t + t  =>  ego moved d = -R^T t."""
    S = len(clip.dets)
    v, w, q = np.full(S, np.nan), np.full(S, np.nan), np.zeros(S)
    for i in range(S - step):
        R, t, rmse, n = _icp(clip.dets[i], clip.dets[i + step])
        if n == 0 or not np.isfinite(rmse):
            continue
        d = -R.T @ t
        v[i + step // 2] = d[0] / step
        w[i + step // 2] = -np.arctan2(R[1, 0], R[0, 0]) / step
        q[i + step // 2] = float(np.clip(1.0 - rmse / 1.5, 0, 1))
    good = np.isfinite(v)
    if good.sum() >= 2:
        v = np.interp(np.arange(S), np.nonzero(good)[0], v[good])
        w = np.interp(np.arange(S), np.nonzero(good)[0], w[good])
    clip.ego_v, clip.ego_w, clip.ego_quality = v, w, q
    clip.reverse = None if not good.any() else (np.median(v[good]) < -0.05) & np.ones(S, bool)


def _link_tracks(clip: RadarClip, gate_m: float = 3.0) -> None:
    """Give Eagle track blobs persistent ids by nearest-neighbour linking (ego-motion compensated)."""
    next_id, prev = 0, None
    out = []
    for i, tr in enumerate(clip.tracks):
        ids = np.full(len(tr), -1)
        if prev is not None and len(tr) and len(prev[0]):
            pts, pid = prev
            dx = clip.ego_v[i] if clip.ego_v is not None and np.isfinite(clip.ego_v[i]) else 0.0
            pred = pts - np.array([dx, 0.0])
            d, j = cKDTree(pred).query(tr, distance_upper_bound=gate_m)
            used = set()
            for a in np.argsort(d):
                if np.isfinite(d[a]) and j[a] not in used:
                    ids[a] = pid[j[a]]
                    used.add(j[a])
        for a in np.nonzero(ids < 0)[0]:
            ids[a] = next_id
            next_id += 1
        out.append(np.column_stack([tr, ids]) if len(tr) else np.zeros((0, 3)))
        prev = (tr, ids)
    clip.tracks = out


# --------------------------------------------------------------------------- HDF (HPCC)
class HdfRadarSource(RadarSource):
    """Reads the RESIM HDF report. Field names verified against report.json's schema listing."""

    AO = '03_TrackerInfo/Tracker_Output/AllObjects/'
    VSE = '03_TrackerInfo/Tracker_Input/VSE/'
    VI = '02_Input_DC_Data/VehicleInfo/'

    def __init__(self, h5: Path, sensor: str):
        self.h5, self.sensor = Path(h5), sensor

    def load(self) -> RadarClip:
        import h5py
        with h5py.File(self.h5, 'r') as f:
            get = lambda p: f[p][()] if p in f else None
            scan = get('01_Scan_Index/scan_index').astype(int)
            S = len(scan)
            x, y = get(self.AO + 'vcs_xposn'), get(self.AO + 'vcs_yposn')
            vx, vy = get(self.AO + 'vcs_xvel'), get(self.AO + 'vcs_yvel')
            st, uid = get(self.AO + 'status'), get(self.AO + 'unique_id')
            ex = get(self.AO + 'existence_probability')
            tracks = []
            for i in range(S):
                ok = (st[i] > 0) & np.isfinite(x[i]) & np.isfinite(y[i]) & ((np.abs(x[i]) + np.abs(y[i])) > 0)
                if ex is not None:
                    ok &= ex[i] > 0.5
                tracks.append(np.column_stack([x[i][ok], y[i][ok], vx[i][ok], vy[i][ok], uid[i][ok]]))
            v = next((get(self.VSE + k) for k in ('signed_filt_veh_speed_over_ground', 'vcs_long_velocity', 'raw_speed_mps') if get(self.VSE + k) is not None), None)
            w = next((get(self.VSE + k) for k in ('comp_yaw_rate_filtered', 'raw_yaw_rate_rps') if get(self.VSE + k) is not None), None)
            rev = get(self.VI + 'f_reverse_gear')
            # absolute clock: ego_Sec + ego_FractionalSec (first of the 10 sub-samples)
            t = None
            sec, frac = get(self.VI + 'ego_Sec'), get(self.VI + 'ego_FractionalSec')
            if sec is not None and frac is not None and np.unique(sec[:, 0]).size > 1:
                scale = 1e9 if frac.max() < 1e9 else 2.0 ** 32
                t = sec[:, 0].astype(float) + frac[:, 0] / scale
            if t is None:
                ts = get(self.VSE + 'timestamp_us')
                if ts is not None and np.unique(ts).size > S // 2:
                    t = ts.astype(float) * 1e-6
        clip = RadarClip('hdf', self.sensor, scan, t, [tr[:, :2] for tr in tracks], tracks,
                         [None] * S, ego_v=None if v is None else v.astype(float),
                         ego_w=None if w is None else w.astype(float),
                         ego_quality=np.ones(S), reverse=None if rev is None else rev.astype(bool),
                         units='per_second', meta={'h5': str(self.h5), 'has_clock': t is not None})
        return clip
