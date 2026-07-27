"""Price data via yfinance, with local CSV caching (same pattern as
signal-scanner-bot/fetchers.py, but daily bars for cross-sectional backtesting
instead of intraday technical signals)."""
from __future__ import annotations

import os
import time
import pandas as pd
import yfinance as yf

import config

os.makedirs(config.PRICE_CACHE_DIR, exist_ok=True)


def _cache_path(symbol: str) -> str:
    return os.path.join(config.PRICE_CACHE_DIR, f"{symbol}.csv")


def fetch_daily_history(symbol: str, period: str = "5y", use_cache: bool = True,
                         max_age_hours: float = 20) -> pd.DataFrame:
    """Fetch daily OHLCV for a symbol, caching to disk. Delisted/invalid
    tickers return an empty DataFrame rather than raising."""
    path = _cache_path(symbol)

    if use_cache and os.path.exists(path):
        age_hours = (time.time() - os.path.getmtime(path)) / 3600
        if age_hours < max_age_hours:
            return pd.read_csv(path, index_col=0, parse_dates=True)

    try:
        df = yf.Ticker(symbol).history(period=period, interval="1d")
    except Exception as e:
        print(f"[prices] {symbol}: fetch error {e}")
        df = pd.DataFrame()

    if df.empty:
        return df

    df.columns = [c.lower() for c in df.columns]
    df = df[["open", "high", "low", "close", "volume"]].copy()
    df.index.name = "date"
    df.to_csv(path)
    return df


def fetch_universe_daily(symbols: list[str] | None = None, period: str = "5y",
                          delay: float = 0.3) -> dict[str, pd.DataFrame]:
    symbols = symbols or config.SYMBOLS
    out = {}
    for sym in symbols:
        df = fetch_daily_history(sym, period=period)
        if not df.empty:
            out[sym] = df
        time.sleep(delay)
    return out


def forward_returns(df: pd.DataFrame, horizons: list[int] = (1, 5, 10, 20)) -> pd.DataFrame:
    """Add forward return columns (fwd_ret_{h}) to a price DataFrame, computed
    on close-to-close basis h trading days ahead."""
    out = df.copy()
    for h in horizons:
        out[f"fwd_ret_{h}"] = out["close"].shift(-h) / out["close"] - 1
    return out


def trailing_return(df: pd.DataFrame, window: int = 20) -> pd.Series:
    """Trailing return over `window` trading days, used as a momentum control."""
    return df["close"] / df["close"].shift(window) - 1


if __name__ == "__main__":
    data = fetch_universe_daily(config.SYMBOLS[:5], period="1y")
    for sym, df in data.items():
        print(sym, df.shape, df.index.min().date(), "->", df.index.max().date())
