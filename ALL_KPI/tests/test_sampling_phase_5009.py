"""Synthetic tests only; no detector, clip or hardware benchmark."""

import importlib.util
import itertools
import math
from pathlib import Path
import unittest


spec = importlib.util.spec_from_file_location('sampling_phase_5009', Path(__file__).resolve().parents[1] / 'auto_research_results' / 'sampling_phase_5009.py')
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class SamplingPhase5009Test(unittest.TestCase):
    """Check phase-dependent counts and validation with synthetic frames."""

    def test_phase_changes_coverage(self):
        frames = [(0., False), (.1, True), (.2, False), (.5, True), (.6, False), (1., False)]
        result = module.phase_coverage(frames, fps=2., phases=[0., .1])
        self.assertEqual(result['positive_runs'], 2)
        self.assertEqual(result['phases'][0]['sample_indices'], [0, 3, 5])
        self.assertEqual(result['phases'][1]['sample_indices'], [1, 4])
        self.assertEqual([x['sampled_positive_runs'] for x in result['phases']], [1, 1])
        self.assertEqual([x['positive_run_coverage'] for x in result['phases']], [.5, .5])

    def test_sparse_and_empty_positive(self):
        result = module.phase_coverage([(0., False), (2., False), (2.1, False), (2.5, False)], fps=2, phases=[0])
        self.assertEqual(result['phases'][0]['sample_indices'], [0, 1, 3])
        self.assertIsNone(result['phases'][0]['positive_run_coverage'])

    def test_boundaries_and_errors(self):
        for frames, fps, phases in [([], 2, [0]), ([(0., 1)], 2, [0]), ([(1., True), (1., False)], 2, [0]),
                                    ([(0., True)], 0, [0]), ([(0., True)], 2, [.5]),
                                    ([(math.nan, True)], 2, [0]), ([(0., True)], 2, [True])]:
            with self.subTest(frames=frames, fps=fps, phases=phases), self.assertRaises(ValueError):
                module.phase_coverage(frames, fps=fps, phases=phases)

    def test_phase_can_miss_all(self):
        frames = [(0., False), (.1, True), (.2, False), (.5, False)]
        result = module.phase_coverage(frames, fps=2, phases=[0, .1])
        self.assertEqual([p['positive_run_coverage'] for p in result['phases']], [0., 1.])

    def test_exhaustive_run_oracle(self):
        timestamps = (0., .1, .2, .5, .6, 1.)
        for flags in itertools.product((False, True), repeat=6):
            result = module.phase_coverage(list(zip(timestamps, flags)), fps=2, phases=[0., .1])
            runs = []
            for i, flag in enumerate(flags):
                if flag and (i == 0 or not flags[i - 1]):
                    runs.append(set())
                if flag:
                    runs[-1].add(i)
            self.assertEqual(result['positive_runs'], len(runs))
            for item, selected in zip(result['phases'], ({0, 3, 5}, {1, 4})):
                self.assertEqual(set(item['sample_indices']), selected)
                self.assertEqual(item['sampled_positive_runs'], sum(bool(run & selected) for run in runs))


if __name__ == '__main__':
    unittest.main()
