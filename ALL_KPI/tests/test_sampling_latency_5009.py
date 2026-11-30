"""Synthetic checks for sampled full-rate detector-positive run delays."""

import importlib.util
import itertools
from pathlib import Path
import unittest


path = Path(__file__).resolve().parents[1] / 'auto_research_results' / 'sampling_latency_5009.py'
spec = importlib.util.spec_from_file_location('sampling_latency_5009', path)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class SamplingLatency5009Test(unittest.TestCase):
    def test_exhaustive_runs(self):
        times = [0., .1, .2, .5, .6, 1.]
        indices = [0, 3, 5]
        for flags in itertools.product((False, True), repeat=len(times)):
            runs = [list(group) for value, group in itertools.groupby(range(len(times)), key=lambda i: flags[i]) if value]
            expected = [times[next(i for i in run if i in indices)] - times[run[0]]
                        for run in runs if any(i in indices for i in run)]
            result = module.positive_run_delays(list(zip(times, flags)), indices)
            self.assertEqual(result['detection_delays_s'], expected)
            self.assertEqual(result['positive_runs'], len(runs))
            self.assertEqual(result['missed_runs'], len(runs) - len(expected))
            self.assertEqual(result['observed_runs'], len(expected))

    def test_concrete_and_invalid(self):
        frames = [(0., False), (.1, True), (.2, True), (.5, True), (.6, False), (1., True)]
        self.assertEqual(module.positive_run_delays(frames, [0, 3]),
                         {'positive_runs': 2, 'observed_runs': 1, 'missed_runs': 1, 'detection_delays_s': [.4]})
        for invalid in ([True], [-1], [6], [3, 3], [3, 0]):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                module.positive_run_delays(frames, invalid)
        for invalid in ([], [(0., 1)], [(1., True), (1., False)], [(float('nan'), True)]):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                module.positive_run_delays(invalid, [])
        self.assertEqual(module.positive_run_delays([(0., False)], [])['detection_delays_s'], [])


if __name__ == '__main__':
    unittest.main()
