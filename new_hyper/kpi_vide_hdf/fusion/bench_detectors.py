"""Apples-to-apples detector + wrapper benchmark on DEV sessions only.

No human labels exist. Quality is measured with label-free proxies that are reported as such:
  cabin_boxes_per_frame     boxes the composite baseline puts in the cabin pane (all are non-targets)
  body_boxes_removed        raw boxes whose bottom-centre sits on the static ego-body mask
  flicker_rate              raw exterior boxes that never join a confirmed (>=3 hit) track
  consensus P/R             vs boxes found by >=2 of 3 strong reference runs (pseudo-GT, biased
                            toward those models; used only to compare variants relative to each other)
  ms_per_composite_frame, peak VRAM (torch allocated + nvidia-smi process total)
"""

from __future__ import annotations

import gc
import json
import subprocess
import sys
import time
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from fusion import detector_tracker as dt                       # noqa: E402
from fusion import stages                                       # noqa: E402
from fusion.common import OUT, discover, read_frames, write_json  # noqa: E402
from fusion.pane_classifier import cabin_score                  # noqa: E402

MODELS = Path('/media/pope/projecteo/models/radvid')
STEP = 4


def smi_mb() -> float:
    try:
        out = subprocess.run(['nvidia-smi', '--query-gpu=memory.used', '--format=csv,noheader,nounits'],
                             capture_output=True, text=True).stdout
        return float(out.strip().splitlines()[0])
    except Exception:
        return float('nan')


def make(name):
    if name.startswith('rfdetr-onnx'):
        _, _, size, prec = name.split('-')
        return dt.RfdetrOnnxBackend(str(MODELS / 'rfdetr_onnx' / size), prec)
    if name.startswith('rfdetr'):
        v = name.split('-')[1]
        return dt.RfdetrBackend(v)
    w, sz = name.split('@')
    return dt.YoloBackend(str(MODELS / f'{w}.pt'), imgsz=int(sz))


def run_variant(name, mode, caps, cache_frames):
    import torch
    backend = make(name)
    torch.cuda.reset_peak_memory_stats()
    base = smi_mb()
    per_cap, lat, smi_peak = {}, [], base
    for c in caps:
        frames, idx = cache_frames[c.id]
        va = stages.video_analysis(c)
        panes = va['panes']
        boxes_full = [tuple(2 * v for v in p.box) for p in panes]
        out = []
        if mode == 'composite':
            for i in range(0, len(frames), 4):
                t0 = time.perf_counter()
                dets = backend.predict(list(frames[i:i + 4]))
                lat.append((time.perf_counter() - t0) / len(dets))
                for d in dets:
                    rec = {}
                    for b in d:
                        cx, cy = (b[0] + b[2]) / 2, (b[1] + b[3]) / 2
                        for pi, (x, y, w, h) in enumerate(boxes_full):
                            if x <= cx < x + w and y <= cy < y + h:
                                rec.setdefault(pi, []).append([b[0] - x, b[1] - y, b[2] - x, b[3] - y, b[4], b[5]])
                    out.append({pi: np.array(v) for pi, v in rec.items()})
        else:
            for i in range(len(frames)):
                crops = [frames[i, y:y + h, x:x + w] for (x, y, w, h) in boxes_full]
                t0 = time.perf_counter()
                dets = backend.predict(crops)
                lat.append(time.perf_counter() - t0)
                out.append({pi: d for pi, d in enumerate(dets)})
            smi_peak = max(smi_peak, smi_mb())
        per_cap[c.id] = out
        smi_peak = max(smi_peak, smi_mb())
    res = {'ms_per_composite_frame': 1000 * float(np.mean(lat)), 'peak_vram_torch_mb': torch.cuda.max_memory_allocated() / 2 ** 20,
           'peak_vram_smi_total_mb': smi_peak, 'smi_idle_mb': base}
    del backend
    gc.collect(); torch.cuda.empty_cache()
    return res, per_cap


def postprocess(per_cap, caps, cabin_of):
    """Apply wrapper steps; returns proxy metrics and filtered exterior boxes per capture/frame."""
    tot = {'frames': 0, 'cabin_boxes': 0, 'raw_ext': 0, 'disc_removed': 0, 'body_removed': 0, 'kept': 0, 'in_tracks': 0}
    filtered = {}
    for c in caps:
        va = stages.video_analysis(c)
        panes = va['panes']
        trackers = {p.index: dt.ByteTrackLite() for p in panes}
        fl = []
        for fr in per_cap[c.id]:
            tot['frames'] += 1
            rec = {}
            for p in panes:
                d = np.asarray(fr.get(p.index, np.zeros((0, 6)))).reshape(-1, 6)
                if p.index == cabin_of[c.id]:
                    tot['cabin_boxes'] += len(d)
                    continue
                tot['raw_ext'] += len(d)
                big = type('P', (), {'box': tuple(2 * v for v in p.box), 'modality': p.modality})
                d1 = dt._filter_pane(d, big, None)
                tot['disc_removed'] += len(d) - len(d1)
                body = stages.session_body_masks(c.session, caps).get(p.index)
                d2 = dt._filter_pane(d1, big, body)
                tot['body_removed'] += len(d1) - len(d2)
                tot['kept'] += len(d2)
                tr = trackers[p.index].update(d2)
                tb = np.array([t['box'] for t in tr]).reshape(-1, 4)
                if len(d2) and len(tb):
                    tot['in_tracks'] += int((dt.iou(d2[:, :4], tb).max(1) > 0.5).sum())
                rec[p.index] = d2
            fl.append(rec)
        filtered[c.id] = fl
    f = max(tot['frames'], 1)
    return {'cabin_boxes_per_frame': tot['cabin_boxes'] / f, 'raw_exterior_boxes_per_frame': tot['raw_ext'] / f,
            'fisheye_disc_removed_per_frame': tot['disc_removed'] / f, 'body_mask_removed_per_frame': tot['body_removed'] / f,
            'kept_boxes_per_frame': tot['kept'] / f,
            'flicker_rate': 1 - tot['in_tracks'] / max(tot['kept'], 1)}, filtered


def consensus_pr(variant_f, refs_f, caps):
    tp = fp = fn = 0
    for c in caps:
        for i, rec in enumerate(variant_f[c.id]):
            for pi, d in rec.items():
                R = [refs[c.id][i].get(pi, np.zeros((0, 6))) for refs in refs_f]
                pool = np.concatenate([r[:, :4] for r in R if len(r)]) if any(len(r) for r in R) else np.zeros((0, 4))
                # consensus boxes: supported by >= 2 reference runs
                cons = []
                for b in pool:
                    votes = sum(1 for r in R if len(r) and dt.iou(b[None], r[:, :4]).max() > 0.5)
                    if votes >= 2 and not any(dt.iou(b[None], np.array(cons)).max() > 0.5 for _ in [0] if cons):
                        cons.append(b)
                cons = np.array(cons).reshape(-1, 4)
                if len(d) and len(cons):
                    m = dt.iou(d[:, :4], cons)
                    hit_d = m.max(1) > 0.5
                    hit_c = m.max(0) > 0.5
                    tp += int(hit_c.sum()); fn += int((~hit_c).sum()); fp += int((~hit_d).sum())
                else:
                    fn += len(cons); fp += len(d)
    return {'precision_vs_consensus': tp / max(tp + fp, 1), 'recall_vs_consensus': tp / max(tp + fn, 1)}


def main():
    caps = [c for c in discover() if c.split == 'dev']
    print('dev captures', len(caps), flush=True)
    cache_frames = {}
    for c in caps:
        f = read_frames(c.combined)
        idx = np.arange(0, len(f), STEP)
        cache_frames[c.id] = (f[idx], idx)
    variants = [('yolo26n@640', 'composite'), ('yolo26s@1280', 'composite'),
                ('yolo26n@640', 'pane'), ('yolo26s@640', 'pane'), ('yolo11s@640', 'pane'),
                ('yolo26s@960', 'pane'), ('yolo11s@960', 'pane')]
    for v in ('nano', 'base'):
        for prec in ('fp32', 'fp16'):
            f = MODELS / 'rfdetr_onnx' / v / ('model_fp16.onnx' if prec == 'fp16' else 'model.onnx')
            if f.is_file() and f.stat().st_size > 1e6 and '--no-rfdetr' not in sys.argv:
                variants.append((f'rfdetr-onnx-{v}-{prec}', 'pane'))
    raw = {}
    report = {'protocol': {'captures': [c.id for c in caps], 'frame_step': STEP, 'split': 'dev sessions only'}, 'variants': {}}
    for name, mode in variants:
        key = f'{name}|{mode}'
        print('running', key, flush=True)
        try:
            perf, per_cap = run_variant(name, mode, caps, cache_frames)
        except Exception as e:                                   # keep the benchmark going, log the failure
            report['variants'][key] = {'error': repr(e)[:300]}
            print('  failed', e, flush=True)
            continue
        raw[key] = per_cap
        report['variants'][key] = perf
        print('  ', perf, flush=True)
    # cabin pane per capture from the strongest pane run: person boxes covering > 6% of the pane
    ref_key = next(k for k in ('yolo26s@960|pane', 'yolo26s@640|pane') if k in raw)
    cabin_of, cabin_ev = {}, {}
    for c in caps:
        va = stages.video_analysis(c)
        scores = {}
        for p in va['panes']:
            area = (2 * p.box[2]) * (2 * p.box[3])
            fr_area = []
            for fr in raw[ref_key][c.id]:
                d = np.asarray(fr.get(p.index, np.zeros((0, 6)))).reshape(-1, 6)
                ppl = d[d[:, 5] == 0]
                fr_area.append(float(((ppl[:, 2] - ppl[:, 0]) * (ppl[:, 3] - ppl[:, 1])).max() / area) if len(ppl) else 0.0)
            scores[p.index] = cabin_score(fr_area, va['static_frac'].get(p.index))
        best = max(scores, key=scores.get)
        cabin_of[c.id] = best if scores[best] > 0.5 else -1
        cabin_ev[c.id] = scores
    report['cabin'] = {'pane_by_capture': cabin_of, 'scores': cabin_ev}
    filt = {}
    for key, per_cap in raw.items():
        cab = cabin_of if '|pane' in key else {c.id: -999 for c in caps}   # composite baseline: no exclusion
        proxy, filt[key] = postprocess(per_cap, caps, cab if '|pane' in key else {k: v for k, v in cabin_of.items()})
        if '|composite' in key:
            # baseline keeps cabin boxes as detections; report them as FPs
            proxy['note'] = 'composite baseline: cabin boxes counted (they are false targets)'
        report['variants'][key].update(proxy)
    refs = [k for k in ('yolo26s@960|pane', 'yolo11s@960|pane', 'rfdetr-onnx-base-fp32|pane', 'rfdetr-onnx-nano-fp32|pane') if k in filt][:3]
    if len(refs) >= 2:
        for key in filt:
            report['variants'][key].update(consensus_pr(filt[key], [filt[r] for r in refs], caps))
        report['consensus_refs'] = refs
    write_json(OUT / 'bench_detectors.json', report)
    print(json.dumps({k: {kk: (round(vv, 3) if isinstance(vv, float) else vv) for kk, vv in v.items()} for k, v in report['variants'].items()}, indent=1))


if __name__ == '__main__':
    main()
