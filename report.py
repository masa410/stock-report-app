"""レポート（辞書型）の組み立てと、見通しの記録・答え合わせ。"""
import datetime as dt
import os

import pandas as pd

import analysis
import config
import store as stmod
import fmt
import news as newsmod
import outlook

JST = dt.timezone(dt.timedelta(hours=9))


def now_jst():
    fake = os.environ.get("STOCK_APP_NOW")          # 試験・画面確認用：時刻を固定する（本番では設定しない）
    if fake:
        return dt.datetime.fromisoformat(fake)
    return dt.datetime.now(JST).replace(tzinfo=None, microsecond=0)


def week_key_and_mode(today):
    """実行した日から、レポートの週（土曜の日付）と種別を決める。土・日は本番、それ以外は暫定版。"""
    wd = today.weekday()      # 月0 … 土5 日6
    if wd == 5:
        return today, "最終"
    if wd == 6:
        return today - dt.timedelta(days=1), "最終"
    return today + dt.timedelta(days=5 - wd), "暫定"


def coming_saturday(now):
    """その時刻の「週」を表す土曜の日付。土曜は、最終版の時刻（9:23）より前ならその日、後なら翌週の土曜。"""
    d = now.date()
    wd = d.weekday()
    if wd == 5:
        return d if (now.hour, now.minute) < config.FINAL_TIME else d + dt.timedelta(days=7)
    if wd == 6:
        return d + dt.timedelta(days=6)
    return d + dt.timedelta(days=5 - wd)


def run_kind(now):
    """毎日の更新で何を作るか。月〜金と、土曜9:23より前＝暫定版。それ以外（土曜9:23以降・日曜）＝見出しを集めるだけ。"""
    wd = now.weekday()
    if wd <= 4 or (wd == 5 and (now.hour, now.minute) < config.FINAL_TIME):
        return "暫定"
    return "取得のみ"


def run_label(now):
    return "朝" if now.hour < 12 else "夕"


def note_due_for(week):
    """締切（最終版の2日後の9:00）。例：土曜 11/28 の週 → 月曜 11/30 09:00:00。"""
    d = dt.date.fromisoformat(str(week)[:10]) + dt.timedelta(days=config.NOTE_DUE_DAYS)
    return "%s %s" % (d, config.NOTE_DUE_TIME)


def _streak_text(series):
    v = [0.0] + [x for x in series if x is not None]
    ch = [v[i] - v[i - 1] for i in range(1, len(v))]
    if not ch or ch[-1] == 0:
        return ""
    up = ch[-1] > 0
    n = 0
    for c in reversed(ch):
        if c != 0 and (c > 0) == up:
            n += 1
        else:
            break
    return ("%d日続伸" if up else "%d日続落") % n if n >= 2 else ""


def one_liner(assets, daily, usd):
    """今日のひとこと（暫定版の一番上）。"""
    o, g = assets["orukan"]["summary"], assets["gold"]["summary"]
    if fmt.week_unpublished({"daily": daily}, "orukan"):
        t = "オルカンの今週分は、まだ公表されていません。"
    else:
        t = "オルカンは今週ここまで %s" % fmt.pct(o["week_return"])
        s = _streak_text(daily["orukan"]) if daily else ""
        t += ("、" + s if s else "") + "。"
    h = o["highs"]
    t += "最高値を更新しました。" if h["ath_update"] else "最高値まで、あと %s。" % fmt.pct(h["ath_remaining_pct"], signed=False)
    t += "\n"
    u = "ゴールドは今週ここまで %s" % fmt.pct(g["week_return"])
    s2 = _streak_text(daily["gold"]) if daily else ""
    t += u + ("、" + s2 if s2 else "") + "。"
    if usd and usd.get("change") is not None:
        t += "ドル円は %.1f円（先週末比 %s円）。" % (usd["last"], ("%+.1f" % usd["change"]).replace("-", "−"))
    return t


def _weekday_ja(d):
    return "月火水木金土日"[d.weekday()]


def build_news_section(judged, total, unclassified):
    items = sorted(judged, key=lambda c: (-c["n_sources"], -(abs(c["scores"]["orukan"]) + abs(c["scores"]["gold"]))))
    shown = []
    for c in items[:15]:
        shown.append({"title": c["title"], "n_sources": c["n_sources"], "trust": c["trust"], "sources": c["sources"][:6],
                      "categories": c["categories"], "scores": c["scores"], "link": (c["links"] or [""])[0],
                      "first_seen": c.get("first_seen", ""), "last_seen": c.get("last_seen", "")})
    un = []
    for c in unclassified[:12]:
        un.append({"title": c["title"], "n_sources": c["n_sources"], "trust": c["trust"],
                   "candidates": newsmod.candidate_keywords(c["title"])})
    return {"clusters": shown, "total": {a: {"up": round(v["up"], 1), "down": round(v["down"], 1)} for a, v in total.items()},
            "scores": {a: newsmod.news_layer_score(total[a]) for a in total},
            "n_topics": len(judged), "unclassified": un, "n_unclassified": len(unclassified)}


def forecast_rows_from(report_week, as_of, assets_out, prices):
    rows = []
    for asset, block in assets_out.items():
        base = prices[asset]
        for r in block["outlook"]["rows"]:
            target = fmt.week_end(report_week) if r["key"] == "1w" else as_of + dt.timedelta(days=r["cal"])
            rows.append({"report_week": str(report_week), "asset": asset, "horizon": r["key"], "issued": str(as_of)[:10],
                         "target": str(target)[:10], "judgment": r["judgment"], "p_up": r["probs"][0], "p_flat": r["probs"][1],
                         "p_down": r["probs"][2], "base_price": base, "band": r["band"], "status": "未確認",
                         "actual_return": "", "actual_label": "", "hit": "", "rule_version": config.RULE_VERSION})
    return rows


def shadow_rows_from(report_week, as_of, market, prices):
    """並行記録の版（2.0）の予想。画面には出さず、見通し記録にだけ入れる。"""
    assets = {a: {"outlook": {"rows": outlook.base_rate_rows(a, market[a].dropna())}} for a in ("orukan", "gold")}
    return [dict(r, rule_version=config.SHADOW_VERSION) for r in forecast_rows_from(report_week, as_of, assets, prices)]


def is_shown(row):
    """画面・答え合わせに出す予想か（並行記録の版は出さない）。"""
    return row.get("rule_version") != config.SHADOW_VERSION


def compare_versions(rows):
    """同じ週・対象・期間で、両方の版の結果が出たものだけを比べる。"""
    done = {}
    for r in rows:
        if r.get("status") == "確認済み":
            key = (r["report_week"], r["asset"], r["horizon"])
            done.setdefault(key, {})["shadow" if not is_shown(r) else "shown"] = r["hit"] == "当たり"
    out = {}
    for (_week, asset, hkey), v in done.items():
        if len(v) == 2:
            d = out.setdefault((asset, hkey), [0, 0, 0])
            d[0] += 1
            d[1] += v["shown"]
            d[2] += v["shadow"]
    order = [h["key"] for h in config.HORIZONS]
    return [{"asset": a, "horizon": h, "n": d[0], "shown": d[1] / d[0], "shadow": d[2] / d[0]}
            for (a, h), d in sorted(out.items(), key=lambda kv: (kv[0][0] != "orukan", order.index(kv[0][1])))]


def short_label(label):
    """上昇優勢 → 上昇（表の幅を節約する）。"""
    return str(label).replace("優勢", "")


def week_table(week_rows, forecasts):
    """週の一覧の表。1週につきオルカンとゴールドの2行。
    予想は「その週」について前の週の最終版が出したもの。実際は、その週に起きたこと。"""
    made = {(str(r["report_week"])[:10], r["asset"]): r for r in forecasts
            if r.get("horizon") == "1w" and is_shown(r) and r.get("status") != "差し替え"}
    out = []
    for row in week_rows:
        prev = str(dt.date.fromisoformat(str(row["week"])[:10]) - dt.timedelta(days=7))
        for asset in ("orukan", "gold"):
            f = made.get((prev, asset))
            done = bool(f) and f.get("status") == "確認済み"
            try:
                ret = float(f["actual_return"]) * 100 if done else float(row[asset + "_ret"])
            except (TypeError, ValueError):
                ret = None
            actual = "―" if ret is None else ("%+.1f%%" % ret).replace("-", "−")
            if done:
                actual = "%s %s" % (short_label(f["actual_label"]), actual)
            out.append({"week": row["week"], "asset": asset,
                        "forecast": short_label(f["judgment"]) if f else "予想なし", "actual": actual,
                        "hit": ("○" if f["hit"] == "当たり" else "×") if done else ("待ち" if f else "―")})
    return out


def add_months(day, months):
    y, m = divmod(day.month - 1 + months, 12)
    return dt.date(day.year + y, m + 1, min(day.day, 28))


HOLIDAY_GAP_DAYS = 6          # 目標日が休みのとき、その何日前までの値なら判定に使うか


def resolve_forecasts(store, market, today=None):
    """目標日が過ぎた予想に、実際の結果を書き込む。戻り値: 更新した件数。

    目標日が休場（クリスマス・年始など）だと、その日の値は出ない。today が目標日より後なら、
    目標日の直前の値で判定する（値が古すぎる場合は、取得の不具合とみて、判定しない）。"""
    rows = store.read(config.SH_FORECAST)
    n = 0
    for i, r in enumerate(rows):
        if r.get("status") != "未確認":
            continue
        s = market.get(r["asset"])
        if s is None or s.empty:
            continue
        target = pd.Timestamp(r["target"])
        if s.index[-1] < target:
            over = today is not None and pd.Timestamp(today) > target
            if not (over and (target - s.index[-1]).days <= HOLIDAY_GAP_DAYS):
                continue
        _, v = analysis.asof(s, target)
        base = float(r["base_price"])
        ret = v / base - 1.0
        band = float(r["band"])
        lab = outlook.actual_label(ret, band)
        r2 = dict(r, status="確認済み", actual_return=round(ret, 6), actual_label=lab,
                  hit="当たり" if lab == r["judgment"] else "外れ")
        store.update(config.SH_FORECAST, i, r2)
        n += 1
    return n


def answers_section(store, backtests):
    rows = [r for r in store.read(config.SH_FORECAST) if is_shown(r)]
    done = [r for r in rows if r.get("status") == "確認済み"]
    pend = [r for r in rows if r.get("status") == "未確認"]
    hlabel = {h["key"]: h["label"] for h in config.HORIZONS}
    recent = sorted(done, key=lambda r: r["target"], reverse=True)[:8]
    live = {}
    for r in done:
        k = (r["asset"], r["horizon"])
        d = live.setdefault(k, [0, 0])
        d[0] += 1
        d[1] += 1 if r["hit"] == "当たり" else 0
    return {
        "recent": [{"issued": r["issued"], "asset": r["asset"], "horizon": hlabel.get(r["horizon"], r["horizon"]),
                    "judgment": r["judgment"], "actual": float(r["actual_return"]), "hit": r["hit"]} for r in recent],
        "n_pending": len(pend),
        "live": {"%s|%s" % k: {"n": v[0], "hit": v[1] / v[0]} for k, v in live.items() if v[0] >= 5},
        "backtest": backtests,
    }


def build_report(market, news_pack, report_date, mode, backtests=None, answers=None, problems=None):
    """report_date: 土曜（または暫定版では実行日）の pandas.Timestamp。"""
    rep_ts = pd.Timestamp(report_date)
    assets = {}
    prices = {}
    for asset, meta in config.ASSETS.items():
        s = market[asset].dropna()
        summ = analysis.weekly_summary(s, rep_ts)
        block = {"label": meta["label"], "unit": meta["unit"], "summary": summ}
        prices[asset] = summ["close"]
        assets[asset] = block
    as_of = pd.Timestamp(assets["orukan"]["summary"]["date"])
    news_sec = build_news_section(*news_pack) if news_pack else None
    if mode == "最終":
        for asset in assets:
            ns = news_sec["scores"][asset] if news_sec else 0.0
            assets[asset]["outlook"] = outlook.build_outlook(asset, market[asset].dropna(), market, ns)
    daily = analysis.daily_moves(market["orukan"].dropna(), market["gold"].dropna(), rep_ts)
    usd = analysis.usdjpy_summary(market["usdjpy"], rep_ts)
    position = one = None
    if mode != "最終":
        position = {}
        for asset in assets:
            ns = news_sec["scores"][asset] if news_sec else 0.0
            position[asset] = outlook.build_outlook(asset, market[asset].dropna(), market, ns)["position"]
        one = one_liner(assets, daily, usd)
    report = {
        "version": 2,
        "week": str(rep_ts.date()),
        "daily": daily,
        "position": position,
        "one_liner": one,
        "note_due": note_due_for(rep_ts.date()) if mode == "最終" else None,
        "mode": mode,
        "report_date": str(rep_ts.date()),
        "weekday": _weekday_ja(rep_ts.date()),
        "as_of": str(as_of.date()),
        "generated_at": str(now_jst()),
        "assets": assets,
        "usdjpy": usd,
        "chart": analysis.weekly_chart(market["orukan"], market["gold"], rep_ts),
        "news": news_sec,
        "answers": answers if mode == "最終" else None,
        "problems": problems or [],
        "history": {"orukan": str(market["orukan"].index[0].date()), "gold": str(market["gold"].index[0].date())},
        "disclaimer": config.DISCLAIMER,
    }
    return report, prices, as_of


def price_row(market, as_of):
    row = {"date": str(as_of.date())}
    for k, key in (("orukan", "orukan"), ("gold", "gold"), ("usdjpy", "usdjpy"), ("us10y", "us10y"), ("dxy", "dxy"), ("vix", "vix")):
        s = market.get(k)
        if s is not None:
            _, v = analysis.asof(s, as_of)
            row[key] = round(v, 4) if v is not None else ""
    return row


# ---------------- 3者（アプリ・Claude・自分）の来週の予想 ----------------
def app_week_labels(final):
    """最終版に出ている、アプリの来週の予想（上昇／横ばい／下落）。"""
    out = {}
    for asset, b in final.get("assets", {}).items():
        for r in (b.get("outlook") or {}).get("rows", []):
            if r["key"] == "1w":
                out[asset] = short_label(r["judgment"])
    return out


def three_open(week, now):
    """その週の予想を、まだ入力・変更できるか。"""
    return str(now)[:19] <= note_due_for(week)


def three_rows_for(store, week):
    return {r["asset"]: r for r in store.read(config.SH_THREE) if str(r["week"])[:10] == str(week)[:10]}


def save_three(store, final, now, values):
    """values: {対象: {列: 値}}。締切後は保存せず False。アプリの予想は、保存した時点の値を控える。"""
    week = final["report_date"]
    if not three_open(week, now):
        return False
    app = app_week_labels(final)
    have = three_rows_for(store, week)
    for asset, v in values.items():
        row = dict(have.get(asset) or {}, **v)
        row.update({"key": "%s|%s" % (week, asset), "week": week, "asset": asset, "app_label": app.get(asset, "")})
        stmod.upsert(store, config.SH_THREE, "key", row)
    return True


def three_table(three, forecasts):
    """毎週の記録（新しい週が上）。週の表示は、結果が出る金曜日。actual が None は、結果が出る前。"""
    actual = {(str(r["report_week"])[:10], r["asset"]): short_label(r["actual_label"]) for r in forecasts
              if r.get("horizon") == "1w" and r.get("status") == "確認済み" and is_shown(r)}
    out = []
    order = list(config.ASSETS)
    for r in sorted(three, key=lambda x: (str(x["week"]), -order.index(x["asset"])), reverse=True):
        week = str(r["week"])[:10]
        out.append({"week": str(dt.date.fromisoformat(week) + dt.timedelta(days=6)), "asset": r["asset"],
                    "actual": actual.get((week, r["asset"])), "app": r.get("app_label", ""),
                    "claude": r.get("claude_label", ""), "mine": r.get("my_label", ""), "memo": r.get("my_memo", "")})
    return out


def three_scores(table):
    """結果が出て、3者の予想がそろった行だけで数える。戻り値: (件数, アプリ, Claude, 自分)。"""
    rows = [r for r in table if r["actual"] and r["app"] and r["claude"] and r["mine"]]
    return (len(rows),) + tuple(sum(r[k] == r["actual"] for r in rows) for k in ("app", "claude", "mine"))
