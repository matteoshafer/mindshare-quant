"""Reddit collector — uses PRAW (OAuth script app, free, read-only).

Reddit's public JSON endpoints now block unauthenticated scraping (403), so
this needs a one-time free app registration, same spirit as the Telegram
bot setup in signal-scanner-bot. Credentials are cached in .env.
"""
from __future__ import annotations

import os
import re
import sys
import time
import datetime as dt

import pandas as pd
import praw
from dotenv import load_dotenv, set_key
from vaderSentiment.vaderSentiment import SentimentIntensityAnalyzer

import config

ENV_PATH = os.path.join(os.path.dirname(__file__), "..", ".env")
_analyzer = SentimentIntensityAnalyzer()


def _ensure_credentials() -> tuple[str, str, str] | None:
    """Load Reddit API credentials from .env, prompting once if missing.

    Returns None (instead of prompting) when stdin isn't interactive, so
    scheduled/automated runs degrade gracefully instead of hanging.
    """
    load_dotenv(ENV_PATH)
    client_id = os.getenv("REDDIT_CLIENT_ID")
    client_secret = os.getenv("REDDIT_CLIENT_SECRET")
    user_agent = os.getenv("REDDIT_USER_AGENT", "mindshare-quant/0.1")

    if client_id and client_secret:
        return client_id, client_secret, user_agent

    if not sys.stdin.isatty():
        print("[reddit] no credentials in .env and stdin is non-interactive; skipping Reddit collector "
              "(run `python3 -m collectors.reddit` in a terminal once to set up)")
        return None

    print("\n=== Reddit API setup (one-time, free) ===")
    print("1. Go to https://www.reddit.com/prefs/apps")
    print("2. Click 'create app' -> choose type 'script'")
    print("3. Redirect URI can be anything, e.g. http://localhost:8080")
    print("4. Copy the client ID (under the app name) and the secret\n")

    client_id = input("Paste your Reddit client ID: ").strip()
    client_secret = input("Paste your Reddit client secret: ").strip()

    if not os.path.exists(ENV_PATH):
        open(ENV_PATH, "a").close()
    set_key(ENV_PATH, "REDDIT_CLIENT_ID", client_id)
    set_key(ENV_PATH, "REDDIT_CLIENT_SECRET", client_secret)
    set_key(ENV_PATH, "REDDIT_USER_AGENT", user_agent)
    print("Saved credentials to .env\n")

    return client_id, client_secret, user_agent


def _get_client() -> praw.Reddit | None:
    try:
        creds = _ensure_credentials()
        if creds is None:
            return None
        client_id, client_secret, user_agent = creds
        reddit = praw.Reddit(
            client_id=client_id,
            client_secret=client_secret,
            user_agent=user_agent,
        )
        reddit.read_only = True
        return reddit
    except Exception as e:
        print(f"[reddit] could not initialize client: {e}")
        return None


def _build_ticker_pattern(symbols: list[str]) -> re.Pattern:
    # Matches $TICKER or a standalone all-caps TICKER (word boundary), case-sensitive
    alts = "|".join(re.escape(s) for s in symbols)
    return re.compile(rf"\$?\b({alts})\b")


def fetch_universe(symbols: list[str] | None = None) -> pd.DataFrame:
    """Scan configured subreddits for ticker mentions within the lookback window.

    Returns a DataFrame indexed by symbol with mention_count, unique_authors,
    avg_score (upvotes), and avg_sentiment (VADER compound, -1..1).
    """
    symbols = symbols or config.SYMBOLS
    reddit = _get_client()
    if reddit is None:
        return pd.DataFrame(
            [{"symbol": s, "mention_count": 0, "unique_authors": 0,
              "avg_score": 0.0, "avg_sentiment": 0.0, "error": "no_client"} for s in symbols]
        )

    pattern = _build_ticker_pattern(symbols)
    cutoff = dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=config.REDDIT_LOOKBACK_HOURS)

    counts: dict[str, dict] = {
        s: {"mentions": 0, "authors": set(), "scores": [], "sentiments": []} for s in symbols
    }

    for sub_name in config.SUBREDDITS:
        try:
            subreddit = reddit.subreddit(sub_name)
            for post in subreddit.new(limit=config.REDDIT_POST_LIMIT):
                created = dt.datetime.fromtimestamp(post.created_utc, tz=dt.timezone.utc)
                if created < cutoff:
                    break  # `.new()` is reverse-chronological
                text = f"{post.title} {post.selftext or ''}"
                matches = set(m.upper() for m in pattern.findall(text))
                if not matches:
                    continue
                sentiment = _analyzer.polarity_scores(text)["compound"]
                for sym in matches:
                    counts[sym]["mentions"] += 1
                    counts[sym]["authors"].add(str(post.author))
                    counts[sym]["scores"].append(post.score)
                    counts[sym]["sentiments"].append(sentiment)
        except Exception as e:
            print(f"[reddit] error scanning r/{sub_name}: {e}")
        time.sleep(1)

    rows = []
    for sym, c in counts.items():
        rows.append({
            "symbol": sym,
            "mention_count": c["mentions"],
            "unique_authors": len(c["authors"]),
            "avg_score": sum(c["scores"]) / len(c["scores"]) if c["scores"] else 0.0,
            "avg_sentiment": sum(c["sentiments"]) / len(c["sentiments"]) if c["sentiments"] else 0.0,
            "error": None,
        })
    return pd.DataFrame(rows)


if __name__ == "__main__":
    df = fetch_universe(config.SYMBOLS[:10])
    print(df)
