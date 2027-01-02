"""Claudeに渡す文章（毎回同じ型）と、返ってきた補足の取り込み。"""
import datetime as dt
import re

import config
import fmt

FORMAT = """【調べること（これが依頼の中心です）】
上のデータは出発点です。要約や言い換えは求めていません。あなた自身で、次のことを調べて答えてください。
1. この1週間（データ基準日までの週）に、オルカン（全世界株式）とゴールド（円建て）が動いた本当の理由。株価・為替・金利・原油・金の値動きと、主要な報道・発表を、自分で調べて裏づける。
2. 上の「ニュース見出し」が、本当にその日に報じられたことか、他の信頼できる媒体でも確認できるか。見出しごとに「確認できた／一部確認／確認できず」で判定する。
3. 来週の予定（米国・日本の経済指標、中央銀行の会合や要人発言、主要企業の決算、地政学上の節目）。日付つきで調べる。
4. この1週間の、日ごとの動きとニュースの流れを踏まえた、経緯の説明（何がきっかけで、どう動いたか）。
5. 1か月後・半年後・3年後（ゴールドは5年後も）の見方。材料と根拠を挙げ、上の「ルール判定」に同意できるか、異論があるかを述べる。
6. あなた自身の来週の予想。上の「来週の予想の条件」で、オルカンとゴールドそれぞれを「上昇」「横ばい」「下落」のどれか1つに決める。

【守ること】
- 検索やWebの閲覧ができる場合は、必ず使って調べる。使えない場合は、その旨を最初の見出しの下の1行目に書き、知っている範囲に限って答える。
- 調べた事実には、出典（媒体名と日付）をつける。事実と、あなたの推測は、書き分ける。
- 調べても確認できなかったことは、確認できなかったと書く。推測で埋めない。
- 上のデータの数字を並べ直すだけの文章は、書かない。
- 売買の推奨と、結果の断定はしない。確率は「目安」として扱う。

【出力形式（最重要。回答はアプリが機械で読み取ります。守られないと取り込めません）】
- 回答は、全体を1つのコードブロックに入れる。最初の行は ```markdown、最後の行は ``` にする。
- コードブロックの最初の行は、必ず「## 今週の動きの要因（調べた結果）」にする。
- コードブロックの前にも後にも、何も書かない。「調べます」「以下が結果です」のような前置き、途中経過の説明、締めのあいさつは、すべて禁止。調査は黙って行い、完成した回答だけを出す。
- 検索ができないなどの断り書きは、前置きにせず、最初の見出しの下の1行目に書く。
- 次の8つの見出しを、文字を変えず、この順で、行の先頭に「## 」を付けて使う。見出しに番号・太字・記号を足さない。
- 「来週の予想」の下は、次の2行だけを書く。区切りは「|」。予想は「上昇」「横ばい」「下落」のどれか1つ、理由は1行。\nオルカン|予想|理由\nゴールド|予想|理由\n- 各項目は5行以内（「ニュースの信ぴょう性」だけは、見出し1件につき1行で、全件を書く）。コードブロックの中で、さらにコードブロックは使わない。

```markdown
## 今週の動きの要因（調べた結果）
## ニュースの信ぴょう性（確認結果）
## 来週の予定と注目点
## 1か月〜半年の見方
## 数年の見方
## ルール判定への所見
## 来週の予想
## 辞書への追加候補
（この最後の見出しの下に、1行1件で「語|分類|上昇／下落／影響なし」の形で、最大5件。分類は 金融政策・為替・景気・株式市場・地政学・関税/政策・AI/半導体・企業業績・原油/エネルギー・インフレ・ゴールド固有 から選ぶ）
```

繰り返します。あなたの返答の一文字目は「```」です。前置きを書かずに、コードブロックから始めてください。"""


def build_prompt(report):
    o, g = report["assets"]["orukan"], report["assets"]["gold"]
    lines = ["あなたは、個人投資家向けの週次レポートを検証する調査担当のアナリストです。次のデータを出発点に、あなた自身で調べ直し、日本語で答えてください。", ""]
    lines.append("■ 週: %s（データ基準 %s）" % (fmt.jp_date(report["report_date"]), report["as_of"]))
    for b in (o, g):
        s = b["summary"]
        lines.append("■ %s: 終値 %s、週間 %s、1か月 %s、3か月 %s、1年 %s、高値から %s" % (
            b["label"], fmt.price(s["close"], ""), fmt.pct(s["week_return"]), fmt.pct(s["ret_1m"]), fmt.pct(s["ret_3m"]),
            fmt.pct(s["ret_1y"]), fmt.pct(s["from_high"])))
    lines += ["■ 最高値の更新:"] + ["  - " + x for x in fmt.highs_lines(report)]
    fx = report["usdjpy"]
    lines.append("■ ドル円: %.1f円（前週比 %s円）" % (fx["last"], "%+.1f" % fx["change"] if fx["change"] is not None else "―"))
    if report.get("assets", {}).get("orukan", {}).get("outlook"):
        lines.append("■ ルール判定（目安の確率）:")
        for asset in ("orukan", "gold"):
            b = report["assets"][asset]
            for r in b["outlook"]["rows"]:
                lines.append("  - %s %s: %s" % (b["label"], r["label"], fmt.probs_text(r["probs"])))
    dm = report.get("daily")
    if dm and dm.get("dates"):
        lines.append("■ 今週の日々の動き（先週金曜の終値を基準にした、その日までの騰落率）:")
        for dd, vo, vg in zip(dm["dates"], dm["orukan"], dm["gold"]):
            lines.append("  - %s（%s）: オルカン %s／ゴールド %s" % (fmt.md(dd), "月火水木金土日"[dt.date.fromisoformat(dd).weekday()],
                                                           fmt.day_pct(vo), fmt.day_pct(vg)))
    n = report.get("news")
    if n:
        lines.append("■ 今週のニュース見出し（配信元数・分類つき）:")
        for c in n["clusters"][:12]:
            lines.append("  - [%d配信元・%s] %s" % (c["n_sources"], "・".join(c["categories"][:2]) or "未分類", c["title"]))
        days = {}
        for c in n["clusters"]:
            if c.get("first_seen") and (c["n_sources"] >= 2 or c["categories"]):
                days.setdefault(c["first_seen"], []).append(c)
        if days:
            lines.append("■ 日ごとのニュースの流れ（その日に初めて出た主な話題）:")
            for day in sorted(days):
                top = sorted(days[day], key=lambda c: -c["n_sources"])[:3]
                lines.append("  - %s: %s" % (fmt.md(day), " ／ ".join(c["title"][:40] for c in top)))
    start, end = fmt.forecast_period(o["summary"].get("date") or report["as_of"], report["as_of"], 7, report["report_date"])
    lines.append("■ 来週の予想の条件: %s の値と比べて、%s にどうなるか。±1%%以内は「横ばい」とする。" % (start, end))
    lines += ["", FORMAT]
    return "\n".join(lines)


HEADINGS = ["今週の動きの要因（調べた結果）", "ニュースの信ぴょう性（確認結果）", "来週の予定と注目点", "1か月〜半年の見方",
            "数年の見方", "ルール判定への所見", "来週の予想", "辞書への追加候補"]


def _plain_heading(line):
    """「##」が消えた見出し行（画面の表示をそのまま写した場合など）を見分ける。違えば None。"""
    t = line.strip().replace("～", "〜")
    t = re.sub(r"^[\s#■●▼*【\[]*(?:\d+[.．)）]\s*)?", "", t)
    t = re.sub(r"[\s*】\]：:]+$", "", t)
    for h in HEADINGS:
        core = h.split("（")[0]
        if re.fullmatch(re.escape(core) + r"(?:\s*[（(][^（()）]{0,12}[）)])?", t):
            return h
    return None


def parse_note(text):
    """Claudeの回答を、見出しごとに分ける。最初の見出しより前の前置きと、コードブロックの印は捨てる。
    戻り値: (見出し→本文の辞書, 辞書候補[(語, 分類, 方向)])"""
    sections, cur = {}, None
    cands = []
    for ln in text.splitlines():
        if ln.strip().startswith("```"):
            continue
        m = re.match(r"^\s*#{1,3}\s*(.+?)\s*$", ln)
        name = _plain_heading(ln) or (m.group(1) if m else None)
        if name:
            cur = name
            sections.setdefault(cur, [])
            continue
        if cur is None or not ln.strip():
            continue
        if "辞書" in cur:
            parts = [p.strip(" 　-・*") for p in re.split(r"[|｜]", ln)]
            if len(parts) >= 3 and parts[0] and parts[2] in ("上昇", "下落", "影響なし"):
                cands.append((parts[0], parts[1], parts[2]))
            continue
        sections[cur].append(ln.strip())
    return {k: "\n".join(v) for k, v in sections.items() if v and "辞書" not in k}, cands


def parse_forecast(sections):
    """「来週の予想」の2行を読み分ける。戻り値: {対象: (予想, 理由)}。読めない行は入れない。"""
    out = {}
    for ln in sections.get("来週の予想", "").splitlines():
        parts = [p.strip(" 　-・*") for p in re.split(r"[|｜\t]", ln.strip().strip("|｜"))]
        if len(parts) < 2:
            continue
        asset = "orukan" if parts[0].startswith("オルカン") else "gold" if parts[0].startswith("ゴールド") else None
        label = parts[1].replace("優勢", "")
        if asset and label in ("上昇", "横ばい", "下落"):
            out[asset] = (label, parts[2] if len(parts) > 2 else "")
    return out
