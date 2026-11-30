"""Synthetic-only cost accounting checks; no detector or video is used."""

import math
import unittest

from ALL_KPI.auto_research_results.sampling_cost_5009 import sampling_cost


class SamplingCost5009Test(unittest.TestCase):
    """Check subset arithmetic, missing observations, and invalid costs."""

    def test_subset_and_zero(self):
        result = sampling_cost([(0., False), (.1, True), (.5, True), (1., False)], [.1, .2, .4, .8])
        self.assertEqual(result['sample_indices'], [0, 2, 3])
        self.assertAlmostEqual(result['full_detector_s'], 1.5)
        self.assertAlmostEqual(result['sampled_detector_s_estimate'], 1.3)
        self.assertAlmostEqual(result['sampled_fraction_of_detector_cost'], 1.3 / 1.5)
        self.assertEqual(result['positive_run_coverage'], 1.)
        self.assertIsNone(sampling_cost([(0., False)], [0.])['sampled_fraction_of_detector_cost'])

    def test_bad_costs_and_timestamps(self):
        for costs in ([], [-1], [float('nan')], [float('inf')], [True], ['1']):
            with self.subTest(costs=costs), self.assertRaises(ValueError):
                sampling_cost([(0., False)], costs)
        with self.assertRaises(ValueError):
            sampling_cost([(0., False), (0., True)], [1., 1.])
        with self.assertRaises(ValueError):
            sampling_cost([(0., False), (.5, True)], [1e308, 1e308])


if __name__ == '__main__':
    unittest.main()
