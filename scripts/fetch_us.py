"""
fetch_us.py — 抓取美股前一日收盤資料（08:10 由 run_08 執行；06:00 run_06 為備援）
來源：Yahoo Finance (yfinance)
標的：^DJI, ^GSPC, ^IXIC, ^SOX
"""

import json
import os
import sys
from index_quote import fetch_many, now_taipei_str

sys.stdout.reconfigure(encoding="utf-8")

DATA_FILE = os.path.join(os.path.dirname(__file__), "..", "data", "latest.json")

TICKERS = {
    "^DJI":  "道瓊工業",
    "^GSPC": "S&P 500",
    "^IXIC": "那斯達克",
    "^SOX":  "費城半導體",
}


def fetch_us_indices():
    return fetch_many(TICKERS)


def main():
    us_data = fetch_us_indices()

    # 讀取既有 latest.json，合併後寫回
    data = {}
    if os.path.exists(DATA_FILE) and os.path.getsize(DATA_FILE) > 2:
        with open(DATA_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)

    data["date"]        = now_taipei_str()[:10]
    if not us_data:
        print("[錯誤] 全部抓取失敗，保留舊資料不覆寫")
        sys.exit(1)
    data["us_indices"] = us_data
    data["us_updated"]  = now_taipei_str()

    with open(DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

    print(f"\n已寫入 {DATA_FILE}")


if __name__ == "__main__":
    main()
