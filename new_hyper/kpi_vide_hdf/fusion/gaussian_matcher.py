"""Calibration-free probabilistic radar-track <-> video-track association.

Each radar object j gives a bearing curve theta_j(t) (vehicle frame, + = left) on the video clock
t = alpha*scan + beta (sync_engine). Each video track i in exterior pane P gives a pixel curve u_i(t),
mapped to bearing with a per-pane model  theta = psi_P + g(k_P * u)  (rectilinear: -atan(u tan(hfov/2)),
fisheye equidistant: -u hfov/2). psi_P comes from the pane classifier, k_P starts at 1.

Cost  = mean_t  e_t^2 / (sigma_map^2 + sigma_u^2 + (dtheta/dt * sigma_t)^2)      (Gaussian / Mahalanobis)
Gate  = chi2_1(0.99) on the mean, >= MIN_COMMON common samples; 1-to-1 Hungarian per pane.
Self-calibration: robust LS refit of (psi_P, k_P) on accepted pairs, re-associate (2 rounds).
Moving-target sync: if the ego-motion sync abstained, grid-search beta by total association evidence.
"""

from __future__ import annotations

import math

import numpy as np
from scipy.optimize import least_squares, linear_sum_assignment

SIGMA_MAP_DEG = 8.0          # residual of the calibration-free bearing map
SIGMA_U_DEG = 2.0            # box-centre jitter
GATE = 6.63                  # chi2(1 dof, 0.99)
MIN_COMMON = 5
SIGMA_LOGSCALE = 0.45        # box height x range consistency (log space, ~x1.6)
SCALE_W = 1.0
PANE_PRIOR: dict = {}        # pane index -> {'psi','k','c'} learned from unambiguous DEV matches (pane_calibration.json)
VEHICLE = {'car', 'truck', 'bus', 'motorcycle', 'bicycle', 'person'}
SENSOR_FOV = {'SRR': (-180.0, 180.0), 'MRR': (-60.0, 60.0)}
VIS_RANGE = {'rectilinear': 70.0, 'fisheye': 35.0}


def wrap(d):
    return (np.asarray(d) + 180.0) % 360.0 - 180.0


def pixel_to_bearing(u, pane, psi, k=1.0, hfov=None):
    from .pane_classifier import HFOV_DEG
    h = math.radians(hfov or HFOV_DEG[pane.modality])
    u = np.clip(np.asarray(u) * k, -1.2, 1.2)
    g = -np.degrees(np.arctan(u * math.tan(h / 2))) if pane.modality == 'rectilinear' else -u * math.degrees(h / 2)
    return wrap(psi + g)


# ----------------------------------------------------------------------------- radar objects
def _ego_poses(clip):
    """Integrate per-scan ego motion (forward v, yaw w) into 2D poses (x, y, psi) in the scan-0 frame."""
    S = len(clip.tracks)
    v = np.nan_to_num(clip.ego_v) if clip.ego_v is not None else np.zeros(S)
    w = np.nan_to_num(clip.ego_w) if clip.ego_w is not None else np.zeros(S)
    pose = np.zeros((S, 3))
    for k in range(1, S):
        x, y, psi = pose[k - 1]
        pose[k] = (x + v[k] * math.cos(psi), y + v[k] * math.sin(psi), psi + w[k])
    return pose


def radar_objects(clip, alpha: float, min_len: int = 10, min_speed_mps: float = 1.5) -> list[dict]:
    """Moving radar tracks + the Eagle reference target, as bearing curves.

    Eagle: track positions are moved to the world frame with the integrated ego pose, a linear
    motion fit gives each track's world velocity, and the static majority's median velocity
    (= residual ego-motion bias) is subtracted. Moving = outlier from the static cluster.
    HDF: tracker over-ground velocity is used directly.
    """
    S = len(clip.tracks)
    by_id: dict[int, list] = {}
    for s, tr in enumerate(clip.tracks):
        for row in tr:
            by_id.setdefault(int(row[-1]), []).append((s, *row[:-1]))
    cands = []
    if clip.units == 'per_scan':
        pose = _ego_poses(clip)
        for tid, rows in by_id.items():
            if len(rows) < min_len:
                continue
            a = np.array(rows)
            s, x, y = a[:, 0].astype(int), a[:, 1], a[:, 2]
            c, sn = np.cos(pose[s, 2]), np.sin(pose[s, 2])
            xw, yw = pose[s, 0] + c * x - sn * y, pose[s, 1] + sn * x + c * y
            A = np.column_stack([s - s.mean(), np.ones(len(s))])
            cx, *_ = np.linalg.lstsq(A, xw, rcond=None)
            cy, *_ = np.linalg.lstsq(A, yw, rcond=None)
            rms = float(np.sqrt(np.mean((xw - A @ cx) ** 2 + (yw - A @ cy) ** 2)))
            if rms > 1.5:
                continue
            cands.append((tid, s, x, y, cx[0] / alpha, cy[0] / alpha))
        if cands:
            V = np.array([[c[4], c[5]] for c in cands])
            bias = np.median(V, 0)
            sig = 1.4826 * np.median(np.linalg.norm(V - bias, axis=1)) + 1e-6
            thr = max(min_speed_mps, 3 * sig)
            moving = [(c, float(np.linalg.norm(np.array(c[4:6]) - bias))) for c in cands]
            moving = [(c, sp) for c, sp in moving if thr < sp < 60]
        else:
            moving, bias, thr = [], np.zeros(2), min_speed_mps
        clip.meta['static_cluster'] = {'bias_mps': np.round(bias, 2).tolist(), 'moving_threshold_mps': round(float(thr), 2),
                                       'linked_tracks': len(cands)}
    else:
        moving = []
        for tid, rows in by_id.items():
            if len(rows) < min_len:
                continue
            a = np.array(rows)
            sp = float(np.median(np.hypot(a[:, 3], a[:, 4]))) if a.shape[1] >= 5 else 0.0
            if min_speed_mps < sp < 60:
                moving.append(((tid, a[:, 0].astype(int), a[:, 1], a[:, 2]), sp))
    objs = [{'id': f'{clip.sensor}:{c[0]}', 'scan': c[1], 'x': c[2], 'y': c[3], 'speed_mps': sp, 'ref': False}
            for c, sp in moving]
    ref = [(s, r[0], r[1]) for s, r in enumerate(clip.reference) if r is not None]
    if len(ref) >= min_len:
        a = np.array(ref)
        objs.append({'id': f'{clip.sensor}:REF', 'scan': a[:, 0].astype(int), 'x': a[:, 1], 'y': a[:, 2],
                     'speed_mps': None, 'ref': True})
    refo = next((o for o in objs if o['ref']), None)
    if refo is not None:                         # radar tracks of the reference car are the same object
        keep = []
        for o in objs:
            if o['ref']:
                keep.append(o)
                continue
            common, ia, ib = np.intersect1d(o['scan'], refo['scan'], return_indices=True)
            if len(common) >= 5:
                d = np.hypot(o['x'][ia] - refo['x'][ib], o['y'][ia] - refo['y'][ib])
                if np.mean(d < 4.0) > 0.5:
                    refo.setdefault('merged', []).append(o['id'])
                    continue
            keep.append(o)
        objs = keep
    for o in objs:
        o['bearing'] = np.degrees(np.arctan2(o['y'], o['x']))
        o['range'] = np.hypot(o['x'], o['y'])
    return objs


# ----------------------------------------------------------------------------- video tracks
def video_tracks(det: dict, panes: list, min_hits: int = 5) -> list[dict]:
    """Collect confirmed tracks per exterior pane: times, normalised u, box height fraction."""
    tracks: dict[tuple, dict] = {}
    pane_by = {p.index: p for p in panes}
    for fr in det['frames']:
        for pi, entry in fr.get('panes', {}).items():
            p = pane_by[int(pi)]
            w, h = p.box[2] * det['scale'], p.box[3] * det['scale']
            for tr in entry.get('tracks', []):
                if tr['cls'] not in VEHICLE:
                    continue
                key = (int(pi), tr['id'])
                x1, y1, x2, y2 = tr['box']
                d = tracks.setdefault(key, {'pane': int(pi), 'id': f'P{pi}:{tr["id"]}', 't': [], 'u': [], 'hf': [], 'cls': []})
                d['t'].append(fr['t']); d['u'].append(((x1 + x2) / 2 - w / 2) / (w / 2)); d['hf'].append((y2 - y1) / h)
                d['cls'].append(tr['cls'])
    out = []
    for d in tracks.values():
        if len(d['t']) >= min_hits:
            for k in ('t', 'u', 'hf'):
                d[k] = np.array(d[k])
            d['cls'] = max(set(d['cls']), key=d['cls'].count)
            out.append(d)
    return out


# ----------------------------------------------------------------------------- association
def pair_cost(obj, trk, pane, psi, k, alpha, beta, sigma_t, sig_map=SIGMA_MAP_DEG):
    t_r = alpha * obj['scan'] + beta
    inside = (trk['t'] >= t_r.min()) & (trk['t'] <= t_r.max())
    if inside.sum() < MIN_COMMON:
        return np.inf, 0, None
    tt = trk['t'][inside]
    th_r = np.interp(tt, t_r, np.unwrap(np.radians(obj['bearing'])))
    th_r = np.degrees(th_r)
    rate = np.gradient(th_r, tt) if len(tt) > 1 else np.zeros_like(tt)
    th_v = pixel_to_bearing(trk['u'][inside], pane, psi, k)
    e = wrap(th_r - th_v)
    from .pane_classifier import HFOV_DEG
    out_fov = np.abs(wrap(th_r - psi)) > HFOV_DEG[pane.modality] / 2 * k + 10
    if out_fov.mean() > 0.1:
        return np.inf, 0, None
    var = sig_map ** 2 + SIGMA_U_DEG ** 2 + (rate * (sigma_t or 0.0)) ** 2
    rng = np.interp(tt, t_r, obj['range'])
    lhr = float(np.median(np.log(np.maximum(trk['hf'][inside], 1e-3)) + np.log(np.maximum(rng, 0.5))))
    return float(np.mean(e ** 2 / var)), int(inside.sum()), (tt, th_r, trk['u'][inside], lhr)


def associate(objs, trks, panes, calib, alpha, beta, sigma_t, sig_map=SIGMA_MAP_DEG):
    pane_by = {p.index: p for p in panes}
    matches = []
    for pi in sorted({t['pane'] for t in trks}):
        T = [t for t in trks if t['pane'] == pi]
        if not T or not objs:
            continue
        psi, k = calib[pi]
        C = np.full((len(objs), len(T)), np.inf)
        aux = {}
        for a, o in enumerate(objs):
            for b, t in enumerate(T):
                c, n, data = pair_cost(o, t, pane_by[pi], psi, k, alpha, beta, sigma_t, sig_map)
                C[a, b] = c
                aux[(a, b)] = (n, data)
        # inverse-range / box-scale Gaussian term: log(h_box) + log(range) ~ const per pane
        L = np.full(C.shape, np.nan)
        for (a, b), (n, data) in aux.items():
            if data is not None:
                L[a, b] = data[3]
        Ctot = C.copy()
        ok = np.isfinite(C) & (C <= GATE) & np.isfinite(L)
        # c = log(h) + log(r) is a physical per-camera constant (focal length x vehicle height). Sources, in
        # order: learned on dev for this pane -> learned for a pane of the same modality -> the reference
        # target's own gated pair in this clip -> none (pure bearing). Never a self-referential median.
        fixed_c = PANE_PRIOR.get(pi, {}).get('c')
        if fixed_c is None:
            fixed_c = next((v['c'] for k, v in PANE_PRIOR.items() if v.get('modality') == pane_by[pi].modality and 'c' in v), None)
        if fixed_c is None:
            ref_rows = [a for a, o in enumerate(objs) if o['id'].endswith(':REF')]
            cand = [(C[a, b], L[a, b]) for a in ref_rows for b in range(len(T)) if C[a, b] <= GATE and np.isfinite(L[a, b])]
            if cand:
                fixed_c = min(cand)[1]
        Ctot = C.copy()
        if fixed_c is not None:
            Ctot = C + np.where(np.isfinite(L), ((L - fixed_c) / SIGMA_LOGSCALE) ** 2, 0.0) * SCALE_W
        # gate BEFORE assignment: out-of-gate pairs get a constant no-match cost, so a gated pair can never be
        # displaced by a cheaper total that uses an out-of-gate pair (classic GNN gating).
        valid = np.isfinite(Ctot) & (C <= GATE) & (Ctot <= GATE * (1 + SCALE_W))
        r, c = linear_sum_assignment(np.where(valid, Ctot, 1e6))
        for a, b in zip(r, c):
            if valid[a, b] and C[a, b] <= GATE and Ctot[a, b] <= GATE * (1 + SCALE_W):
                matches.append({'radar': objs[a]['id'], 'video': T[b]['id'], 'pane': pi, 'cost': float(C[a, b]),
                                'scale_cost': float(Ctot[a, b] - C[a, b]),
                                'n': aux[(a, b)][0], 'confidence': float(math.exp(-Ctot[a, b] / 2)), '_data': aux[(a, b)][1]})
    return matches


PSI0: dict = {}
PSI_BOUND = 25.0


def refit_calibration(matches, panes, calib):
    """Self-calibrate (psi, k) per pane from accepted pairs (robust soft-L1 least squares),
    bounded to +-25 deg / [0.8, 1.25] around the pane classifier's prior."""
    pane_by = {p.index: p for p in panes}
    for p in panes:
        PSI0.setdefault(p.index, p.yaw_deg)
    new = dict(calib)
    for pi in {m['pane'] for m in matches}:
        data = [m['_data'] for m in matches if m['pane'] == pi]
        th = np.concatenate([d[1] for d in data]); u = np.concatenate([d[2] for d in data])
        if len(th) < 10 or np.ptp(u) < 0.15:
            continue                                  # not enough spread to fit a scale: keep prior
        f = lambda q: wrap(th - pixel_to_bearing(u, pane_by[pi], q[0], q[1]))
        x0 = [float(np.clip(calib[pi][0], PSI0[pi] - PSI_BOUND + 0.1, PSI0[pi] + PSI_BOUND - 0.1)), float(np.clip(calib[pi][1], 0.81, 1.24))]
        sol = least_squares(f, x0=x0, loss='soft_l1', f_scale=5.0,
                            bounds=([PSI0[pi] - PSI_BOUND, 0.8], [PSI0[pi] + PSI_BOUND, 1.25]))
        new[pi] = (float(sol.x[0]), float(sol.x[1]))
    return new


def _solve(objs, trks, ext, calib0, alpha, beta, sigma_t):
    """REF-anchored calibration -> wide gate -> self-calibrate pane yaw/scale -> tight gate.
    The DGPS reference target is the one radar object whose identity is known a priori, so the bearing
    map is first fitted to it alone; other tracks cannot then drag (psi, k) towards a wrong pairing."""
    calib = calib0
    refs = [o for o in objs if o['id'].endswith(':REF')]
    if refs:
        mr = associate(refs, trks, ext, calib0, alpha, beta, sigma_t, sig_map=20.0)
        calib = refit_calibration(mr, ext, calib0)
    m = associate(objs, trks, ext, calib, alpha, beta, sigma_t, sig_map=20.0)
    calib = refit_calibration([x for x in m if x['radar'].endswith(':REF')] or m, ext, calib)
    m = associate(objs, trks, ext, calib, alpha, beta, sigma_t, sig_map=10.0)
    calib = refit_calibration(m, ext, calib)
    m = associate(objs, trks, ext, calib, alpha, beta, sigma_t)
    ev = sum(x['n'] * (1 - x['cost'] / GATE) for x in m)
    return ev, m, calib


def _timing_evidence(objs, trks, ext, calib0, alpha, beta, sig=10.0, max_off=20.0):
    """Offset-search objective with a FROZEN bearing map (only a bounded per-pane offset), so a time
    shift cannot be absorbed by recalibration. Per pair: sum_t max(0, 1 - (e_t/sig)^2 / GATE);
    pairs chosen 1-to-1 per pane by Hungarian on negative evidence."""
    pane_by = {p.index: p for p in ext}
    total = 0.0
    for pi in sorted({t['pane'] for t in trks}):
        T = [t for t in trks if t['pane'] == pi]
        E = np.zeros((len(objs), len(T)))
        for a, o in enumerate(objs):
            t_r = alpha * o['scan'] + beta
            th = np.degrees(np.unwrap(np.radians(o['bearing'])))
            for b, t in enumerate(T):
                inside = (t['t'] >= t_r.min()) & (t['t'] <= t_r.max())
                if inside.sum() < MIN_COMMON:
                    continue
                e = wrap(np.interp(t['t'][inside], t_r, th) - pixel_to_bearing(t['u'][inside], pane_by[pi], *calib0[pi]))
                off = float(np.clip(np.median(e), -max_off, max_off))
                E[a, b] = np.sum(np.clip(1 - ((e - off) / sig) ** 2 / GATE, 0, None))
        if E.size:
            r, c = linear_sum_assignment(-E)
            total += float(E[r, c].sum())
    return total


def run_matching(objs, trks, panes, alpha, beta, sigma_t, sync_ok: bool, prior_sd: float = 0.5):
    """Stage-2: association + moving-target sync refinement.

    beta is searched in [beta0 - 1.5, beta0 + 1.5] whenever moving objects / the reference target exist;
    the refined offset is accepted only if its association evidence is unique (> 1.5x the best
    alternative more than 0.4 s away) and >= 10 sample-units; otherwise stage-1 is kept.
    """
    ext = [p for p in panes if p.role == 'EXTERIOR' and p.yaw_deg is not None]
    calib0 = {p.index: (PANE_PRIOR.get(p.index, {}).get('psi', p.yaw_deg), PANE_PRIOR.get(p.index, {}).get('k', 1.0)) for p in ext}
    PSI0.clear()
    PSI0.update({k: v[0] for k, v in calib0.items()})
    trks = [t for t in trks if t['pane'] in calib0]
    result = {'beta_stage1': beta, 'sigma_stage1': sigma_t, 'beta_used': beta, 'sigma_t_used': sigma_t,
              'sync_refined': False}
    static_scene = (not sync_ok and objs and
                    all(np.ptp(np.degrees(np.unwrap(np.radians(o['bearing'])))) < 5.0 for o in objs))
    result['static_scene'] = bool(static_scene)
    if static_scene and trks:
        # ego and every radar object static: bearing association does not depend on the time offset
        _, matches, calib = _solve(objs, trks, ext, calib0, alpha, beta, 0.0)
        result['calibration'] = {str(k): {'psi_deg': v[0], 'k': v[1]} for k, v in calib.items()}
        result.update(status='ok', sync_mode='time_invariant_static_scene', sigma_t_used=None)
        return result, matches
    if objs and trks:
        grid = np.arange(beta - 1.5, beta + 1.5001, 0.1)
        evs = [_timing_evidence(objs, trks, ext, calib0, alpha, b) for b in grid]
        evs = np.array(evs)
        if evs.max() > 0:
            kbest = int(evs.argmax())
            best = float(grid[kbest])
            far = np.abs(grid - best) > 0.4
            second = float(evs[far].max()) if far.any() else 0.0
            # posterior over the grid: evidence (tempered) x stage-1 / span prior N(beta0, prior_sd)
            sd0 = sigma_t if (sync_ok and sigma_t) else prior_sd
            logp = (evs - evs.max()) / max(1.0, 0.1 * evs.max()) - 0.5 * ((grid - result['beta_stage1']) / sd0) ** 2
            w = np.exp(logp - logp.max())
            w /= w.sum()
            mean = float(np.sum(w * grid))
            sd = float(np.sqrt(np.sum(w * (grid - mean) ** 2)))
            result['moving_target_sync'] = {'beta': mean, 'evidence': float(evs.max()), 'second': second,
                                            'sd': sd, 'grid': [round(float(g), 2) for g in grid],
                                            'evidence_curve': [round(float(e), 2) for e in evs]}
            informative = sd < 0.8 * sd0
            result['moving_target_sync']['informative'] = bool(informative)
            if evs.max() >= 10 and sd <= 0.5 and informative:
                beta, sigma_t, sync_ok = mean, sd, True
                result.update(beta_used=beta, sigma_t_used=sigma_t, sync_refined=True)
    if not sync_ok:
        result['status'] = 'unresolved_sync'
        return result, []
    _, matches, calib = _solve(objs, trks, ext, calib0, alpha, beta, sigma_t)
    result['calibration'] = {str(k): {'psi_deg': v[0], 'k': v[1]} for k, v in calib.items()}
    result['status'] = 'ok'
    result['sync_mode'] = 'moving_target' if result['sync_refined'] else 'ego_motion'
    return result, matches


# ----------------------------------------------------------------------------- metrics
def visibility(obj, panes, calib, alpha, beta, t_lo, t_hi, sensor):
    """Is radar object in an exterior camera FOV, within visual range, during the video window?"""
    from .pane_classifier import HFOV_DEG
    t = alpha * obj['scan'] + beta
    win = (t >= t_lo) & (t <= t_hi)
    if win.sum() < MIN_COMMON:
        return 'outside_time_window'
    b, r = obj['bearing'][win], obj['range'][win]
    for p in panes:
        if p.role != 'EXTERIOR' or p.index not in calib:
            continue
        half = HFOV_DEG[p.modality] / 2 * 0.95
        inside = (np.abs(wrap(b - calib[p.index][0])) < half) & (r < VIS_RANGE[p.modality])
        if inside.sum() >= MIN_COMMON:
            return 'visible_eligible'
    return 'out_of_fov_or_range'


def capture_metrics(objs, trks, matches, panes, calib, alpha, beta, t_lo, t_hi, sensor):
    vis = {o['id']: visibility(o, panes, calib, alpha, beta, t_lo, t_hi, sensor) for o in objs}
    elig = [k for k, v in vis.items() if v == 'visible_eligible']
    matched_r = {m['radar'] for m in matches}
    matched_v = {m['video'] for m in matches}
    lo, hi = SENSOR_FOV[sensor]
    # video tracks inside the radar's FOV (by pane yaw) are the denominator for possible radar misses
    in_fov = [t for t in trks if t['pane'] in calib and lo <= wrap(calib[t['pane']][0]) <= hi]
    m_e = len([k for k in elig if k in matched_r])
    return {
        'radar_objects': len(objs),
        'visible_eligible': len(elig),
        'out_of_fov_or_range': sum(v == 'out_of_fov_or_range' for v in vis.values()),
        'outside_time_window': sum(v == 'outside_time_window' for v in vis.values()),
        'matched': m_e,
        'match_pct': (100.0 * m_e / len(elig)) if elig else None,
        'unmatched_radar_possible_ghost_or_occluded': len(elig) - m_e,
        'ghost_rate_pct': (100.0 * (len(elig) - m_e) / len(elig)) if elig else None,
        'video_tracks_in_radar_fov': len(in_fov),
        'unmatched_video_possible_radar_miss': len([t for t in in_fov if t['id'] not in matched_v]),
        'association_confidence': float(np.mean([m['confidence'] for m in matches])) if matches else None,
        'reference_target_matched': any(m['radar'].endswith(':REF') for m in matches),
        'visibility': vis,
    }
