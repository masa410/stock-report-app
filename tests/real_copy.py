"""画面確認用：本番のスプレッドシートの内容を、メモリ上に写す（読み取りだけ。本番へは何も書かない）。
STOCK_APP_MEMORY=copy で app.py を起動すると使われる。PCの .streamlit/secrets.toml が要る。"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import config
import store as st
import store_factory

SHEETS = (config.SH_REPORT, config.SH_FORECAST, config.SH_NEWS, config.SH_DICT, config.SH_PRICE, config.SH_WEEKS,
          config.SH_PROV, config.SH_DAILY, config.SH_SETTINGS, config.SH_MEMO)


def fill(mem):
    real = store_factory.from_secrets_file()
    for sh in SHEETS:
        rows = real.read(sh)
        mem.ensure(sh)
        if rows:
            mem.append(sh, rows)
