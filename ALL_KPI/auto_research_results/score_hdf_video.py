"""Score paired HDF/video locally using calibrated image projections and YOLO26n."""

import argparse
from bisect import bisect_left, bisect_right
import json
import math
from pathlib import Path
from time import perf_counter
from typing import Any

import cv2
import h5py
import numpy as np

from radar_video_score import score


def load_panes(path: Path | None) -> list[tuple[float, float, float, float]]:
    """Read non-overlapping normalized pane rectangles; default to the full frame."""
    if path is None:
        return [(0., 0., 1., 1.)]
    values = json.loads(path.read_text(encoding='utf-8'))
    if not isinstance(values, list) or not 1 <= len(values) <= 5:
        raise ValueError('panes must be a list of 1–5 rectangles')
    panes: list[tuple[float, float, float, float]] = []
    for row in values:
        if not isinstance(row, list) or len(row) != 4 or any(type(v) not in (int, float) for v in row):
            raise ValueError('each pane must be [left, top, right, bottom]')
        x1, y1, x2, y2 = map(float, row)
        if not (0 <= x1 < x2 <= 1 and 0 <= y1 < y2 <= 1):
            raise ValueError('pane must have nonzero area within normalized frame')
        if any(max(x1, a) < min(x2, c) and max(y1, b) < min(y2, d) for a, b, c, d in panes):
            raise ValueError('panes must not overlap')
        panes.append((x1, y1, x2, y2))
    return panes


def detect_video(video: Path, model: Any, panes: list[tuple[float, float, float, float]], *,
                 sample_fps: float, max_seconds: float, video_start_s: float, device: str,
                 single_pane_batch: bool = False) -> list[dict]:
    """Decode once, infer on sampled pane crops, return boxes in composite coordinates."""
    capture = cv2.VideoCapture(str(video.resolve()), cv2.CAP_FFMPEG)
    frames: list[dict] = []
    previous = -1.
    next_sample = 0.
    try:
        if not capture.isOpened():
            raise ValueError('could not open video via OpenCV FFmpeg backend')
        while capture.grab():
            timestamp = capture.get(cv2.CAP_PROP_POS_MSEC) / 1000.
            if not math.isfinite(timestamp) or timestamp <= previous:
                raise ValueError('video has missing or non-increasing presentation timestamps')
            previous = timestamp
            if timestamp >= max_seconds:
                break
            if timestamp + 1e-8 < next_sample:
                continue
            next_sample = (math.floor((timestamp + 1e-8) * sample_fps) + 1) / sample_fps
            success, image = capture.retrieve()
            if not success:
                raise ValueError('could not decode a sampled frame')
            height, width = image.shape[:2]
            pixel_panes = [(round(a * width), round(b * height), round(c * width), round(d * height))
                           for a, b, c, d in panes]
            if any(x2 <= x1 or y2 <= y1 for x1, y1, x2, y2 in pixel_panes):
                raise ValueError('a pane is smaller than one pixel in the decoded video')
            crops = [image[y1:y2, x1:x2] for x1, y1, x2, y2 in pixel_panes]
            options = dict(imgsz=640, rect=False, device=device, classes=[2, 3, 5, 7], max_det=100, verbose=False)
            results = ([model.predict(crop, **options)[0] for crop in crops] if single_pane_batch
                       else model.predict(crops, **options))
            if len(results) != len(crops):
                raise ValueError('detector did not return one result per pane')
            boxes = []
            for result, (a, b, c, d) in zip(results, pixel_panes, strict=True):
                if result.boxes is None:
                    raise ValueError('checkpoint is not a detection model')
                for x1, y1, x2, y2 in result.boxes.xyxyn.cpu().tolist():
                    if not (0 <= x1 < x2 <= 1 and 0 <= y1 < y2 <= 1):
                        continue
                    boxes.append([(a + x1 * (c - a)) / width, (b + y1 * (d - b)) / height,
                                  (a + x2 * (c - a)) / width, (b + y2 * (d - b)) / height])
            frames.append({'timestamp_s': timestamp + video_start_s, 'boxes': boxes})
    finally:
        capture.release()
    if not frames:
        raise ValueError('no sampled video frames')
    return frames


def sampled_radar(path: Path, clock_key: str, points_key: str, video: list[dict], tolerance: float,
                  panes: list[tuple[float, float, float, float]]) -> tuple[list[dict], list[dict]]:
    """Pair video and HDF rows chronologically; omit padding and flag off-pane points."""
    with h5py.File(path, 'r') as handle:
        clock, points = handle[clock_key], handle[points_key]
        if not isinstance(clock, h5py.Dataset) or not isinstance(points, h5py.Dataset):
            raise ValueError('clock and projections must be HDF datasets')
        if (len(clock.shape) != 1 or not 0 < clock.shape[0] <= 1_000_000 or
                len(points.shape) != 3 or points.shape[0] != clock.shape[0] or points.shape[2] != 2 or
                points.shape[1] > 4096 or clock.dtype.kind not in 'iuf' or points.dtype.kind not in 'iuf'):
            raise ValueError('expected clock [frames] and numeric projections [frames, objects, 2]')
        timestamps = np.asarray(clock[:], dtype=float)
        if not np.isfinite(timestamps).all() or not (np.diff(timestamps) > 0).all():
            raise ValueError('HDF clock must be finite and strictly increasing in seconds')
        times = [frame['timestamp_s'] for frame in video]
        if not all(math.isfinite(t) for t in times) or any(a >= b for a, b in zip(times, times[1:])):
            raise ValueError('sampled video timestamps must be finite and strictly increasing')
        radar, aligned_video = [], []
        cursor = 0
        # ponytail: one calibrated composite projection per observation; overlapping
        # candidate projections require a track-aware matcher to avoid double counting.
        for i, t in enumerate(times):
            low = bisect_left(timestamps, t - tolerance, lo=cursor)
            high = bisect_right(timestamps, t + tolerance, lo=low)
            if low == high:
                continue
            # Use nearest within rows that no later sample can use. If all rows
            # are shared, assign the earliest to preserve chronological coverage.
            exclusive = high if i + 1 == len(times) else bisect_left(timestamps, times[i + 1] - tolerance, low, high)
            exclusive = max(low + 1, exclusive)
            midpoint = bisect_left(timestamps, t, low, exclusive)
            k = min((max(low, midpoint - 1), min(exclusive - 1, midpoint)),
                    key=lambda n: (abs(timestamps[n] - t), n))
            cursor = k + 1
            projected = []
            for x, y in np.asarray(points[k], dtype=float):
                if np.isnan(x) and np.isnan(y):
                    continue  # Explicit padding, not a sensor observation.
                if not (math.isfinite(x) and math.isfinite(y)):
                    raise ValueError('invalid projection: use finite coordinates or [NaN, NaN] padding')
                if any(a <= x <= c and b <= y <= d for a, b, c, d in panes):
                    projected.append([float(x), float(y)])
                else:
                    projected.append([-1., -1.])
            # Use the paired video timestamp as the scoring key after enforcing
            # the real timestamp gate above, so scoring cannot rematch frames.
            radar.append({'timestamp_s': t, 'points': projected})
            aligned_video.append(video[i])
    return radar, aligned_video


def main() -> None:
    """Read local paths, run a bounded video pilot, and emit the aggregate JSON score."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--video', type=Path, required=True)
    parser.add_argument('--hdf', type=Path, action='append', required=True)
    parser.add_argument('--weights', type=Path, required=True, help='approved local YOLO26n .pt or .onnx')
    parser.add_argument('--panes', type=Path, help='normalized composite rectangles JSON')
    parser.add_argument('--clock-key', required=True, help='HDF timestamps in seconds, same domain as video start')
    parser.add_argument('--points-key', required=True, help='calibrated normalized composite x,y projections')
    parser.add_argument('--video-start-s', required=True, type=float, help='video zero in HDF clock domain')
    parser.add_argument('--sample-fps', type=float, default=2.)
    parser.add_argument('--max-seconds', type=float, default=30.)
    parser.add_argument('--max-time-delta', type=float, default=.1)
    parser.add_argument('--device', default='cpu')
    args = parser.parse_args()
    if (not math.isfinite(args.video_start_s) or not 0 < args.sample_fps <= 10 or
            not 0 < args.max_seconds <= 60 or not 0 < args.max_time_delta <= .5):
        parser.error('require finite clock offset, 0 < FPS <= 10, duration <= 60s and tolerance <= 0.5s')
    if args.weights.suffix.lower() not in {'.pt', '.onnx'} or not all(
        path.is_file() for path in [args.weights, args.video, *args.hdf]
    ):
        parser.error('weights, video and HDF inputs must be existing local files')
    import ultralytics

    try:
        panes = load_panes(args.panes)
        start = perf_counter()
        model = ultralytics.YOLO(str(args.weights.resolve()), task='detect')
        frames = detect_video(args.video, model, panes, sample_fps=args.sample_fps,
                              max_seconds=args.max_seconds, video_start_s=args.video_start_s, device=args.device,
                              single_pane_batch=args.weights.suffix.lower() == '.onnx')
        inference_seconds = perf_counter() - start
        comparisons = []
        for index, hdf in enumerate(args.hdf, 1):
            radar, aligned_video = sampled_radar(hdf, args.clock_key, args.points_key, frames, args.max_time_delta, panes)
            result = score(radar, aligned_video, max_time_delta=0.)
            result['sampled_point_coverage'] = result.pop('coverage')
            comparisons.append({'hdf_input': index, 'aligned_video_frames': len(aligned_video), **result})
    except (OSError, KeyError, ValueError, RuntimeError) as exc:
        parser.exit(2, f'Scoring failed: {exc}\n')
    print(json.dumps({'sampled_video_frames': len(frames), 'opencv_version': cv2.__version__,
                      'ultralytics_version': ultralytics.__version__,
                      'video_decode_and_detect_seconds': round(inference_seconds, 3), 'comparisons': comparisons},
                     indent=2, allow_nan=False))


if __name__ == '__main__':
    main()
