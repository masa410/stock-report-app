"""週の一覧の表（予想・実際・当否）。ダミーの値だけを使う。"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import report as rpt

WEEKS = [{"week": "2026-12-26", "orukan_ret": "3.29", "gold_ret": "-0.66"}]


def fc(asset, status="確認済み", version="1.0", week="2026-12-19"):
    return {"report_week": week, "asset": asset, "horizon": "1w", "judgment": "横ばい", "status": status,
            "actual_return": "0.0329", "actual_label": "上昇優勢", "hit": "外れ", "rule_version": version}


class TestWeekTable(unittest.TestCase):
    def test_forecast_made_the_week_before(self):
        o, g = rpt.week_table(WEEKS, [fc("orukan")])
        self.assertEqual((o["forecast"], o["actual"], o["hit"]), ("横ばい", "上昇 +3.3%", "×"))
        self.assertEqual((g["forecast"], g["actual"], g["hit"]), ("予想なし", "−0.7%", "―"))

    def test_pending_replaced_and_shadow(self):
        o = rpt.week_table(WEEKS, [fc("orukan", "未確認")])[0]
        self.assertEqual((o["hit"], o["actual"]), ("待ち", "+3.3%"))
        for other in (fc("orukan", "差し替え"), fc("orukan", version="2.0"), fc("orukan", week="2026-12-26")):
            self.assertEqual(rpt.week_table(WEEKS, [other])[0]["forecast"], "予想なし")


if __name__ == "__main__":
    unittest.main()
