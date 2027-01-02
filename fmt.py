"""表示の整形（アプリとWordで共通）。"""
import datetime as dt

import config


def pct(x, signed=True, digits=1):
    if x is None:
        return "―"
    v = x * 100
    t = ("%+." + str(digits) + "f%%") % v if signed else ("%." + str(digits) + "f%%") % v
    return t.replace("-", "−")


def price(x, asset):
    if x is None:
        return "―"
    return "{:,.0f}{}".format(x, "円")


def md(iso):
    d = dt.date.fromisoformat(str(iso)[:10])        # 「2026-11-20 00:00:00」のように時刻つきで保存された日付も読める
    return "%d月%d日" % (d.month, d.day)


def jp_date(iso):
    d = dt.date.fromisoformat(str(iso)[:10])
    return "%d年%d月%d日（%s）" % (d.year, d.month, d.day, "月火水木金土日"[d.weekday()])


def day(d, year=False):
    """12/25（金）のような短い日付。"""
    s = "%d/%d（%s）" % (d.month, d.day, "月火水木金土日"[d.weekday()])
    return "%d/%s" % (d.year, s) if year else s


def week_end(report_date):
    """来週の予想の判定日：最終版の週（土曜）の、次の金曜。休みで基準日が前にずれても、変わらない。"""
    d = dt.date.fromisoformat(str(report_date)[:10])
    return d + dt.timedelta(days=(4 - d.weekday()) % 7 or 7)


def forecast_period(base_iso, as_of_iso, cal_days, report_date=None):
    """予想の期間（いつの値から、いつまで）。戻り値: (基準日の表示, 目標日の表示)。
    base_iso はその銘柄の値の日付（休場だと as_of より前になる）。目標日は as_of から数える。"""
    base = dt.date.fromisoformat(str(base_iso)[:10])
    target = dt.date.fromisoformat(str(as_of_iso)[:10]) + dt.timedelta(days=cal_days)
    if cal_days == 7 and report_date:
        target = week_end(report_date)
    year = cal_days > 31 and base.year != target.year
    return day(base, year), day(target, year)


def probs_text(p):
    return "上昇優勢%d%%・横ばい%d%%・下落優勢%d%%" % (p[0], p[1], p[2])


def range_text(a):
    return "%s 〜 %s" % (pct(a["p10"]), pct(a["p90"]))


def analog_text(a):
    if not a:
        return "データ不足"
    return "%d件／上昇%d%%／中央値%s" % (a["count"], round(a["share_up"] * 100), pct(a["median"]))


def title_of(report):
    d = jp_date(report["report_date"])
    return ("週次レポート　" + d) if report["mode"] == "最終" else ("暫定版（%s曜日時点）　%s" % (report["weekday"], d))


def highs_lines(report):
    """最高値の更新の見出し（最上段）。"""
    lines = []
    for asset in ("orukan", "gold"):
        b = report["assets"][asset]
        h = b["summary"]["highs"]
        label = b["label"]
        close = b["summary"]["close"]
        if h["ath_update"]:
            line = "%s：設定来の最高値を更新（%s）。前の最高値 %s（%s）を %s（%s）上回りました。" % (
                label, price(h["ath_new"], asset), price(h["ath_prev"], asset), md(h["ath_prev_date"]),
                price(h["ath_margin"], asset), pct(h["ath_margin_pct"], digits=2))
            if h.get("ath_streak", 1) >= 2:
                line += "更新は%d週連続です。" % h["ath_streak"]
            lines.append(line)
        else:
            lines.append("%s：最高値の更新なし。最高値 %s（%s）まで、あと %s。" % (
                label, price(h["ath_value"], asset), md(h["ath_date"]), pct(h["ath_remaining_pct"], signed=False)))
        if h["ytd_update"]:
            lines.append("%s：年初来高値も更新。" % label)
    return lines


def disclaimer_range_note(report):
    return ("※過去最高値は、取得できる過去データの範囲（オルカン：%s〜、ゴールド：%s〜）での比較です。" % (
        report["history"]["orukan"][:7].replace("-", "年") + "月", report["history"]["gold"][:7].replace("-", "年") + "月"))


def day_pct(v):
    """日々の動きの1マス。値がまだ公表されていない日は「未公表」。"""
    return "未公表" if v is None else ("%+.2f%%" % v).replace("-", "−")


def week_unpublished(report, asset):
    """今週の値が、1日分も公表されていないとき True。"""
    values = (report.get("daily") or {}).get(asset) or []
    return bool(values) and all(v is None for v in values)


def due_text(due):
    """締切の表示。例：1月4日（月）9:00。以前の形（23:59:59）は「24:00」と書く。"""
    due = str(due)
    d = dt.date.fromisoformat(due[:10])
    clock = "24:00" if due[11:19] == "23:59:59" else "%d:%s" % (int(due[11:13]), due[14:16])
    return "%s（%s）%s" % (md(due[:10]), "月火水木金土日"[d.weekday()], clock)
