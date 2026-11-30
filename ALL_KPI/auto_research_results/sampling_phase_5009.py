"""Measure sensitivity of sampled detector-positive runs to sampling phase.

This consumes existing full-rate detector output; it does not run a detector,
measure speed, or estimate object/event recall.
"""

import math
from numbers import Real


def phase_coverage(frames: list[tuple[float, bool]], *, fps: float, phases: list[float]) -> dict:
    """Count full-rate positive runs intersected by samples for each phase.

    Inputs: strictly increasing nonnegative presentation times and Boolean detector
    presence, a positive sampling rate, and offsets in seconds in [0, 1/fps).
    Select the first frame at or after each phase-aligned grid deadline; missed
    deadlines are skipped, not replayed. Outputs per-phase counts and coverage.
    """
    def finite(value: object) -> bool:
        return isinstance(value, Real) and not isinstance(value, bool) and math.isfinite(value)

    if not finite(fps) or fps <= 0 or not math.isfinite(1 / fps) or 1 / fps == 0:
        raise ValueError('fps must have a finite positive period')
    period = 1 / fps
    if not phases or any(not finite(p) or p < 0 or p >= period for p in phases):
        raise ValueError('phases must be nonempty and in [0, period)')
    if not frames:
        raise ValueError('frames must not be empty')
    previous = -1.0
    runs = []
    for i, (timestamp, present) in enumerate(frames):
        if not finite(timestamp) or timestamp < 0 or timestamp <= previous or type(present) is not bool:
            raise ValueError('frames require increasing nonnegative times and Boolean detections')
        previous = timestamp
        if present:
            if i == 0 or not frames[i - 1][1]:
                runs.append([])
            runs[-1].append(i)
    results = []
    for phase in phases:
        deadline = float(phase)
        selected = []
        for i, (timestamp, _) in enumerate(frames):
            if timestamp >= deadline:
                selected.append(i)
                # ponytail: practical timestamp ranges only; reject overflow rather than silently miscount.
                elapsed = (timestamp - phase) / period
                if not math.isfinite(elapsed):
                    raise ValueError('timestamp/period exceeds supported numeric range')
                deadline = phase + (math.floor(elapsed) + 1) * period
                if not math.isfinite(deadline) or deadline <= timestamp:
                    raise ValueError('sampling deadline exceeds floating-point resolution')
        selected_set = set(selected)
        hit = sum(any(i in selected_set for i in run) for run in runs)
        results.append({'phase_s': float(phase), 'sample_indices': selected,
                        'sampled_positive_runs': hit, 'positive_run_coverage': hit / len(runs) if runs else None})
    return {'full_frames': len(frames), 'positive_runs': len(runs), 'phases': results}
