"""Cached pipeline stages shared by validate.py and the benchmarks."""

from __future__ import annotations

import pickle
from pathlib import Path

import cv2
import numpy as np

from . import pane_classifier as pc
from .common import OUT, Capture, probe, read_frames
from .radar_source import EagleRadarSource, HdfRadarSource

CACHE = OUT / 'cache'
ANALYSIS_W, ANALYSIS_H = 960, 540          # flow / layout analysis resolution (half of 1920x1080)


def _cached(name: str, fn, refresh: bool = False):
    p = CACHE / f'{name}.pkl'
    if p.is_file() and not refresh:
        return pickle.loads(p.read_bytes())
    obj = fn()
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(pickle.dumps(obj))
    return obj


def radar_clips(cap: Capture, prefer_hdf: bool = True, refresh: bool = False) -> list:
    """HDF when present (HPCC), otherwise Eagle overlay. Same RadarClip either way."""
    clips = []
    for sensor in ('SRR', 'MRR'):
        h5 = cap.hdf.get((sensor, 'dgps_enabled', 'output')) or cap.hdf.get((sensor, 'dgps_disabled', 'output'))
        if prefer_hdf and h5:
            clips.append(_cached(f'{cap.id}_{sensor}_hdf', lambda: HdfRadarSource(h5, sensor).load(), refresh))
        elif sensor in cap.eagle:
            clips.append(_cached(f'{cap.id}_{sensor}_eagle', lambda: EagleRadarSource(cap.eagle[sensor], sensor).load(), refresh))
    return clips


def video_analysis(cap: Capture, refresh: bool = False) -> dict:
    """Layout, modality, body masks and per-pane flow signals at analysis resolution."""
    def run():
        info = probe(cap.combined)
        g = read_frames(cap.combined, size=(ANALYSIS_W, ANALYSIS_H), gray=True)
        boxes = pc.detect_grid(g)
        panes, sigs, masks, static_frac = [], {}, {}, {}
        for i, b in enumerate(boxes):
            x, y, w, h = b
            pf = np.ascontiguousarray(g[:, y:y + h, x:x + w])
            p = pc.Pane(i, b)
            p.fisheye_ratio = pc.fisheye_ratio(pf)
            p.modality = 'fisheye' if p.fisheye_ratio > 0.35 else 'rectilinear'
            vm = pc.valid_mask(p, (h, w))
            s0 = pc.flow_signals(pf, vm)
            moving = np.nanmedian(s0['mag']) > 0.6
            body = pc.static_body_mask(pf, vm, moving)
            static_frac[i] = float((pf[::4].astype(np.float32).std(0)[vm] < 4).mean())
            if body is not None and body.mean() > 0.01:
                masks[i] = body
                sigs[i] = pc.flow_signals(pf, vm & ~body)
            else:
                sigs[i] = s0
            panes.append(p)
        return {'info': info, 'panes': panes, 'sigs': sigs, 'body_masks': masks, 'static_frac': static_frac,
                'n_frames': len(g), 'analysis_size': (ANALYSIS_W, ANALYSIS_H)}
    return _cached(f'{cap.id}_video', run, refresh)


def ground_speed(cap: Capture, refresh: bool = False) -> dict:
    """Per-pane ground-band speed proxy (separate cache so layout cache is reused)."""
    va = video_analysis(cap)

    def run():
        g = read_frames(cap.combined, size=(ANALYSIS_W, ANALYSIS_H), gray=True)
        out = {}
        for p in va['panes']:
            x, y, w, h = p.box
            pf = np.ascontiguousarray(g[:, y:y + h, x:x + w])
            out[p.index] = pc.ground_band_speed(pf, pc.valid_mask(p, (h, w)), va['body_masks'].get(p.index))
        return out
    return _cached(f'{cap.id}_gspeed', run, refresh)


def session_body_masks(session: str, caps: list, refresh: bool = False) -> dict:
    """Ego hood/roof/pillar mask per pane, pooled over the MOVING frames of every capture in the
    session (cameras are rigidly mounted, so static clips reuse it)."""
    def run():
        stack = {}
        for c in caps:
            if c.session != session:
                continue
            gs = ground_speed(c)
            va = video_analysis(c)
            ext_speed = np.nanmax(np.vstack([gs[i] for i in gs]), 0)
            moving = np.nonzero(ext_speed > 0.8)[0]
            if len(moving) < 15:
                continue
            g = read_frames(c.combined, size=(ANALYSIS_W, ANALYSIS_H), gray=True)
            for p in va['panes']:
                x, y, w, h = p.box
                stack.setdefault(p.index, []).append(g[moving[::2], y:y + h, x:x + w].astype(np.float32))
        masks = {}
        for pi, chunks in stack.items():
            arr = np.concatenate(chunks)
            if len(arr) < 20:
                continue
            p = next(q for q in video_analysis(next(c for c in caps if c.session == session))['panes'] if q.index == pi)
            vm = pc.valid_mask(p, arr.shape[1:])
            std = cv2.GaussianBlur(arr.std(0), (0, 0), 2)
            thr = max(6.0, float(np.percentile(std[vm], 20)))
            m = ((std < thr) & vm).astype(np.uint8)
            m = cv2.morphologyEx(m, cv2.MORPH_OPEN, np.ones((7, 7), np.uint8))
            m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, np.ones((15, 15), np.uint8))
            n, lab, st, _ = cv2.connectedComponentsWithStats(m)
            keep = np.zeros(m.shape, bool)
            H, W = m.shape
            for k in range(1, n):
                xx, yy, ww, hh, area = st[k]
                cy = float(np.nonzero(lab == k)[0].mean())
                if area > 0.02 * m.size and yy + hh >= H * 0.85 and cy > 0.6 * H and yy > 0.35 * H:
                    keep |= lab == k
            masks[pi] = keep
        return masks
    return _cached(f'session_{session}_body', run, refresh)
