"""予想の期間の表示。"""
import datetime as dt
import os
import sys
import unittest

import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import fmt
import report


class TestPeriod(unittest.TestCase):
    def test_week(self):
        self.assertEqual(fmt.forecast_period("2026-12-25", "2026-12-25", 7), ("12/25（金）", "1/1（金）"))

    def test_holiday_base(self):
        self.assertEqual(fmt.forecast_period("2026-12-24 00:00:00", "2026-12-25", 7)[0], "12/24（木）")

    def test_holiday_base_keeps_friday(self):
        # 年末の休みで基準日が水曜でも、来週の判定日は翌週の金曜
        self.assertEqual(fmt.forecast_period("2026-12-30", "2026-12-30", 7, "2027-01-02"), ("12/30（水）", "1/8（金）"))

    def test_record_target_is_friday(self):
        block = {"orukan": {"outlook": {"rows": [
            {"key": k, "cal": c, "band": 0.01, "probs": [1, 1, 1], "judgment": "横ばい"} for k, c in (("1w", 7), ("1m", 30))]}}}
        rows = report.forecast_rows_from(dt.date(2027, 1, 2), pd.Timestamp("2026-12-30"), block, {"orukan": 1})
        self.assertEqual([r["target"] for r in rows], ["2027-01-08", "2027-01-29"])

    def test_long_shows_year(self):
        self.assertEqual(fmt.forecast_period("2026-12-25", "2026-12-25", 182), ("2026/12/25（金）", "2027/6/25（金）"))


if __name__ == "__main__":
    unittest.main()
