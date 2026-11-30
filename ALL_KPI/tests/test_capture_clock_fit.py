"""Synthetic-only tests for independently anchored capture clock fitting."""

import unittest

from ALL_KPI.auto_research_results.capture_clock_fit import fit_capture_clock, scan_to_video_pts


class CaptureClockFitTests(unittest.TestCase):
    def test_missing_and_outlier_anchors(self):
        fit = fit_capture_clock([(0, 1.0), (10, 2.0), (30, 4.0), (40, 5.0), (20, 9.0)],
                                max_residual_seconds=0.01)
        self.assertTrue(fit["available"], fit)
        self.assertEqual(fit["inlier_indices"], [0, 1, 2, 3])
        self.assertEqual(fit["valid_scan_interval"], (0, 40))
        self.assertAlmostEqual(scan_to_video_pts(fit, 20), 3.0)
        self.assertIsNone(scan_to_video_pts(fit, 41))
        self.assertGreater(abs(fit["residuals_seconds"][4]), 1)

    def test_missing_evidence_and_bad_inputs_are_unavailable(self):
        cases = [[], [(0, 0), (1, 1)], [(1, 1), (1, 1), (2, 2)],
                 [(0, 3), (1, 2), (2, 1)], [(0, 1), (1, float('nan')), (2, 3)],
                 [(0, 1), (1, 1), (2, 1)], [(True, 1), (1, 2), (2, 3)]]
        for points in cases:
            with self.subTest(points=points):
                self.assertFalse(fit_capture_clock(points, max_residual_seconds=0.01)["available"])
        self.assertFalse(fit_capture_clock([(0, 0), (1, 1), (2, 2)], max_residual_seconds=0)["available"])
        self.assertIsNone(scan_to_video_pts({"available": False}, 0))

    def test_ambiguous_equal_consensus_rejected(self):
        # Two four-point models are equally supported: y=x and y=2x.
        points = [(0, 0), (1, 1), (2, 2), (3, 3), (4, 8), (5, 10), (6, 12)]
        self.assertFalse(fit_capture_clock(points, max_residual_seconds=0.001)["available"])

    def test_noisy_verified_anchors(self):
        fit = fit_capture_clock([(0, 1.001), (10, 1.999), (20, 3.001), (30, 3.999)],
                                max_residual_seconds=0.01)
        self.assertTrue(fit["available"], fit)
        self.assertLessEqual(fit["max_inlier_residual_seconds"], 0.01)
        self.assertIsNone(scan_to_video_pts(fit, 1.5))


if __name__ == "__main__":
    unittest.main()
