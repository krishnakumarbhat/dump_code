"""Synthetic-only checks of explicit raw tracker projection and coverage."""

import importlib.util
import tempfile
import unittest
from pathlib import Path

import h5py
import numpy as np

MODULE = Path(__file__).resolve().parents[1] / 'auto_research_results' / 'tracker_projection_5009.py'
spec = importlib.util.spec_from_file_location('tracker_projection_5009', MODULE)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class Projection5009Test(unittest.TestCase):
    """Exercise the local fixture, invalid contracts, and non-overwriting output."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.src = Path(self.tmp.name) / 'raw.h5'
        self.dst = Path(self.tmp.name) / 'projected.h5'
        with h5py.File(self.src, 'w') as f:
            f['ticks'] = [1000, 1500]
            f['forward'] = [[10., 10., 0., np.nan], [10., 10., 10., np.nan]]
            f['left'] = [[0., -10., 0., np.nan], [-1., 0., 0., np.nan]]
            f['up'] = [[0., 0., 0., np.nan], [2., 0., 0., np.nan]]
        self.kw = dict(clock_key='ticks', coordinate_keys={'x': 'forward', 'y': 'left', 'z': 'up'},
                       clock_scale=.001, clock_offset=5., rotation=[[0, -1, 0], [0, 0, -1], [1, 0, 0]],
                       translation=[0, 0, 0], intrinsics=[100, 100, 50, 40], image_size=[100, 80],
                       pane=[.5, 0, 1, 1])

    def test_synthetic_projection_and_coverage(self):
        result = module.project_tracker(self.src, self.dst, **self.kw)
        self.assertEqual(result, {'observations': 6, 'in_view': 4, 'outside': 2, 'coverage': 4 / 6})
        with h5py.File(self.dst, 'r') as f:
            np.testing.assert_allclose(f['clock_s'][:], [6., 6.5])
            p = f['radar_xy_norm'][:]
            np.testing.assert_allclose(p[0, 0], [.75, .5])
            np.testing.assert_allclose(p[1, 0], [.8, .25])
            np.testing.assert_allclose(p[0, 1:3], [[-1, -1], [-1, -1]])
            self.assertTrue(np.isnan(p[0, 3]).all())
        with self.assertRaises((FileExistsError, OSError)):
            module.project_tracker(self.src, self.dst, **self.kw)

    def test_scorer_compatibility(self):
        scorer_path = MODULE.parent / 'radar_video_score.py'
        scorer_spec = importlib.util.spec_from_file_location('radar_video_score', scorer_path)
        scorer = importlib.util.module_from_spec(scorer_spec)
        scorer_spec.loader.exec_module(scorer)
        module.project_tracker(self.src, self.dst, **self.kw)
        with h5py.File(self.dst, 'r') as f:
            rows = f['radar_xy_norm'][:]
            radar = [{'timestamp_s': float(t), 'points': [p.tolist() for p in points if not np.isnan(p).all()]}
                     for t, points in zip(f['clock_s'][:], rows)]
        video = [{'timestamp_s': 6., 'boxes': [[.7, .4, .8, .6]]},
                 {'timestamp_s': 6.5, 'boxes': [[.7, .1, .9, .4]]}]
        result = scorer.score(radar, video, max_time_delta=0.)
        self.assertEqual((result['total'], result['outside'], result['eligible'], result['matched']), (6, 2, 4, 2))
        self.assertEqual(result['coverage'], 4 / 6)

    def test_rejects_bad_calibration_clock_and_partial_padding(self):
        for change in ({'clock_scale': 0}, {'rotation': [[-1, 0, 0], [0, 1, 0], [0, 0, 1]]},
                       {'coordinate_keys': {'x': 'forward', 'y': 'left'}}, {'pane': [0, 0, 0, 1]}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                module.project_tracker(self.src, self.dst, **(self.kw | change))
        with h5py.File(self.src, 'a') as f:
            f['up'][0, 3] = 0
        with self.assertRaises(ValueError):
            module.project_tracker(self.src, self.dst, **self.kw)
        self.assertFalse(self.dst.exists())

    def test_nonmonotonic_clock_rejected(self):
        with h5py.File(self.src, 'a') as f:
            f['ticks'][1] = 1000
        with self.assertRaisesRegex(ValueError, 'strictly increasing'):
            module.project_tracker(self.src, self.dst, **self.kw)


if __name__ == '__main__':
    unittest.main()
