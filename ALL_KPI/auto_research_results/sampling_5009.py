"""Summarize temporal detection loss from subsampling full-rate local observations.

This compares frame-level detector presence, not object recall or ground truth.
It neither runs a detector nor measures inference speed.
"""

import math
from numbers import Real


def compare_sampling(frames: list[tuple[float, bool]], *, fps: float = 2.0) -> dict:
    """Compare sampled and full-rate positive runs; inputs use video-relative seconds.

    Each frame is (strictly increasing presentation time, detector-positive bool).
    Returns counts, sample indices and positive-run coverage; no-positive coverage
    is None. A positive run is consecutive positive frames, not a tracked object.
    """
    if isinstance(fps, bool) or not isinstance(fps, Real) or not math.isfinite(fps) or fps <= 0:
        raise ValueError("fps must be finite and positive")
    if not frames:
        raise ValueError("frames must not be empty")
    sampled = []
    previous = -1.0
    next_sample = 0.0
    for i, (timestamp, positive) in enumerate(frames):
        if (isinstance(timestamp, bool) or not isinstance(timestamp, Real) or
                not math.isfinite(timestamp) or timestamp < 0 or timestamp <= previous or
                type(positive) is not bool):
            raise ValueError("frames require strictly increasing nonnegative times and Boolean detections")
        previous = timestamp
        # Match the scorer's presentation-timestamp selection, including its tolerance.
        if timestamp + 1e-8 >= next_sample:
            sampled.append(i)
            next_sample = (math.floor((timestamp + 1e-8) * fps) + 1) / fps
    selected = set(sampled)
    runs = hit = 0
    in_run = run_hit = False
    for i, (_, positive) in enumerate(frames):
        if positive:
            if not in_run:
                runs += 1
                in_run = True
                run_hit = False
            if i in selected and not run_hit:
                hit += 1
                run_hit = True
        else:
            in_run = False
    return {"full_frames": len(frames), "sampled_frames": len(sampled),
            "sample_indices": sampled, "positive_runs": runs, "sampled_positive_runs": hit,
            "positive_run_coverage": hit / runs if runs else None}


if __name__ == "__main__":
    # ponytail: synthetic self-check only; real comparisons require authorized full-rate detector output.
    import itertools

    if not __debug__:
        raise RuntimeError("self-check requires assertions enabled")
    result = compare_sampling([(0.0, False), (0.1, True), (0.2, False), (0.5, True), (0.6, True)])
    assert result["sample_indices"] == [0, 3]
    assert (result["positive_runs"], result["sampled_positive_runs"], result["positive_run_coverage"]) == (2, 1, 0.5)
    assert compare_sampling([(0.0, False)])["positive_run_coverage"] is None
    try:
        compare_sampling([(0.0, True), (0.0, False)])
    except ValueError:
        pass
    else:
        raise AssertionError("duplicate timestamps must be rejected")
    for flags in itertools.product((False, True), repeat=6):
        result = compare_sampling(list(zip((0., .1, .2, .5, .6, 1.), flags)))
        runs = []
        for i, flag in enumerate(flags):
            if flag and (i == 0 or not flags[i - 1]):
                runs.append([])
            if flag:
                runs[-1].append(i)
        assert result["sample_indices"] == [0, 3, 5]
        assert result["positive_runs"] == len(runs)
        assert result["sampled_positive_runs"] == sum(bool(set(run) & {0, 3, 5}) for run in runs)
    print("64 synthetic sequences passed; no detector or real clip used")
