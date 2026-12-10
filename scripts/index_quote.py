"""
index_quote.py — 美股/亞股指數「最近一個已收盤交易日」報價（共用模組）

為什麼需要：
  - Yahoo 日K 偶爾會漏掉最新一個交易日（亞股 08:10 抓時常缺前一日 → 顯示的是前天收盤）
  - 盤中執行時 iloc[-1] 會是「尚未收盤的當日K」
  - 舊版直接取最後兩根日K，不檢查日期 → 資料過期也看不出來

做法：
  1. 抓日K，剔除「交易所當地今天、且尚未收盤」的那根
  2. 用 5 分K 找出最近一個已收盤的交易日（期望日期）
  3. 日K 缺了期望日期 → 用該日 5 分K 最後一筆補上，標 approx=True
  4. 回傳 as_of（資料日期，交易所當地日期）供網頁/推播顯示
"""

import math
from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

import yfinance as yf

# 各交易所收盤時間（當地時間），收盤後再加緩衝才視為「當日K 已定案」
SESSION_CLOSE = {
    "America/New_York": time(16, 0),
    "Asia/Tokyo":       time(15, 30),
    "Asia/Seoul":       time(15, 30),
}
SETTLE_BUFFER = timedelta(minutes=30)


def _session_done(day, now_ex: datetime, tz_name: str) -> bool:
    """day（交易所當地日期）的交易時段是否已結束"""
    if day < now_ex.date():
        return True
    if day > now_ex.date():
        return False
    close_t = SESSION_CLOSE.get(tz_name, time(16, 0))
    close_dt = datetime.combine(day, close_t, tzinfo=now_ex.tzinfo) + SETTLE_BUFFER
    return now_ex >= close_dt


def fetch_quote(symbol: str, name: str) -> dict | None:
    tk = yf.Ticker(symbol)
    daily = tk.history(period="10d", interval="1d")
    if daily.empty:
        print(f"[警告] {symbol} 無日K資料")
        return None

    tz_name = str(daily.index.tz)
    now_ex = datetime.now(ZoneInfo(tz_name))

    closes = {}  # {date: (close, approx)}
    for ts, row in daily.iterrows():
        c = float(row["Close"])
        if math.isnan(c) or not _session_done(ts.date(), now_ex, tz_name):
            continue
        closes[ts.date()] = (c, False)

    # 用 5 分K 檢查日K 是否漏了最近一個已收盤交易日
    try:
        intra = tk.history(period="5d", interval="5m")
        if not intra.empty:
            last_px = intra["Close"].dropna().groupby(intra.index.date).last()
            done_days = [d for d in last_px.index if _session_done(d, now_ex, tz_name)]
            if done_days:
                expected = max(done_days)
                if expected not in closes:
                    closes[expected] = (float(last_px[expected]), True)
                    print(f"[警告] {symbol} 日K 缺 {expected}，改用 5 分K 最後一筆 {last_px[expected]:.2f}（近似值）")
    except Exception as e:
        print(f"[警告] {symbol} 5 分K 檢查失敗: {e}")

    days = sorted(closes)
    if len(days) < 2:
        print(f"[警告] {symbol} 已收盤資料不足")
        return None

    d1, d0 = days[-1], days[-2]
    close, approx = closes[d1]
    prev = closes[d0][0]
    change = close - prev
    q = {
        "name":       name,
        "close":      round(close, 2),
        "change":     round(change, 2),
        "change_pct": round(change / prev * 100, 2),
        "as_of":      d1.isoformat(),
    }
    if approx:
        q["approx"] = True
    print(f"{name}({symbol}) {d1}: {close:.2f}  {change:+.2f}  {q['change_pct']:+.2f}%"
          + ("  [近似]" if approx else ""))
    return q


def fetch_many(tickers: dict) -> dict:
    result = {}
    for symbol, name in tickers.items():
        try:
            q = fetch_quote(symbol, name)
            if q:
                result[symbol] = q
        except Exception as e:
            print(f"[錯誤] {symbol}: {e}")
    return result


def now_taipei_str() -> str:
    return datetime.now(ZoneInfo("Asia/Taipei")).strftime("%Y-%m-%d %H:%M:%S")
