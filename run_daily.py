"""毎日（朝7:13・夕18:13ごろ）、GitHub Actionsから呼ばれる入口。価格・ニュースを取り、暫定版を更新する。"""
import datetime as dt
import os
import sys

import config
import datasrc
import news as newsmod
import pipeline
import report as rpt
import store as stmod
import store_factory

LAST_ITEM = "最後の集計"


def hours_since_last(store, now):
    """最後に集計が成功してから何時間たったか。記録がない・読めないときは None。"""
    text = (stmod.get_settings(store).get(LAST_ITEM) or "").strip()
    try:
        last = dt.datetime.fromisoformat(text[:19])
    except ValueError:
        return None
    return (dt.datetime.fromisoformat(str(now)[:19]) - last).total_seconds() / 3600.0


def mark_done(store, now):
    stmod.get_settings(store)          # 設定シートが空なら、先に初期値を入れる
    stmod.upsert(store, config.SH_SETTINGS, "item", {
        "item": LAST_ITEM, "value": str(now)[:19],
        "desc": next(d for a, _b, d in config.DEFAULT_SETTINGS if a == LAST_ITEM)})


def main(store=None, now=None):
    store = store or store_factory.get_store()
    now = now or rpt.now_jst()
    if os.environ.get("SKIP_IF_FRESH") == "1":
        # GitHubの定期実行（保険）：外部起動が動いている間は、何もしない
        age = hours_since_last(store, now)
        if age is not None and 0 <= age < config.BACKUP_SKIP_HOURS:
            print("直近の集計から %.1f 時間なので、何もしません（保険の実行）" % age)
            return None
    market, problems = datasrc.load_market()
    items, nprob = newsmod.fetch_all_headlines()
    problems = list(problems) + list(nprob)
    out = pipeline.run_daily(store, market, now, items, problems)
    mark_done(store, now)
    print("見出し %d 件を取得、新しく %d 件を保存。%s。通知 %d 件。取得できなかった項目 %d 件" % (
        len(items), out["added"], "暫定版を更新しました" if out["report"] else "見出しだけ集めました（土曜9:23以降・日曜）",
        len(out["alerts"]), len(problems)))
    for p in problems:
        print("  注意:", p)
    return out


if __name__ == "__main__":
    try:
        main()
    except Exception as e:  # noqa: BLE001
        print("失敗:", type(e).__name__, e)
        sys.exit(1)
