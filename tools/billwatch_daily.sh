#!/bin/sh
# Daily bill run wrapper (D-442; Paul's approval of 2026-11-30). Started by the user LaunchAgent
# tools/org.glassbox.billwatch.plist once a day, after Paul reviews and loads it himself; never loaded by a tool.
# Runs only in the main build checkout; bills/daily.py refuses a frozen or judged checkout, any other checkout and a
# second run the same day. Keys come from the Keychain inside the run; none is passed here. Nothing is committed or
# pushed: the watch files and bills/watch/runs/<date>.json and .md wait for a reviewed commit.
set -u
CHECKOUT="$HOME/Projects/permit-f5build"
LOGDIR="$HOME/Library/Logs/glassbox"
mkdir -p "$LOGDIR"
cd "$CHECKOUT" || { echo "$(date -u +%FT%TZ) main build checkout not found" >> "$LOGDIR/billwatch.log"; exit 1; }
PATH="/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:$HOME/.local/bin"
export PATH
echo "$(date -u +%FT%TZ) daily bill run start" >> "$LOGDIR/billwatch.log"
uv run --frozen python -m bills.watch daily >> "$LOGDIR/billwatch.log" 2>&1
status=$?
echo "$(date -u +%FT%TZ) daily bill run end, exit $status" >> "$LOGDIR/billwatch.log"
exit $status
