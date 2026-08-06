"""Combine the three collectors into a single cross-sectional mindshare score.

Design choice: "mindshare" = volume/velocity of attention (how much a stock
is being talked about, relative to the rest of the universe *today*), kept
separate from *sentiment* (bullish/bearish tilt of that attention). A stock
can have huge mindshare with negative sentiment (a meltdown everyone's
talking about) -- that's a very different trade signal than huge mindshare
with positive sentiment (a squeeze/momentum setup), so collapsing the two
into one number would throw away the more actionable part.

Improvement: each source is scored as *abnormal* attention (this stock vs.
its own recent baseline) rather than raw level, whenever enough baseline
history exists -- see backtest.py's docstring for why (raw level tested as
noise; a spike relative to a stock's own normal chatter is the part that's
been shown to matter). Falls back to a raw cross-sectional z-score per
source until enough history has accumulated to build that baseline.

Reddit note: Reddit's own API now requires going through their "Responsible
Builder Policy" review for automated stock-mention tracking, and that
application was rejected. This uses ApeWisdom (apewisdom.io) instead -- a
free, unauthenticated third party that already aggregates Reddit stock
mentions (WSB, r/stocks, etc.) as a public service, and conveniently returns
a same-call 24h-ago comparison, so its abnormal-attention signal doesn't
need to wait on our own accumulated snapshot history the way Trends and
StockTwits do. `collectors/reddit.py` (direct PRAW) is left in the repo
unused in case direct Reddit access becomes available later.
"""
from __future__ import annotations

import os
import numpy as np
import pandas as pd

import config
import storage
from collectors import apewisdom, stocktwits, trends

TRENDS_BASELINE_MIN_COVERAGE = 0.5   # fraction of symbols needing cached trends history
OWN_HISTORY_MIN_DAYS = 5             # min accumulated daily snapshots before using it as a baseline
OWN_HISTORY_MIN_COVERAGE = 0.5


def _zscore(s: pd.Series) -> pd.Series:
    s = s.astype(float)
    mu, sigma = s.mean(skipna=True), s.std(skipna=True)
    if not sigma or np.isnan(sigma):
        return pd.Series(0.0, index=s.index)
    return (s - mu) / sigma


def _trends_baseline_map(symbols: list[str]) -> dict:
    """Trailing ~8-week mean search interest per symbol, excluding the most
    recent cached week so a live spike doesn't leak into its own baseline."""
    path = config.TRENDS_HISTORY_CACHE
    if not os.path.exists(path):
        return {}
    hist = pd.read_csv(path, parse_dates=["date"])
    hist = hist[hist["symbol"].isin(symbols)].sort_values("date")

    baseline = {}
    for sym, grp in hist.groupby("symbol"):
        vals = grp["interest"].dropna()
        if len(vals) >= 9:
            baseline[sym] = vals.iloc[-9:-1].mean()
        elif len(vals) >= 2:
            baseline[sym] = vals.iloc[:-1].mean()
    return baseline


def _own_history_baseline_map(symbols: list[str], metric_col: str, min_days: int = OWN_HISTORY_MIN_DAYS) -> dict:
    """Trailing mean of a snapshot metric from data/mindshare_snapshots.csv,
    per symbol, once enough accumulated daily history exists for it."""
    snaps = storage.load_snapshots()
    if snaps.empty or metric_col not in snaps.columns:
        return {}
    snaps = snaps[snaps["symbol"].isin(symbols)]
    counts = snaps.groupby("symbol")[metric_col].count()
    eligible = counts[counts >= min_days].index
    if len(eligible) == 0:
        return {}
    return snaps[snaps["symbol"].isin(eligible)].groupby("symbol")[metric_col].mean().to_dict()


def _abnormal_or_raw(current: pd.Series, baseline_map: dict, min_coverage: float) -> tuple[pd.Series, str]:
    """Return (signal, mode). Uses log(current)-log(baseline) abnormal attention
    if enough symbols have a baseline; otherwise falls back to the raw series
    (mixing raw and log-ratio scales in one cross-section would break the
    z-score, so it's all-or-nothing per source per run)."""
    baseline = current.index.to_series().map(baseline_map)
    coverage = baseline.notna().mean()
    if coverage >= min_coverage:
        abnormal = np.log1p(current.fillna(0)) - np.log1p(baseline)
        return abnormal.fillna(0.0), "abnormal"
    return current, "raw"


def compute_mindshare(symbols: list[str] | None = None,
                       use_reddit: bool = True,
                       use_stocktwits: bool = True,
                       use_trends: bool = True) -> pd.DataFrame:
    symbols = symbols or config.SYMBOLS
    universe = [u for u in config.UNIVERSE if u["symbol"] in symbols]
    modes = {}

    merged = pd.DataFrame({"symbol": symbols}).set_index("symbol")
    weights_used = {}

    if use_reddit:
        r = apewisdom.fetch_universe(symbols).set_index("symbol")
        merged["reddit_mentions"] = r["mentions"]
        merged["reddit_upvotes"] = r["upvotes"]
        merged["reddit_mentions_24h_ago"] = r["mentions_24h_ago"]
        if r["mentions"].sum() > 0:
            # ApeWisdom hands us a same-call 24h-ago baseline directly, so
            # abnormal attention is available immediately -- no bootstrap wait.
            abnormal = np.log1p(r["mentions"]) - np.log1p(r["mentions_24h_ago"])
            modes["reddit"] = "abnormal"
            z = 0.5 * _zscore(abnormal) + 0.5 * _zscore(r["upvotes"])
            merged["z_reddit"] = z
            weights_used["z_reddit"] = config.WEIGHT_REDDIT
        else:
            merged["z_reddit"] = 0.0

    if use_stocktwits:
        st = stocktwits.fetch_universe(symbols).set_index("symbol")
        merged["stocktwits_messages"] = st["message_count"]
        merged["stocktwits_users"] = st["unique_users"]
        total = st["bullish"] + st["bearish"]
        merged["stocktwits_bull_ratio"] = np.where(total > 0, st["bullish"] / total.replace(0, np.nan), np.nan)
        if st["message_count"].sum() > 0:
            baseline = _own_history_baseline_map(symbols, "stocktwits_messages")
            signal, mode = _abnormal_or_raw(st["message_count"], baseline, OWN_HISTORY_MIN_COVERAGE)
            modes["stocktwits"] = mode
            z = 0.5 * _zscore(signal) + 0.5 * _zscore(st["unique_users"])
            merged["z_stocktwits"] = z
            weights_used["z_stocktwits"] = config.WEIGHT_STOCKTWITS
        else:
            merged["z_stocktwits"] = 0.0

    if use_trends:
        t = trends.fetch_live_interest(universe).set_index("symbol")
        merged["trends_interest"] = t["interest"]
        if t["interest"].notna().sum() > 0:
            baseline = _trends_baseline_map(symbols)
            signal, mode = _abnormal_or_raw(t["interest"], baseline, TRENDS_BASELINE_MIN_COVERAGE)
            modes["trends"] = mode
            merged["z_trends"] = _zscore(signal)
            weights_used["z_trends"] = config.WEIGHT_TRENDS
        else:
            merged["z_trends"] = 0.0

    # Renormalize weights over whichever sources actually returned data
    total_w = sum(weights_used.values())
    if total_w > 0:
        merged["mindshare_score"] = sum(
            merged[col] * (w / total_w) for col, w in weights_used.items()
        )
    else:
        merged["mindshare_score"] = 0.0

    merged["mindshare_rank"] = merged["mindshare_score"].rank(ascending=False, method="min")
    merged.attrs["signal_modes"] = modes
    return merged.sort_values("mindshare_score", ascending=False)


if __name__ == "__main__":
    df = compute_mindshare(config.SYMBOLS[:8])
    pd.set_option("display.width", 160)
    pd.set_option("display.max_columns", 20)
    print(f"signal modes used: {df.attrs.get('signal_modes')}\n")
    print(df)
