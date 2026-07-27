#!/bin/bash
# Daily cron entry point: computes today's mindshare snapshot and appends it
# to data/mindshare_snapshots.csv. Logs to data/live_signal.log.
cd "$(dirname "$0")"
source venv/bin/activate
python3 live_signal.py >> data/live_signal.log 2>&1
