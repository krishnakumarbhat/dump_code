"""Video <-> radar time alignment from a shared ego-motion fingerprint.

Model: video_time = alpha * scan + beta          (alpha = radar cycle in s/scan, beta = offset)

Channels (each z-normalised, NCC over the overlap):
  speed   radar |forward motion| per scan      vs  video background-flow magnitude (exterior panes)
  accel   d/dt of the above (start/stop events are the sharpest features)
  yaw     radar yaw motion                      vs  common horizontal pan of exterior panes
Search: grid over alpha x beta, peak + second-peak, block bootstrap -> N(beta_hat, sigma^2).
Abstain: static (no ego motion in either modality), ambiguous (peak not unique), or
alpha inconsistent with the session/global consensus (pass 2 refits beta with alpha fixed).
"""

from __future__ import annotations

import numpy as np


def _z(x):
    x = np.asarray(x, float)
    s = np.nanstd(x)
    return (x - np.nanmean(x)) / s if s > 1e-9 else np.zeros_like(x)


def _smooth(x, k=5):
    x = np.asarray(x, float)
    good = np.isfinite(x)
    if good.sum() < 2:
        return np.zeros_like(x)
    x = np.interp(np.arange(len(x)), np.nonzero(good)[0], x[good])
    ker = np.ones(k) / k
    return np.convolve(np.pad(x, k // 2, mode='edge'), ker, mode='valid')[: len(x)]


def radar_channels(clips: list) -> dict:
    """Fuse ego motion of several radar clips (SRR/MRR share the vehicle) weighted by quality."""
    S = min(len(c.ego_v) for c in clips if c.ego_v is not None)
    v = np.zeros(S); w = np.zeros(S); q = np.zeros(S)
    for c in clips:
        if c.ego_v is None:
            continue
        qq = np.clip(np.nan_to_num(c.ego_quality[:S]), 0.05, 1) * (3.0 if c.sensor == 'SRR' else 1.0)
        v += qq * np.nan_to_num(c.ego_v[:S]); w += qq * np.nan_to_num(c.ego_w[:S]); q += qq
    v, w = v / np.maximum(q, 1e-6), w / np.maximum(q, 1e-6)
    sp = _smooth(np.abs(v), 7)
    return {'speed': sp, 'accel': np.gradient(_smooth(sp, 5)), 'yaw': _smooth(w, 5), 'v_signed': _smooth(v, 5),
            'n': S, 'motion_energy': float(np.std(sp)), 'mean_speed': float(np.mean(sp))}


def video_channels(pane_sigs: dict, fps: float) -> dict:
    """pane_sigs: {pane_index: flow_signals dict} for EXTERIOR panes only."""
    mags, pans = [], []
    for sig in pane_sigs.values():
        m = np.asarray(sig['mag'], float)
        if np.nanmedian(m) > 0 or np.isfinite(m).sum() > 5:
            mags.append(m / (np.nanmedian(m[m > 0]) + 1e-6) if np.any(m > 0) else m)
        pans.append(np.asarray(sig['a'], float))
    mag = np.nanmedian(np.vstack(mags), 0) if mags else None
    pan = np.nanmedian(np.vstack(pans), 0) if pans else None
    sp = _smooth(mag, 5)
    raw_med = float(np.nanmedian([np.nanmedian(s['mag']) for s in pane_sigs.values()]))
    p90 = float(np.nanmax([np.nanpercentile(_smooth(s['mag'], 5), 90) for s in pane_sigs.values()]))
    return {'speed': sp, 'accel': np.gradient(_smooth(sp, 5)), 'yaw': _smooth(pan, 5),
            'fps': fps, 'n': len(sp), 'motion_px': raw_med, 'motion_p90': p90,
            'motion_energy': float(np.nanstd(np.nan_to_num(np.vstack([np.asarray(s['mag'], float) for s in pane_sigs.values()]))))}


WEIGHTS = {'speed': 1.0, 'accel': 0.7, 'yaw': 0.5}


def _score(rad, vid, alpha, betas, chans):
    """NCC score for each beta at fixed alpha. Video channels are sampled at radar scan times."""
    S = rad['n']
    tv = np.arange(vid['n']) / vid['fps']
    out = np.full(len(betas), np.nan)
    cover = np.zeros(len(betas))
    for bi, beta in enumerate(betas):
        t = alpha * np.arange(S) + beta
        inside = (t >= tv[0]) & (t <= tv[-1])
        n_in = inside.sum()
        cover[bi] = n_in * alpha / max(tv[-1], 1e-6)
        if n_in < 25 or cover[bi] < 0.6:
            continue
        tot, wsum = 0.0, 0.0
        for ch in chans:
            r = rad[ch][inside]
            v = np.interp(t[inside], tv, np.nan_to_num(vid[ch]))
            if np.std(r) < 1e-9 or np.std(v) < 1e-9:
                continue
            tot += WEIGHTS[ch] * float(np.mean(_z(r) * _z(v)))
            wsum += WEIGHTS[ch]
        out[bi] = tot / wsum if wsum else np.nan
    return out, cover


def align(rad: dict, vid: dict, beta_step: float = 0.02, chans=('speed', 'accel', 'yaw'),
          alpha_prior: float | None = None, alpha_rel_sd: float = 0.12, beta_prior_sd: float = 1.0,
          decorr_scans: int = 10) -> dict:
    """Grid posterior over (alpha [video-s per scan], beta [s]).

    log p = -N_eff/2 * log(1 - rho^2)      (Gaussian likelihood of correlation, rho = channel NCC)
            + log prior(alpha, beta)       (same-span hypothesis: alpha0 = T_video / N_scans, beta0 = 0)
    Distinct alignments are compared by where the radar clip MIDPOINT lands on the video timeline,
    because many (alpha, beta) pairs describe the same placement.
    """
    res = {'channels': list(chans)}
    static_r = rad['motion_energy'] < 0.03
    static_v = vid['motion_p90'] < 0.35
    res['radar_motion_energy'], res['video_motion_p90'] = rad['motion_energy'], vid['motion_p90']
    T = vid['n'] / vid['fps']
    S = rad['n']
    a0 = alpha_prior or T / S
    res['alpha_prior'] = a0
    if static_r or static_v:
        res.update(status='abstain_static', reason=f'radar_static={static_r} video_static={static_v}')
        return res
    alphas = a0 * np.linspace(1 - 3 * alpha_rel_sd, 1 + 3 * alpha_rel_sd, 49)
    rows = []
    for a in alphas:
        betas = np.arange(-3 * beta_prior_sd, 3 * beta_prior_sd + 1e-9, beta_step)
        sc, cover = _score(rad, vid, a, betas, chans)
        for b, r, cv in zip(betas, sc, cover):
            if np.isfinite(r):
                n_eff = max(3.0, cover_n(cv, T, a) / decorr_scans)
                ll = -0.5 * n_eff * np.log(max(1e-6, 1 - min(r, 0.999) ** 2)) * np.sign(r)
                lp = -0.5 * ((a / a0 - 1) / alpha_rel_sd) ** 2 - 0.5 * (b / beta_prior_sd) ** 2
                rows.append((a, b, r, ll, lp, a * S / 2 + b))
    if not rows:
        res.update(status='abstain_no_overlap')
        return res
    R = np.array(rows)
    post = R[:, 3] + R[:, 4]
    post = np.exp(post - post.max()); post /= post.sum()
    k = int(np.argmax(R[:, 3] + R[:, 4]))
    a_hat, b_hat, rho = R[k, 0], R[k, 1], R[k, 2]
    mid = R[:, 5]
    mid_mean = float(np.sum(post * mid))
    sigma = float(np.sqrt(np.sum(post * (mid - mid_mean) ** 2)))
    # likelihood-only uniqueness (no prior): best rho vs best rho with midpoint > 0.4 s away
    kl = int(np.argmax(R[:, 2]))
    far = np.abs(mid - mid[kl]) > 0.4
    second = float(R[far, 2].max()) if far.any() else -1.0
    prior_z = float(np.hypot((a_hat / a0 - 1) / alpha_rel_sd, b_hat / beta_prior_sd))
    res.update(alpha=float(a_hat), beta=float(b_hat), sigma_t=sigma, peak=float(rho),
               lik_peak=float(R[kl, 2]), lik_second=second,
               peak_ratio=float(R[kl, 2] / second) if second > 0 else float('inf'),
               lik_mid=float(mid[kl]), map_mid=float(mid[k]), prior_z=prior_z,
               agrees_with_prior=bool(prior_z < 2.0))
    if rho < 0.35:
        res['status'] = 'abstain_weak_peak'
    elif sigma > 0.25:
        res['status'] = 'abstain_ambiguous'
    else:
        res['status'] = 'synced'
    return res


def cover_n(cover_frac, T, a):
    return cover_frac * T / a


def consensus_alpha(results: list[dict]) -> dict:
    """Radar cycle must be the same for every capture: robust consensus over confident fits."""
    a = np.array([r['alpha'] for r in results if r.get('status') == 'synced'])
    if len(a) < 2:
        return {'alpha': None, 'n': int(len(a))}
    med = float(np.median(a))
    mad = float(np.median(np.abs(a - med)) * 1.4826)
    return {'alpha': med, 'mad': mad, 'n': int(len(a)), 'values': a.tolist()}


# ----------------------------------------------------------------------------- event-based sync
def event_times(t: np.ndarray, x: np.ndarray, levels=(0.3, 0.5, 0.7)) -> dict | None:
    """Times where a smoothed motion signal crosses fractions of its low->high range at the
    dominant start/stop transition. Returns {'kind': 'start'|'stop', 'times': [...] } or None."""
    x = _smooth(np.asarray(x, float), 9)
    lo, hi = np.percentile(x, 10), np.percentile(x, 90)
    if hi - lo < 1e-6:
        return None
    y = (x - lo) / (hi - lo)
    n = len(y)
    head, tail = np.median(y[: n // 5]), np.median(y[-n // 5:])
    if abs(tail - head) < 0.5:
        return None                                    # no dominant transition in this clip
    kind = 'start' if tail > head else 'stop'
    yy = y if kind == 'start' else 1 - y
    times = []
    for lv in levels:
        above = yy >= lv
        # last time the signal goes from below to above and stays mostly above afterwards
        idx = [i for i in range(1, n) if above[i] and not above[i - 1] and above[i:].mean() > 0.7]
        if not idx:
            return None
        i = idx[0]
        f = (lv - yy[i - 1]) / max(yy[i] - yy[i - 1], 1e-9)
        times.append(float(t[i - 1] + f * (t[i] - t[i - 1])))
    return {'kind': kind, 'times': times}


def align_events(rad: dict, vid: dict, alpha: float, beta0: float = 0.0) -> dict:
    """Shift beta so that the radar start/stop event lands on the video one (alpha fixed)."""
    tv = np.arange(vid['n']) / vid['fps']
    tr = alpha * np.arange(rad['n']) + beta0
    ev_v, ev_r = event_times(tv, vid['speed']), event_times(tr, rad['speed'])
    if not ev_v or not ev_r or ev_v['kind'] != ev_r['kind']:
        return {'status': 'no_common_event', 'video_event': ev_v, 'radar_event': ev_r}
    d = np.array(ev_v['times']) - np.array(ev_r['times'])
    return {'status': 'event', 'kind': ev_v['kind'], 'residual_s': float(np.mean(d)),
            'residual_spread_s': float(np.std(d)), 'video_event': ev_v, 'radar_event': ev_r,
            'beta': beta0 + float(np.mean(d))}


def sync_capture(rad: dict, pane_speed: dict, fps: float, exterior: list[int], levels=(0.15, 0.25, 0.35),
                 prior_sd: float = 0.5, max_abs_residual: float = 1.5) -> dict:
    """Stage-1 sync (ego motion). Returns a Gaussian N(beta, sigma_t^2) on the video clock.

    alpha : same-span hypothesis (radar file and video file cover the same wall-clock span).
    beta  : Gaussian prior N(0, prior_sd^2) x per-pane start/stop event likelihoods
            (ground-band speed proxy vs radar ego speed). Per-pane events further than
            max_abs_residual from the prior are rejected as outliers (logged).
    Stage 2 (gaussian_matcher.run_matching) refines beta with moving targets when available.
    """
    n = len(next(iter(pane_speed.values())))
    T = n / fps
    alpha = T / rad['n']
    res = {'alpha': alpha, 'alpha_source': 'same_span_hypothesis', 'T_video': T, 'n_scans': rad['n'],
           'radar_motion_energy': rad['motion_energy'], 'prior': {'beta': 0.0, 'sd': prior_sd}}
    gmax = max(float(np.nanpercentile(pane_speed[i], 95)) for i in exterior) if exterior else 0.0
    res['video_ground_flow_p95'] = gmax
    if rad['motion_energy'] < 0.03 or gmax < 0.25:
        res.update(status='abstain_static', beta=0.0, sigma_t=None,
                   reason='no ego motion in radar and/or video: offset unobservable from ego motion')
        return res
    per, rejected = {}, {}
    for i in exterior:
        tv = np.arange(n) / fps
        tr = alpha * np.arange(rad['n'])
        ev_v, ev_r = event_times(tv, _smooth(pane_speed[i], 9), levels), event_times(tr, rad['speed'], levels)
        if ev_v and ev_r and ev_v['kind'] == ev_r['kind']:
            d = np.array(ev_v['times']) - np.array(ev_r['times'])
            rec = {'kind': ev_v['kind'], 'residual_s': float(d.mean()), 'spread_s': float(d.std())}
            (per if abs(rec['residual_s']) <= max_abs_residual else rejected)[i] = rec
    res['per_pane'], res['rejected_panes'] = per, rejected
    if not per:
        res.update(status='abstain_no_event', beta=0.0, sigma_t=None,
                   reason='motion present but no consistent start/stop event')
        return res
    r = np.array([p['residual_s'] for p in per.values()])
    between = float(np.std(r)) if len(r) > 1 else 0.3
    s2 = np.array([max(p['spread_s'], 0.15) ** 2 + between ** 2 for p in per.values()])
    prec = 1 / prior_sd ** 2 + np.sum(1 / s2)
    beta = float((0.0 / prior_sd ** 2 + np.sum(r / s2)) / prec)
    sigma = float(np.sqrt(1 / prec))
    res.update(beta=beta, sigma_t=sigma, inter_pane_spread_s=between, n_panes=len(per),
               status='synced_fine' if sigma < 0.2 else ('synced_coarse' if sigma < 0.45 else 'abstain_ambiguous'))
    return res
