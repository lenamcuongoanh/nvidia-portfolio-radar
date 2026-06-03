#!/bin/bash
# NVIDIA Portfolio Radar 日刷新流水线
set -e
cd "$(dirname "$0")"

PY=/usr/bin/python3
LOG=daily_run.log

echo "=== $(date) === fetch market data ===" >> "$LOG"
$PY fetch_data.py >> "$LOG" 2>&1 || { echo "fetch failed" >> "$LOG"; exit 1; }

echo "=== $(date) === claude scoring ===" >> "$LOG"
$PY score.py >> "$LOG" 2>&1 || { echo "scorer failed" >> "$LOG"; exit 2; }

echo "=== $(date) === build site ===" >> "$LOG"
$PY build_site.py >> "$LOG" 2>&1 || { echo "build failed" >> "$LOG"; exit 3; }

echo "=== $(date) === git push ===" >> "$LOG"
/usr/bin/git add -A data.json raw_data.json index.html "c/" >> "$LOG" 2>&1
/usr/bin/git commit -m "daily refresh $(date -u +%Y-%m-%d)" >> "$LOG" 2>&1 || echo "no changes" >> "$LOG"
/usr/bin/git push >> "$LOG" 2>&1 || echo "push failed (no remote?)" >> "$LOG"

echo "=== $(date) === done ===" >> "$LOG"
