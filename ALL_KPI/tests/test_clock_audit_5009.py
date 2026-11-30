"""Synthetic anchor checks; no recording or inferred clock is involved."""

import unittest
from itertools import product

from ALL_KPI.auto_research_results.clock_audit_5009 import audit_clock_anchors


class ClockAudit5009Test(unittest.TestCase):
    def test_exact_and_drift(self):
        result = audit_clock_anchors([(1000, 6), (1500, 6.5)], scale=.001, offset=5, tolerance_s=0)
        self.assertEqual(result['residuals_s'], [0, 0])
        self.assertTrue(result['within_tolerance'])
        result = audit_clock_anchors([(1000, 6), (1500, 6.6)], scale=.001, offset=5, tolerance_s=.05)
        self.assertAlmostEqual(result['max_absolute_residual_s'], .1)
        self.assertFalse(result['within_tolerance'])

    def test_invalid_inputs(self):
        for anchors, kwargs in [
            ([(1, 1)], {}), ([(1, 1), (1, 2)], {}), ([(1, 2), (2, 1)], {}),
            ([(1, 1), (2, float('nan'))], {}), ([(1, 1), (2, 2)], {'scale': 0}),
            ([(1, 1), (2, 2)], {'tolerance_s': -1}), ([(1, 1), (2, 2)], {'scale': True}),
            ([(1e308, 1), (1.1e308, 2)], {'scale': 10}),
            ([None, (2, 2)], {}),
        ]:
            with self.subTest(anchors=anchors, kwargs=kwargs), self.assertRaises(ValueError):
                audit_clock_anchors(anchors, **({'scale': 1, 'offset': 0, 'tolerance_s': 0} | kwargs))

    def test_integer_oracle(self):
        for offset, delta, tolerance in product(range(-2, 3), repeat=3):
            if tolerance < 0:
                continue
            anchors = [(0, 10), (4, 14 + delta)]
            result = audit_clock_anchors(anchors, scale=1, offset=10 + offset, tolerance_s=tolerance)
            expected = max(abs(offset), abs(offset - delta))
            self.assertEqual(result['max_absolute_residual_s'], expected)
            self.assertEqual(result['within_tolerance'], expected <= tolerance)


if __name__ == '__main__':
    unittest.main()
