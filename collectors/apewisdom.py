"""ApeWisdom collector -- free, unauthenticated, third-party aggregator of
Reddit stock mentions (WSB, r/stocks, etc.).

Reddit's own API now requires going through their "Responsible Builder
Policy" review for this kind of use case (automated stock-mention tracking),
and that application was rejected. ApeWisdom already does the same
mention-counting as a public service, with no auth or approval gate, and
usefully includes a same-call 24h-ago comparison -- so abnormal attention
can be computed immediately instead of waiting on our own accumulated
snapshot history to build a baseline (see mindshare.py).
"""
from __future__ import annotations

import time
import requests
import pandas as pd

BASE_URL = "https://apewisdom.io/api/v1.0/filter/{filter}/page/{page}"
HEADERS = {"User-Agent": "mindshare-quant/0.1 (research tool)"}


def fetch_rankings(filter_name: str = "all-stocks", max_pages: int = 11,
                    delay: float = 0.5) -> pd.DataFrame:
    """Fetch the full current mention-ranking table. `filter_name` can be
    'all-stocks' (aggregated across subs) or a specific subreddit name."""
    rows = []
    page = 1
    while page <= max_pages:
        try:
            r = requests.get(BASE_URL.format(filter=filter_name, page=page),
                              headers=HEADERS, timeout=15)
            r.raise_for_status()
            data = r.json()
        except (requests.RequestException, ValueError) as e:
            print(f"[apewisdom] page {page} failed: {e}")
            break

        results = data.get("results", [])
        if not results:
            break
        rows.extend(results)

        total_pages = data.get("pages", 1)
        if page >= total_pages:
            break
        page += 1
        time.sleep(delay)

    if not rows:
        return pd.DataFrame(columns=["ticker", "mentions", "upvotes", "rank",
                                      "rank_24h_ago", "mentions_24h_ago"])
    return pd.DataFrame(rows)


def fetch_universe(symbols: list[str], filter_name: str = "all-stocks") -> pd.DataFrame:
    """Look up each symbol in the current rankings. Symbols with no chatter
    today simply don't appear in the ranked list -- that's a real 0, not
    missing data, so they're filled with zeros rather than NaN."""
    rankings = fetch_rankings(filter_name).set_index("ticker")

    def _int_or(val, default=0):
        return int(val) if pd.notna(val) else default

    rows = []
    for sym in symbols:
        if sym in rankings.index:
            row = rankings.loc[sym]
            if isinstance(row, pd.DataFrame):  # duplicate ticker rows, take first
                row = row.iloc[0]
            rows.append({
                "symbol": sym,
                "mentions": _int_or(row["mentions"]),
                "upvotes": _int_or(row["upvotes"]),
                "mentions_24h_ago": _int_or(row["mentions_24h_ago"]),
                "rank": _int_or(row["rank"], default=None),
                "rank_24h_ago": _int_or(row["rank_24h_ago"], default=None),
            })
        else:
            rows.append({
                "symbol": sym, "mentions": 0, "upvotes": 0,
                "mentions_24h_ago": 0, "rank": None, "rank_24h_ago": None,
            })
    return pd.DataFrame(rows)


if __name__ == "__main__":
    import config
    df = fetch_universe(config.SYMBOLS)
    pd.set_option("display.width", 160)
    print(df.sort_values("mentions", ascending=False))
