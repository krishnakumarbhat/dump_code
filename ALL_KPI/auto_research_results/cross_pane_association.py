"""Match one radar observation against several calibrated, overlapping camera panes."""

from collections.abc import Mapping, Sequence
from math import isfinite

from radar_video_score import _matching


def _coordinates(values: Sequence[float], count: int) -> bool:
    """Return whether the supplied local image coordinates are finite and normalized."""
    return len(values) == count and all(type(v) in (float, int) and isfinite(v) and 0 <= v <= 1 for v in values)


def associate_panes(
    observations: Sequence[Mapping[str, Sequence[float]]],
    boxes_by_pane: Mapping[str, Sequence[Sequence[float]]],
) -> dict[str, int | float | None]:
    """Match already-synchronized observations and pane-local detector boxes.

    An observation may project into many panes, but counts at most once. A
    successful pane inference can return an empty list; a missing pane is not
    evidence. An empty observation has no assessable projection. Coordinates
    must already account for lens calibration, crop, and visibility masks.
    Results are per observation, not track accuracy or proof of radar ghosts.
    """
    # ponytail: cap this per-sample kernel; later add sparse matching for denser inputs.
    if len(observations) > 1024 or len(boxes_by_pane) > 5 or sum(map(len, boxes_by_pane.values())) > 500:
        raise ValueError('association exceeds the supported per-frame budget')
    indexed: dict[str, list[tuple[int, Sequence[float]]]] = {}
    box_count = 0
    for pane, boxes in sorted(boxes_by_pane.items()):
        if not pane:
            raise ValueError('camera pane must have a nonempty ID')
        indexed[pane] = []
        for box in boxes:
            if not (_coordinates(box, 4) and box[0] < box[2] and box[1] < box[3]):
                raise ValueError('invalid normalized camera box')
            indexed[pane].append((box_count, box))
            box_count += 1
    edges = []
    unknown = 0
    for candidates in observations:
        compatible = []
        assessable = False
        for pane, point in sorted(candidates.items()):
            if not pane or not _coordinates(point, 2):
                raise ValueError('invalid normalized radar projection')
            if pane not in indexed:
                continue
            assessable = True
            x, y = point
            compatible.extend(index for index, (x1, y1, x2, y2) in indexed[pane]
                              if x1 <= x <= x2 and y1 <= y <= y2)
        if assessable:
            edges.append(compatible)
        else:
            unknown += 1
    matched = len(_matching(edges, box_count))
    eligible = len(edges)
    return {'matched': matched, 'eligible': eligible, 'unmatched': eligible - matched,
            'unknown': unknown, 'score': 100 * matched / eligible if eligible else None,
            'coverage': eligible / len(observations) if observations else None}
