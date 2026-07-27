"""Google Trends collector via pytrends (free, unofficial/unauthenticated).

This is the only free source with real multi-year historical depth, which
makes it the backbone of the initial backtest (see backtest.py). Live/recent
interest is also pulled to feed the daily mindshare score.

Google aggressively rate-limits multi-term batched queries, so this fetches
one term at a time with a delay + manual exponential backoff on 429s. Each
term's series is 0-100 relative to *its own* peak, not comparable across
tickers in raw form -- mindshare.py cross-sectionally z-scores it, which is
fine (rank/relative-move within the term's own history is what matters).
"""
from __future__ import annotations

import time
import pandas as pd
from pytrends.request import TrendReq

import config


def _client() -> TrendReq:
    return TrendReq(hl="en-US", tz=360, retries=0)


def _fetch_one(py: TrendReq, term: str, timeframe: str, max_attempts: int = 4) -> pd.DataFrame:
    delay = config.TRENDS_REQUEST_DELAY
    last_err = None
    for attempt in range(max_attempts):
        try:
            py.build_payload([term], timeframe=timeframe)
            return py.interest_over_time()
        except Exception as e:
            last_err = e
            is_429 = "429" in str(e)
            wait = delay * (2 ** attempt) if is_429 else delay
            time.sleep(wait)
    raise last_err


def fetch_live_interest(universe: list[dict] | None = None,
                         timeframe: str = config.TRENDS_TIMEFRAME_LIVE) -> pd.DataFrame:
    """Fetch recent (7-day) search interest for each ticker's company name.

    Returns one row per symbol with `interest` = mean interest over the window
    and `interest_latest` = most recent value, each 0-100 relative to that
    term's own peak in the window.
    """
    universe = universe or config.UNIVERSE
    py = _client()
    rows = []

    for u in universe:
        try:
            df = _fetch_one(py, u["name"], timeframe)
        except Exception as e:
            print(f"[trends] failed for {u['name']}: {e}")
            rows.append({"symbol": u["symbol"], "interest": None,
                         "interest_latest": None, "error": str(e)})
            time.sleep(config.TRENDS_REQUEST_DELAY)
            continue

        if df.empty or u["name"] not in df.columns:
            rows.append({"symbol": u["symbol"], "interest": 0.0,
                         "interest_latest": 0.0, "error": None})
        else:
            series = df[u["name"]]
            rows.append({
                "symbol": u["symbol"],
                "interest": float(series.mean()),
                "interest_latest": float(series.iloc[-1]),
                "error": None,
            })
        time.sleep(config.TRENDS_REQUEST_DELAY)

    return pd.DataFrame(rows)


def fetch_history(universe: list[dict] | None = None,
                   timeframe: str = config.TRENDS_TIMEFRAME_HISTORY) -> pd.DataFrame:
    """Fetch multi-year weekly interest history per symbol (long-running).

    Returns a long-format DataFrame: date, symbol, interest.
    """
    universe = universe or config.UNIVERSE
    py = _client()
    frames = []

    for u in universe:
        try:
            df = _fetch_one(py, u["name"], timeframe)
        except Exception as e:
            print(f"[trends] history failed for {u['name']}: {e}")
            time.sleep(config.TRENDS_REQUEST_DELAY)
            continue

        if not df.empty and u["name"] in df.columns:
            sub = df[[u["name"]]].reset_index()
            sub.columns = ["date", "interest"]
            sub["symbol"] = u["symbol"]
            frames.append(sub[["date", "symbol", "interest"]])

        time.sleep(config.TRENDS_REQUEST_DELAY)

    if not frames:
        return pd.DataFrame(columns=["date", "symbol", "interest"])
    return pd.concat(frames, ignore_index=True)


if __name__ == "__main__":
    df = fetch_live_interest(config.UNIVERSE[:5])
    print(df)
