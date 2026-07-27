"""All configurable settings for the mindshare quant model."""

# ── Universe: small/mid-cap + meme-stock-prone names ─────────────────────────
# `name` is used for Google Trends search terms and loose text matching.
# `aliases` are extra tickers/nicknames seen in social text (e.g. old ticker).

UNIVERSE = [
    {"symbol": "GME",   "name": "GameStop"},
    {"symbol": "AMC",   "name": "AMC Entertainment"},
    {"symbol": "BBBY",  "name": "Bed Bath Beyond"},
    {"symbol": "KOSS",  "name": "Koss Corporation"},
    {"symbol": "BBIG",  "name": "Vinco Ventures"},
    {"symbol": "PLTR",  "name": "Palantir"},
    {"symbol": "SOFI",  "name": "SoFi Technologies"},
    {"symbol": "RIVN",  "name": "Rivian"},
    {"symbol": "LCID",  "name": "Lucid Motors"},
    {"symbol": "NIO",   "name": "Nio Inc"},
    {"symbol": "CVNA",  "name": "Carvana"},
    {"symbol": "UPST",  "name": "Upstart"},
    {"symbol": "AFRM",  "name": "Affirm"},
    {"symbol": "COIN",  "name": "Coinbase"},
    {"symbol": "MARA",  "name": "Marathon Digital"},
    {"symbol": "RIOT",  "name": "Riot Platforms"},
    {"symbol": "MSTR",  "name": "MicroStrategy"},
    {"symbol": "DKNG",  "name": "DraftKings"},
    {"symbol": "PLUG",  "name": "Plug Power"},
    {"symbol": "FCEL",  "name": "FuelCell Energy"},
    {"symbol": "CLOV",  "name": "Clover Health"},
    {"symbol": "SPCE",  "name": "Virgin Galactic"},
    {"symbol": "TLRY",  "name": "Tilray"},
    {"symbol": "SNDL",  "name": "SNDL Inc"},
    {"symbol": "ATER",  "name": "Aterian"},
    {"symbol": "DJT",   "name": "Trump Media Technology"},
    {"symbol": "PHUN",  "name": "Phunware"},
    {"symbol": "CVKD",  "name": "Cadrenal Therapeutics"},
    {"symbol": "SIRI",  "name": "Sirius XM"},
    {"symbol": "IONQ",  "name": "IonQ"},
    {"symbol": "SMCI",  "name": "Super Micro Computer"},
    {"symbol": "ROOT",  "name": "Root Insurance"},
    {"symbol": "OPEN",  "name": "Opendoor Technologies"},
    {"symbol": "FUBO",  "name": "fuboTV"},
    {"symbol": "BBAI",  "name": "BigBear.ai"},
    {"symbol": "SOUN",  "name": "SoundHound AI"},
]

SYMBOLS = [u["symbol"] for u in UNIVERSE]

# ── Reddit ─────────────────────────────────────────────────────────────────

SUBREDDITS = [
    "wallstreetbets",
    "stocks",
    "smallstreetbets",
    "pennystocks",
    "RobinHoodPennyStocks",
    "shortsqueeze",
]

REDDIT_POST_LIMIT = 200        # posts to scan per subreddit per run
REDDIT_LOOKBACK_HOURS = 24     # only count posts newer than this

# ── StockTwits ────────────────────────────────────────────────────────────

STOCKTWITS_MSG_LIMIT = 30      # messages returned per symbol by the public API
STOCKTWITS_REQUEST_DELAY = 1.5 # seconds between requests (be polite / avoid 429s)

# ── Google Trends ─────────────────────────────────────────────────────────

TRENDS_TIMEFRAME_LIVE = "now 7-d"
TRENDS_TIMEFRAME_HISTORY = "today 5-y"
TRENDS_BATCH_SIZE = 5           # pytrends allows max 5 terms per request
TRENDS_REQUEST_DELAY = 2.0

# ── Mindshare factor weights ──────────────────────────────────────────────

WEIGHT_REDDIT = 0.4
WEIGHT_STOCKTWITS = 0.35
WEIGHT_TRENDS = 0.25

# ── Storage ─────────────────────────────────────────────────────────────

SNAPSHOT_PATH = "data/mindshare_snapshots.csv"
TRENDS_HISTORY_CACHE = "data/trends_history_cache.csv"
PRICE_CACHE_DIR = "data/prices"
