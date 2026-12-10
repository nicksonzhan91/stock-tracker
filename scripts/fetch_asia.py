"""
fetch_asia.py — 抓取日韓即時指數（08:00 執行）
來源：Yahoo Finance (yfinance)
標的：^N225, ^KS11
"""

import json
import os
import sys
from index_quote import fetch_many, now_taipei_str

sys.stdout.reconfigure(encoding="utf-8")

DATA_FILE = os.path.join(os.path.dirname(__file__), "..", "data", "latest.json")

TICKERS = {
    "^N225": "日經 225",
    "^KS11": "韓國綜合",
}


def fetch_asia_indices():
    return fetch_many(TICKERS)


def main():
    asia_data = fetch_asia_indices()

    data = {}
    if os.path.exists(DATA_FILE) and os.path.getsize(DATA_FILE) > 2:
        with open(DATA_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)

    if not asia_data:
        print("[錯誤] 全部抓取失敗，保留舊資料不覆寫")
        sys.exit(1)
    data["asia_indices"] = asia_data
    data["asia_updated"] = now_taipei_str()

    with open(DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

    print(f"\n已寫入 {DATA_FILE}")


if __name__ == "__main__":
    main()
