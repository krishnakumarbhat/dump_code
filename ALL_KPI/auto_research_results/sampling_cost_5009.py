"""Account for recorded detector-call costs under the existing sampling schedule.

This sums per-frame measurements from one full-rate run; it does not rerun a
detector, measure end-to-end wall time, or establish object/event recall.
"""

import math
from numbers import Real

from ALL_KPI.auto_research_results.sampling_5009 import compare_sampling


def sampling_cost(frames: list[tuple[float, bool]], detector_seconds: list[float], *, fps: float = 2.0) -> dict:
    """Sum measured per-frame detector costs for full and sampled frame sets.

    Inputs: video-relative (timestamp, detector-positive) frames, one finite
    nonnegative detector-call duration per frame, and the sampling rate.
    Outputs: sampling statistics, cost sums and their ratio (None if full cost
    is zero). The subset sum is a counterfactual, not a measured second run.
    """
    if len(detector_seconds) != len(frames) or any(
        isinstance(value, bool) or not isinstance(value, Real) or not math.isfinite(value) or value < 0
        for value in detector_seconds
    ):
        raise ValueError('detector_seconds must contain one finite nonnegative duration per frame')
    result = compare_sampling(frames, fps=fps)
    try:
        full = math.fsum(detector_seconds)
        sampled = math.fsum(detector_seconds[index] for index in result['sample_indices'])
    except OverflowError as exc:
        raise ValueError('total detector duration overflow') from exc
    return {**result, 'full_detector_s': full, 'sampled_detector_s_estimate': sampled,
            'sampled_fraction_of_detector_cost': sampled / full if full else None}
