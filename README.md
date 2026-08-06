# mindshare-quant

A quant model that ranks stocks by social-media "mindshare" — how much
abnormal attention they're getting on Reddit, StockTwits, and Google Trends
relative to their own normal baseline — and pairs that with price trend to
turn it into an actual trade classification, not just a popularity list.

Built entirely on free data sources, no paid API keys and no auth of any
kind required — Reddit mindshare comes via [ApeWisdom](https://apewisdom.io),
a free third-party aggregator, since Reddit's own API now requires an
application through their "Responsible Builder Policy" for this kind of use
case and that application was rejected (see Setup below).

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
[live_signal] signal modes used per source: {'reddit': 'abnormal', 'stocktwits': 'abnormal', 'trends': 'abnormal'}
[storage] appended 36 rows for 2026-08-05 -> data/mindshare_snapshots.csv (216 total rows)

Top 10 by mindshare (highest social attention, relative to this universe today):

        mindshare_score  mindshare_rank  reddit_mentions  reddit_upvotes  stocktwits_messages  stocktwits_bull_ratio  trends_interest
symbol
SOUN              1.588               1                44             140                   30                   1.000           12.220
SOFI              0.696               2                 3               8                   30                   0.571           40.189
DJT               0.578               3                 2               4                   30                   0.526           11.757
LCID              0.480               4                 1               1                   30                   0.429           29.077
SPCE              0.445               5                 1               7                   30                   0.714           51.704
DKNG              0.439               6                 6               8                   30                   0.583           40.604
TLRY              0.434               7                 0               0                   30                   0.778           44.249
AFRM              0.390               8                 1               3                   30                   1.000           56.036
IONQ              0.343               9                14              41                   30                   0.885           14.500
GME               0.243              10                 1               1                   30                   1.000           42.391

Top 10 mindshare names classified by trailing 20-day price trend:

        mindshare_score  mom_20                                           setup
symbol
SOUN              1.588  -0.054  Crowded / potential fade (price trending down)
SOFI              0.696   0.029               Early / no trend confirmation yet
DJT               0.578   0.173    Momentum confirm (price already trending up)
LCID              0.480   0.151    Momentum confirm (price already trending up)
SPCE              0.445   0.091    Momentum confirm (price already trending up)
DKNG              0.439  -0.199  Crowded / potential fade (price trending down)
TLRY              0.434   0.014               Early / no trend confirmation yet
AFRM              0.390  -0.035               Early / no trend confirmation yet
IONQ              0.343  -0.114  Crowded / potential fade (price trending down)
GME               0.243  -0.124  Crowded / potential fade (price trending down)
```

Reading this: SOUN is the standout — 44 Reddit mentions (its trailing
baseline is far lower) and 140 upvotes, by far the top score, but the price
is already trending down over the last 20 days, so it's flagged "crowded /
potential fade" rather than a buy signal. DJT, LCID, and SPCE are elevated
attention *and* an already-rising price — the crowd piling into a move
that's working. That pairing is the actual output to act on; the raw
mindshare ranking alone would have put SOUN on top with no way to tell
those two very different setups apart.

All three sources are in `abnormal` mode here: Trends always has a baseline
from its 5-year cache, Reddit (via ApeWisdom) gets a same-call 24h-ago
baseline for free, and StockTwits crossed its 5-day accumulated-snapshot
threshold (216 rows / 36 symbols = 6 days of history at this point).

## Setup

```bash
cd mindshare-quant
python3 -m venv venv && source venv/bin/activate
pip install -r requirements.txt
```

No auth needed for any source — that's it, `live_signal.py` is ready to run.

**Why not Reddit's own API:** `collectors/reddit.py` (direct PRAW) is still
in the repo and would work if you have Reddit API access, but as of this
writing Reddit requires new script apps used for automated stock-mention
tracking to go through a "Responsible Builder Policy" review, and that
application was rejected here. `collectors/apewisdom.py` is what's actually
wired into `mindshare.py` — it's a free, unauthenticated third party that
already aggregates the same Reddit stock-mention data as a public service.
If you get your own Reddit API access approved later, swapping `apewisdom`
back for `reddit` in `mindshare.py`'s import is a one-line change.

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

- **Reddit** (via ApeWisdom): mention count + upvotes across WSB/r/stocks/etc.
- **StockTwits**: message count + unique users in the most recent stream.
- **Google Trends**: search interest for the company name.

For each source, the *level* (mention count, interest, etc.) is converted to
*abnormal* attention — `log(current) - log(own trailing baseline)` — once a
baseline is available:

- Reddit: baseline = the same-call 24h-ago mention count ApeWisdom already
  returns, so this one is abnormal from the very first run.
- Trends: baseline = trailing 8-week mean from the cached 5-year history
  (`data/trends_history_cache.csv`), excluding the most recent week so a
  live spike can't leak into its own baseline.
- StockTwits: baseline = trailing mean from `data/mindshare_snapshots.csv`,
  once a symbol has 5+ days of accumulated history (StockTwits doesn't
  expose its own trailing comparison the way ApeWisdom does).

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
│   ├── apewisdom.py         Reddit mention aggregator (used) -- free, no auth
│   ├── reddit.py            Direct PRAW collector (unused -- see Setup)
│   ├── stocktwits.py        Public StockTwits stream API
│   └── trends.py            pytrends search-interest (live + history)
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
