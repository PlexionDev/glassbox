"""E-197 frozen forecast (validation/registrations/e197_registration.json; freeze-5 validation, f5/validation): freeze-5's
2026 and 2027 forecasts for every county and state, frozen in a committed file and in the forecast ledger before any
October 2026 permit value is read.

What:   `build` runs `node cli/run.ts --state S --e189-forecast <tmp>` for every state and DC on the freeze-5 tree with
        production settings (no extra run flag: the production range layer as freeze-5 ships it, data through 2025, the
        window starting in 2026 with no bridge year; cli/run.ts exits after the baseline), through the E-189 builder
        (pipeline/e189_forecasts.py build), and writes validation/accuracy/e197/forecast_freeze5.json: per state and
        county the draw quantiles p05-p95 of 2026 and 2027, the county type and the as-of five-year total (2021-2025).
        `ledger` appends the file's row to validation/forecast_ledger.jsonl (append-only; pipeline/forecast_ledger.py
        checks that committed rows are never edited or removed). No value is printed: counts and SHA-256 only.
Why:    E-197 checks freeze-5 against permit data no one has read (October 2026); the forecast it is checked against must
        be fixed in a record before that month is posted.
Usage:  uv run --frozen python -m pipeline.e197_forecasts build
        uv run --frozen python -m pipeline.e197_forecasts ledger
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
from pathlib import Path

from pipeline import e189_forecasts as F

ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = "validation/accuracy/e197"
FORECAST = f"{OUT_DIR}/forecast_freeze5.json"
LEDGER = F.LEDGER
RUN_ID = "e197-freeze5-origin2025-years2026-2027"


def ledger_row(root: Path = ROOT) -> dict | None:
    """The ledger row that freezes the forecast file as it is now, or None."""
    p, led = root / FORECAST, root / LEDGER
    if not p.is_file() or not led.is_file():
        return None
    sha = hashlib.sha256(p.read_bytes()).hexdigest()
    for ln in led.read_text().splitlines():
        if ln.strip():
            r = json.loads(ln)
            if r.get("file") == FORECAST and r.get("sha256") == sha and r.get("run_id") == RUN_ID:
                return r
    return None


def append_ledger(root: Path = ROOT) -> dict:
    """Append the frozen forecast's row to the forecast ledger (append-only; one row per file SHA-256)."""
    body = (root / FORECAST).read_bytes()
    doc = json.loads(body)
    row = {"run_id": RUN_ID, "file": FORECAST, "date": dt.datetime.now(dt.UTC).date().isoformat(),
           "sha256": hashlib.sha256(body).hexdigest(), "model_code_sha256": doc["model_code_sha256"][:16]}
    led = root / LEDGER
    text = led.read_text() if led.exists() else ""
    for ln in text.splitlines():
        if ln.strip() and json.loads(ln).get("sha256") == row["sha256"]:
            return json.loads(ln)
    if text and not text.endswith("\n"):
        raise SystemExit(f"{LEDGER} does not end in a newline")
    with led.open("a") as fh:
        fh.write(json.dumps(row, sort_keys=True) + "\n")
    return row


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["build", "ledger"])
    ap.add_argument("--jobs", type=int, default=4)
    a = ap.parse_args()
    if a.cmd == "build":
        if (ROOT / FORECAST).exists():
            raise SystemExit(f"e197-forecasts: {FORECAST} exists; a frozen forecast is never rebuilt in place")
        doc = F.build("freeze5", [], a.jobs)
        doc |= {"experiment": "E-197", "decision": "pending (freeze-5 validation, f5/validation)", "arm": "freeze5",
                "command": "node cli/run.ts --state <S> --e189-forecast <file> (freeze-5 production settings, no extra flag)"}
        (ROOT / OUT_DIR).mkdir(parents=True, exist_ok=True)
        (ROOT / FORECAST).write_text(json.dumps(doc, sort_keys=True) + "\n")
        sha = hashlib.sha256((ROOT / FORECAST).read_bytes()).hexdigest()
        print(f"wrote {FORECAST}: {doc['state_count']} states, {doc['county_count']} counties, SHA-256 {sha}")
    else:
        r = append_ledger()
        print(f"ledger row {r['run_id']} {r['sha256']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
