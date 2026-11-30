"""Audit supplied clock anchors; this does not establish synchronization."""

import math
from numbers import Real


def audit_clock_anchors(anchors, *, scale, offset, tolerance_s):
    """Check explicit raw/video anchor pairs against an affine clock mapping.

    Inputs: two or more ordered (raw clock, video seconds) pairs, positive
    seconds-per-unit scale, seconds offset, and nonnegative residual tolerance.
    Outputs: signed residuals, maximum absolute residual and tolerance decision.
    Passing anchors do not prove that the pairing, clock, or calibration is real.
    """
    def finite(value):
        return not isinstance(value, bool) and isinstance(value, Real) and math.isfinite(value)

    if not all(finite(v) for v in (scale, offset, tolerance_s)) or scale <= 0 or tolerance_s < 0:
        raise ValueError('invalid clock mapping or tolerance')
    pairs = list(anchors)
    if len(pairs) < 2:
        raise ValueError('at least two anchors required')
    residuals = []
    previous_raw = previous_video = None
    for pair in pairs:
        if not isinstance(pair, (tuple, list)) or len(pair) != 2 or not all(finite(v) for v in pair):
            raise ValueError('anchors must contain finite numeric pairs')
        raw, video = pair
        if previous_raw is not None and (raw <= previous_raw or video <= previous_video):
            raise ValueError('both anchor clocks must be strictly increasing')
        residual = raw * scale + offset - video
        if not math.isfinite(residual):
            raise ValueError('clock conversion overflow')
        residuals.append(residual)
        previous_raw, previous_video = raw, video
    maximum = max(abs(value) for value in residuals)
    return {'anchor_count': len(pairs), 'residuals_s': residuals,
            'max_absolute_residual_s': maximum, 'within_tolerance': maximum <= tolerance_s}
