"""Synthetic offline landmark-to-scorer integration and fail-closed checks."""

import hashlib
import json
import sys
from pathlib import Path

import h5py
import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'auto_research_results'))
from landmark_projection_5009 import project_with_landmarks
from radar_video_score import score


def fixture(tmp_path):
    """Create only generated input artifacts, reviewed-landmark stand-ins and geometry."""
    source, video, dest = (tmp_path / name for name in ('input.h5', 'video.bin', 'output.h5'))
    video.write_bytes(b'synthetic video identity, not a decodable video')
    with h5py.File(source, 'w') as f:
        f['scan'] = [0, 10, 20]
        for key, values in {'x': [[0.], [0.], [0.]], 'y': [[0.], [0.], [0.]],
                            'z': [[10.], [10.], [10.]]}.items():
            f[key] = values
    sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
    manifest = {'version': 1, 'video_sha256': sha(video), 'hdf_sha256': sha(source),
                'pts_basis': 'relative_to_first_video_frame',
                'anchors': [{'event_id': str(i), 'origin': 'recorded_sync_marker',
                             'scan': i * 10, 'pts_s': float(i)} for i in range(3)]}
    geometry = dict(coordinate_keys={'x': 'x', 'y': 'y', 'z': 'z'},
                    rotation=np.eye(3), translation=[0, 0, 0], intrinsics=[100, 100, 50, 40],
                    image_size=[100, 80], pane=[0, 0, 1, 1])
    return source, video, dest, manifest, geometry


def run(data):
    """Run the bridge on a synthetic fixture; return its fit and counts."""
    source, video, dest, manifest, geometry = data
    return project_with_landmarks(source, video, dest, json.dumps(manifest).encode(),
                                  max_residual_seconds=.01, clock_key='scan', **geometry)


def test_landmarks_project_and_score(tmp_path):
    """Check affine clock, projected points and synthetic score end to end."""
    data = fixture(tmp_path)
    result = run(data)
    assert result['fit']['valid_scan_interval'] == (0, 20)
    with h5py.File(data[2], 'r') as f:
        np.testing.assert_allclose(f['clock_s'][:], [0, 1, 2])
        np.testing.assert_allclose(f['radar_xy_norm'][:, 0], [[.5, .5]] * 3)
        radar = [{'timestamp_s': float(t), 'points': p.tolist()} for t, p in zip(f['clock_s'][:], f['radar_xy_norm'][:])]
    video = [{'timestamp_s': float(i), 'boxes': [[.4, .4, .6, .6]]} for i in range(3)]
    assert (score(radar, video, max_time_delta=0)['matched'], result['projection']['in_view']) == (3, 3)
    with pytest.raises((FileExistsError, OSError)):
        run(data)


@pytest.mark.parametrize('fault', ['video_hash', 'hdf_hash', 'missing', 'basis', 'origin', 'inconsistent', 'outside', 'float', 'nonmonotonic', 'negative_pts'])
def test_abstains_without_output(tmp_path, fault):
    """Reject incorrect evidence and unsupported scan clocks without output."""
    data = fixture(tmp_path)
    source, video, dest, manifest, _ = data
    if fault == 'video_hash':
        video.write_bytes(b'changed')
    elif fault == 'hdf_hash':
        manifest['hdf_sha256'] = '0' * 64
    elif fault == 'missing':
        manifest['anchors'] = []
    elif fault == 'basis':
        manifest['pts_basis'] = 'unknown'
    elif fault == 'origin':
        manifest['anchors'][0]['origin'] = 'frame_count_ratio'
    elif fault == 'inconsistent':
        manifest['anchors'][1]['pts_s'] = 1.5
    elif fault == 'negative_pts':
        # A permitted fit can dip below zero between its noisy boundary anchors.
        manifest['anchors'] = [
            {'event_id': str(i), 'origin': 'recorded_sync_marker', 'scan': scan, 'pts_s': pts}
            for i, (scan, pts) in enumerate([(0, 0), (10, 0), (20, 0.01)])]
    else:
        with h5py.File(source, 'a') as f:
            del f['scan']
            f['scan'] = {'outside': [0, 10, 21], 'float': [0., 10., 20.],
                         'nonmonotonic': [0, 10, 10]}[fault]
        manifest['hdf_sha256'] = hashlib.sha256(source.read_bytes()).hexdigest()
    with pytest.raises(ValueError):
        run(data)
    assert not dest.exists()
