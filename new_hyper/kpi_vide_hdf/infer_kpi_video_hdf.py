"""Run local YOLO detection on the first 15 captures, never on held-out videos."""

import hashlib
import argparse
import json
import math
import os
import tempfile
from pathlib import Path
from time import perf_counter

os.environ['YOLO_OFFLINE'] = 'true'
os.environ['YOLO_AUTOINSTALL'] = 'false'
os.environ['YOLO_CONFIG_DIR'] = str(Path.home() / 'AppData/Local/Temp/opencode/hpcc-cv-pilot/config')

import cv2
import torch
import ultralytics

VIEW = Path.home() / 'Desktop/kpi_vide_hdf'
DATA = Path.home() / 'Desktop/data_dir'
WEIGHTS = Path.home() / 'AppData/Local/Temp/opencode/hpcc-cv-pilot/yolo26n.pt'


def sha256(path: Path) -> str:
    """Return a file's SHA-256 without loading it into memory."""
    with path.open('rb') as handle:
        return hashlib.file_digest(handle, 'sha256').hexdigest()


def detect(video: Path, model) -> list:
    """Decode the full video once and infer on frames sampled at two hertz."""
    capture = cv2.VideoCapture(str(video), cv2.CAP_FFMPEG)
    frames, previous, next_sample = [], -1.0, 0.0
    try:
        if not capture.isOpened():
            raise ValueError('video could not be decoded')
        while capture.grab():
            pts = capture.get(cv2.CAP_PROP_POS_MSEC) / 1000
            if not math.isfinite(pts) or pts <= previous:
                raise ValueError('non-increasing presentation timestamp')
            previous = pts
            if pts + 1e-8 < next_sample:
                continue
            next_sample = (math.floor((pts + 1e-8) * 2) + 1) / 2
            ok, image = capture.retrieve()
            if not ok:
                raise ValueError('sampled frame decode failed')
            result = model.predict(image, imgsz=640, rect=False, device='cpu',
                                   conf=0.25, classes=[0, 1, 2, 3, 5, 7], max_det=100, verbose=False)[0]
            if result.boxes is None:
                raise ValueError('model returned no detection object')
            boxes = []
            for xy, confidence, cls in zip(result.boxes.xyxyn.cpu().tolist(), result.boxes.conf.cpu().tolist(), result.boxes.cls.cpu().tolist()):
                if all(math.isfinite(x) for x in xy + [confidence]) and 0 <= xy[0] < xy[2] <= 1 and 0 <= xy[1] < xy[3] <= 1:
                    boxes.append([*xy, confidence, int(cls)])
            frames.append({'time': pts, 'boxes': boxes})
    finally:
        capture.release()
    if not frames:
        raise ValueError('no frames sampled')
    return frames


def main() -> None:
    """Run analysis captures or one explicitly requested held-out capture."""
    parser = argparse.ArgumentParser()
    parser.add_argument('--test-id', help='explicitly run a single held-out capture')
    args = parser.parse_args()
    document = json.loads((VIEW / 'report.json').read_text(encoding='utf-8'))
    captures = document['captures']
    if len(captures) != 21 or [x['id'] for x in captures] != sorted(x['id'] for x in captures):
        raise ValueError('expected 21 ordered captures')
    if any((row['split'] == 'analysis') != (i < 15) for i, row in enumerate(captures)):
        raise ValueError('refusing an incorrect 15/6 split')
    if not WEIGHTS.is_file():
        raise FileNotFoundError('local model checkpoint not found')
    weight_hash = sha256(WEIGHTS)
    torch.set_num_threads(4)
    model = ultralytics.YOLO(str(WEIGHTS), task='detect')
    output = VIEW / 'detections'
    output.mkdir(exist_ok=True)
    selected = captures[:15] if args.test_id is None else [x for x in captures[15:] if x['id'] == args.test_id]
    if not selected:
        raise ValueError('test-id is not a held-out capture')
    for row in selected:
        relative = row['video'].removeprefix('/data/')
        source = (DATA / relative).resolve(strict=True)
        if not source.is_relative_to(DATA.resolve()):
            raise ValueError('video path escapes dataset')
        manifest = json.loads((DATA / row['id'] / 'manifest.json').read_text(encoding='utf-8'))
        asset = relative.removeprefix(row['id'] + '/')
        entries = [item for item in manifest['files'] if item['asset'] == asset]
        if len(entries) != 1 or sha256(source) != entries[0]['sha256']:
            raise ValueError('video checksum mismatch')
        target = output / (row['id'] + '.json')
        if target.is_file():
            prior = json.loads(target.read_text(encoding='utf-8'))
            if prior.get('video_sha256') == entries[0]['sha256'] and prior.get('model_sha256') == weight_hash:
                print(row['id'], 'verified existing detection output', flush=True)
                continue
            raise ValueError('existing detection output has a different identity; refusing overwrite')
        start = perf_counter()
        frames = detect(source, model)
        if sha256(source) != entries[0]['sha256']:
            raise ValueError('video changed during inference')
        result = {'id': row['id'], 'status': 'complete', 'video_sha256': entries[0]['sha256'],
                  'model': 'YOLO26n pretrained COCO', 'model_sha256': weight_hash,
                  'ultralytics_version': ultralytics.__version__, 'opencv_version': cv2.__version__,
                  'sample_fps': 2, 'confidence_threshold': 0.25, 'classes': [0, 1, 2, 3, 5, 7],
                  'layout': 'whole composite frame; pane geometry and orientation unknown',
                  'elapsed_seconds': round(perf_counter() - start, 3), 'frames': frames}
        fd, tmp = tempfile.mkstemp(prefix='.detection-', suffix='.json', dir=output)
        try:
            with os.fdopen(fd, 'w', encoding='utf-8') as stream:
                json.dump(result, stream, allow_nan=False, separators=(',', ':'))
            os.replace(tmp, target)
        finally:
            if os.path.exists(tmp):
                os.unlink(tmp)
        print(row['id'], len(frames), 'sampled frames;', sum(len(f['boxes']) for f in frames), 'boxes;', result['elapsed_seconds'], 'seconds', flush=True)
    print('Completed', len(selected), 'explicitly selected capture(s).', flush=True)


if __name__ == '__main__':
    main()
