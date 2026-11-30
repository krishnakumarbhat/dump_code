"""Runnable checks for radar/video geometry and evidence accounting."""

import importlib.util
from pathlib import Path
import unittest

spec = importlib.util.spec_from_file_location(
    "radar_video_score", Path(__file__).resolve().parents[1] / "auto_research_results" / "radar_video_score.py"
)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
score = module.score


class ScoreTests(unittest.TestCase):
    def test_evidence_and_coverage(self):
        radar = [{"timestamp_s": 0, "points": [[0.2, 0.2], [0.3, 0.3], [1.1, 0.5]]},
                 {"timestamp_s": 2, "points": [[0.4, 0.4]]}]
        video = [{"timestamp_s": 0.05, "boxes": [[0.1, 0.1, 0.4, 0.4]]}]
        self.assertEqual(score(radar, video), {"score": 50.0, "matched": 1, "eligible": 2,
                         "outside": 1, "unknown": 1, "total": 4, "coverage": 0.5})

    def test_maximum_matching_and_inclusive_edges(self):
        radar = [{"timestamp_s": 0, "points": [[0.5, 0.5], [0.1, 0.1]]}]
        video = [{"timestamp_s": 0.1, "boxes": [[0, 0, 0.5, 0.5], [0.4, 0.4, 0.6, 0.6]]}]
        self.assertEqual(score(radar, video)["score"], 100.0)

    def test_unpaired_and_empty(self):
        radar = [{"timestamp_s": 0, "points": [[0, 0]]}, {"timestamp_s": 0, "points": [[1, 1]]}]
        result = score(radar, [{"timestamp_s": 0, "boxes": []}])
        self.assertEqual((result["score"], result["eligible"], result["unknown"]), (0.0, 1, 1))
        self.assertIsNone(score([], [])["score"])
        self.assertIsNone(score([], [])["coverage"])

    def test_bad_values(self):
        with self.assertRaises(ValueError):
            score([], [], max_time_delta=-1)
        with self.assertRaises(ValueError):
            score([{"timestamp_s": 0, "points": [[float("nan"), 0]]}], [])
        with self.assertRaises(ValueError):
            score([], [{"timestamp_s": 0, "boxes": [[0, 0, 2, 1]]}])


if __name__ == "__main__":
    unittest.main()
