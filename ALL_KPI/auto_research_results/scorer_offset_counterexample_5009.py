"""Synthetic counterexample: match count alone cannot identify clock offset."""

from radar_video_score import score


def main() -> None:
    """Score three shifts of synthetic observations and assert identical counts."""
    video = [{'timestamp_s': t, 'boxes': [[.4, .4, .6, .6]]} for t in range(5)]
    counts = []
    for shift in (-1, 0, 1):
        radar = [{'timestamp_s': t + shift, 'points': [[.5, .5]]} for t in (1, 2, 3)]
        counts.append((shift, score(radar, video, max_time_delta=0)['matched']))
    if counts != [(-1, 3), (0, 3), (1, 3)]:
        raise AssertionError(counts)
    print('Synthetic shift/matched:', counts)


if __name__ == '__main__':
    main()
