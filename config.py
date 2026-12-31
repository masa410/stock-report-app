"""設定・定数（ルールの目盛りはここだけで変える）。"""

# 版の印。app.py の期待する版と違うとき（サーバーに古い部品が残っているとき）、app.py が部品を読み込み直す
APP_VERSION = "5.1"

ASSETS = {
    "orukan": {"label": "オルカン", "full": "eMAXIS Slim 全世界株式", "unit": "円", "digits": 0},
    "gold": {"label": "ゴールド（円建て）", "full": "金の国際先物価格の円換算", "unit": "円/g", "digits": 0},
}

# 見通しの区分：キー、表示名、営業日数、目標日までのカレンダー日数、横ばいの幅（±）、対象
HORIZONS = [
    {"key": "1w", "label": "来週", "days": 5, "cal": 7, "band": 0.01, "assets": ["orukan", "gold"]},
    {"key": "1m", "label": "1か月後", "days": 21, "cal": 30, "band": 0.025, "assets": ["orukan", "gold"]},
    {"key": "6m", "label": "半年後", "days": 126, "cal": 182, "band": 0.05, "assets": ["orukan", "gold"]},
    {"key": "1y", "label": "1年後", "days": 252, "cal": 365, "band": 0.08, "assets": ["orukan", "gold"]},
    {"key": "3y", "label": "3年後", "days": 756, "cal": 1095, "band": 0.15, "assets": ["orukan", "gold"]},
    {"key": "5y", "label": "5年（参考）", "days": 1260, "cal": 1826, "band": 0.25, "assets": ["gold"]},
]

# ルール判定の目盛り
RULE_SCALE = {"1w": 1.0, "1m": 0.8, "6m": 0.5, "1y": 0.4, "3y": 0.25, "5y": 0.2}      # 材料の点数の効き方
RULE_FLAT = {"1w": 0.5, "1m": 0.3, "6m": 0.0, "1y": -0.1, "3y": -0.3, "5y": -0.4}      # 「横ばい」の出やすさ
RULE_DRIFT = {                                                              # 長期の上向きの偏り（上昇側に足す）
    "orukan": {"1w": 0.05, "1m": 0.10, "6m": 0.30, "1y": 0.45, "3y": 0.60, "5y": 0.60},
    "gold": {"1w": 0.00, "1m": 0.05, "6m": 0.20, "1y": 0.30, "3y": 0.40, "5y": 0.50},
}
RULE_K = 0.3          # 点数を確率に変える強さ
NEWS_WEIGHT = 0.5     # ニュース点数（−2〜+2）の重み


def rule_fingerprint():
    """ルールの目盛りの指紋。目盛りを変えたら値が変わる（変えたのに版を上げ忘れると、試験が失敗する）。"""
    import hashlib
    import json
    body = json.dumps([RULE_SCALE, RULE_FLAT, RULE_DRIFT, RULE_K, NEWS_WEIGHT, [(h["key"], h["band"]) for h in HORIZONS]],
                      sort_keys=True)
    return hashlib.sha1(body.encode("utf-8")).hexdigest()[:10]


# ルールの版の履歴（新しい版が下）。予想の記録には、その時点の版が入る。
# ルールの目盛り（上の RULE_* ・ NEWS_WEIGHT ・ HORIZONS の band）を変えるときは、必ず、版を上げて、ここに1行足す。
# 版が変わると、過去の成績を、同じ物差しでは比べられないため、版ごとに分けて見る。
RULE_HISTORY = [
    ("1.0", "2026-11-21", "初版（過去統計＋ルール判定＋ニュース層）", "ec020551c1"),
    ("1.1", "2026-12-31", "1年後を追加（ほかの期間の判定は、変えていない）", "3c8b060bd8"),
]
RULE_VERSION = RULE_HISTORY[-1][0]

# 並行して記録するだけの版（画面・Word・答え合わせには出さない）。2.0＝材料を使わず、過去の上昇・横ばい・下落の割合をそのまま確率にする
SHADOW_VERSION = "2.0"
SHADOW_HORIZONS = ("1w", "1m", "6m")

# 版の振り返り（1.0と2.0の比較）を促す日。「済ませた」を押すと、次は REVIEW_MONTHS か月後
REVIEW_FIRST = "2027-06-12"
REVIEW_MONTHS = 6

# GitHubの定期実行（保険）は、この時間内に集計があれば何もしない。
# 外部起動の間隔は最大13時間（18:13→翌7:13）なので、それより長くしてある
BACKUP_SKIP_HOURS = 14

LABELS = ["上昇優勢", "横ばい", "下落優勢"]

# データ取得
YAHOO_CHART = "https://query1.finance.yahoo.com/v8/finance/chart/{sym}?period1={p1}&period2={p2}&interval=1d"
YAHOO_SYMBOLS = {"gold_usd": "GC=F", "usdjpy": "JPY=X", "us10y": "^TNX", "dxy": "DX-Y.NYB", "vix": "^VIX"}
TOUSHIN_CSV = ("https://toushin-lib.fwg.ne.jp/FdsWeb/FDST030000/csv-file-download"
               "?isinCd=JP90C000H1T1&associFundCd=0331418A")
TROY_OZ_G = 31.1035
USER_AGENT = "Mozilla/5.0 (compatible; personal-research)"

# ニュース
GOOGLE_NEWS = "https://news.google.com/rss/search?q={q}+when:7d&hl=ja&gl=JP&ceid=JP:ja"
NEWS_QUERIES = ["日経平均 株価", "米国株 ダウ ナスダック", "円相場 ドル円", "金価格 ゴールド",
                "FRB 利下げ 利上げ", "日銀 金融政策", "原油 中東", "関税 貿易", "半導体 AI 決算"]
YAHOO_NEWS_RSS = "https://news.yahoo.co.jp/rss/categories/business.xml"
NEWS_SIMILARITY = 0.45
TRUST = [(3, "信ぴょう性が高い", 1.0), (2, "信用できる", 0.8), (1, "要確認", 0.4)]

# シート名
SH_REPORT = "週次レポート"
SH_FORECAST = "見通し記録"
SH_NEWS = "ニュース"
SH_DICT = "辞書"
SH_PRICE = "価格履歴"
SH_SETTINGS = "設定"
SH_DAILY = "日次記録"
SH_PROV = "暫定版"
SH_WEEKS = "週一覧"
SH_MEMO = "週メモ"
SH_NOTIFY = "通知記録"
SH_THREE = "3者予想"

# 週の区切り：土曜の9:23に最終版を作る。これより前の土曜は、まだ「暫定」の扱い
FINAL_TIME = (9, 23)
# 締切：最終版の2日後（月曜）の9:00。3者の来週の予想と、補足の期限に使う（補足は過ぎても取り込めるが「期限後」と表示）
NOTE_DUE_DAYS = 2
NOTE_DUE_TIME = "09:00:00"

# 設定シートの初期値（項目, 値, 説明）。プログラムを直さずに、シートの値を書き換えて変える
DEFAULT_SETTINGS = [
    ("通知を送る", "はい", "「いいえ」にすると、メール通知を止める"),
    ("通知先メール", "", "大きな動き・最高値の更新を送る先（空欄なら、通知しない）"),
    ("大きな動きの目安（前日比 ±%）", "3", "オルカン・ゴールドのどちらかが、この値を超えたら通知"),
    ("最高値の更新を通知", "はい", "過去最高値・年初来高値を更新したときに通知"),
    ("最後の集計", "", "毎日の更新が最後に成功した時刻（自動で書き込みます。直さないでください）"),
    ("次の振り返り日", "", "予想ルールの振り返り（1.0と2.0の比較）をアプリが次にお知らせする日（空欄なら 2027-06-12）"),
    ("起動用の合鍵の期限", "", "外部サービス（cron-job.org）から起動する合鍵（GitHubのトークン）の期限。更新したら書き換える"),
    ("ニュースの保持（月）", "12", "これより古い見出しは削除の対象（今は自動削除しません）"),
]

DISCLAIMER = ("本レポートは、過去の統計と、ルール・見出しの単語判定にもとづく参考情報であり、投資の助言ではありません。"
              "予想は外れることがあります。ゴールドは国際先物価格の円換算で、国内の小売価格とは異なります。"
              "ニュースは見出しのみを収集し、本文は保存していません。")
