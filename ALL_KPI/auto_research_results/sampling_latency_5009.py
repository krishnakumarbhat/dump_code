"""Measure detection delay within full-rate positive runs, not ground-truth events."""

import math
from numbers import Real


def positive_run_delays(frames: list[tuple[float, bool]], sample_indices: list[int]) -> dict:
    """Return sampled-run delays and missed counts for full-rate detector output.

    Inputs are strictly increasing video-relative timestamps and Boolean detector
    presence, plus unique increasing indices of already selected video frames.
    Outputs include a delay for every hit run and a count of unobserved runs.
    These are detector-output delays, not object recall or inference latency.
    """
    if not frames:
        raise ValueError('frames must not be empty')
    previous = -1.0
    for timestamp, positive in frames:
        if (isinstance(timestamp, bool) or not isinstance(timestamp, Real) or
                not math.isfinite(timestamp) or timestamp < 0 or timestamp <= previous or
                type(positive) is not bool):
            raise ValueError('frames require strictly increasing nonnegative times and Boolean detections')
        previous = timestamp
    if (any(type(i) is not int or i < 0 or i >= len(frames) for i in sample_indices) or
            any(a >= b for a, b in zip(sample_indices, sample_indices[1:]))):
        raise ValueError('sample indices must be unique, increasing and in bounds')
    selected = set(sample_indices)
    delays = []
    runs = missed = 0
    start = None
    observed = False
    for i, (timestamp, positive) in enumerate(frames):
        if positive:
            if start is None:
                start = timestamp
                observed = False
                runs += 1
            if i in selected and not observed:
                delays.append(timestamp - start)
                observed = True
        elif start is not None:
            missed += not observed
            start = None
    if start is not None:
        missed += not observed
    return {'positive_runs': runs, 'observed_runs': len(delays), 'missed_runs': missed,
            'detection_delays_s': delays}
