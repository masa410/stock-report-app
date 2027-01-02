"""週次株価レポート（スマホ用アプリ）。毎日の暫定版・土曜の最終版・週の一覧（見返し）・Claude補足の取り込み・辞書・通知設定。"""
import datetime as dt
import io
import json
import os
import time

import altair as alt
import pandas as pd
import streamlit as st
import streamlit.components.v1 as components

import config

EXPECTED_VERSION = "5.4"          # config.py の APP_VERSION と同じ値にする（変更のたびに、両方を上げる）
if getattr(config, "APP_VERSION", None) != EXPECTED_VERSION:
    # サーバーに、前の版の部品がメモリに残っていると、新しい画面と食い違ってエラーになる。読み込み直して防ぐ
    import importlib
    import sys
    for _name in ("config", "dictseed", "fmt", "analysis", "outlook", "news", "datasrc", "gsheets_client", "store", "report",
                  "notify", "pipeline", "prompt", "login_token", "docx_report", "store_factory", "run_daily", "run_weekly"):
        if _name in sys.modules:
            importlib.reload(sys.modules[_name])

import docx_report
import fmt
import login_token
import pipeline
import prompt
import report as rpt
import store as stmod

st.set_page_config(page_title="週次株価レポート", page_icon="📈", layout="centered")

_login_keeper = components.declare_component(
    "login_keeper", path=os.path.join(os.path.dirname(os.path.abspath(__file__)), "login_keeper"))

st.markdown("""
<style>
.block-container {padding-top: 4rem; padding-bottom: 3rem;}
.hi-box {border: 2px solid #e5484d; background: rgba(229,72,77,0.10); border-radius: 10px; padding: 0.8rem 1rem; margin: 0.4rem 0 0.8rem 0;}
.hi-box b.t {color: #ff6b70; font-size: 1.1rem;}
.one {border: 1px solid rgba(250,250,250,0.18); background: rgba(250,250,250,0.04); border-radius: 12px; padding: 0.7rem 0.9rem; margin: 0.3rem 0 0.8rem 0; font-size: 1.02rem; line-height: 1.6;}
.card {border: 1px solid rgba(250,250,250,0.18); border-radius: 10px; padding: 0.6rem 0.8rem; margin-bottom: 0.5rem;}
.chip {display:inline-block; padding: 0.05rem 0.5rem; border-radius: 999px; font-size: 0.8rem; margin-right: 0.3rem;}
.c3 {background:#1f6f43; color:#fff;} .c2 {background:#8a6d1a; color:#fff;} .c1 {background:#6b3b3b; color:#fff;}
.s-prov {background:#3b4a6b; color:#fff;} .s-wait {background:#b45309; color:#fff;} .s-done {background:#1f6f43; color:#fff;} .s-late {background:#7f1d1d; color:#fff;}
.new {background:#e5484d; color:#fff;}
.sub {color:#9aa3b2; font-size:0.85rem;}
.ln {border:1px solid #888}
div[data-testid="stButton"] button, div[data-testid="stDownloadButton"] button {font-size: 1.05rem; padding: 0.6rem 1rem;
  background: #2a2f3a; color: #ff8a8e; border: 1px solid #3b4252;}
div[data-testid="stDialog"] > div { align-items:center !important; }
</style>
""", unsafe_allow_html=True)

STATE_CLASS = {"暫定": "s-prov", "最終・補足待ち": "s-wait", "補足待ち（期限後）": "s-late", "完成": "s-done"}
WD = "月火水木金土日"


# ---------------- 接続 ----------------
@st.cache_resource
def get_store():
    if os.environ.get("STOCK_APP_MEMORY"):          # 試験用（保存先を持たない）
        s = stmod.MemoryStore()
        if os.environ.get("STOCK_APP_MEMORY") == "copy":      # 本番のデータの写し（読み取りだけ・画面確認用）
            import sys
            sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "tests"))
            import real_copy
            real_copy.fill(s)
        if os.environ.get("STOCK_APP_MEMORY") == "demo":
            import sys
            sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "tests"))
            import demo_seed
            demo_seed.fill(s)
        return s
    import store_factory
    return store_factory.from_streamlit_secrets(st.secrets)


@st.cache_resource
def _last_seen():
    """{ログインの札: 最後に操作した時刻}。サーバーが動いている間だけ覚える。"""
    return {}


def gate():
    if os.environ.get("STOCK_APP_MEMORY"):          # 試験・画面確認用（ダミーのデータ）では、合い言葉を求めない
        return True
    pw = ""
    try:
        pw = st.secrets.get("app_password", "")
    except Exception:  # noqa: BLE001
        pw = ""
    if not pw:
        return True
    try:
        secret = str(st.secrets["gcp_service_account"]["private_key"])
    except Exception:  # noqa: BLE001
        secret = ""
    # 毎回、同じ形で置く（形を変えると、接続を作り直したときに値が届かなくなる）
    kept = str(_login_keeper(key="login_keeper", default="") or "").split("|")[0]
    seen = _last_seen()
    now = time.time()
    for token in (st.session_state.get("login_token"), kept):
        if login_token.check(token, pw, secret, now) and login_token.active(seen, token, now):
            seen[token] = now               # 操作のたびに、30分を数え直す
            st.session_state["login_token"] = token
            components.html("<script>try{window.localStorage.setItem('stockLogin',%s)}catch(e){}</script>"
                            % json.dumps(token), height=0)
            return True
    st.session_state.pop("login_token", None)
    st.markdown("### 週次株価レポート")
    x = st.text_input("合い言葉", type="password")
    if st.button("ログイン", key="login"):
        if x == pw:
            token = login_token.make(pw, secret)
            seen[token] = time.time()
            st.session_state["login_token"] = token
            st.rerun()
        else:
            st.error("合い言葉が違います")
    return False


@st.cache_data(ttl=60, show_spinner=False)
def load_cached(_store, stamp):
    return stmod.load_reports(_store), stmod.load_provs(_store), [r for r in _store.read(config.SH_WEEKS) if r.get("week")]


# ---------------- ポップアップ ----------------
@st.dialog("お知らせ", width="large", dismissible=False)
def popup(kind, text):
    st.markdown("### " + ("✅ " if kind == "ok" else "⚠️ ") + text)
    if st.button("OK", key="popup_ok"):
        st.session_state["stamp"] = st.session_state.get("stamp", 0) + 1
        st.rerun()


def refresh():
    st.session_state["stamp"] = st.session_state.get("stamp", 0) + 1


# ---------------- 表示部品 ----------------
def line(df, height=170):
    """縦軸を0から始めず、値の幅に合わせて表示する折れ線（銘柄ごとに色分け）。"""
    long = df.reset_index().melt(id_vars="index", var_name="銘柄", value_name="値")
    order = list(df.index)
    ch = alt.Chart(long).mark_line(point=(len(order) <= 14), strokeWidth=2.5).encode(
        x=alt.X("index:N", sort=order, title=None, axis=alt.Axis(labelAngle=0, labelOverlap="parity", labelLimit=60)),
        y=alt.Y("値:Q", scale=alt.Scale(zero=False), title=None),
        color=alt.Color("銘柄:N", scale=alt.Scale(domain=["オルカン", "ゴールド"], range=["#e5484d", "#f5c542"]),
                        legend=alt.Legend(orient="bottom", title=None)),
    ).properties(height=height)
    st.altair_chart(ch, use_container_width=True)


def _wd(iso):
    x = dt.date.fromisoformat(str(iso)[:10])
    return "%d/%d（%s）" % (x.month, x.day, WD[x.weekday()])


def daily_chart(report, height=170):
    dm = report.get("daily")
    if not dm or not dm.get("dates"):
        return False
    idx = ["先週金"] + [WD[dt.date.fromisoformat(d).weekday()] for d in dm["dates"]]
    line(pd.DataFrame({"オルカン": [100.0] + [None if v is None else 100 + v for v in dm["orukan"]],
                       "ゴールド": [100.0] + [None if v is None else 100 + v for v in dm["gold"]]},
                      index=idx, dtype=float), height)
    return True


def daily_table(report):
    dm = report.get("daily")
    if dm and dm.get("dates"):
        st.dataframe(pd.DataFrame({"": [_wd(d) for d in dm["dates"]],
                                   "オルカン": [fmt.day_pct(v) for v in dm["orukan"]],
                                   "ゴールド": [fmt.day_pct(v) for v in dm["gold"]]}),
                     hide_index=True, use_container_width=True)


def highs_box(report):
    body = "<br>".join(fmt.highs_lines(report))
    st.markdown('<div class="hi-box"><b class="t">最高値の更新</b><br>%s</div>' % body, unsafe_allow_html=True)
    st.caption(fmt.disclaimer_range_note(report))


def news_card(c):
    cls = "c3" if c["n_sources"] >= 3 else "c2" if c["n_sources"] == 2 else "c1"
    cats = "・".join(c["categories"][:2]) or "未分類"
    st.markdown('<div class="card"><b>%s</b><br><span class="chip %s">%s</span><span class="chip ln">%d配信元</span>'
                '<span class="chip ln">%s</span> <span class="sub">オルカン %s／ゴールド %s</span></div>' % (
                    c["title"], cls, c["trust"], c["n_sources"], cats, docx_report._sc(c["scores"]["orukan"]),
                    docx_report._sc(c["scores"]["gold"])), unsafe_allow_html=True)


def shown_clusters(report):
    n = report.get("news") or {"clusters": []}
    return [c for c in n["clusters"] if c["n_sources"] >= 2 or c["categories"]]


# ---------------- 今週 ----------------
def tab_week(report):
    o, g = report["assets"]["orukan"]["summary"], report["assets"]["gold"]["summary"]
    prov = report["mode"] != "最終"
    if prov:
        st.markdown('<div class="one"><b>今日のひとこと</b><br>%s</div>' % report["one_liner"].replace("\n", "<br>"), unsafe_allow_html=True)
        h = o["highs"]
        if h["ath_update"]:
            highs_box(report)
        else:
            st.markdown('<div class="card">最高値まで　<b>あと %s</b>（%s・%s）　<span class="sub">更新したら、ここが赤い枠で目立ちます</span></div>' % (
                fmt.pct(h["ath_remaining_pct"], signed=False), fmt.price(h["ath_value"], ""), fmt.md(h["ath_date"])), unsafe_allow_html=True)
            gh = g["highs"]
            if gh["ath_update"]:
                highs_box(report)
        c1, c2 = st.columns(2)
        if fmt.week_unpublished(report, "orukan"):
            c1.metric("オルカン（今週分は未公表）", fmt.price(o["close"], ""))
        else:
            c1.metric("オルカン（今週ここまで）", fmt.price(o["close"], ""), "%+.1f%%" % (o["week_return"] * 100))
        c2.metric("ゴールド（円/g）", fmt.price(g["close"], ""), "%+.1f%%" % (g["week_return"] * 100))
        st.markdown("**今週の日々の動き**（先週金曜の終値を100）")
        daily_chart(report)
        daily_table(report)
        st.markdown("**今の位置**")
        for asset, label in (("orukan", "オルカン"), ("gold", "ゴールド")):
            st.caption(("%s：%s" % (label, "／".join((report.get("position") or {}).get(asset, [])))).replace("-", "−"))
        st.info("見通し（上昇優勢・下落優勢などの目安確率）は、土曜 9:23 の最終版で更新されます。「見通し」タブには、先週の最終版が出ています。")
        return
    highs_box(report)
    c1, c2 = st.columns(2)
    c1.metric("オルカン", fmt.price(o["close"], ""), "%+.1f%%" % (o["week_return"] * 100))
    c2.metric("ゴールド（円/g）", fmt.price(g["close"], ""), "%+.1f%%" % (g["week_return"] * 100))
    if report.get("daily", {}).get("dates"):
        st.markdown("**今週の日々の動き**（先週金曜の終値を100）")
        daily_chart(report)
        daily_table(report)
    fx = report["usdjpy"]
    if fx["change"] is not None:
        st.caption("ドル円 %.1f円（前週比 %+.1f円、%s）。%s" % (
            fx["last"], fx["change"], "円安方向" if fx["change"] > 0 else "円高方向", docx_report._compare_line(o, g)))
    df = pd.DataFrame({
        "": ["週内の高値（終値）", "週内の安値（終値）", "直近1か月", "直近3か月", "直近1年", "年初来", "高値から"],
        "オルカン": [fmt.price(o["week_high"], ""), fmt.price(o["week_low"], ""), fmt.pct(o["ret_1m"]), fmt.pct(o["ret_3m"]),
                  fmt.pct(o["ret_1y"]), fmt.pct(o["ret_ytd"]), fmt.pct(o["from_high"]) if o["from_high"] < 0 else "最高値"],
        "ゴールド": [fmt.price(g["week_high"], ""), fmt.price(g["week_low"], ""), fmt.pct(g["ret_1m"]), fmt.pct(g["ret_3m"]),
                  fmt.pct(g["ret_1y"]), fmt.pct(g["ret_ytd"]), fmt.pct(g["from_high"]) if g["from_high"] < 0 else "最高値"],
    })
    st.dataframe(df, hide_index=True, use_container_width=True)
    ch = report["chart"]
    if ch["dates"]:
        st.line_chart(pd.DataFrame({"オルカン": ch["orukan"], "ゴールド": ch["gold"]}, index=pd.to_datetime(ch["dates"])), height=220)
        st.caption("直近1年の推移（1年前を100とした指数）")


# ---------------- 見通し ----------------
def tab_outlook(cur, final):
    if cur["mode"] != "最終":
        if not final:
            st.info("最初の最終版（土曜 9:23）ができると、見通しが出ます。")
            return
    report = final if cur["mode"] != "最終" else cur
    st.info("%s の値をもとに、%s の最終版で作った予想です。次の更新は、土曜 9:23 です。"
            % (fmt.jp_date(report["as_of"]), fmt.md(report["report_date"])))
    names = {k: v["label"] for k, v in report["assets"].items()}
    asset = st.radio("銘柄", list(names), format_func=lambda k: names[k], horizontal=True, label_visibility="collapsed")
    o = report["assets"][asset]["outlook"]
    st.caption(("いまの位置：" + "／".join(o["position"])).replace("-", "−"))
    with st.expander("ルール判定の根拠（どの材料が何点か）"):
        for c in o["components"]:
            st.write("・%s　%s　→　%+.1f点" % (c["name"], c["value"], c["score"]))
        st.write("合計：%+.1f点" % o["total_score"])
    for r in o["rows"]:
        top = max(r["probs"])
        start, end = fmt.forecast_period(report["assets"][asset]["summary"]["date"], report["as_of"], r["cal"], report["report_date"])
        with st.expander("%s　%s → %s　%s %d%%" % (r["label"], start, end, r["judgment"], top), expanded=(r["key"] == "1w")):
            st.caption("%s の値と比べて、%s にどうなるかの予想です（その日が休みなら、直前の値で判定します）。" % (start, end))
            st.markdown("**ルール判定（目安の確率）**")
            for lab, v in zip(config.LABELS, r["probs"]):
                st.progress(v / 100, text="%s %d%%" % (lab, v))
            st.markdown("**過去統計（別枠）**")
            st.write("過去の同じ局面：" + fmt.analog_text(r["analog"]))
            if r["analog"]:
                st.write("80%が収まる幅：" + fmt.range_text(r["analog"]))
                if r["key"] in ("1y", "3y", "5y"):
                    st.caption("日付が重なる件が多く、参考程度です。")


# ---------------- このページの内容 ----------------
PAGES = {
    "今週": ("今週ここまでの値動き。", ["今日のひとこと", "価格", "日々の動き", "今の位置"]),
    "見通し": ("この先の予想。", ["来週〜5年の予想", "判定の根拠", "3者の来週の予想（入力）　↓一番下"]),
    "ニュース": ("今週の見出し。", ["分類ごとの主なニュース", "分類されなかった話題"]),
    "週の一覧": ("週ごとの振り返り。", ["予想と結果の表", "値動きの比較", "選んだ週のまとめ"]),
    "答え合わせ": ("予想は当たったか。", ["過去データでの試験", "実際の結果", "3者の成績　↓一番下"]),
    "補足": ("Claudeの調査。", ["依頼文をコピー", "返答を貼る", "取り込む"]),
    "実行": ("手動の操作と設定。", ["更新", "最終版", "通知", "合鍵の期限", "Word"]),
}
ASSET_SHORT = {"orukan": "株", "gold": "金"}


def toc(name):
    lead, items = PAGES[name]
    with st.container(border=True):
        st.markdown("**このページの内容**　" + lead + "\n\n" + "　".join("①②③④⑤"[i] + x for i, x in enumerate(items)))


# ---------------- 3者の来週の予想 ----------------
def three_input(final, store, now):
    week = final["report_date"]
    due = rpt.note_due_for(week)
    is_open = rpt.three_open(week, now)
    app = rpt.app_week_labels(final)
    have = rpt.three_rows_for(store, week)
    note = final.get("claude_note")
    start, end = fmt.forecast_period(final["assets"]["orukan"]["summary"]["date"], final["as_of"], 7, final["report_date"])
    st.divider()
    st.markdown("**3者の来週の予想**　%s → %s　横ばい＝±1%%以内" % (start, end))
    if is_open:
        st.info("入力できるのは、**土曜 9:23 〜 月曜 9:00** です（今回は **%s** まで。何度でも直せます）。\n\n"
                "①「補足」で依頼文をコピー → ②Claudeの返答を取り込む → ③下で自分の予想を保存" % fmt.due_text(due))
    else:
        st.warning("締切（%s）を過ぎたので、この週の予想は変更できません。次の入力は、土曜 9:23 からです。" % fmt.due_text(due))
    picks = {}
    for asset in ("orukan", "gold"):
        row = have.get(asset, {})
        with st.container(border=True):
            st.markdown("**%s**　アプリ：**%s**　／　Claude：**%s**" % (
                final["assets"][asset]["label"].split("（")[0], app.get(asset, "―"), row.get("claude_label") or "予想なし"))
            if row.get("claude_reason"):
                st.caption("Claudeの理由：" + row["claude_reason"])
            mine = row.get("my_label") or None
            if is_open:
                choices = ["上昇", "横ばい", "下落"]
                picks[asset] = st.radio("自分の予想", choices, index=choices.index(mine) if mine in choices else None,
                                        horizontal=True, key="mine_%s_%s" % (week, asset))
            else:
                st.markdown("自分の予想：**%s**" % (mine or "予想なし"))
    if note and note["sections"].get("来週の予定と注目点"):
        with st.expander("Claudeの「来週の予定と注目点」を見る"):
            st.markdown(note["sections"]["来週の予定と注目点"])
    saved = have.get("orukan", {})
    if is_open:
        memo = st.text_input("理由のメモ（任意）", value=saved.get("my_memo", ""), key="mine_memo_" + week)
        if saved.get("my_at"):
            st.caption("保存済み：%s" % saved["my_at"][5:16].replace("-", "/"))
        if st.button("自分の予想を保存", type="primary", key="save_mine"):
            if not all(picks.values()):
                st.session_state["pending"] = ("ng", "オルカンとゴールドの両方を選んでください")
            else:
                values = {a: {"my_label": v, "my_memo": memo.strip(), "my_at": str(now)[:19]} for a, v in picks.items()}
                ok = rpt.save_three(store, final, rpt.now_jst(), values)
                st.session_state["pending"] = ("ok", "自分の予想を保存しました") if ok else ("ng", "締切を過ぎたので、保存できません")
            st.rerun()
    elif saved.get("my_memo"):
        st.caption("自分のメモ：" + saved["my_memo"])
    st.caption("Claudeは、アプリの予想を見てから予想しています。")


def three_results(store):
    st.divider()
    st.markdown("**3者の成績**（来週の予想。3者がそろった週だけ）")
    table = rpt.three_table(store.read(config.SH_THREE), store.read(config.SH_FORECAST))
    n, a, c, m = rpt.three_scores(table)
    if n:
        st.markdown("**アプリ %d/%d　／　Claude %d/%d　／　自分 %d/%d**" % (a, n, c, n, m, n))
        st.caption("当たった数／件数。株と金を1件ずつ数えます。")
    else:
        st.caption("3者の結果がそろった週は、まだありません。")
    if not table:
        st.caption("記録は、「見通し」で自分の予想を保存するか、Claudeの返答を取り込むと始まります。")
        return

    def cell(r, k):
        v = r[k]
        if not v:
            return "なし"
        if not r["actual"]:
            return v
        return ("横" if v == "横ばい" else v[0]) + ("○" if v == r["actual"] else "×")

    st.markdown("**毎週の記録**（新しい週が上。これまでの全部の週が残ります）")
    st.caption("週＝結果が出る金曜日　／　株＝オルカン、金＝ゴールド　／　○当たり・×外れ　／　「待ち」は結果が出る前")
    st.dataframe(pd.DataFrame([{"週": fmt.day(dt.date.fromisoformat(r["week"])).split("（")[0], "銘柄": ASSET_SHORT[r["asset"]],
                                "実際": r["actual"] or "待ち", "アプリ": cell(r, "app"), "Claude": cell(r, "claude"),
                                "自分": cell(r, "mine")} for r in table]), hide_index=True, use_container_width=True)
    memos = []
    for r in table:
        if r["memo"] and (r["week"], r["memo"]) not in memos:
            memos.append((r["week"], r["memo"]))
    if memos:
        with st.expander("自分のメモを振り返る"):
            for week, memo in memos:
                st.markdown("- **%sの週**：%s" % (fmt.md(week), memo))


# ---------------- ニュース ----------------
def tab_news(report, store):
    n = report.get("news")
    if not n:
        st.info("ニュースはありません。")
        return
    fetched = report.get("fetched_at") or report["generated_at"]
    st.caption("最終取得：%s　／　朝と夕に更新されます。見出しは無料RSS、配信元の数で信ぴょう性を示します。" % fetched[:16])
    today = fetched[:10]
    fresh = [c for c in shown_clusters(report) if c.get("last_seen") == today and c.get("first_seen") == today][:5]
    if fresh:
        st.markdown('**今日の新着**　<span class="chip new">新着 %d</span>' % len(fresh), unsafe_allow_html=True)
        for c in fresh:
            news_card(c)
    st.markdown("**今週の主なニュース（分類別）**")
    groups = {}
    for c in shown_clusters(report):
        groups.setdefault((c["categories"] or ["未分類"])[0], []).append(c)
    for cat, cs in sorted(groups.items(), key=lambda kv: -len(kv[1])):
        with st.expander("%s（%d件）" % (cat, len(cs))):
            for c in cs:
                news_card(c)
    st.markdown("ニュース判定（−2〜+2）：オルカン **%+.1f**／ゴールド **%+.1f**" % (n["scores"]["orukan"], n["scores"]["gold"]))
    with st.expander("分類されなかった話題：%d件（タップで辞書に追加）" % n["n_unclassified"]):
        for i, u in enumerate(n["unclassified"][:8]):
            st.write(u["title"])
            c1, c2, c3 = st.columns(3)
            w = c1.selectbox("語", u["candidates"] or ["―"], key="w%d" % i)
            cat = c2.selectbox("分類", sorted({x[1] for x in __import__("dictseed").SEED}), key="c%d" % i)
            d = c3.selectbox("方向", ["上昇", "下落", "影響なし"], key="d%d" % i)
            if st.button("辞書に追加", key="add%d" % i) and w != "―":
                pipeline.add_dictionary_word(store, w, cat, d)
                st.toast("「%s」を辞書に追加しました" % w)


# ---------------- 週の一覧（見返し） ----------------
def week_note_label(row, now):
    due = rpt.note_due_for(row["week"])
    if row.get("note_at"):
        return "期限後" if row["note_at"][:19] > due[:19] else "済み"
    return "なし" if str(now)[:19] > due[:19] else "待ち"


def tab_weeks(store, finals, week_rows, now):
    rows = list(week_rows)
    if len(rows) < len(finals):                       # 過去の最終版の分を、自動で一覧に足す
        pipeline.backfill_weeks(store, now)
        refresh()
        rows = [r for r in store.read(config.SH_WEEKS) if r.get("week")]
    if not rows:
        st.info("まだ、最終版が１つもありません。土曜 9:23 に、最初の最終版ができます。")
        return
    rows = sorted(rows, key=lambda r: r["week"], reverse=True)
    forecasts = store.read(config.SH_FORECAST)
    st.markdown("**週の一覧**（行をタップすると、その週の最終版が開きます）")
    st.caption("株＝オルカン、金＝ゴールド　／　予想：その週がどうなるかを、前の週の最終版で出したもの　／　実際：その週の値動き　／　当否：○当たり・×外れ　／　★：最高値の週")
    ahead = [r for r in forecasts if str(r.get("report_week"))[:10] == str(rows[0]["week"])[:10]
             and r.get("horizon") == "1w" and rpt.is_shown(r) and r.get("status") == "未確認"]
    if ahead:
        parts = ["%s：**%s**" % ({"orukan": "オルカン", "gold": "ゴールド"}[r["asset"]], rpt.short_label(r["judgment"]))
                 for r in sorted(ahead, key=lambda r: r["asset"] != "orukan")]
        st.markdown("これから（%s まで）の予想　%s" % (fmt.md(ahead[0]["target"]), "　".join(parts)))

    table = rpt.week_table(rows, forecasts)
    high = {r["week"]: r["high"] not in ("", "なし") for r in rows}
    note = {r["week"]: week_note_label(r, now) for r in rows}
    df = pd.DataFrame({"週": [fmt.md(t["week"]).replace("月", "/").replace("日", "") + ("★" if high[t["week"]] else "") for t in table],
                       "銘柄": [{"orukan": "株", "gold": "金"}[t["asset"]] for t in table],
                       "予想": [t["forecast"] for t in table], "実際": [t["actual"] for t in table],
                       "当否": [t["hit"] for t in table], "補足": [note[t["week"]] for t in table]})
    sel = st.dataframe(df, hide_index=True, use_container_width=True, on_select="rerun", selection_mode="single-row", key="weeklist")
    picked = sel.selection.rows if hasattr(sel, "selection") else []

    st.markdown("**週をまたいだ値動きの比較**")
    span = st.radio("期間", ["直近8週", "半年（26週）", "1年（52週）"], horizontal=True, index=1, label_visibility="collapsed")
    n = {"直近8週": 8, "半年（26週）": 26, "1年（52週）": 52}[span]
    ch = finals[-1][3]["chart"] if finals else None
    if ch and ch["dates"]:
        k = min(n + 1, len(ch["dates"]))
        o, g = ch["orukan"][-k:], ch["gold"][-k:]
        line(pd.DataFrame({"オルカン": [v / o[0] * 100 for v in o], "ゴールド": [v / g[0] * 100 for v in g]},
                          index=[fmt.md(d) for d in ch["dates"][-k:]]), 220)
        st.caption("%sの推移（最初の週を100とした指数）。毎週の金曜の終値から作っています。" % span)
    if picked:
        week = table[picked[0]]["week"]
        rep = next((r for w, m, g, r in finals if w == week), None)
        st.markdown("---")
        if rep is None:
            st.info("この週のレポートが見つかりません。")
        else:
            week_detail(store, rep, next(r for r in rows if r["week"] == week), now)
    else:
        st.caption("↑ 一覧の行をタップすると、その週の中身（①まとめ〜⑦Word）が、ここに開きます。")


def week_detail(store, rep, row, now):
    week = rep["report_date"]
    st.markdown("#### %s の週（%s）" % (fmt.md(week), stmod.report_status(rep, now)))
    o, g = rep["assets"]["orukan"]["summary"], rep["assets"]["gold"]["summary"]
    st.markdown("**① まとめ**")
    c1, c2 = st.columns(2)
    c1.metric("オルカン（週間）", fmt.price(o["close"], ""), "%+.1f%%" % (o["week_return"] * 100))
    c2.metric("ゴールド（円/g・週間）", fmt.price(g["close"], ""), "%+.1f%%" % (g["week_return"] * 100))
    st.caption("最高値の更新：" + row.get("high", "なし"))
    st.markdown("**② その週の日々の動き**")
    if not daily_chart(rep, 150):
        st.caption("この週は、日々の記録がありません（毎日の更新を始める前の週です）。")
    st.markdown("**③ その週の主なニュース（確定）**")
    cs = shown_clusters(rep)
    n = rep.get("news") or {}
    if cs:
        st.caption("この週の話題は %d件。そのうち、配信元の多さと、値動きへの影響の大きさが目立つ上位 %d件を、分類別に残しています。" % (
            n.get("n_topics", len(cs)), len(cs)))
        groups = {}
        for c in cs:
            groups.setdefault((c["categories"] or ["未分類"])[0], []).append(c)
        for cat, items in sorted(groups.items(), key=lambda kv: -len(kv[1])):
            with st.expander("%s（%d件）" % (cat, len(items)), expanded=(len(groups) == 1)):
                for c in items:
                    news_card(c)
    else:
        st.caption("主なニュースはありません。")
    st.markdown("**④ 見通しと答え合わせ**")
    names = {"orukan": "オルカン", "gold": "ゴールド"}
    asset = st.radio("銘柄", list(names), format_func=lambda k: names[k], horizontal=True, label_visibility="collapsed",
                     key="wk_asset_" + week)
    results = {r["horizon"]: r for r in store.read(config.SH_FORECAST)
               if r.get("report_week") == week and r.get("asset") == asset and rpt.is_shown(r)}
    for r in rep["assets"][asset].get("outlook", {}).get("rows", []):
        res = results.get(r["key"])
        if res and res.get("status") == "確認済み":
            tail = "　→　結果 %s（%s）%s" % (fmt.pct(float(res["actual_return"])), res["actual_label"], res["hit"])
        else:
            tail = "　→　確認待ち（%s）" % (str(res["target"])[:10] if res else "―")
        st.caption("%s：%s %d%%%s" % (r["label"], r["judgment"], max(r["probs"]), tail))
    st.markdown("**⑤ Claudeの補足**")
    note = rep.get("claude_note")
    if note:
        if stmod.note_late(rep):
            st.caption("※期限後に取り込み")
        for k, v in note["sections"].items():
            with st.expander(k):
                st.write(v)
    else:
        st.caption("補足はありません。")
    st.markdown("**⑥ 自分のメモ**")
    key = "memo_" + week
    if key not in st.session_state:
        st.session_state[key] = stmod.get_memo(store, week)
    st.text_area("メモ", key=key, placeholder="この週について、気づいたことを自由に書けます（保存すると、週に残ります）",
                 label_visibility="collapsed")
    if st.button("メモを保存", key="memosave_" + week):
        stmod.set_memo(store, week, st.session_state[key], now)
        st.toast("メモを保存しました")
    st.markdown("**⑦ Word**")
    buf = io.BytesIO()
    try:
        docx_report.build_docx(rep, buf)
        st.download_button("Wordをダウンロード", buf.getvalue(), file_name="週報_%s.docx" % week, key="dl_" + week)
    except Exception as e:  # noqa: BLE001
        st.error("Wordを作れませんでした：%s" % e)


# ---------------- 答え合わせ ----------------
def tab_answers(final):
    if not final:
        st.info("最初の最終版（土曜 9:23）ができると、答え合わせが出ます。")
        return
    a = final["answers"]
    bt = a["backtest"]
    st.info("「当たり」が、「横ばい固定」「上昇固定」より高ければ、ルール判定に意味があります。低い間は、参考程度に見てください。")
    with st.expander("この画面の読み方（くわしく）", expanded=False):
        st.markdown(
            "**この画面は、「このアプリの予想は信用できるのか」を確かめるためのものです。**\n\n"
            "- **上の表**は、アプリのルール判定を、過去の実際の値動きに当てはめたときに、何％当たったかの試験です。\n"
            "- **当たり**：ルール判定が、実際の結果と合っていた割合です。\n"
            "- **横ばい固定／上昇固定**：何も考えず、毎回「横ばい」または「上昇優勢」と答えた場合の、当たった割合です（比べるための基準）。\n"
            "- **見方**：「当たり」が、この2つより高ければ、ルール判定に意味があります。同じか低い間は、参考程度に見てください。\n"
            "- **下の表（実際の予想の結果）**は、毎週出した本物の予想が、期日を過ぎたあとの結果です。件数が増えるほど、参考になります。\n"
            "- 3年後の100％などは、過去に上昇しか無かったための数字です。参考程度に見てください。")
    st.markdown("**過去データでの試験（バックテスト）の当たった割合**")
    rows = []
    for asset in ("orukan", "gold"):
        for h in config.HORIZONS:
            x = bt.get(asset, {}).get(h["key"])
            if x:
                rows.append({"対象": config.ASSETS[asset]["label"].split("（")[0], "期間": h["label"],
                             "当たり": "%d%%" % round(x["hit"] * 100), "横ばい固定": "%d%%" % round(x["always_flat"] * 100),
                             "上昇固定": "%d%%" % round(x["always_up"] * 100)})
    st.dataframe(pd.DataFrame(rows), hide_index=True, use_container_width=True)
    st.caption("ニュースは過去が無いため、価格と外部環境だけの試験です。「横ばい固定」「上昇固定」は、毎回同じ答えを出した場合の割合（比較用）です。")
    st.markdown("**実際の予想の結果**（確認待ち %d件）" % a["n_pending"])
    if a["recent"]:
        st.dataframe(pd.DataFrame([{"予想日": r["issued"], "対象": config.ASSETS[r["asset"]]["label"].split("（")[0],
                                    "期間": r["horizon"], "予想": r["judgment"], "結果": fmt.pct(r["actual"]), "判定": r["hit"]}
                                   for r in a["recent"]]), hide_index=True, use_container_width=True)
    else:
        st.caption("まだ結果が確認できた予想はありません。")


# ---------------- 補足 ----------------
def tab_note(final, store, now):
    if not final:
        st.info("補足は、土曜 9:23 に最初の最終版ができてから取り込めます。")
        return
    week = final["report_date"]
    note = final.get("claude_note")
    due = final.get("note_due") or rpt.note_due_for(week)
    st.caption("対象：%s の週の最終版" % fmt.md(week))
    if note:
        if stmod.note_late(final):
            st.warning("期限後に取り込みました（期限：%s）。" % fmt.due_text(due))
        else:
            st.success("補足は、%s に取り込み済みです。" % note["saved_at"][5:16].replace("-", "/"))
        for k, v in note["sections"].items():
            st.markdown("**%s**" % k)
            st.write(v)
        if note["candidates"]:
            st.markdown("**辞書への追加候補（タップで追加）**")
            for i, (w, c, d) in enumerate(note["candidates"]):
                if st.button("「%s」を %s・%s で追加" % (w, c, d), key="nc%d" % i):
                    pipeline.add_dictionary_word(store, w, c, d)
                    st.toast("追加しました")
        st.markdown("---")
        st.markdown("**補足を入れ直す**")
    else:
        if str(now)[:19] <= due[:19]:
            st.warning("補足の期限：%s　（過ぎても取り込めますが「期限後に取り込み」となり、Claudeの予想は数えません）" % fmt.due_text(due))
        else:
            st.error("補足の期限（%s）を過ぎています。取り込むと「期限後に取り込み」と表示されます。" % fmt.due_text(due))
    st.markdown("**Claudeに補足を頼む（クリックだけ）**")
    text = prompt.build_prompt(final)
    components.html(_clip_buttons(text), height=200)
    pasted = st.text_area("貼り付け欄（Claudeの回答）", key="paste_area", height=120, label_visibility="collapsed",
                          placeholder="ここにClaudeの回答が入ります")
    st.caption("依頼文には、その週の日々の動きと、日ごとのニュースの流れが入ります。回答は黒い枠で返るので、枠の右上の「コピー」で写してください。")
    if st.button("③ 取り込む", key="import", type="primary"):
        sections, cands = prompt.parse_note(pasted)
        if not pasted.strip():
            st.session_state["pending"] = ("ng", "貼り付け欄の内容が、アプリに届いていません。欄の中を一度タップしてから、もう一度「③ 取り込む」を押してください")
        elif not sections:
            st.session_state["pending"] = ("ng", "見出し（「今週の動きの要因」など）が見つかりません。回答の枠の右上の「コピー」で写して、貼り直してください")
        else:
            rep = dict(final, claude_note={"sections": sections, "candidates": cands, "saved_at": str(rpt.now_jst())})
            stmod.save_report(store, week, "最終", final["generated_at"], rep)
            pipeline.sync_week_row(store, rep, now)
            got = prompt.parse_forecast(sections)
            msg = "Claudeの補足を取り込みました" + ("（期限後）" if stmod.note_late(rep) else "")
            values = {a: {"claude_label": v[0], "claude_reason": v[1], "claude_at": str(now)[:19]} for a, v in got.items()}
            if not rpt.three_open(week, now):
                msg += "。締切後のため、Claudeの予想は記録しません"
            else:
                rpt.save_three(store, rep, now, values)
                if len(got) < 2:
                    msg += "。Claudeの来週の予想は、読めない分があります（予想なし）"
            st.session_state["pending"] = ("ok", msg)
        st.rerun()


def _clip_buttons(text):
    return """
<style>button{font-size:16px;padding:10px 14px;margin:4px 6px 4px 0;background:#2a2f3a;color:#ff8a8e;border:1px solid #3b4252;border-radius:8px}
#m{color:#aaa;font-size:13px;margin-top:6px;font-family:sans-serif}</style>
<button id="c">① Claudeに渡す文章をコピー</button><button id="s">② 共有（Claudeアプリへ）</button><button id="p">貼り付け欄へ貼り付け</button>
<div id="m"></div>
<script>
const T = %s;
const m = document.getElementById('m');
function say(x){m.textContent = x;}
// アプリに「操作した」と知らせる（ログインを覚える30分を数え直すため）
function touch(){try{window.localStorage.setItem('stockTouch', String(Date.now()));}catch(e){}}
function legacyCopy(t){const a=document.createElement('textarea');a.value=t;document.body.appendChild(a);a.select();
  let ok=false;try{ok=document.execCommand('copy');}catch(e){} document.body.removeChild(a);return ok;}
document.getElementById('c').onclick = async () => {
  touch();
  try { await navigator.clipboard.writeText(T); say('コピーしました。Claudeに貼り付けてください'); }
  catch(e){ say(legacyCopy(T) ? 'コピーしました。Claudeに貼り付けてください' : 'コピーできませんでした。共有ボタンを使ってください'); }
};
document.getElementById('s').onclick = async () => {
  touch();
  if (navigator.share) { try { await navigator.share({text: T}); say('共有しました'); } catch(e){ say('共有を取りやめました'); } }
  else { say('この端末では共有が使えません。コピーを使ってください'); }
};
document.getElementById('p').onclick = async () => {
  touch();
  try {
    const t = await navigator.clipboard.readText();
    const ta = window.parent.document.querySelector('textarea[aria-label="貼り付け欄（Claudeの回答）"]');
    if (!ta) { say('貼り付け欄が見つかりません'); return; }
    const set = Object.getOwnPropertyDescriptor(window.parent.HTMLTextAreaElement.prototype, 'value').set;
    set.call(ta, t); ta.dispatchEvent(new Event('input', {bubbles: true}));
    await new Promise(r => setTimeout(r, 300));
    ta.dispatchEvent(new window.parent.FocusEvent('focusout', {bubbles: true}));
    say('貼り付けました。下の「取り込む」を押してください');
  } catch(e){ say('自動の貼り付けが許可されませんでした。貼り付け欄を長押しして貼り付けてください'); }
};
</script>""" % json.dumps(text, ensure_ascii=False)


# ---------------- 実行 ----------------
def tab_run(cur, final, store, now):
    today = now.date()
    st.markdown("**今日の分を更新する（暫定版）**")
    st.caption("平日は、朝7:13と夕18:13ごろに自動で更新されます。押すのは、自動が遅れたときの予備です。")
    kind = rpt.run_kind(now)
    if kind == "取得のみ":
        st.info("今は土曜 9:23 より後（または日曜）なので、見出しだけを集めます。月曜から、新しい週の暫定版が育ちます。")
    if st.button("今日の分を更新する", key="run_daily", type="primary", disabled=st.session_state.get("running", False)):
        st.session_state["running"] = True
        try:
            import run_daily
            with st.spinner("取得・分析・保存しています（1分ほどかかります）"):
                out = run_daily.main(store, now)
            st.session_state["pending"] = ("ok", "暫定版を更新しました" if out["report"] else "見出しを集めました（%d件）" % out["added"])
        except Exception as e:  # noqa: BLE001
            st.session_state["pending"] = ("ng", "更新できませんでした：%s" % e)
        st.session_state["running"] = False
        st.rerun()
    st.markdown("**今週の最終版を作る**")
    st.caption("土曜 9:23 に自動で作られます。自動が失敗したときだけ押します（土曜・日曜のみ）。取り込み済みの補足は、消えません。")
    if st.button("今週の最終版を作る", key="run_final", disabled=today.weekday() < 5 or st.session_state.get("running", False)):
        st.session_state["running"] = True
        try:
            import run_weekly
            with st.spinner("取得・分析・保存しています（1分ほどかかります）"):
                rep = run_weekly.main(store, today)
            st.session_state["pending"] = ("ok", "%s を作りました（最終）" % fmt.jp_date(rep["report_date"]))
        except Exception as e:  # noqa: BLE001
            st.session_state["pending"] = ("ng", "作れませんでした：%s" % e)
        st.session_state["running"] = False
        st.rerun()
    if today.weekday() < 5:
        st.caption("（平日は、押せません。土曜になってから、押してください）")

    st.markdown("**通知（メール）**")
    s = stmod.get_settings(store)
    on = st.toggle("大きな動きと最高値の更新を、メールで知らせる", value=(s.get("通知を送る", "はい") == "はい"), key="set_on")
    try:
        thr0 = float(s.get("大きな動きの目安（前日比 ±%）") or 3)
    except ValueError:
        thr0 = 3.0
    thr = st.number_input("大きな動きの目安（前日比 ±％）", value=thr0, step=0.5, key="set_thr")
    mail = st.text_input("通知先のメールアドレス", value=s.get("通知先メール", ""), key="set_mail")
    if st.button("設定を保存", key="set_save"):
        for item, val in (("通知を送る", "はい" if on else "いいえ"), ("大きな動きの目安（前日比 ±%）", str(thr)), ("通知先メール", mail.strip())):
            stmod.upsert(store, config.SH_SETTINGS, "item", {"item": item, "value": val,
                                                          "desc": next((d for a, b, d in config.DEFAULT_SETTINGS if a == item), "")})
        st.toast("設定を保存しました")
    st.caption("送信には、メール送信用の合鍵（GitHub Actionsの Secrets）が要ります。同じ内容は、二重には送りません。")

    st.markdown("**自動実行の外部起動（合鍵の期限）**")
    st.caption("朝夕と土曜の自動実行は、外部サービス（cron-job.org）から、GitHubの合鍵（トークン）で起動します。期限が切れると起動が止まり、GitHub側の定期実行（遅れることがあります）だけになります。")
    exp_s = (s.get("起動用の合鍵の期限") or "").strip()
    try:
        exp = dt.date.fromisoformat(exp_s)
    except ValueError:
        exp = None
    if exp is None:
        st.info("合鍵の期限が、まだ入っていません。外部起動の設定が済んだら、下に期限を入れてください。")
    else:
        left = (exp - today).days
        if left < 0:
            st.error("合鍵の期限（%s）が切れています。新しい合鍵を作って、cron-job.orgへ入れ直してください。" % fmt.jp_date(exp_s))
        elif left <= 30:
            st.warning("合鍵の期限（%s）まで、あと %d日です。早めに新しい合鍵に替えてください。" % (fmt.jp_date(exp_s), left))
        else:
            st.success("合鍵の期限：%s（あと %d日）" % (fmt.jp_date(exp_s), left))
    new_exp = st.date_input("合鍵の期限", value=exp or (today + dt.timedelta(days=365)), key="set_exp")
    if st.button("期限を保存", key="set_exp_save"):
        stmod.upsert(store, config.SH_SETTINGS, "item", {"item": "起動用の合鍵の期限", "value": str(new_exp),
                                                      "desc": next((d for a, b, d in config.DEFAULT_SETTINGS if a == "起動用の合鍵の期限"), "")})
        refresh()
        st.toast("期限を保存しました")
        st.rerun()
    st.caption("合鍵を作り替えたら、この期限を書き換えます。作り替え方は、手順書「外部起動の設定と更新」にあります。")

    st.markdown("**Word**")
    if final:
        buf = io.BytesIO()
        try:
            docx_report.build_docx(final, buf)
            st.download_button("最新の週のWordをダウンロード", buf.getvalue(), file_name="週報_%s.docx" % final["report_date"], key="dl")
        except Exception as e:  # noqa: BLE001
            st.error("Wordを作れませんでした：%s" % e)
    st.caption("PCでアプリを開くと、C:\\株価分析\\2026年\\11月\\ のように、年・月のフォルダが自動で作られ、まだ置いていない週のWordが全部置かれます。")


# ---------------- 本体 ----------------
def review_box(store, now):
    """半年ごとに、予想ルールの振り返り（1.0と2.0の比較）を促す。"""
    today = now.date()
    if str(today) < config.REVIEW_FIRST:
        return
    due = (stmod.get_settings(store).get("次の振り返り日") or "").strip() or config.REVIEW_FIRST
    if str(today) < due[:10]:
        return
    st.warning("予想ルールの振り返りの時期です。Claudeに「株価アプリの予想ルール1.0と2.0を比べて」と声をかけてください。"
               "（画面の判定は1.0、2.0は過去の割合をそのまま使う版で、裏で記録しています）")
    with st.expander("これまでの当たり（両方の版の結果が出た分）"):
        rows = rpt.compare_versions(store.read(config.SH_FORECAST))
        if rows:
            st.dataframe(pd.DataFrame([{"対象": config.ASSETS[r["asset"]]["label"].split("（")[0],
                                        "期間": next(h["label"] for h in config.HORIZONS if h["key"] == r["horizon"]),
                                        "件数": r["n"], "1.0": "%d%%" % round(r["shown"] * 100),
                                        "2.0": "%d%%" % round(r["shadow"] * 100)} for r in rows]),
                         hide_index=True, use_container_width=True)
        else:
            st.caption("両方の版の結果が出た予想は、まだありません。")
        if st.button("振り返りを済ませた（半年後にまた知らせる）", key="review_done"):
            next_day = today
            next_day = rpt.add_months(next_day, config.REVIEW_MONTHS)
            stmod.upsert(store, config.SH_SETTINGS, "item", {
                "item": "次の振り返り日", "value": str(next_day),
                "desc": next(d for a, _b, d in config.DEFAULT_SETTINGS if a == "次の振り返り日")})
            st.rerun()


def main():
    if not gate():
        return
    store = get_store()
    now = rpt.now_jst()
    finals, provs, week_rows = load_cached(store, st.session_state.get("stamp", 0))
    final = finals[-1][3] if finals else None
    prov = provs[-1][3] if provs else None
    cur = prov if prov and (final is None or prov["week"] > final["report_date"]) else final

    st.markdown("### 週次レポート")
    review_box(store, now)
    if cur is None:
        st.info("まだレポートがありません。「実行」タブで「今日の分を更新する」を押してください。")
    else:
        status = stmod.report_status(cur, now)
        fetched = cur.get("fetched_at") or cur["generated_at"]
        when = ("最終取得 %s（%s）" % (fetched[5:16].replace("-", "/"), cur["weekday"])) if cur["mode"] != "最終" else "%s 作成" % fetched[5:16].replace("-", "/")
        if cur["mode"] == "最終":
            sub = "%s の週　%s" % (fmt.md(cur.get("week") or cur["report_date"]), when)
        else:
            sub = "%s の週　%s" % (fmt.md(cur.get("week") or cur["report_date"]), when)
        st.markdown('<span class="chip %s">%s</span> <span class="sub">%s</span>' % (STATE_CLASS[status], status, sub),
                    unsafe_allow_html=True)
        if cur["mode"] == "最終" and not cur.get("claude_note"):
            due = cur.get("note_due") or rpt.note_due_for(cur["report_date"])
            if str(now)[:19] <= due[:19]:
                st.warning("補足の期限：%s　（過ぎても取り込めます）" % fmt.due_text(due))
            else:
                st.error("補足の期限を過ぎています（取り込むと「期限後に取り込み」と表示されます）")
        if cur.get("problems"):
            st.caption("取得できなかった項目：" + " / ".join(cur["problems"])[:200])
    tabs = st.tabs(list(PAGES))
    for name, tab in zip(PAGES, tabs):
        with tab:
            toc(name)
    with tabs[0]:
        if cur:
            tab_week(cur)
        else:
            st.write("―")
    with tabs[1]:
        if cur:
            tab_outlook(cur, final)
            if final:
                three_input(final, store, now)
        else:
            st.write("―")
    with tabs[2]:
        if cur:
            tab_news(cur, store)
        else:
            st.write("―")
    with tabs[3]:
        tab_weeks(store, finals, week_rows, now)
    with tabs[4]:
        tab_answers(final)
        three_results(store)
    with tabs[5]:
        tab_note(final, store, now)
    with tabs[6]:
        tab_run(cur, final, store, now)
    pend = st.session_state.pop("pending", None)
    if pend:
        popup(*pend)


main()
