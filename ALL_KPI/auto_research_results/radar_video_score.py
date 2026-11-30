"""Score radar projections against video detections, not radar ghost targets.

Coordinates use the same calibrated normalized composite frame. A radar point
is eligible evidence only when it lies in [0, 1]² and has a paired video frame.
Frames are paired one-to-one within the temporal gate; points and containing
boxes are then paired one-to-one. The score is 100 * matched / eligible, or
None when no eligible evidence exists. Coverage is eligible / all radar points,
or None when there are no radar points. Outside-view and temporally unpaired
points are reported separately and never counted as detection failures.
"""

import math
from numbers import Real


def _number(value):
    """Validate a finite real number and return it as a float."""
    if isinstance(value, bool) or not isinstance(value, Real) or not math.isfinite(value):
        raise ValueError("coordinates, timestamps and time gate must be finite numbers")
    return float(value)


def _matching(edges, right_count):
    """Return maximum-cardinality one-to-one matches for ordered adjacency lists."""
    owner = [-1] * right_count

    def augment(left, seen):
        for right in edges[left]:
            if right in seen:
                continue
            seen.add(right)
            if owner[right] == -1 or augment(owner[right], seen):
                owner[right] = left
                return True
        return False

    for left in range(len(edges)):
        augment(left, set())
    return {left: right for right, left in enumerate(owner) if left != -1}


def score(radar_frames, video_frames, *, max_time_delta=0.1):
    """Return detection evidence and coverage for synchronized radar/video frames.

    Inputs are frame dictionaries with timestamp_s and points or boxes; the
    gate is inclusive and measured in seconds. Boxes must be ordered and lie
    within the normalized frame; radar points may lie outside it. Invalid
    numeric values or geometry raise ValueError (missing keys raise KeyError).
    Frame matching maximizes pair count, preferring closer times locally; it
    does not interpolate, infer camera visibility, or establish ghost targets.
    """
    gate = _number(max_time_delta)
    if gate < 0:
        raise ValueError("max_time_delta must be nonnegative")
    radar = []
    for frame in radar_frames:
        points = []
        for point in frame["points"]:
            if len(point) != 2:
                raise ValueError("each radar point must have two coordinates")
            points.append(tuple(_number(value) for value in point))
        radar.append((_number(frame["timestamp_s"]), points))
    video = []
    for frame in video_frames:
        boxes = []
        for box in frame["boxes"]:
            if len(box) != 4:
                raise ValueError("each box must have four coordinates")
            x1, y1, x2, y2 = (_number(value) for value in box)
            if not (0 <= x1 < x2 <= 1 and 0 <= y1 < y2 <= 1):
                raise ValueError("boxes must be nonempty and within the normalized frame")
            boxes.append((x1, y1, x2, y2))
        video.append((_number(frame["timestamp_s"]), boxes))

    frame_edges = [sorted((j for j, (time, _) in enumerate(video)
                           if abs(rtime - time) <= gate),
                          key=lambda j: (abs(rtime - video[j][0]), j))
                   for rtime, _ in radar]
    frame_matches = _matching(frame_edges, len(video))
    matched = eligible = outside = unknown = 0
    for index, (_, points) in enumerate(radar):
        in_view = [point for point in points if 0 <= point[0] <= 1 and 0 <= point[1] <= 1]
        outside += len(points) - len(in_view)
        if index not in frame_matches:
            unknown += len(in_view)
            continue
        eligible += len(in_view)
        boxes = video[frame_matches[index]][1]
        edges = [[j for j, (x1, y1, x2, y2) in enumerate(boxes)
                  if x1 <= x <= x2 and y1 <= y <= y2] for x, y in in_view]
        matched += len(_matching(edges, len(boxes)))
    total = eligible + outside + unknown
    return {"score": 100.0 * matched / eligible if eligible else None,
            "matched": matched, "eligible": eligible, "outside": outside,
            "unknown": unknown, "total": total,
            "coverage": eligible / total if total else None}
