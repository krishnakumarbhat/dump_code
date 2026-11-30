"""Fit a capture clock only from independently verified cross-sensor landmarks.

Landmarks are (radar scan index, video presentation timestamp in seconds).
The caller must supply a meaningful residual tolerance in seconds; this module
does not infer timing from frame counts or certify landmark provenance.
"""

import math
from itertools import combinations, islice
from numbers import Integral, Real


def fit_capture_clock(landmarks, *, max_residual_seconds):
    """Fit a positive affine clock; return evidence or an unavailable reason.

    Inputs: verified scan/PTS pairs and an explicitly chosen residual tolerance.
    Outputs: a dictionary with fit coefficients, residuals and inlier interval,
    or an unavailable result. At least three and a strict majority must agree.
    """
    def unavailable(reason):
        return {"available": False, "reason": reason}

    if (isinstance(max_residual_seconds, bool) or
            not isinstance(max_residual_seconds, Real) or
            not math.isfinite(max_residual_seconds) or max_residual_seconds <= 0):
        return unavailable("invalid residual tolerance")
    try:
        points = list(islice(landmarks, 101))
    except (TypeError, ValueError):
        return unavailable("invalid landmarks")
    # ponytail: bound the exhaustive consensus search; use a scalable robust
    # estimator if more than 100 independently verified landmarks are needed.
    if len(points) < 3 or len(points) > 100:
        return unavailable("need 3 to 100 landmarks")
    clean = []
    for point in points:
        if not isinstance(point, (tuple, list)) or len(point) != 2:
            return unavailable("invalid landmark")
        scan, pts = point
        if (isinstance(scan, bool) or not isinstance(scan, Integral) or not 0 <= scan <= 2**53 or
                isinstance(pts, bool) or not isinstance(pts, Real) or
                not math.isfinite(pts) or pts < 0):
            return unavailable("invalid landmark")
        clean.append((int(scan), float(pts)))
    if len({x for x, _ in clean}) != len(clean):
        return unavailable("duplicate scan index")

    best = set()
    support = 0
    for (x1, y1), (x2, y2) in combinations(clean, 2):
        slope = (y2 - y1) / (x2 - x1)
        if not math.isfinite(slope) or slope <= 0:
            continue
        inliers = frozenset(i for i, (x, y) in enumerate(clean)
                            if abs((y - y1) - slope * (x - x1)) <= max_residual_seconds)
        if len(inliers) > support:
            support, best = len(inliers), {inliers}
        elif len(inliers) == support:
            best.add(inliers)
    if support < 3 or support * 2 <= len(clean):
        return unavailable("insufficient consensus")
    if len(best) != 1:
        return unavailable("ambiguous consensus")
    inliers = next(iter(best))
    selected = [clean[i] for i in sorted(inliers)]
    mean_x = sum(x for x, _ in selected) / support
    mean_y = sum(y for _, y in selected) / support
    variance = sum((x - mean_x) ** 2 for x, _ in selected)
    if not variance:
        return unavailable("degenerate landmarks")
    slope = sum((x - mean_x) * (y - mean_y) for x, y in selected) / variance
    intercept = mean_y - slope * mean_x
    if not math.isfinite(slope) or slope <= 0 or not math.isfinite(intercept):
        return unavailable("invalid fit")
    residuals = [y - (intercept + slope * x) for x, y in clean]
    if (not all(math.isfinite(r) for r in residuals) or
            any(abs(residuals[i]) > max_residual_seconds for i in inliers) or
            any(abs(residuals[i]) <= max_residual_seconds for i in range(len(clean)) if i not in inliers)):
        return unavailable("unstable consensus")
    return {"available": True, "seconds_per_scan": slope, "intercept_seconds": intercept,
            "valid_scan_interval": (min(x for x, _ in selected), max(x for x, _ in selected)),
            "inlier_indices": sorted(inliers), "residuals_seconds": residuals,
            "max_inlier_residual_seconds": max(abs(residuals[i]) for i in inliers),
            "landmark_count": len(clean), "tolerance_seconds": max_residual_seconds}


def scan_to_video_pts(fit, scan):
    """Map an integer scan inside the evidence interval, otherwise return None."""
    if not fit.get("available") or isinstance(scan, bool) or not isinstance(scan, Integral):
        return None
    low, high = fit["valid_scan_interval"]
    if not low <= scan <= high:
        return None
    return fit["intercept_seconds"] + fit["seconds_per_scan"] * scan
