"""Append-only daily snapshot storage.

Reddit and StockTwits only expose recent/live data through their free APIs
-- there's no historical archive to backtest against. So the honest way to
validate the mindshare factor on those two sources is to start recording a
daily snapshot now and let a real forward-looking track record accumulate.
Google Trends is the exception (see backtest.py), since it does have free
multi-year history.
"""
from __future__ import annotations

import os
import datetime as dt
import pandas as pd

import config


def append_snapshot(mindshare_df: pd.DataFrame, as_of: dt.date | None = None) -> None:
    """Append today's mindshare_df (indexed by symbol) to the snapshot CSV."""
    as_of = as_of or dt.date.today()
    out = mindshare_df.reset_index().copy()
    out.insert(0, "date", as_of.isoformat())

    path = config.SNAPSHOT_PATH
    os.makedirs(os.path.dirname(path), exist_ok=True)

    if os.path.exists(path):
        existing = pd.read_csv(path)
        existing = existing[existing["date"] != as_of.isoformat()]  # avoid dup for same day
        combined = pd.concat([existing, out], ignore_index=True)
    else:
        combined = out

    combined.to_csv(path, index=False)
    print(f"[storage] appended {len(out)} rows for {as_of.isoformat()} -> {path} "
          f"({len(combined)} total rows)")


def load_snapshots() -> pd.DataFrame:
    path = config.SNAPSHOT_PATH
    if not os.path.exists(path):
        return pd.DataFrame()
    df = pd.read_csv(path, parse_dates=["date"])
    return df


def days_of_history() -> int:
    df = load_snapshots()
    if df.empty:
        return 0
    return df["date"].nunique()
