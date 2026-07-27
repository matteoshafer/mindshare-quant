"""StockTwits collector — free public API, no auth required.

Endpoint returns the most recent messages for a symbol, each optionally
tagged with a user-provided Bullish/Bearish sentiment label.
"""
from __future__ import annotations

import time
import requests
import pandas as pd

from config import STOCKTWITS_REQUEST_DELAY

BASE_URL = "https://api.stocktwits.com/api/2/streams/symbol/{symbol}.json"
HEADERS = {"User-Agent": "mindshare-quant/0.1 (research tool)"}


def fetch_symbol(symbol: str) -> dict:
    """Fetch recent StockTwits stream for a symbol. Returns raw metrics dict."""
    url = BASE_URL.format(symbol=symbol)
    try:
        r = requests.get(url, headers=HEADERS, timeout=15)
        r.raise_for_status()
    except requests.RequestException as e:
        return {"symbol": symbol, "error": str(e), "message_count": 0,
                "bullish": 0, "bearish": 0, "unique_users": 0, "watchers": None}

    data = r.json()
    messages = data.get("messages", [])

    bullish = bearish = 0
    users = set()
    for m in messages:
        sentiment = (m.get("entities") or {}).get("sentiment")
        if sentiment:
            label = sentiment.get("basic")
            if label == "Bullish":
                bullish += 1
            elif label == "Bearish":
                bearish += 1
        user_id = (m.get("user") or {}).get("id")
        if user_id is not None:
            users.add(user_id)

    watchers = (data.get("symbol") or {}).get("watchlist_count")

    return {
        "symbol": symbol,
        "message_count": len(messages),
        "bullish": bullish,
        "bearish": bearish,
        "unique_users": len(users),
        "watchers": watchers,
        "error": None,
    }


def fetch_universe(symbols: list[str], delay: float = STOCKTWITS_REQUEST_DELAY) -> pd.DataFrame:
    """Fetch StockTwits metrics for every symbol in the universe, rate-limited."""
    rows = []
    for i, sym in enumerate(symbols):
        rows.append(fetch_symbol(sym))
        if i < len(symbols) - 1:
            time.sleep(delay)
    return pd.DataFrame(rows)


if __name__ == "__main__":
    import config
    df = fetch_universe(config.SYMBOLS[:5])
    print(df)
