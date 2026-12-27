"""ログインを覚えておくための「期限つきの札」。合い言葉そのものは、ブラウザに保存しない。

最後に操作した時から IDLE_MINUTES 分で切れる（最後の操作の時刻はサーバー側で覚える。ブラウザの値は信用しない）。
ログインから MAX_HOURS 時間たった札は、操作を続けていても使えない。

札は「期限.署名」。署名の鍵は、Secretsの中の長い秘密鍵と合い言葉から作るので、
札を見ても合い言葉は分からず、期限を書き換えると通らない。合い言葉を変えると、前の札は使えなくなる。
"""
import hashlib
import hmac
import time

IDLE_MINUTES = 30               # 最後の操作から、この時間で切れる
MAX_HOURS = 12                  # ログインから、この時間で必ず切れる


def _sign(expires, password, secret):
    key = hashlib.sha256((secret + "|" + password).encode("utf-8")).digest()
    return hmac.new(key, ("stock-login:%d" % expires).encode("ascii"), hashlib.sha256).hexdigest()


def make(password, secret, now=None):
    expires = int(time.time() if now is None else now) + MAX_HOURS * 3600
    return "%d.%s" % (expires, _sign(expires, password, secret))


def check(token, password, secret, now=None):
    if not password or not isinstance(token, str):
        return False
    head, _, sig = token.partition(".")
    if not (head.isdigit() and sig and len(head) <= 12):
        return False
    expires = int(head)
    now = time.time() if now is None else now
    if not now < expires <= now + MAX_HOURS * 3600:
        return False
    return hmac.compare_digest(sig.encode("utf-8"), _sign(expires, password, secret).encode("ascii"))


def active(seen, token, now=None):
    """seen は {札: 最後に操作した時刻}。覚えがない札（サーバーの再起動後など）は、切れた扱い。"""
    last = seen.get(token)
    now = time.time() if now is None else now
    return last is not None and now - last <= IDLE_MINUTES * 60
