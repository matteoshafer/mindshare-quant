"""Historical backtest of the mindshare factor.

IMPORTANT LIMITATION: Reddit and StockTwits only expose recent data through
their free APIs -- there's no historical archive, so they can't be backtested
today. This backtest uses Google Trends search interest (which does have
~5 years of free history) as the mindshare proxy. Treat this as a proxy
check on the *concept* ("does elevated public attention predict returns?"),
not a backtest of the exact live 3-source score in mindshare.py. A true
backtest of the full score will only be possible after storage.py has
accumulated enough daily snapshots (see storage.days_of_history()).

Two signals are tested and compared:

- `interest`: raw search-interest level (the original version of this
  backtest). Result was a null/noise-level spread -- being a stock that's
  *generally* talked about a lot isn't predictive on its own.
- `abnormal`: abnormal attention, i.e. this week's interest relative to the
  stock's own trailing 8-week baseline (log-ratio, a la Da/Engelberg/Gao's
  "In Search of Attention" abnormal search volume index). This asks a
  different, more specific question: does a *spike* in attention relative
  to a stock's own normal chatter level predict returns -- which is closer
  to what actually happens before a squeeze/breakout than the raw level is.

Methodology: weekly cross-sectional tercile sort (High/Mid/Low), forward
returns measured 5 and 20 trading days later, spread = High minus Low. Also
double-sorts on trailing 20-day momentum to check whether any effect is
just momentum in disguise.
"""
from __future__ import annotations

import os
import numpy as np
import pandas as pd

import config
import prices
from collectors import trends


def get_trends_history(universe: list[dict] | None = None, force_refresh: bool = False) -> pd.DataFrame:
    """Load cached trends history, fetching only symbols missing from the
    cache (the cache is shared across runs with different subsets of the
    universe, so it must be topped up rather than blindly reused)."""
    universe = universe or config.UNIVERSE
    path = config.TRENDS_HISTORY_CACHE
    wanted_symbols = {u["symbol"] for u in universe}

    cached = pd.DataFrame(columns=["date", "symbol", "interest"])
    if not force_refresh and os.path.exists(path):
        cached = pd.read_csv(path, parse_dates=["date"])

    have_symbols = set(cached["symbol"].unique()) if not cached.empty else set()
    missing = [u for u in universe if u["symbol"] not in have_symbols]

    if missing:
        print(f"[backtest] fetching trends history for {len(missing)} missing symbol(s) "
              f"(slow, rate-limited): {[u['symbol'] for u in missing]}")
        fresh = trends.fetch_history(missing)
        cached = pd.concat([cached, fresh], ignore_index=True)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        cached.to_csv(path, index=False)
        print(f"[backtest] cache now has {len(cached)} rows -> {path}")
    else:
        print(f"[backtest] cache already covers all {len(wanted_symbols)} requested symbols")

    return cached[cached["symbol"].isin(wanted_symbols)]


def build_panel(universe: list[dict] | None = None) -> pd.DataFrame:
    universe = universe or config.UNIVERSE
    symbols = [u["symbol"] for u in universe]

    trends_hist = get_trends_history(universe)
    if trends_hist.empty:
        raise RuntimeError("no trends history available -- Google Trends may be rate-limiting this run")

    price_data = prices.fetch_universe_daily(symbols, period="5y")

    rows = []
    for sym in symbols:
        if sym not in price_data:
            continue
        pdf = prices.forward_returns(price_data[sym], horizons=[5, 20])
        pdf["mom_20"] = prices.trailing_return(price_data[sym], window=20)
        pdf = pdf.reset_index().rename(columns={"date": "trade_date"})
        pdf["trade_date"] = pd.to_datetime(pdf["trade_date"], utc=True).dt.tz_localize(None)

        tdf = trends_hist[trends_hist["symbol"] == sym][["date", "interest"]].copy()
        tdf["date"] = pd.to_datetime(tdf["date"]).dt.tz_localize(None)
        if tdf.empty:
            continue

        # Map each weekly trends observation to the next available trading day
        tdf = tdf.sort_values("date")
        pdf = pdf.sort_values("trade_date")
        merged = pd.merge_asof(tdf, pdf, left_on="date", right_on="trade_date",
                                direction="forward", tolerance=pd.Timedelta(days=7))
        merged["symbol"] = sym
        rows.append(merged.dropna(subset=["trade_date"]))

    if not rows:
        return pd.DataFrame()
    panel = pd.concat(rows, ignore_index=True)

    # Abnormal attention: this observation vs. the stock's own trailing
    # baseline, computed per symbol so nothing looks ahead in time.
    panel = panel.sort_values(["symbol", "date"])
    baseline = panel.groupby("symbol")["interest"].transform(
        lambda s: s.shift(1).rolling(window=8, min_periods=4).mean()
    )
    panel["baseline"] = baseline
    panel["abnormal"] = np.log1p(panel["interest"]) - np.log1p(panel["baseline"])

    return panel


def _tercile(s: pd.Series) -> pd.Series:
    try:
        return pd.qcut(s, 3, labels=["Low", "Mid", "High"], duplicates="drop")
    except ValueError:
        return pd.Series(["Mid"] * len(s), index=s.index)


def _winsorize(s: pd.Series, lower: float = 0.01, upper: float = 0.99) -> pd.Series:
    """Clip extreme returns so a handful of squeeze/delisting events (this
    universe is full of them -- GME/AMC/BBIG 2021, BBBY 2023, etc.) don't
    dominate the mean of a small cross-section."""
    lo, hi = s.quantile(lower), s.quantile(upper)
    return s.clip(lo, hi)


def _score_signal(panel: pd.DataFrame, signal_col: str) -> dict:
    """Tercile-sort `signal_col` cross-sectionally per date and score forward
    returns. Rows where signal_col is NaN (e.g. abnormal needs 4+ weeks of
    trailing history) are dropped for this signal only."""
    sub = panel.dropna(subset=[signal_col]).copy()
    if sub.empty:
        return {}

    sub["tercile"] = sub.groupby("date")[signal_col].transform(_tercile)
    sub["mom_tercile"] = sub.groupby("date")["mom_20"].transform(
        lambda s: _tercile(s) if s.notna().sum() >= 3 else pd.Series(["Mid"] * len(s), index=s.index)
    )

    out = {"n_observations": len(sub), "n_symbols": sub["symbol"].nunique()}
    for horizon in [5, 20]:
        col = f"fwd_ret_{horizon}"
        by_tercile = sub.groupby("tercile", observed=True)[col].agg(["mean", "std", "count"])
        by_tercile["se"] = by_tercile["std"] / np.sqrt(by_tercile["count"])
        out[f"h{horizon}_simple"] = by_tercile

        spread = se_spread = None
        if "High" in by_tercile.index and "Low" in by_tercile.index:
            spread = by_tercile.loc["High", "mean"] - by_tercile.loc["Low", "mean"]
            se_spread = float(np.sqrt(by_tercile.loc["High", "se"] ** 2 + by_tercile.loc["Low", "se"] ** 2))
        out[f"h{horizon}_spread"] = spread
        out[f"h{horizon}_spread_tstat"] = (spread / se_spread) if spread is not None and se_spread else None

        neutral_spreads = []
        for _, grp in sub.groupby("mom_tercile", observed=True):
            bt = grp.groupby("tercile", observed=True)[col].mean()
            if "High" in bt.index and "Low" in bt.index:
                neutral_spreads.append(bt["High"] - bt["Low"])
        out[f"h{horizon}_momentum_neutral_spread"] = float(np.mean(neutral_spreads)) if neutral_spreads else None

    return out


def run_backtest(universe: list[dict] | None = None) -> dict:
    panel = build_panel(universe)
    if panel.empty:
        print("[backtest] no data to backtest")
        return {}

    for h in [5, 20]:
        panel[f"fwd_ret_{h}"] = _winsorize(panel[f"fwd_ret_{h}"])

    results = {
        "date_range": (panel["date"].min(), panel["date"].max()),
        "level": _score_signal(panel, "interest"),
        "abnormal": _score_signal(panel, "abnormal"),
    }
    return results


def print_results(results: dict) -> None:
    if not results:
        print("No results.")
        return
    print(f"\nDate range: {results['date_range'][0].date()} -> {results['date_range'][1].date()}")

    for label, key in [("RAW LEVEL (search interest)", "level"),
                        ("ABNORMAL (interest vs. own trailing 8-wk baseline)", "abnormal")]:
        res = results[key]
        if not res:
            print(f"\n=== {label}: no data ===")
            continue
        print(f"\n=== {label} === ({res['n_observations']} obs, {res['n_symbols']} symbols)")
        for h in [5, 20]:
            print(f"--- {h}-trading-day forward return, by tercile ---")
            print(res[f"h{h}_simple"])
            spread, t = res[f"h{h}_spread"], res[f"h{h}_spread_tstat"]
            if spread is not None:
                print(f"High-Low spread: {spread:.4%}  (t-stat ~{t:.2f})" if t else f"High-Low spread: {spread:.4%}")
            mn = res[f"h{h}_momentum_neutral_spread"]
            print(f"High-Low spread, momentum-neutral: {mn:.4%}" if mn is not None else "momentum-neutral: n/a")
            print()


if __name__ == "__main__":
    res = run_backtest()
    print_results(res)
