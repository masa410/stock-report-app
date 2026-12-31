"""予想の期間の表示。"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import fmt


class TestPeriod(unittest.TestCase):
    def test_week(self):
        self.assertEqual(fmt.forecast_period("2026-12-25", "2026-12-25", 7), ("12/25（金）", "1/1（金）"))

    def test_holiday_base(self):
        self.assertEqual(fmt.forecast_period("2026-12-24 00:00:00", "2026-12-25", 7)[0], "12/24（木）")

    def test_long_shows_year(self):
        self.assertEqual(fmt.forecast_period("2026-12-25", "2026-12-25", 182), ("2026/12/25（金）", "2027/6/25（金）"))


if __name__ == "__main__":
    unittest.main()
