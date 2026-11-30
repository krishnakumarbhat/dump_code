from pathlib import Path
import sys

import pytest


pytest.importorskip('cv2')
h5py = pytest.importorskip('h5py')
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'auto_research_results'))
from score_hdf_video import load_panes, sampled_radar, score


def test_alignment_uses_explicit_clock_and_separates_off_pane(tmp_path):
    """Use the closest sample without reuse; abstain for out-of-pane observations."""
    hdf = tmp_path / 'fixture.h5'
    with h5py.File(hdf, 'w') as handle:
        handle['clock'] = [10., 10.5]
        pad = [float('nan'), float('nan')]
        handle['xy'] = [[[.25, .25], [.75, .25], pad], [[.2, .2], [.35, .35], pad]]
    video = [{'timestamp_s': t, 'boxes': [[.1, .1, .3, .3]]} for t in (9.8, 10.01, 10.51, 11.)]
    radar, aligned = sampled_radar(hdf, 'clock', 'xy', video, .1, [(0., 0., .5, 1.)])
    assert [item['timestamp_s'] for item in aligned] == [10.01, 10.51]
    result = score(radar, aligned, max_time_delta=0.)
    assert result['score'] == pytest.approx(100 * 2 / 3)
    assert (result['matched'], result['eligible'], result['outside'], result['coverage']) == (2, 3, 1, .75)
    radar, aligned = sampled_radar(hdf, 'clock', 'xy', video, .001, [(0., 0., .5, 1.)])
    assert score(radar, aligned)['score'] is None


def test_alignment_uses_two_rows_when_nearest_is_shared(tmp_path):
    """Two samples eligible for one shared nearest row still get unique rows."""
    hdf = tmp_path / 'fixture.h5'
    with h5py.File(hdf, 'w') as handle:
        handle['clock'] = [0., .1]
        handle['xy'] = [[[.1, .1]], [[.2, .2]]]
    video = [{'timestamp_s': t, 'boxes': []} for t in (.04, .05)]
    radar, aligned = sampled_radar(hdf, 'clock', 'xy', video, .1, [(0., 0., 1., 1.)])
    assert aligned == video
    assert [row['points'] for row in radar] == [[[.1, .1]], [[.2, .2]]]


def test_reject_overlapping_panes(tmp_path):
    """Overlapping crops would double-count visual evidence."""
    layout = tmp_path / 'layout.json'
    layout.write_text('[[0,0,0.6,1],[0.5,0,1,1]]', encoding='utf-8')
    with pytest.raises(ValueError, match='not overlap'):
        load_panes(layout)
