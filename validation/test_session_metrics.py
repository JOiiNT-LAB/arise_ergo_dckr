"""Tests of session_metrics.compute: python3 -m unittest discover validation"""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from session_metrics import compute  # noqa: E402

VALID = dict(trunk_valid=True, neck_valid=True, left_arm_valid=True, right_arm_valid=True,
             in_view=True)


def samples(start_s, count, step_s=0.1, **fields):
    return [dict(VALID, entity_id="e", time_index=round((start_s + i * step_s) * 1000),
                 **fields) for i in range(count)]


class ComputeTest(unittest.TestCase):

    def test_time_weighted_share_of_rula_over_threshold(self):
        # 10 s at RULA 3 then 5 s at RULA 6 (CRITICAL), samples every 0.1 s
        rows = samples(0, 100, rula_full=3, alert_level=0) + \
            samples(10, 50, rula_full=6, alert_level=2)
        m = compute(rows)
        self.assertAlmostEqual(m["duration_s"], 15.0, places=3)
        self.assertAlmostEqual(m["valid_s"], 15.0, places=3)
        self.assertAlmostEqual(m["rula_ge_threshold_s"], 5.0, places=3)
        self.assertAlmostEqual(m["rula_ge_threshold_pct"], 100 / 3, places=2)
        self.assertAlmostEqual(m["alert_ok_s"], 10.0, places=3)
        self.assertAlmostEqual(m["alert_critical_s"], 5.0, places=3)
        self.assertEqual(m["rula_max"], 6)

    def test_share_is_by_time_not_by_rows(self):
        # same 5 s at RULA 6, but sampled 5 times more often than the 5 s at RULA 2
        rows = samples(0, 10, step_s=0.5, rula_full=2) + samples(5, 50, step_s=0.1, rula_full=6)
        m = compute(rows, max_gap=0.5)
        self.assertAlmostEqual(m["rula_ge_threshold_pct"], 50.0, places=1)

    def test_invalid_samples_are_left_out(self):
        rows = samples(0, 50, rula_full=2) + samples(5, 50, rula_full=7, trunk_valid=False)
        m = compute(rows)
        self.assertAlmostEqual(m["invalid_s"], 5.0, places=3)
        self.assertAlmostEqual(m["valid_s"], 5.0, places=3)
        self.assertEqual(m["rula_ge_threshold_s"], 0.0)
        self.assertEqual(m["rula_max"], 2)

    def test_gaps_and_out_of_view_rows_count_as_out_of_view(self):
        # 5 s, then the out-of-view row, then nothing for 10 s, then 5 s again
        rows = samples(0, 50, rula_full=2) + \
            [dict(VALID, entity_id="e", time_index=5000, in_view=False, rula_full=2)] + \
            samples(15, 50, rula_full=2)
        m = compute(rows)
        self.assertAlmostEqual(m["duration_s"], 20.0, places=3)
        self.assertAlmostEqual(m["valid_s"], 10.0, places=2)
        self.assertAlmostEqual(m["out_of_view_s"], 10.0, places=2)

    def test_rows_without_flags_count_as_valid(self):
        rows = [dict(entity_id="e", time_index=i * 100, rula_full=5) for i in range(10)]
        m = compute(rows)
        self.assertAlmostEqual(m["valid_s"], 1.0, places=3)
        self.assertAlmostEqual(m["rula_ge_threshold_pct"], 100.0)


if __name__ == "__main__":
    unittest.main()
