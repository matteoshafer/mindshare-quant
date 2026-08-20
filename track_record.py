"""Walk-forward track record of the live mindshare_score, using accumulated
daily snapshots from data/mindshare_snapshots.csv.

backtest.py can only test Google Trends interest historically (5 years),
because Reddit and StockTwits have no free historical archive -- that's a
proxy for the *concept*, not the actual live 3-source score. This script is
the real thing: for every past date live_signal.py ran, look up what each
symbol's mindshare_score actually was, then check what its price did
afterward. It's the honest, no-lookahead answer to "would this have worked,"
using nothing but what the live system actually saw and stored.

Early on this is a small-sample, informational read, not a statistically
meaningful backtest -- the reported n makes that explicit. It gets more
meaningful every day the cron keeps running.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

import prices
import storage

HORIZONS = (5, 10)
MIN_DATES_FOR_STATS = 10   # snapshot dates needed before terciles are worth reading at all


def build_panel(horizons: tuple[int, ...] = HORIZONS) -> pd.DataFrame:
    snaps = storage.load_snapshots()
    if snaps.empty:
        return pd.DataFrame()

    symbols = sorted(snaps["symbol"].unique().tolist())
    price_data = prices.fetch_universe_daily(symbols, period="1y")

    rows = []
    for sym in symbols:
        if sym not in price_data:
            continue
        pdf = prices.forward_returns(price_data[sym], horizons=list(horizons))
        pdf = pdf.reset_index().rename(columns={"date": "trade_date"})
        pdf["trade_date"] = pd.to_datetime(pdf["trade_date"], utc=True).dt.tz_localize(None)
        pdf = pdf.sort_values("trade_date")

        sdf = snaps[snaps["symbol"] == sym][["date", "mindshare_score"]].copy()
        sdf["date"] = pd.to_datetime(sdf["date"]).dt.tz_localize(None)
        sdf = sdf.sort_values("date")
        if sdf.empty:
            continue

        merged = pd.merge_asof(sdf, pdf, left_on="date", right_on="trade_date",
                                direction="forward", tolerance=pd.Timedelta(days=5))
        merged["symbol"] = sym
        rows.append(merged.dropna(subset=["trade_date"]))

    if not rows:
        return pd.DataFrame()
    return pd.concat(rows, ignore_index=True)


def _tercile(s: pd.Series) -> pd.Series:
    try:
        return pd.qcut(s, 3, labels=["Low", "Mid", "High"], duplicates="drop")
    except ValueError:
        return pd.Series(["Mid"] * len(s), index=s.index)


def run(horizons: tuple[int, ...] = HORIZONS) -> dict:
    panel = build_panel(horizons)
    if panel.empty:
        return {}

    results = {"n_dates": panel["date"].nunique(), "n_obs": len(panel)}
    for h in horizons:
        col = f"fwd_ret_{h}"
        sub = panel.dropna(subset=[col]).copy()
        if sub.empty:
            continue
        n_dates = sub["date"].nunique()
        results[f"h{h}_n_dates"] = n_dates
        if n_dates < 2:
            continue

        sub["tercile"] = sub.groupby("date")["mindshare_score"].transform(_tercile)
        by = sub.groupby("tercile", observed=True)[col].agg(["mean", "std", "count"])
        results[f"h{h}"] = by
        if "High" in by.index and "Low" in by.index:
            results[f"h{h}_spread"] = by.loc["High", "mean"] - by.loc["Low", "mean"]

    return results


def print_results(results: dict) -> None:
    if not results:
        print("No accumulated snapshot history with realized forward returns yet -- "
              "run live_signal.py for a few more days first.")
        return

    print(f"Live track record: {results['n_dates']} snapshot date(s), {results['n_obs']} "
          f"symbol-date observations recorded so far.")
    print("This is the actual 3-source live mindshare_score (not the Trends-only proxy "
          f"in backtest.py). Below {MIN_DATES_FOR_STATS} snapshot dates, read this as "
          "informational only -- not enough independent dates for the tercile spread to "
          "mean anything statistically.\n")

    for h in HORIZONS:
        n_dates = results.get(f"h{h}_n_dates", 0)
        if f"h{h}" not in results:
            print(f"--- {h}-trading-day forward return: no snapshot is old enough yet "
                  f"to have a realized {h}-day return ---\n")
            continue
        flag = "" if n_dates >= MIN_DATES_FOR_STATS else "  [informational only, n too small]"
        print(f"--- {h}-trading-day forward return, by live mindshare_score tercile "
              f"({n_dates} dates){flag} ---")
        print(results[f"h{h}"])
        spread = results.get(f"h{h}_spread")
        print(f"High-Low spread: {spread:.4%}\n" if spread is not None else "\n")


if __name__ == "__main__":
    res = run()
    print_results(res)
