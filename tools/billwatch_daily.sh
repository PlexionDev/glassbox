#!/bin/sh
# Daily bill run wrapper (D-442; Paul's approval of 2026-11-30). Started by the user LaunchAgent
# tools/org.glassbox.billwatch.plist once a day, after Paul reviews and loads it himself; never loaded by a tool.
# Runs in the test copy Paul named (<projects folder>/permit-f6watch), after `git pull --ff-only` there, so the run never
# leaves the merge target (<projects folder>/permit-f5build) with uncommitted watch files. bills/daily.py refuses a frozen or
# judged checkout, any checkout outside its allowlist and a second run the same day. Keys come from the Keychain inside the run; none is passed here. Nothing is committed or
# pushed: the watch files and bills/watch/runs/<date>.json and .md wait for a reviewed commit.
set -u
CHECKOUT="$HOME/Projects/permit-f6watch"
LOGDIR="$HOME/Library/Logs/glassbox"
mkdir -p "$LOGDIR"
cd "$CHECKOUT" || { echo "$(date -u +%FT%TZ) test copy checkout not found" >> "$LOGDIR/billwatch.log"; exit 1; }
PATH="/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:$HOME/.local/bin"
export PATH
if ! git pull --ff-only >> "$LOGDIR/billwatch.log" 2>&1; then
  echo "$(date -u +%FT%TZ) git pull --ff-only failed in the test copy (uncommitted changes or a diverged branch); no run today" >> "$LOGDIR/billwatch.log"
  exit 1
fi
echo "$(date -u +%FT%TZ) daily bill run start" >> "$LOGDIR/billwatch.log"
uv run --frozen python -m bills.watch daily >> "$LOGDIR/billwatch.log" 2>&1
status=$?
echo "$(date -u +%FT%TZ) daily bill run end, exit $status" >> "$LOGDIR/billwatch.log"
exit $status
