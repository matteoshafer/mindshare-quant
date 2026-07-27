"""Daily live signal runner.

Pulls all 3 sources, computes today's mindshare ranking, prints the top
movers, and appends a snapshot to data/mindshare_snapshots.csv so a real
forward-tested history accumulates over time (see storage.py docstring for
why that matters).

Usage:
    python3 live_signal.py            # full universe
    python3 live_signal.py --top 10   # only print top 10
"""
from __future__ import annotations

import argparse
import pandas as pd

import config
import mindshare
import storage


def run(top_n: int = 15) -> pd.DataFrame:
    print(f"[live_signal] computing mindshare for {len(config.SYMBOLS)} symbols...")
    df = mindshare.compute_mindshare()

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

    days = storage.days_of_history()
    print(f"\n[live_signal] {days} day(s) of snapshot history accumulated so far "
          f"(need ~60+ for a meaningful walk-forward backtest of the live 3-source score).")

    return df


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--top", type=int, default=15)
    args = parser.parse_args()
    run(top_n=args.top)
