"""The daily bill run (D-442; Paul's approval of 2026-11-30): `python -m bills.watch daily`.

Paul's rules: once a day; only on the test copy and the main build, never the frozen judged copy; respect each
source's terms and query limits; never print or log keys; if a source fails, log it and move on without retrying in a
loop; show the first run's results table.

What:   guard (refuses a frozen or judged checkout, and any checkout that is not the main build or the test copy),
        run stamp (refuses a second run on the same day, across checkouts), then every state through bills/watch.py
        with the keys from the Keychain (no second try after a failure; one state's failure never stops the run), the
        mapping script, the app file, the first reading of new housing bills (bills/first_reading.py), a dated run log and the table of all 51 places. Nothing is committed or pushed:
        the watch files, bills/watch/runs/<date>.json and bills/watch/runs/<date>.md are picked up by a reviewed commit.
Inputs: the committed watch files and rule; keys from the macOS Keychain (bills/keys.py); the network through
        pipeline/source_access.py and pipeline/http.py.
"""

from __future__ import annotations

import datetime as dt
import json
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RUNS = ROOT / "bills" / "watch" / "runs"
STAMP = Path.home() / ".glassbox" / "billwatch_stamp.json"  # shared by every checkout: one run a day in all
# The checkouts the run may use (Paul: "only on the test copy and the main build"): the main build and the lane's
# test copy. Any other checkout is refused.
ALLOWED = [Path.home() / "Projects" / "permit-f5build", Path.home() / "Projects" / "permit-f6watch"]
FROZEN_MARKERS = ("FROZEN", ".frozen", "JUDGED", ".judged")
FROZEN_REF = re.compile(r"(^|/)(model-)?freeze|frozen|judged|submission|submitted", re.I)


class Refused(RuntimeError):
    pass


def _git(root: Path, *args: str) -> str:
    r = subprocess.run(["git", *args], cwd=root, capture_output=True, text=True)
    return r.stdout.strip() if r.returncode == 0 else ""


def checkout_refusal(root: Path, allowed: list[Path] | None = None) -> str | None:
    """Why the run may not use this checkout, or None. A frozen or judged checkout (a marker file at its root, a
    freeze or judged tag on its commit, or a branch of that name) is refused first, then any checkout that is not
    the main build or the test copy."""
    root = root.resolve()
    for m in FROZEN_MARKERS:
        if (root / m).exists():
            return f"frozen or judged checkout: marker file {m} at {root}"
    for t in _git(root, "tag", "--points-at", "HEAD").split():
        if FROZEN_REF.search(t):
            return f"frozen or judged checkout: its commit carries the tag {t}"
    br = _git(root, "rev-parse", "--abbrev-ref", "HEAD")
    if br and FROZEN_REF.search(br):
        return f"frozen or judged checkout: branch {br}"
    if br == "HEAD":
        return "detached checkout (a tag or a fixed commit): refused"
    ok = [a.resolve() for a in (allowed if allowed is not None else ALLOWED) if a.exists()]
    if root not in ok:
        return f"{root} is not the main build or the test copy ({', '.join(str(a) for a in ALLOWED)})"
    return None


def write_refusal(path: Path, root: Path = ROOT) -> str | None:
    """A file the run writes must lie inside this checkout, and the checkout must pass the guard."""
    try:
        path.resolve().relative_to(root.resolve())
    except ValueError:
        return f"{path} is outside the checkout {root}"
    return checkout_refusal(root)


def stamp_refusal(today: str, stamp: Path | None = None) -> str | None:
    stamp = stamp or STAMP  # read at call time, so a test's stand-in path is the one used
    if stamp.exists():
        try:
            d = json.loads(stamp.read_text())
        except ValueError:
            d = {}
        if d.get("date") == today:
            return f"a daily run already happened today ({today}, in {d.get('checkout')}); one run a day"
    return None


def take_stamp(today: str, stamp: Path | None = None) -> None:
    stamp = stamp or STAMP
    stamp.parent.mkdir(parents=True, exist_ok=True)
    stamp.write_text(json.dumps({"date": today, "checkout": str(ROOT), "started_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")}) + "\n")


def _places() -> list[tuple[str, str]]:
    # the state channel log (bills/watch/state_channels.json) names all 50 states and DC
    chans = json.loads((ROOT / "bills" / "watch" / "state_channels.json").read_text())["states"]
    return sorted((st.lower(), r["name"]) for st, r in chans.items())


def table_rows(log: list[dict] | None = None) -> list[dict]:
    """One row per place (50 states and DC): channel, housing bills listed, with no final action, and what is open."""
    from bills import watch
    chans = json.loads((watch.WATCH / "state_channels.json").read_text())["states"]
    events = {e["state"]: e for e in (log or [])}
    rows = []
    for abbr, name in _places():
        ch = chans.get(abbr.upper(), {})
        if abbr in watch.APP_HELD:
            rows.append({"place": name, "channel": "excluded until its blind score", "housing_bills": None, "no_final_action": None,
                         "still_open": "excluded until its blind score"})
            continue
        w = watch.load_watch(abbr) if abbr in watch.STATES else None
        if w is None:
            rows.append({"place": name, "channel": "not established", "housing_bills": None, "no_final_action": None,
                         "still_open": ch.get("reason") or "no channel yet"})
            continue
        if w["verdict"] == "read":
            src = w.get("source") or "official"
            channel = "own site" if src == "official" else "Open States (third party)" if src.startswith("Open States") else "LegiScan backup (third party)"
            bills = w.get("bills") or []
            opens = []
            if src != "official":
                opens.append("own site refused or has no list: " + (ch.get("reason") or "see the channel log")[:140])
            if abbr in watch.OS_STATES | watch.OS_GAP_FILL and src.startswith("LegiScan"):
                opens.append("Open States paging continues on later runs")
            e = events.get(abbr) or {}
            if e.get("failed_reads"):
                opens.append(f"{e['failed_reads']} read(s) failed this run (logged)")
            rows.append({"place": name, "channel": channel, "housing_bills": len(bills),
                         "new_since_last_run": sum(1 for b in bills if b.get("change") == "new"),
                         "no_final_action": sum(1 for b in bills if b.get("no_final_action")),
                         "still_open": "; ".join(opens) or "nothing"})
        else:
            channel = "not established" if ch.get("status") in ("not established", None) else "checked by hand"
            rows.append({"place": name, "channel": channel, "housing_bills": None, "no_final_action": None,
                         "still_open": (w.get("reason") or "not read")[:220]})
    return rows


def table_md(rows: list[dict], today: str) -> str:
    out = [f"# Bill watch, daily run {today}", "", "| Place | Channel | Housing bills | New since last run | No final action | Still open or failed |",
           "| --- | --- | --- | --- | --- | --- |"]
    for r in rows:
        f = lambda v: "" if v is None else str(v)
        out.append(f"| {r['place']} | {r['channel']} | {f(r['housing_bills'])} | {f(r.get('new_since_last_run'))} | {f(r['no_final_action'])} | {r['still_open'].replace('|', '/')} |")
    return "\n".join(out) + "\n"


def main(argv: list[str] | None = None) -> int:
    from bills import watch
    from bills.keys import redact
    today = dt.date.today().isoformat()
    if why := checkout_refusal(ROOT):
        print(f"refused: {why}", file=sys.stderr)
        return 2
    if why := stamp_refusal(today):
        print(f"refused: {why}", file=sys.stderr)
        return 3
    take_stamp(today)
    watch.NO_RETRY = True
    log: list[dict] = []
    started = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
    watch.run(watch.STATES, keyed=True, log=log, keychain_only=True)
    steps = []
    m = subprocess.run(["node", "app/scripts/map-watched-bills.ts"], cwd=ROOT, capture_output=True, text=True)
    steps.append({"step": "map watched bills", "ok": m.returncode == 0, "detail": redact((m.stdout or m.stderr).strip()[-300:])})
    watch.write_json(watch.APP_FILE, watch.app_file())
    # f7/record: the same day's first reading of new housing bills in the working states (bills/first_reading.py):
    # the next session where the current one has ended, its texts mapped, then the page's file and the feed file.
    # Nothing is sent to anyone.
    try:
        from bills import first_reading
        fr_log: list[dict] = []
        first_reading.run(fr_log)
        steps.append({"step": "first reading", "ok": True, "detail": redact(json.dumps(fr_log))[-300:]})
    except Exception as e:  # logged, never retried
        steps.append({"step": "first reading", "ok": False, "detail": redact(f"{type(e).__name__}: {str(e)[:250]}")})
    counter = None
    try:
        from bills import legiscan
        counter = json.loads(legiscan.COUNTER.read_text()) if legiscan.COUNTER.exists() else None
    except Exception:
        counter = None
    rows = table_rows(log)
    RUNS.mkdir(parents=True, exist_ok=True)
    for p in (RUNS / f"{today}.json", RUNS / f"{today}.md"):
        if why := write_refusal(p):
            print(f"refused to write {p}: {why}", file=sys.stderr)
            return 2
    watch.write_json(RUNS / f"{today}.json", {
        "what": "Daily bill run log (bills/daily.py, D-442)", "date": today, "started_utc": started,
        "finished_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "checkout": ROOT.name,
        "states": log, "steps": steps, "legiscan_counter": counter, "table": rows})
    (RUNS / f"{today}.md").write_text(redact(table_md(rows, today)))
    print(f"wrote bills/watch/runs/{today}.json and .md; nothing committed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
