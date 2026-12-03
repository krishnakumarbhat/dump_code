"""Detector backends + per-pane wrapper + ByteTrack-style tracker (own MIT-clean implementation).

Backends (same interface: predict(list[RGB]) -> list[[K,6] x1,y1,x2,y2,conf,cls_name_index]):
  YoloBackend    ultralytics YOLO11/YOLO26 (AGPL-3.0 - flag for org approval), FP16 on CUDA
  RfdetrBackend  RF-DETR Nano/Small (Apache-2.0), DINOv2 backbone, NMS-free, FP16 autocast
Wrapper modes:
  composite      whole 2x2 frame (old baseline)
  pane           per-pane native-resolution crops, cabin skipped, fisheye-disc + ego-body masking
  pane+track     pane + tracker; only confirmed tracks (>=3 hits) are emitted
"""

from __future__ import annotations

import time
from dataclasses import dataclass

import numpy as np
from scipy.optimize import linear_sum_assignment

CLASSES = ('person', 'bicycle', 'car', 'motorcycle', 'bus', 'truck')
COCO80 = {0: 0, 1: 1, 2: 2, 3: 3, 5: 4, 7: 5}           # ultralytics COCO-80 index -> CLASSES index
COCO91 = {1: 0, 2: 1, 3: 2, 4: 3, 6: 4, 8: 5}           # RF-DETR COCO category id -> CLASSES index


class YoloBackend:
    def __init__(self, weights: str, imgsz: int = 640, conf: float = 0.25, device: str = 'cuda'):
        from ultralytics import YOLO
        self.model, self.imgsz, self.conf, self.device = YOLO(weights, task='detect'), imgsz, conf, device
        self.name = f'{weights.rsplit("/", 1)[-1].removesuffix(".pt")}@{imgsz}'

    def predict(self, images: list) -> list:
        res = self.model.predict([im[..., ::-1] for im in images], imgsz=self.imgsz, conf=self.conf, device=self.device,
                                 half=self.device == 'cuda', classes=list(COCO80), verbose=False, max_det=100)
        out = []
        for r in res:
            b = r.boxes
            xy, cf, cl = b.xyxy.cpu().numpy(), b.conf.cpu().numpy(), b.cls.cpu().numpy().astype(int)
            out.append(np.array([[*xy[k], cf[k], COCO80[cl[k]]] for k in range(len(cf)) if cl[k] in COCO80]).reshape(-1, 6))
        return out


class RfdetrBackend:
    def __init__(self, variant: str = 'nano', conf: float = 0.35, resolution: int | None = None,
                 weights_dir: str = '/media/pope/projecteo/models/radvid'):
        import torch
        from rfdetr import RFDETRNano, RFDETRSmall
        cls = {'nano': RFDETRNano, 'small': RFDETRSmall}[variant]
        import os
        kw = {'resolution': resolution} if resolution else {}
        w = os.path.join(weights_dir, f'rf-detr-{variant}.pth')
        if os.path.isfile(w):
            kw['pretrain_weights'] = w
        self.model = cls(**kw)
        try:
            self.model.optimize_for_inference(dtype=torch.float16)
        except Exception:                                    # older/newer API: run with autocast instead
            pass
        self.conf, self.name, self.torch = conf, f'rfdetr-{variant}', torch

    def predict(self, images: list) -> list:
        from PIL import Image
        with self.torch.autocast('cuda', dtype=self.torch.float16):
            dets = self.model.predict([Image.fromarray(im) for im in images], threshold=self.conf)
        if not isinstance(dets, list):
            dets = [dets]
        out = []
        for d in dets:
            rows = [[*d.xyxy[k], d.confidence[k], COCO91[int(d.class_id[k])]] for k in range(len(d)) if int(d.class_id[k]) in COCO91]
            out.append(np.array(rows, float).reshape(-1, 6))
        return out


# ----------------------------------------------------------------------------- tracker
def iou(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    if len(a) == 0 or len(b) == 0:
        return np.zeros((len(a), len(b)))
    x1 = np.maximum(a[:, None, 0], b[None, :, 0]); y1 = np.maximum(a[:, None, 1], b[None, :, 1])
    x2 = np.minimum(a[:, None, 2], b[None, :, 2]); y2 = np.minimum(a[:, None, 3], b[None, :, 3])
    inter = np.clip(x2 - x1, 0, None) * np.clip(y2 - y1, 0, None)
    area = lambda z: (z[:, 2] - z[:, 0]) * (z[:, 3] - z[:, 1])
    return inter / (area(a)[:, None] + area(b)[None, :] - inter + 1e-9)


@dataclass
class _Trk:
    id: int
    box: np.ndarray
    vel: np.ndarray
    cls: int
    conf: float
    hits: int = 1
    miss: int = 0


class ByteTrackLite:
    """Two-stage IoU association (high then low confidence), constant-velocity box prediction."""

    def __init__(self, high=0.45, low=0.15, iou_gate=0.25, max_miss=4, min_hits=3):
        self.high, self.low, self.gate, self.max_miss, self.min_hits = high, low, iou_gate, max_miss, min_hits
        self.trks: list[_Trk] = []
        self.next_id = 0

    def update(self, dets: np.ndarray) -> list[dict]:
        for t in self.trks:
            t.box = t.box + t.vel
        hi, lo = dets[dets[:, 4] >= self.high], dets[(dets[:, 4] >= self.low) & (dets[:, 4] < self.high)]
        pool = list(range(len(self.trks)))
        for stage, D in ((0, hi), (1, lo)):
            if not len(D) or not pool:
                if stage == 0:
                    unmatched_hi = list(range(len(D)))
                continue
            T = np.array([self.trks[i].box for i in pool])
            cost = 1 - iou(T, D[:, :4])
            r, c = linear_sum_assignment(cost)
            used_t, used_d = set(), set()
            for a, b in zip(r, c):
                if cost[a, b] <= 1 - self.gate:
                    t = self.trks[pool[a]]
                    nb = D[b, :4]
                    t.vel = 0.6 * t.vel + 0.4 * (nb - (t.box - t.vel))
                    t.box, t.conf, t.cls = nb, float(D[b, 4]), int(D[b, 5])
                    t.hits += 1
                    t.miss = 0
                    used_t.add(pool[a]); used_d.add(b)
            pool = [i for i in pool if i not in used_t]
            if stage == 0:
                unmatched_hi = [k for k in range(len(D)) if k not in used_d]
        for i in pool:
            self.trks[i].miss += 1
        for k in unmatched_hi if len(hi) else []:
            self.trks.append(_Trk(self.next_id, hi[k, :4].copy(), np.zeros(4), int(hi[k, 5]), float(hi[k, 4])))
            self.next_id += 1
        self.trks = [t for t in self.trks if t.miss <= self.max_miss]
        return [{'id': t.id, 'box': t.box.tolist(), 'cls': CLASSES[t.cls], 'conf': round(t.conf, 3),
                 'vel': t.vel.tolist(), 'hits': t.hits}
                for t in self.trks if t.hits >= self.min_hits and t.miss == 0]


# ----------------------------------------------------------------------------- wrapper
def run_detection(frames_rgb: np.ndarray, times: np.ndarray, panes: list, backend, mode: str,
                  masks: dict | None = None, batch: int = 4) -> dict:
    """frames_rgb: [N,H,W,3] full composite at native res. panes: list of Pane (box in this res).
    Returns per-frame results + timing. Boxes are in full-frame pixel coordinates."""
    import torch
    N = len(frames_rgb)
    lat, results = [], []
    if torch.cuda.is_available():
        torch.cuda.reset_peak_memory_stats()
    if mode == 'composite':
        for i in range(0, N, batch):
            t0 = time.perf_counter()
            dets = backend.predict(list(frames_rgb[i:i + batch]))
            lat.append((time.perf_counter() - t0) / len(dets))
            for k, d in enumerate(dets):
                results.append({'t': float(times[i + k]), 'raw': d.tolist(), 'pane_of': [_pane_of(b, panes) for b in d]})
        return {'frames': results, 'ms_per_frame': 1000 * float(np.mean(lat)), 'peak_vram_mb': _vram()}

    ext = [p for p in panes if p.role == 'EXTERIOR']
    trackers = {p.index: ByteTrackLite() for p in ext}
    for i in range(N):
        crops = [frames_rgb[i, p.box[1]:p.box[1] + p.box[3], p.box[0]:p.box[0] + p.box[2]] for p in ext]
        t0 = time.perf_counter()
        dets = backend.predict(crops) if crops else []
        lat.append(time.perf_counter() - t0)
        fr = {'t': float(times[i]), 'panes': {}}
        for p, d in zip(ext, dets):
            d = _filter_pane(d, p, masks.get(p.index) if masks else None)
            entry = {'raw': d.tolist()}
            if mode == 'pane+track':
                entry['tracks'] = trackers[p.index].update(d)
            fr['panes'][p.index] = entry
        results.append(fr)
    return {'frames': results, 'ms_per_frame': 1000 * float(np.mean(lat)), 'peak_vram_mb': _vram()}


def _filter_pane(d: np.ndarray, pane, body: np.ndarray | None) -> np.ndarray:
    if not len(d):
        return d
    w, h = pane.box[2], pane.box[3]
    cx, cy = (d[:, 0] + d[:, 2]) / 2, (d[:, 1] + d[:, 3]) / 2
    keep = np.ones(len(d), bool)
    if pane.modality == 'fisheye':
        keep &= ((cx - w / 2) / (w * 0.46)) ** 2 + ((cy - h / 2) / (h * 0.53)) ** 2 < 1
    if body is not None:
        bh, bw = body.shape
        integ = np.pad(body.astype(np.float32), ((1, 0), (1, 0))).cumsum(0).cumsum(1)
        sx, sy = bw / w, bh / h
        for k in range(len(d)):
            x1, y1 = int(np.clip(d[k, 0] * sx, 0, bw - 1)), int(np.clip(d[k, 1] * sy, 0, bh - 1))
            x2, y2 = int(np.clip(d[k, 2] * sx, x1 + 1, bw)), int(np.clip(d[k, 3] * sy, y1 + 1, bh))
            frac = (integ[y2, x2] - integ[y1, x2] - integ[y2, x1] + integ[y1, x1]) / max((x2 - x1) * (y2 - y1), 1)
            if frac > 0.5:
                keep[k] = False
    keep &= (d[:, 2] - d[:, 0]) < 0.9 * w
    keep &= ~((d[:, 3] > 0.9 * h) & ((d[:, 2] - d[:, 0]) > 0.45 * w))   # ego-body-sized box at pane bottom                                # pane-filling boxes = artefacts
    return d[keep]


def _pane_of(b, panes) -> int:
    cx, cy = (b[0] + b[2]) / 2, (b[1] + b[3]) / 2
    for p in panes:
        x, y, w, h = p.box
        if x <= cx < x + w and y <= cy < y + h:
            return p.index
    return -1


def _vram() -> float:
    try:
        import torch
        return torch.cuda.max_memory_allocated() / 2 ** 20 if torch.cuda.is_available() else 0.0
    except Exception:
        return 0.0


class RfdetrOnnxBackend:
    """RF-DETR via ONNX Runtime CUDA (onnx-community export, Apache-2.0). No PyTorch, no nvcc.
    Outputs follow the HF export: logits [B,Q,C] (sigmoid), pred_boxes [B,Q,4] cxcywh normalised."""

    def __init__(self, model_dir: str, variant: str = 'fp32', conf: float = 0.4):
        import json
        import os
        import onnxruntime as ort
        name = 'model_fp16.onnx' if variant == 'fp16' else 'model.onnx'
        so = ort.SessionOptions()
        so.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
        self.sess = ort.InferenceSession(os.path.join(model_dir, name), so,
                                         providers=['CUDAExecutionProvider', 'CPUExecutionProvider'])
        pp = json.load(open(os.path.join(model_dir, 'preprocessor_config.json')))
        cfg = json.load(open(os.path.join(model_dir, 'config.json')))
        size = pp.get('size', {})
        self.hw = (size.get('height', 384), size.get('width', 384))
        self.mean = np.array(pp.get('image_mean', [0.485, 0.456, 0.406]), np.float32)
        self.std = np.array(pp.get('image_std', [0.229, 0.224, 0.225]), np.float32)
        id2label = {int(k): v for k, v in cfg['id2label'].items()}
        want = {'person': 0, 'bicycle': 1, 'car': 2, 'motorcycle': 3, 'bus': 4, 'truck': 5}
        self.map = {k: want[v] for k, v in id2label.items() if v in want}
        inp = self.sess.get_inputs()[0]
        self.inp, self.fp16 = inp.name, 'float16' in inp.type
        self.out_names = [o.name for o in self.sess.get_outputs()]
        self.conf, self.name = conf, f'rfdetr-onnx-{os.path.basename(model_dir)}-{variant}'

    def predict(self, images: list) -> list:
        import cv2
        out = []
        for im in images:
            H, W = im.shape[:2]
            x = cv2.resize(im, (self.hw[1], self.hw[0]), interpolation=cv2.INTER_LINEAR).astype(np.float32) / 255.0
            x = ((x - self.mean) / self.std).transpose(2, 0, 1)[None]
            res = dict(zip(self.out_names, self.sess.run(None, {self.inp: x.astype(np.float16 if self.fp16 else np.float32)})))
            logits = res.get('logits', list(res.values())[0])[0].astype(np.float32)
            boxes = res.get('pred_boxes', list(res.values())[1])[0].astype(np.float32)
            prob = 1 / (1 + np.exp(-logits))
            cls = prob.argmax(1)
            sc = prob[np.arange(len(cls)), cls]
            rows = []
            for q in np.nonzero(sc >= self.conf)[0]:
                c = int(cls[q])
                if c not in self.map:
                    continue
                cx, cy, bw, bh = boxes[q]
                rows.append([(cx - bw / 2) * W, (cy - bh / 2) * H, (cx + bw / 2) * W, (cy + bh / 2) * H, float(sc[q]), self.map[c]])
            out.append(np.array(rows, float).reshape(-1, 6))
        return out
