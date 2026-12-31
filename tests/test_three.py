"""3者（アプリ・Claude・自分）の来週の予想。ダミーの値だけを使う。"""
import datetime as dt
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import config
import fmt
import prompt
import report as rpt
import store as st

FINAL = {"report_date": "2027-01-02", "assets": {
    "orukan": {"outlook": {"rows": [{"key": "1w", "judgment": "上昇優勢"}]}},
    "gold": {"outlook": {"rows": [{"key": "1w", "judgment": "横ばい"}]}}}}
NOTE = """## 今週の動きの要因（調べた結果）
a
## 来週の予想
| オルカン | 横ばい | 様子見 |
ゴールド｜下落優勢｜金利が重し
## 辞書への追加候補
"""


def fc(asset, label, status="確認済み", version="1.1"):
    return {"report_week": "2027-01-02", "asset": asset, "horizon": "1w", "status": status,
            "actual_label": label, "rule_version": version}


class TestThree(unittest.TestCase):
    def test_parse(self):
        sec, _ = prompt.parse_note(NOTE)
        self.assertEqual(prompt.parse_forecast(sec),
                         {"orukan": ("横ばい", "様子見"), "gold": ("下落", "金利が重し")})
        sec, _ = prompt.parse_note("## 来週の予想\nオルカン|予想|理由\nゴールド|わからない|x")
        self.assertEqual(prompt.parse_forecast(sec), {})
        self.assertEqual(prompt.parse_forecast({}), {})

    def test_deadline_is_monday_nine(self):
        self.assertEqual(rpt.note_due_for("2027-01-02"), "2027-01-04 09:00:00")
        self.assertTrue(rpt.three_open("2027-01-02", dt.datetime(2027, 1, 4, 9, 0, 0)))
        self.assertFalse(rpt.three_open("2027-01-02", dt.datetime(2027, 1, 4, 9, 0, 1)))
        self.assertEqual(fmt.due_text("2027-01-04 09:00:00"), "1月4日（月）9:00")
        self.assertEqual(fmt.due_text("2026-12-27 23:59:59"), "12月27日（日）24:00")

    def test_save_merge_and_closed(self):
        s = st.MemoryStore()
        early, late = dt.datetime(2027, 1, 2, 12, 0), dt.datetime(2027, 1, 4, 10, 0)
        self.assertTrue(rpt.save_three(s, FINAL, early, {"orukan": {"claude_label": "横ばい"}}))
        self.assertTrue(rpt.save_three(s, FINAL, early, {"orukan": {"my_label": "下落"}, "gold": {"my_label": "上昇"}}))
        self.assertFalse(rpt.save_three(s, FINAL, late, {"orukan": {"my_label": "上昇"}}))
        rows = rpt.three_rows_for(s, "2027-01-02")
        self.assertEqual(len(s.read(config.SH_THREE)), 2)
        self.assertEqual((rows["orukan"]["app_label"], rows["orukan"]["claude_label"], rows["orukan"]["my_label"]),
                         ("上昇", "横ばい", "下落"))

    def test_table_and_scores(self):
        three = [{"week": "2027-01-02", "asset": "orukan", "app_label": "上昇", "claude_label": "横ばい", "my_label": "上昇"},
                 {"week": "2027-01-02", "asset": "gold", "app_label": "横ばい", "claude_label": "", "my_label": "下落"}]
        table = rpt.three_table(three, [fc("orukan", "上昇優勢"), fc("gold", "下落優勢"), fc("orukan", "下落優勢", version="2.0")])
        self.assertEqual([(r["asset"], r["week"], r["actual"]) for r in table],
                         [("orukan", "2027-01-08", "上昇"), ("gold", "2027-01-08", "下落")])
        self.assertEqual(rpt.three_scores(table), (1, 1, 0, 1))       # 金はClaudeが無いので数えない
        self.assertEqual(rpt.three_scores(rpt.three_table(three, [fc("orukan", "", "未確認")])), (0, 0, 0, 0))


if __name__ == "__main__":
    unittest.main()
