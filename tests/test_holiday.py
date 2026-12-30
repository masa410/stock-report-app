"""目標日が休場のときの答え合わせ（ダミーの値だけを使う）。"""
import datetime as dt
import os
import sys
import unittest

import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import config
import report as rpt
import store as st


def make(target="2026-12-25"):
    s = st.MemoryStore()
    s.ensure(config.SH_FORECAST)
    s.append(config.SH_FORECAST, [{"report_week": "2026-12-19", "asset": "gold", "horizon": "1w", "issued": "2026-12-18",
                                   "target": target, "judgment": "横ばい", "base_price": "100", "band": "0.01",
                                   "status": "未確認", "rule_version": "1.0"}])
    return s


MARKET = {"gold": pd.Series([100.0, 100.5], index=pd.to_datetime(["2026-12-23", "2026-12-24"]))}


class TestHoliday(unittest.TestCase):
    def test_judged_with_last_value_after_target(self):
        s = make()
        self.assertEqual(rpt.resolve_forecasts(s, MARKET, dt.date(2026, 12, 26)), 1)
        r = s.read(config.SH_FORECAST)[0]
        self.assertEqual((r["status"], r["actual_label"], r["hit"]), ("確認済み", "横ばい", "当たり"))

    def test_not_on_target_day(self):
        self.assertEqual(rpt.resolve_forecasts(make(), MARKET, dt.date(2026, 12, 25)), 0)
        self.assertEqual(rpt.resolve_forecasts(make(), MARKET), 0)

    def test_stale_data_is_not_used(self):
        self.assertEqual(rpt.resolve_forecasts(make("2027-01-08"), MARKET, dt.date(2027, 1, 9)), 0)


if __name__ == "__main__":
    unittest.main()
