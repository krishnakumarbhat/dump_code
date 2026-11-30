"""Synthetic HDF clock-precision regression checks; no real captures."""

import tempfile
import unittest
from pathlib import Path

import h5py
import numpy as np

from ALL_KPI.auto_research_results.clock_precision_5009 import audit_integer_clock
from ALL_KPI.auto_research_results.tracker_projection_5009 import project_tracker


class ClockPrecision5009Test(unittest.TestCase):
    """Check precision loss, ordinary conversion and invalid input."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / 'fixture.h5'

    def fixture(self, values):
        with h5py.File(self.path, 'w') as handle:
            handle['clock/ticks'] = values

    def audit(self, **kw):
        return audit_integer_clock(self.path, clock_key='clock/ticks',
                                   **({'clock_scale': 1., 'clock_offset': 0.} | kw))

    def test_large_integer_loses_tick(self):
        self.fixture(np.array([2**53, 2**53 + 1, 2**53 + 2], dtype=np.int64))
        result = self.audit()
        self.assertEqual(result['raw_nonincreasing'], 0)
        self.assertEqual(result['converted_nonincreasing'], 1)
        self.assertEqual(result['lost_increases'], 1)
        self.assertEqual(result['max_abs_error_s'], 1.)

    def test_offset_rounding_and_nonmonotonic_input(self):
        self.fixture([0, 1, 1, 2])
        result = self.audit(clock_offset=float(2**53))
        self.assertEqual((result['raw_nonincreasing'], result['converted_nonincreasing'], result['lost_increases']), (1, 2, 1))
        self.assertEqual(result['max_abs_error_s'], 1.)

    def test_adapter_rejects_collapsed_clock_without_output(self):
        self.fixture(np.array([2**53, 2**53 + 1], dtype=np.int64))
        with h5py.File(self.path, 'a') as handle:
            for name in ('x', 'y', 'z'):
                handle[name] = [[1.], [1.]]
        destination = self.path.with_name('projected.h5')
        with self.assertRaisesRegex(ValueError, 'strictly increasing'):
            project_tracker(self.path, destination, clock_key='clock/ticks',
                            coordinate_keys={'x': 'x', 'y': 'y', 'z': 'z'},
                            clock_scale=1., clock_offset=0., rotation=np.eye(3),
                            translation=[0, 0, 0], intrinsics=[1, 1, 0, 0],
                            image_size=[10, 10], pane=[0, 0, 1, 1])
        self.assertEqual(self.audit()['lost_increases'], 1)
        self.assertFalse(destination.exists())

    def test_exact_and_reject_invalid(self):
        self.fixture([0, 2, 4])
        self.assertEqual(self.audit(clock_scale=.5, clock_offset=1.)['max_abs_error_s'], 0.)
        for change in ({'clock_scale': 0}, {'clock_scale': float('nan')}, {'clock_offset': float('inf')}, {'clock_scale': True}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.audit(**change)
        self.fixture([1., 2.])
        with self.assertRaises(ValueError):
            self.audit()
        self.fixture(np.empty(0, dtype=np.int64))
        with self.assertRaises(ValueError):
            self.audit()


if __name__ == '__main__':
    unittest.main()
