"""
fetch_options.py — 抓取台指選擇權壓力/支撐履約價（每月第三週四 20:00 執行）
來源：TAIFEX optDailyMarketReport
方法：各近月合約（非週選擇權）的成交量，取 Call 最大履約價 → 壓力，Put 最大 → 支撐
以成交量作為市場關注度指標（每日行情表另有 *未沖銷契約量 欄，需要時可改用 OI）
"""

import json
import os
import sys
from datetime import datetime, timedelta
import requests
import urllib3
from bs4 import BeautifulSoup

sys.stdout.reconfigure(encoding="utf-8")
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

DATA_FILE = os.path.join(os.path.dirname(__file__), "..", "data", "latest.json")

TAIFEX_OPT_MKT = "https://www.taifex.com.tw/cht/3/optDailyMarketReport"
TWSE_FMTQIK    = "https://www.twse.com.tw/rwd/zh/afterTrading/FMTQIK?response=json"

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
}


def _last_trading_date() -> str:
    """從 TWSE 取最近一個交易日（格式 YYYY/MM/DD）"""
    try:
        resp = requests.get(TWSE_FMTQIK, headers=HEADERS, timeout=15, verify=False)
        rows = resp.json().get("data", [])
        if rows:
            roc   = rows[-1][0]   # e.g. "115/05/08"
            parts = roc.split("/")
            year  = int(parts[0]) + 1911
            return f"{year}/{parts[1]}/{parts[2]}"
    except Exception:
        pass
    return datetime.now().strftime("%Y/%m/%d")


def fetch_strike_volumes(session: requests.Session, query_date: str) -> tuple:
    """
    從 TAIFEX optDailyMarketReport 取各履約價成交量（一般＋盤後合計）
    只取「近月」月選擇權：到期月份為 6 碼 YYYYMM（排除週選 W/F）、且到期日晚於查詢日的最近一個
    回傳 (resistance: int, support: int)

    2026-12-10 修正：
      - 舊版送 queryStartDate/commodityId，期交所不認 → 忽略日期、回預設頁（盤後時段）
      - 舊版沒有篩近月，把 202612~202706 所有月份加總 → 壓力/支撐跑到 ±30% 的遠價外
    """
    resistance = None
    support    = None

    try:
        resp = session.post(TAIFEX_OPT_MKT, data={
            "queryType":    "2",
            "marketCode":   "0",
            "commodity_id": "TXO",
            "queryDate":    query_date,
            "button":       "送出查詢",
        }, timeout=30)
        soup = BeautifulSoup(resp.text, "html.parser")

        call_vol = {}
        put_vol  = {}
        qd = query_date.replace("/", "")

        for tbl in soup.find_all("table"):
            rows = [[td.get_text(strip=True) for td in tr.find_all(["td", "th"])]
                    for tr in tbl.find_all("tr")]
            if len(rows) < 10 or "履約價" not in rows[0]:
                continue

            header = rows[0]
            try:
                i_vol = header.index("*合計成交量")
            except ValueError:
                print(f"[錯誤] 找不到合計成交量欄位，表頭: {header}")
                break

            # 近月 = 到期日 > 查詢日 的最近月選擇權
            monthly = sorted({(r[2], r[1]) for r in rows[1:]
                              if len(r) > i_vol and r[1].isdigit() and len(r[1]) == 6
                              and r[2].isdigit() and r[2] > qd})
            if not monthly:
                print("[錯誤] 找不到近月合約")
                break
            near_expiry, near = monthly[0]
            print(f"近月合約: {near}（到期 {near_expiry}）")

            for cells in rows[1:]:
                if len(cells) <= i_vol or cells[1] != near:
                    continue
                vol_str = cells[i_vol].replace(",", "")
                if not cells[3].isdigit() or not vol_str.isdigit():
                    continue
                strike, vol = int(cells[3]), int(vol_str)
                if vol <= 0:
                    continue
                if cells[4] == "Call":
                    call_vol[strike] = call_vol.get(strike, 0) + vol
                elif cells[4] == "Put":
                    put_vol[strike] = put_vol.get(strike, 0) + vol
            break  # 只處理第一個符合的表格

        if call_vol:
            resistance = max(call_vol, key=call_vol.get)
            print(f"壓力（Call 成交量最大履約價）: {resistance}  "
                  f"（成交量 {call_vol[resistance]:,} 口）")

        if put_vol:
            support = max(put_vol, key=put_vol.get)
            print(f"支撐（Put  成交量最大履約價）: {support}  "
                  f"（成交量 {put_vol[support]:,} 口）")

        if call_vol:
            top3c = sorted(call_vol.items(), key=lambda x: x[1], reverse=True)[:3]
            print(f"Call Top3: {top3c}")
        if put_vol:
            top3p = sorted(put_vol.items(), key=lambda x: x[1], reverse=True)[:3]
            print(f"Put  Top3: {top3p}")

    except Exception as e:
        print(f"[錯誤] 履約價成交量: {e}")

    return resistance, support


def main():
    print("=== 抓取選擇權壓力/支撐（每月第三週四）===")

    session = requests.Session()
    session.verify = False
    session.headers.update(HEADERS)
    session.get(TAIFEX_OPT_MKT, timeout=15)

    # 可指定日期重算：python scripts/fetch_options.py 2026/11/19
    query_date = sys.argv[1] if len(sys.argv) > 1 else _last_trading_date()
    print(f"查詢日期: {query_date}")

    resistance, support = fetch_strike_volumes(session, query_date)
    if resistance is None or support is None:
        print("[錯誤] 壓力/支撐抓取失敗，保留舊資料不覆寫")
        sys.exit(1)

    data = {}
    if os.path.exists(DATA_FILE) and os.path.getsize(DATA_FILE) > 2:
        with open(DATA_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)

    data["options_strikes"] = {
        "resistance": resistance,
        "support":    support,
        "month":      query_date[:7].replace("/", "-"),
        "data_date":  query_date.replace("/", "-"),
        "updated":    datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "note":       "近月月選擇權（一般＋盤後）成交量最大履約價",
    }

    with open(DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

    print(f"\n已寫入 {DATA_FILE}")


if __name__ == "__main__":
    main()
