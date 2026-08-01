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


def classify(row: pd.Series) -> str:
    """Attention alone doesn't say which way a stock breaks -- pairing it
    with trailing price trend splits high-mindshare names into two very
    different trade setups:
      - Momentum confirm: attention is elevated *and* price is already
        trending up -- the crowd is piling into a move that's working.
      - Crowded / potential fade: attention is elevated *while* price is
        trending down -- everyone's talking about a stock that's losing,
        which is either capitulation-forming-a-bottom or a falling knife.
      - Early / no confirmation: attention elevated, no clear trend yet.
    """
    mom = row.get("mom_20")
    if pd.isna(mom):
        return "no price data"
    if mom > MOMENTUM_THRESHOLD:
        return "Momentum confirm (price already trending up)"
    if mom < -MOMENTUM_THRESHOLD:
        return "Crowded / potential fade (price trending down)"
    return "Early / no trend confirmation yet"


def run(top_n: int = 15) -> pd.DataFrame:
    print(f"[live_signal] computing mindshare for {len(config.SYMBOLS)} symbols...")
    df = mindshare.compute_mindshare()
    print(f"[live_signal] signal modes used per source: {df.attrs.get('signal_modes')}")

    storage.append_snapshot(df)

    pd.set_option("display.width", 160)
    pd.set_option("display.max_columns", 20)
    pd.set_option("display.float_format", lambda x: f"{x:,.3f}")

    cols = ["mindshare_score", "mindshare_rank", "reddit_mentions", "stocktwits_messages",
            "stocktwits_bull_ratio", "trends_interest", "reddit_sentiment"]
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

    print(f"\nTop {top_n} mindshare names classified by trailing 20-day price trend:\n")
    print(top[["mindshare_score", "mom_20", "setup"]])

    days = storage.days_of_history()
    print(f"\n[live_signal] {days} day(s) of snapshot history accumulated so far "
          f"(need ~60+ for a meaningful walk-forward backtest of the live 3-source score).")

    return df


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--top", type=int, default=15)
    args = parser.parse_args()
    run(top_n=args.top)
