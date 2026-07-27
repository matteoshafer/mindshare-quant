"""Combine the three collectors into a single cross-sectional mindshare score.

Design choice: "mindshare" = volume/velocity of attention (how much a stock
is being talked about, relative to the rest of the universe *today*), kept
separate from *sentiment* (bullish/bearish tilt of that attention). A stock
can have huge mindshare with negative sentiment (a meltdown everyone's
talking about) -- that's a very different trade signal than huge mindshare
with positive sentiment (a squeeze/momentum setup), so collapsing the two
into one number would throw away the more actionable part.
"""
from __future__ import annotations

import pandas as pd
import numpy as np

import config
from collectors import reddit, stocktwits, trends


def _zscore(s: pd.Series) -> pd.Series:
    s = s.astype(float)
    mu, sigma = s.mean(skipna=True), s.std(skipna=True)
    if not sigma or np.isnan(sigma):
        return pd.Series(0.0, index=s.index)
    return (s - mu) / sigma


def compute_mindshare(symbols: list[str] | None = None,
                       use_reddit: bool = True,
                       use_stocktwits: bool = True,
                       use_trends: bool = True) -> pd.DataFrame:
    symbols = symbols or config.SYMBOLS
    universe = [u for u in config.UNIVERSE if u["symbol"] in symbols]

    merged = pd.DataFrame({"symbol": symbols}).set_index("symbol")
    weights_used = {}

    if use_reddit:
        r = reddit.fetch_universe(symbols).set_index("symbol")
        merged["reddit_mentions"] = r["mention_count"]
        merged["reddit_authors"] = r["unique_authors"]
        merged["reddit_sentiment"] = r["avg_sentiment"]
        has_signal = r["error"].isna() if "error" in r else pd.Series(True, index=r.index)
        if (r["mention_count"].sum() > 0):
            z = 0.5 * _zscore(r["mention_count"]) + 0.5 * _zscore(r["unique_authors"])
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
            z = 0.5 * _zscore(st["message_count"]) + 0.5 * _zscore(st["unique_users"])
            merged["z_stocktwits"] = z
            weights_used["z_stocktwits"] = config.WEIGHT_STOCKTWITS
        else:
            merged["z_stocktwits"] = 0.0

    if use_trends:
        t = trends.fetch_live_interest(universe).set_index("symbol")
        merged["trends_interest"] = t["interest"]
        if t["interest"].notna().sum() > 0:
            merged["z_trends"] = _zscore(t["interest"].fillna(0))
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
    return merged.sort_values("mindshare_score", ascending=False)


if __name__ == "__main__":
    df = compute_mindshare(config.SYMBOLS[:8])
    pd.set_option("display.width", 160)
    pd.set_option("display.max_columns", 20)
    print(df)
