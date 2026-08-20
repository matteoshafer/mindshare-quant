"""Daily live signal runner.

Pulls all 3 sources, computes today's mindshare ranking, classifies the top
names by how attention relates to price trend, and appends a snapshot to
data/mindshare_snapshots.csv so a real forward-tested history accumulates
over time (see storage.py docstring for why that matters).

Usage:
    python3 live_signal.py            # full universe
    python3 live_signal.py --top 10   # only print top 10
"""
from __future__ import annotations

import argparse
import pandas as pd

import config
import mindshare
import prices
import storage

MOMENTUM_THRESHOLD = 0.05   # +/-5% trailing 20-trading-day return
BULLISH_THRESHOLD = 0.65    # StockTwits bull_ratio above this = crowd is bullish
BEARISH_THRESHOLD = 0.35    # below this = crowd is bearish


def _sentiment_bucket(bull_ratio) -> str:
    if pd.isna(bull_ratio):
        return "unknown"
    if bull_ratio >= BULLISH_THRESHOLD:
        return "bullish"
    if bull_ratio <= BEARISH_THRESHOLD:
        return "bearish"
    return "mixed"


def classify(row: pd.Series) -> str:
    """Attention alone doesn't say which way a stock breaks. Pairing it with
    trailing price trend *and* crowd sentiment (StockTwits bull_ratio) splits
    high-mindshare names into distinct setups instead of just two buckets:
      - price up + crowd bullish: the crowd piling into a move that's working.
      - price up + crowd not bought in: rising on attention the crowd hasn't
        caught up to yet -- possible early-stage move.
      - price down + crowd bullish: bulls buying a falling price -- either
        early conviction or a classic bag-holder setup, hard to tell apart
        from mindshare alone.
      - price down + crowd bearish/mixed: capitulation -- either forming a
        bottom or a falling knife everyone correctly hates.
      - no clear trend yet: attention elevated, price hasn't moved yet.
    """
    mom = row.get("mom_20")
    if pd.isna(mom):
        return "no price data"

    trend = "up" if mom > MOMENTUM_THRESHOLD else ("down" if mom < -MOMENTUM_THRESHOLD else "flat")
    sentiment = _sentiment_bucket(row.get("stocktwits_bull_ratio"))

    if trend == "up":
        if sentiment == "bullish":
            return "Momentum confirm (price up, crowd bullish)"
        return "Rising ahead of the crowd (price up, sentiment not yet bullish)"
    if trend == "down":
        if sentiment == "bullish":
            return "Dip-buying crowd (price down, crowd still bullish -- risky)"
        return "Capitulation / crowded short (price down, crowd bearish or split)"
    if sentiment == "bullish":
        return "Early bullish buildup (no trend yet, crowd already bullish)"
    if sentiment == "bearish":
        return "Early bearish buildup (no trend yet, crowd already bearish)"
    return "Early / no confirmation yet"


def run(top_n: int = 15) -> pd.DataFrame:
    print(f"[live_signal] computing mindshare for {len(config.SYMBOLS)} symbols...")
    df = mindshare.compute_mindshare()
    print(f"[live_signal] signal modes used per source: {df.attrs.get('signal_modes')}")

    storage.append_snapshot(df)

    pd.set_option("display.width", 160)
    pd.set_option("display.max_columns", 20)
    pd.set_option("display.float_format", lambda x: f"{x:,.3f}")

    cols = ["mindshare_score", "mindshare_rank", "reddit_mentions", "reddit_upvotes",
            "stocktwits_messages", "stocktwits_bull_ratio", "trends_interest"]
    cols = [c for c in cols if c in df.columns]

    print(f"\nTop {top_n} by mindshare (highest social attention, relative to this universe today):\n")
    print(df[cols].head(top_n))

    print(f"\nBottom {top_n} by mindshare (lowest social attention):\n")
    print(df[cols].tail(top_n))

    # Momentum-classify the top names -- this is the "how would you actually
    # use this" step: mindshare tells you *what's* being talked about,
    # trailing price trend tells you which of two very different setups
    # you're looking at.
    top = df.head(top_n).copy()
    mom_vals = {}
    for sym in top.index:
        pdf = prices.fetch_daily_history(sym, period="6mo")
        if pdf.empty or len(pdf) < 21:
            mom_vals[sym] = float("nan")
            continue
        mom_vals[sym] = prices.trailing_return(pdf, window=20).iloc[-1]
    top["mom_20"] = pd.Series(mom_vals)
    top["setup"] = top.apply(classify, axis=1)

    print(f"\nTop {top_n} mindshare names classified by trailing 20-day price trend + crowd sentiment:\n")
    print(top[["mindshare_score", "mom_20", "stocktwits_bull_ratio", "setup"]])

    days = storage.days_of_history()
    print(f"\n[live_signal] {days} day(s) of snapshot history accumulated so far "
          f"(need ~60+ for a statistically meaningful walk-forward backtest of the live "
          f"3-source score -- run track_record.py for the interim/informational read so far).")

    return df


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--top", type=int, default=15)
    args = parser.parse_args()
    run(top_n=args.top)
