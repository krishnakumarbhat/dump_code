"""Conservative diagnostics for dark-gutter OpenCV composite frames."""

from collections.abc import Sequence

import cv2
import numpy as np


def _seams(dark_fraction: np.ndarray) -> list[tuple[int, int]]:
    """Find dark interior bands flanked by non-dark image regions."""
    n = len(dark_fraction)
    mask = dark_fraction >= .92
    transitions = np.flatnonzero(np.diff(np.r_[False, mask, False]))
    result = []
    margin = max(3, round(n * .02))
    for start, stop in zip(transitions[::2], transitions[1::2]):
        if not (n * .16 <= start < stop <= n * .84 and 1 <= stop - start <= n * .045):
            continue
        left, right = dark_fraction[start - margin:start], dark_fraction[stop:stop + margin]
        if float(np.mean(left)) < .72 and float(np.mean(right)) < .72:
            result.append((int(start), int(stop)))
    return result


def _candidate(frame: np.ndarray) -> list[tuple[float, float, float, float]] | None:
    """Return 2+2, 2+3 or 3+2 crop evidence from one frame, if unambiguous."""
    height, width = frame.shape[:2]
    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY) if frame.ndim == 3 else frame
    dark = gray <= 12
    dividers = _seams(dark.mean(axis=1))
    if len(dividers) != 1:
        return None
    y1, y2 = dividers[0]
    if not height * .32 <= (y1 + y2) / 2 <= height * .68:
        return None
    panes = []
    for top, bottom in ((0, y1), (y2, height)):
        borders = _seams(dark[top:bottom].mean(axis=0))
        if len(borders) not in (1, 2):
            return None
        left = 0
        for right, next_left in [*borders, (width, width)]:
            if right - left < width * .18:
                return None
            panes.append((left / width, top / height, right / width, bottom / height))
            left = next_left
    return panes if len(panes) in (4, 5) else None


def diagnose_pane_layout(frames: Sequence[np.ndarray]) -> dict:
    """Require stable borders in 3–12 OpenCV frames; never infer orientations."""
    if not 3 <= len(frames) <= 12:
        return {'layout': None, 'reason': 'need 3–12 sampled frames'}
    if any(not isinstance(frame, np.ndarray) or frame.dtype != np.uint8 or
           frame.ndim not in (2, 3) or min(frame.shape[:2]) < 72 or
           (frame.ndim == 3 and frame.shape[2] != 3) for frame in frames):
        raise ValueError('frames must be grayscale or BGR uint8, at least 72x72')
    if any(frame.shape[:2] != frames[0].shape[:2] for frame in frames):
        raise ValueError('all frames must have the same size')
    candidates = [_candidate(frame) for frame in frames]
    observed = [candidate for candidate in candidates if candidate is not None]
    if len(observed) < max(3, (3 * len(frames) + 3) // 4):
        return {'layout': None, 'reason': 'not enough frames with supported dark gutters'}
    if len({len(candidate) for candidate in observed}) != 1:
        return {'layout': None, 'reason': 'pane count is inconsistent across frames'}
    stack = np.asarray(observed)
    if np.max(np.ptp(stack, axis=0)) > .015:
        return {'layout': None, 'reason': 'pane boundaries are inconsistent across frames'}
    return {'layout': np.median(stack, axis=0).tolist(), 'support_frames': len(observed),
            'sampled_frames': len(frames), 'orientation': None}
