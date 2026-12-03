"""End-to-end Validate pipeline: scores each capture for log ranking (never fakes a score).

python fusion/validate.py                 # dev sessions only
python fusion/validate.py --heldout       # final evaluation on held-out sessions (run once)
python fusion/validate.py --ids A B       # explicit captures

Per capture -> fusion_out/<id>.json (panes, sync, per-sensor metrics, tracks for the viewer)
All        -> fusion_out/metrics.json   (ranking table + split summaries)
"""

from __future__ import annotations

import argparse
import math
import sys
import time
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from fusion import detector_tracker as dt                      # noqa: E402
from fusion import gaussian_matcher as gm                      # noqa: E402
from fusion import pane_classifier as pc                       # noqa: E402
from fusion import stages                                      # noqa: E402
from fusion import sync_engine as se                           # noqa: E402
from fusion.common import OUT, discover, read_frames, write_json  # noqa: E402

DETECTOR = {'kind': 'yolo', 'weights': '/media/pope/projecteo/models/radvid/yolo26s.pt', 'imgsz': 640}
DET_STEP = 2            # 12.5 Hz on the 25 fps composite
CABIN_STEP = 8


def make_detector():
    if DETECTOR['kind'] == 'yolo':
        return dt.YoloBackend(DETECTOR['weights'], imgsz=DETECTOR['imgsz'])
    return dt.RfdetrOnnxBackend(DETECTOR['dir'], DETECTOR.get('prec', 'fp32'))


def circ_mean(deg, w):
    r = np.radians(deg)
    return float(np.degrees(np.arctan2(np.sum(w * np.sin(r)), np.sum(w * np.cos(r)))))


def session_panes(session, caps, backend, prior=None):
    """Pane layout/role/orientation decided once per session (rigid mounts), from all its captures."""
    votes, cabin = {}, {}
    for c in caps:
        if c.session != session:
            continue
        va = stages.video_analysis(c)
        clips = stages.radar_clips(c)
        rad = se.radar_channels(clips)
        moving = rad['speed'] > 0.08
        ego_sign = 0.0
        if moving.sum() > 20:
            ego_sign = float(np.sign(np.median(rad['v_signed'][moving])))
        # cabin evidence from sampled frames
        f = read_frames(c.combined)[::CABIN_STEP]
        for p in va['panes']:
            x, y, w, h = [2 * v for v in p.box]
            dets = backend.predict([np.ascontiguousarray(im[y:y + h, x:x + w]) for im in f])
            area = []
            for d in dets:
                ppl = d[d[:, 5] == 0]
                area.append(float(((ppl[:, 2] - ppl[:, 0]) * (ppl[:, 3] - ppl[:, 1])).max() / (w * h)) if len(ppl) else 0.0)
            cabin.setdefault(p.index, []).append(pc.cabin_score(area, va['static_frac'].get(p.index)))
            q = pc.Pane(p.index, p.box, p.modality, p.fisheye_ratio)
            pc.classify_orientation(va['sigs'][p.index], q, p.box[2], ego_sign)
            if q.yaw_deg is not None:
                votes.setdefault(p.index, []).append((q.yaw_deg, q.confidence, c.id, ego_sign))
    ref = next(c for c in caps if c.session == session)
    panes = [pc.Pane(p.index, p.box, p.modality, p.fisheye_ratio) for p in stages.video_analysis(ref)['panes']]
    for p in panes:
        p.cabin_score = float(np.mean(cabin.get(p.index, [0])))
        if p.cabin_score > 0.5:
            p.role, p.label, p.yaw_deg, p.confidence = 'NON_EXTERIOR', 'CABIN', None, round(p.cabin_score, 3)
            p.evidence['cabin'] = 'large near-field person + static interior'
            continue
        v = votes.get(p.index, [])
        if v:
            yaw = circ_mean(np.array([a for a, *_ in v]), np.array([b for _, b, *_ in v]) + 1e-3)
            p.yaw_deg, p.label = yaw, pc.yaw_label(yaw)
            spread = float(np.std([abs(((a - yaw) + 180) % 360 - 180) for a, *_ in v]))
            p.confidence = round(float(np.mean([b for _, b, *_ in v])) * math.exp(-spread / 30), 3)
            p.evidence['votes'] = [{'capture': cid, 'yaw': round(a, 1), 'conf': b, 'ego_sign': s} for a, b, cid, s in v]
            p.evidence['assumption'] = 'ego direction from radar BEV (Eagle: up = vehicle forward; HDF: f_reverse_gear)'
        else:
            p.evidence['orientation'] = 'abstain: no moving capture in session'
    # vehicle-level prior (dev sessions only) for panes this session could not resolve confidently
    for p in panes:
        pr = (prior or {}).get(p.index)
        if p.role == 'EXTERIOR' and pr and pr['modality'] == p.modality and (p.yaw_deg is None or p.confidence < 0.3):
            p.evidence['session_estimate'] = {'yaw': p.yaw_deg, 'conf': p.confidence}
            p.yaw_deg, p.label = pr['yaw_deg'], pc.yaw_label(pr['yaw_deg'])
            p.confidence = round(0.8 * pr['confidence'], 3)
            p.evidence['orientation'] = f"vehicle-level prior from dev sessions {pr['sessions']}"
    # symmetry tie-breaker: twin panes of the same modality on a rigid rig face opposite sides
    for p in panes:
        if p.role == 'EXTERIOR' and p.yaw_deg is None:
            twins = [q for q in panes if q is not p and q.role == 'EXTERIOR' and q.modality == p.modality and q.yaw_deg is not None]
            if len(twins) == 1 and abs(twins[0].yaw_deg) > 30:
                p.yaw_deg = -twins[0].yaw_deg
                p.label = pc.yaw_label(p.yaw_deg)
                p.confidence = round(0.5 * twins[0].confidence, 3)
                p.evidence['orientation'] = f'symmetry prior: mirror of pane {twins[0].index} (flow abstained)'
    return panes


def vehicle_prior(caps, backend, refresh=False):
    """Pooled pane yaw per pane slot from DEV sessions only (same vehicle/rig: CEER_PT047)."""
    import json
    path = OUT / 'vehicle_prior.json'
    if path.is_file() and not refresh:
        return {int(k): v for k, v in json.loads(path.read_text()).items()}
    pool = {}
    for sess in sorted({c.session for c in caps if c.split == 'dev'}):
        for p in session_panes(sess, caps, backend, prior=None):
            if p.yaw_deg is not None and p.confidence >= 0.3 and 'symmetry' not in str(p.evidence.get('orientation', '')):
                pool.setdefault(p.index, []).append((p.yaw_deg, p.confidence, p.modality, sess))
    prior = {}
    for k, v in pool.items():
        yaw = circ_mean(np.array([a for a, *_ in v]), np.array([b for _, b, *_ in v]))
        prior[k] = {'yaw_deg': yaw, 'confidence': float(np.mean([b for _, b, *_ in v])), 'modality': v[0][2],
                    'sessions': [x[3] for x in v]}
    write_json(path, prior)
    return prior


def learn_pane_calibration(results):
    """Per-pane (psi, k, c=log(h)+log(r)) from UNAMBIGUOUS dev matches: the reference target matched in a
    pane where it was the only radar candidate and exactly one video track existed."""
    import json
    pool, modality = {}, {}
    for r in results:
        if r['split'] != 'dev':
            continue
        for s, rec in r['sensors'].items():
            for m in rec.get('matches', []):
                if not m['radar'].endswith(':REF') or not m.get('unambiguous'):
                    continue
                cal = rec['calibration'][str(m['pane'])]
                pool.setdefault(m['pane'], []).append((cal['psi_deg'], cal['k'], m['lhr']))
                modality[m['pane']] = next(p['modality'] for p in r['panes'] if p['index'] == m['pane'])
    out = {}
    for pi, v in pool.items():
        if len(v) >= 3:
            a = np.array(v)
            out[pi] = {'psi': float(np.median(a[:, 0])), 'k': float(np.median(a[:, 1])), 'c': float(np.median(a[:, 2])), 'n': len(v),
                       'modality': modality[pi]}
    write_json(OUT / 'pane_calibration.json', out)
    return out


def detect_and_track(cap, panes, backend, body):
    f = read_frames(cap.combined)
    fps = stages.video_analysis(cap)['info']['fps']
    idx = np.arange(0, len(f), DET_STEP)
    full = [pc.Pane(p.index, tuple(2 * v for v in p.box), p.modality, p.fisheye_ratio, role=p.role) for p in panes]
    masks = {p.index: body.get(p.index) for p in panes}
    res = dt.run_detection(f[idx], idx / fps, full, backend, 'pane+track', masks)
    res['scale'] = 2
    res['step'] = DET_STEP
    return res


def process(cap, panes, backend, caps):
    t0 = time.time()
    va = stages.video_analysis(cap)
    gs = stages.ground_speed(cap)
    clips = stages.radar_clips(cap)
    rad = se.radar_channels(clips)
    fps = va['info']['fps']
    ext = [p.index for p in panes if p.role == 'EXTERIOR']
    sync = se.sync_capture(rad, {i: gs[i] for i in ext}, fps, ext)
    body = stages.session_body_masks(cap.session, caps)
    det = detect_and_track(cap, panes, backend, body)
    trks = gm.video_tracks(det, panes)
    T = va['n_frames'] / fps
    sync_ok = sync['status'].startswith('synced')
    alpha, beta = sync['alpha'], sync.get('beta', 0.0) or 0.0
    sigma = sync.get('sigma_t') or 0.5
    sensors = {}
    for clip in clips:
        objs = gm.radar_objects(clip, alpha)
        info, matches = gm.run_matching(objs, trks, panes, alpha, beta, sigma, sync_ok)
        rec = {'match_status': info['status'], 'sync_refined_by_objects': info.get('sync_refined', False),
               'sigma_t_used': info.get('sigma_t_used'), 'sync_mode': info.get('sync_mode'),
               'moving_target_sync': info.get('moving_target_sync'),
               'valid_detection_count_per_scan': float(np.mean([len(d) for d in clip.dets])),
               'persistent_radar_tracks': int(sum(1 for o in objs if not o['ref'])),
               'reference_target_present': any(o['ref'] for o in objs)}
        if info['status'] == 'ok':
            calib = {int(k): (v['psi_deg'], v['k']) for k, v in info['calibration'].items()}
            m = gm.capture_metrics(objs, trks, matches, panes, calib, alpha, info['beta_used'], 0.0, T, clip.sensor)
            rec.update({k: v for k, v in m.items() if k != 'visibility'})
            rec['visibility'] = m['visibility']
            rec['calibration'] = info['calibration']
            per_pane_trk = {}
            for t in trks:
                per_pane_trk[t['pane']] = per_pane_trk.get(t['pane'], 0) + 1
            rec['matches'] = [{**{k: v for k, v in x.items() if k != '_data'}, 'lhr': x['_data'][3],
                               'unambiguous': per_pane_trk.get(x['pane'], 0) == 1} for x in matches]
            rec['beta_used'] = info['beta_used']
            if not m['visible_eligible']:
                rec['score_status'] = 'abstain_no_visible_eligible_objects'
            else:
                rec['score_status'] = 'scored'
        else:
            rec['score_status'] = 'abstain_' + info['status']
        sensors[clip.sensor] = rec
    out = {'id': cap.id, 'session': cap.session, 'split': cap.split,
           'radar_source': clips[0].source if clips else None,
           'video': {'fps': fps, 'frames': va['n_frames'], 'duration_s': T},
           'panes': [p.to_dict() for p in panes], 'sync': sync,
           'detector': {'name': backend.name, 'ms_per_frame': det['ms_per_frame'], 'peak_vram_mb': det['peak_vram_mb'],
                        'video_tracks': len(trks)},
           'sensors': sensors, 'elapsed_s': round(time.time() - t0, 1)}
    # viewer payload: tracked boxes per sampled frame + radar objects on the video clock
    out['viewer'] = viewer_payload(det, panes, clips, alpha, sensors, beta)
    write_json(OUT / f'{cap.id}.json', out)
    return out


def viewer_payload(det, panes, clips, alpha, sensors, beta):
    frames = []
    for fr in det['frames']:
        boxes = []
        for pi, entry in fr['panes'].items():
            for tr in entry.get('tracks', []):
                boxes.append({'pane': int(pi), 'id': f'P{pi}:{tr["id"]}', 'cls': tr['cls'], 'conf': tr['conf'],
                              'box': [round(v / 2, 1) for v in tr['box']]})        # pane-local, 960x540 composite space
        frames.append({'t': round(fr['t'], 3), 'boxes': boxes})
    matches = {}
    for s, rec in sensors.items():
        for m in rec.get('matches', []):
            matches[m['video']] = {'radar': m['radar'], 'confidence': round(m['confidence'], 3)}
    radar = {}
    for clip in clips:
        b = sensors.get(clip.sensor, {}).get('beta_used', beta)
        radar[clip.sensor] = {'t0': b, 'dt': alpha, 'n': len(clip.tracks)}
    return {'frames': frames, 'matches': matches, 'radar_clock': radar,
            'pane_boxes_960': [list(p.box) for p in panes]}


def summarize(results):
    rows = []
    for r in results:
        for s, rec in r['sensors'].items():
            rows.append({'id': r['id'], 'session': r['session'], 'split': r['split'], 'sensor': s,
                         'sync_status': r['sync']['status'],
                         'sync_refined_by_objects': rec.get('sync_refined_by_objects'), 'sync_mode': rec.get('sync_mode'),
                         'sigma_t_s': rec.get('sigma_t_used') if rec.get('sigma_t_used') is not None else r['sync'].get('sigma_t'),
                         'score_status': rec['score_status'], 'match_pct': rec.get('match_pct'),
                         'visible_eligible': rec.get('visible_eligible'), 'matched': rec.get('matched'),
                         'ghost_rate_pct': rec.get('ghost_rate_pct'),
                         'unmatched_video_possible_radar_miss': rec.get('unmatched_video_possible_radar_miss'),
                         'valid_detection_count_per_scan': rec['valid_detection_count_per_scan'],
                         'persistent_radar_tracks': rec['persistent_radar_tracks'],
                         'association_confidence': rec.get('association_confidence'),
                         'reference_target_matched': rec.get('reference_target_matched')})
    scored = [x for x in rows if x['score_status'] == 'scored']
    # ranking: match%, penalised by timing uncertainty and low confidence; abstained rows are listed, not ranked
    for x in scored:
        sig = x['sigma_t_s'] or 0.5
        x['rank_score'] = round((x['match_pct'] or 0) * (x['association_confidence'] or 0) ** 0.5 * math.exp(-sig), 2)
    rows.sort(key=lambda x: (x['score_status'] != 'scored', -(x.get('rank_score') or 0)))
    by_split = {}
    for sp in ('dev', 'heldout'):
        R = [r for r in results if r['split'] == sp]
        if not R:
            continue
        st = [r['sync']['status'] for r in R]
        by_split[sp] = {'captures': len(R),
                        'sync_status_counts': {k: st.count(k) for k in sorted(set(st))},
                        'sync_coverage_pct_stage1_ego': 100 * sum(s.startswith('synced') for s in st) / len(R),
                        'sync_coverage_pct_after_objects': 100 * sum(
                            r['sync']['status'].startswith('synced') or any(v.get('sync_refined_by_objects') for v in r['sensors'].values())
                            for r in R) / len(R),
                        'scored_sensor_rows': sum(1 for x in rows if x['split'] == sp and x['score_status'] == 'scored'),
                        'pane_labels': {r['id']: [p['label'] for p in r['panes']] for r in R}}
    return {'ranking': rows, 'summary': by_split}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--heldout', action='store_true')
    ap.add_argument('--ids', nargs='*')
    ap.add_argument('--no-pass2', action='store_true')
    a = ap.parse_args()
    caps = discover()
    if a.ids:
        sel = [c for c in caps if c.id in a.ids]
    else:
        sel = [c for c in caps if c.split == ('heldout' if a.heldout else 'dev')]
    backend = make_detector()
    import json as _json
    calp = OUT / 'pane_calibration.json'
    if (a.heldout or a.ids) and calp.is_file():
        gm.PANE_PRIOR.update({int(k): v for k, v in _json.loads(calp.read_text()).items()}); gm.PSI_BOUND = 10.0
    prior = vehicle_prior(caps, backend)
    print('vehicle prior', {k: (round(v['yaw_deg']), round(v['confidence'], 2)) for k, v in prior.items()}, flush=True)
    panes_by_session = {}
    results = []
    for c in sel:
        if c.session not in panes_by_session:
            panes_by_session[c.session] = session_panes(c.session, caps, backend, prior)
            print('session', c.session, [(p.index, p.label, None if p.yaw_deg is None else round(p.yaw_deg), p.confidence)
                                         for p in panes_by_session[c.session]], flush=True)
        r = process(c, panes_by_session[c.session], backend, caps)
        results.append(r)
        print(c.id, r['sync']['status'], {s: (v['score_status'], v.get('match_pct'), v.get('visible_eligible')) for s, v in r['sensors'].items()},
              f"{r['elapsed_s']}s", flush=True)
    if not a.heldout and not a.ids:
        cal = learn_pane_calibration(results)
        print('learned pane calibration (dev only)', cal, flush=True)
        if cal and not a.no_pass2:
            gm.PANE_PRIOR.clear(); gm.PANE_PRIOR.update(cal); gm.PSI_BOUND = 10.0
            results = [process(c, panes_by_session[c.session], backend, caps) for c in sel]
            for r in results:
                print('pass2', r['id'], {s: (v['score_status'], v.get('match_pct'), v.get('visible_eligible')) for s, v in r['sensors'].items()}, flush=True)
    path = OUT / ('metrics_heldout.json' if a.heldout else 'metrics.json')
    prev = {}
    write_json(path, {**prev, **summarize(results), 'detector': DETECTOR, 'det_step': DET_STEP})
    print('wrote', path)


if __name__ == '__main__':
    main()
