# mindshare-quant

A quant model that ranks stocks by social-media "mindshare" — how much
abnormal attention they're getting on Reddit, StockTwits, and Google Trends
relative to their own normal baseline — and pairs that with price trend to
turn it into an actual trade classification, not just a popularity list.

Built entirely on free data sources. No paid API keys required (Reddit needs
a one-time free app registration; StockTwits and Google Trends need none).

## Why "abnormal" attention, not raw popularity

The first version of this scored stocks by raw attention *level* (how much
a stock is talked about, period). Backtested against 5 years of Google
Trends data, that had no real edge — being a stock people generally talk
about a lot isn't predictive by itself:

| Signal | 5-day High-Low spread | 20-day High-Low spread |
|---|---|---|
| Raw attention level | +0.51% (t ≈ 1.4, not significant) | -0.38% (t ≈ -0.5, not significant) |
| **Abnormal attention** (vs. own trailing 8-week baseline) | **+2.17% (t ≈ 5.95)** | **+3.84% (t ≈ 4.90)** |

"Abnormal" attention asks a more specific question: is this stock getting
*more* attention than *it usually does*, not just more than other stocks.
That's much closer to what precedes a real squeeze or breakout. The spread
holds up almost unchanged when neutralized against trailing 20-day momentum,
so it isn't just momentum wearing a disguise. (Methodology: weekly
cross-sectional tercile sort, forward returns winsorized at 1%/99%, see
`backtest.py`.)

Mindshare (attention volume) is also kept deliberately separate from
sentiment (bullish/bearish tilt of that attention) — a stock can have huge
mindshare with negative sentiment (a meltdown everyone's talking about),
which is a very different setup than huge mindshare with positive sentiment
(a squeeze). Collapsing the two into one number would erase that
distinction, so sentiment is reported alongside the score, not folded into it.

## Example run

```
$ python3 live_signal.py --top 10

[live_signal] computing mindshare for 36 symbols...
[live_signal] signal modes used per source: {'stocktwits': 'raw', 'trends': 'abnormal'}
[storage] appended 36 rows for 2026-07-31 -> data/mindshare_snapshots.csv (108 total rows)

Top 10 by mindshare (highest social attention, relative to this universe today):

        mindshare_score  mindshare_rank  reddit_mentions  stocktwits_messages  stocktwits_bull_ratio  trends_interest
symbol
LCID              0.850               1                 0                    30                   0.667           32.858
GME               0.804               2                 0                    30                   0.944           41.479
SPCE              0.711               3                 0                    30                   0.750           48.391
BBBY              0.677               4                 0                    30                   0.538           46.462
COIN              0.649               5                 0                    30                   1.000           46.006
RIVN              0.646               6                 0                    30                   0.714           41.876
DJT               0.469               7                 0                    30                   0.133           10.136
AFRM              0.453               8                 0                    30                   0.818           48.189
MSTR              0.406               9                 0                    30                   0.625           37.941
BBAI              0.322              10                 0                    30                   0.833           22.905

Top 10 mindshare names classified by trailing 20-day price trend:

        mindshare_score  mom_20                                           setup
symbol
LCID              0.850   0.220    Momentum confirm (price already trending up)
GME               0.804  -0.048               Early / no trend confirmation yet
SPCE              0.711  -0.065  Crowded / potential fade (price trending down)
BBBY              0.677  -0.127  Crowded / potential fade (price trending down)
COIN              0.649  -0.087  Crowded / potential fade (price trending down)
RIVN              0.646  -0.167  Crowded / potential fade (price trending down)
DJT               0.469   0.148    Momentum confirm (price already trending up)
AFRM              0.453  -0.151  Crowded / potential fade (price trending down)
MSTR              0.406  -0.062  Crowded / potential fade (price trending down)
BBAI              0.322  -0.221  Crowded / potential fade (price trending down)
```

Reading this: LCID and DJT are elevated attention *and* an already-rising
price — the crowd piling into a move that's working. SPCE, BBBY, COIN, RIVN,
AFRM, MSTR, and BBAI are elevated attention on names that are actually
trending *down* — either capitulation forming a bottom, or a falling knife.
That split is the actual output to act on; the raw ranking alone isn't.

(`reddit_mentions` is 0 here because Reddit wasn't authenticated for this
run — see Setup below. `stocktwits` is still in `raw` mode because the
daily-snapshot history it needs for its own abnormal baseline hadn't
accumulated 5 days yet at the time of this run.)

## Setup

```bash
cd mindshare-quant
python3 -m venv venv && source venv/bin/activate
pip install -r requirements.txt
```

StockTwits and Google Trends need no auth. Reddit requires a one-time free
app registration:

```bash
python3 -m collectors.reddit
```

This walks you through https://www.reddit.com/prefs/apps (create a "script"
app) and saves the client ID/secret to `.env`. If you skip it, Reddit is
silently excluded and the mindshare score reweights across the remaining
sources — nothing breaks.

## Usage

```bash
python3 live_signal.py              # today's mindshare ranking + setup classification, full universe
python3 live_signal.py --top 10     # only show top/bottom 10

python3 backtest.py                 # historical backtest, raw level vs. abnormal attention
```

`run_daily.sh` is scheduled via cron (`crontab -l`) to run `live_signal.py`
every weekday at 6pm and append a snapshot to `data/mindshare_snapshots.csv`.
That accumulated history is what lets Reddit and StockTwits eventually
switch from `raw` to `abnormal` mode too (see below).

## How the score is built

Each source contributes a signal, z-scored cross-sectionally against the
rest of `config.UNIVERSE`:

- **Reddit**: mention count + unique authors across `config.SUBREDDITS` in
  the last `REDDIT_LOOKBACK_HOURS`.
- **StockTwits**: message count + unique users in the most recent stream.
- **Google Trends**: search interest for the company name.

For each source, the *level* (mention count, interest, etc.) is converted to
*abnormal* attention — `log(current) - log(own trailing baseline)` — once
enough baseline history exists for at least half the universe:

- Trends: baseline = trailing 8-week mean from the cached 5-year history
  (`data/trends_history_cache.csv`), excluding the most recent week so a
  live spike can't leak into its own baseline.
- Reddit / StockTwits: baseline = trailing mean from
  `data/mindshare_snapshots.csv`, once a symbol has 5+ days of accumulated
  history.

If there isn't enough baseline coverage yet, that source falls back to a
plain cross-sectional z-score of the raw level instead — so the score is
always computable, it just gets sharper as more daily history accumulates.
`mindshare.compute_mindshare()` reports which mode (`raw` vs `abnormal`) was
used per source in `df.attrs["signal_modes"]`.

`mindshare_score` = weighted average of whichever sources returned data
(`WEIGHT_REDDIT` / `WEIGHT_STOCKTWITS` / `WEIGHT_TRENDS` in `config.py`,
renormalized over the sources actually available that run).

## Backtest limitations (read this before trusting the numbers)

Reddit and StockTwits only expose **recent/live** data through their free
APIs — there is no free historical archive of past mentions. That means:

- `backtest.py` can only backtest **Google Trends** search interest as a
  mindshare proxy, going back 5 years. It's a reasonable proxy for "was the
  public paying unusual attention to this stock," but it isn't the same
  signal as the live 3-source `mindshare_score`.
- A true backtest of the live score will only become possible once
  `data/mindshare_snapshots.csv` has accumulated enough daily history —
  check `storage.days_of_history()`. Treat anything before ~2-3 months of
  accumulated snapshots as too little data to draw conclusions from.
- The universe is small (~36 tickers) and dominated by historically
  extremely volatile names (2021 meme-stock era, several since delisted).
  Forward returns are winsorized at the 1%/99% level, but results should
  still be read as "does this look directionally real," not a
  production-grade Sharpe ratio.
- A handful of original meme-era tickers turned out delisted/bankrupt/
  renamed since (NKLA, WISH, PROG, IRNT, MULN, DWAC→DJT) — `config.UNIVERSE`
  was adjusted accordingly; price fetches fail gracefully for any symbol
  Yahoo no longer has data for.

## Project structure

```
mindshare-quant/
├── config.py              Universe, subreddits, weights, all thresholds
├── collectors/
│   ├── reddit.py           PRAW-based mention/sentiment scanner
│   ├── stocktwits.py       Public StockTwits stream API
│   └── trends.py           pytrends search-interest (live + history)
├── prices.py               yfinance OHLCV + forward returns, local cache
├── mindshare.py            Combines collectors into one cross-sectional score
├── storage.py              Appends daily snapshots for future backtesting
├── backtest.py             Raw-level vs. abnormal-attention historical backtest
├── live_signal.py          Daily entry point (also run by cron) + setup classification
└── run_daily.sh            Cron wrapper
```

## Disclaimer

Educational/research project, not investment advice. Small, volatile
universe; free-tier data with real coverage gaps (see Limitations); do your
own research before trading on any of this.
