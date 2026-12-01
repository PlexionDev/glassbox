"""LegiScan API, backup and cross-check for the bill watch (D-442; Paul's ruling 2026-11-27).

What:   LegiScan's official API (https://api.legiscan.com/, one query per call) is used only where Open States has a gap:
        as a backup when a state's Open States read fails, and as a cross-check of the states read from Open States.
        Disagreements are kept as notes beside the state's list, never merged. Data: CC BY 4.0, credited on screen.
        The key (Keychain item glassbox-legiscan, bills/keys.py) can only travel in the URL, so:
          - https only; a plain-http URL is refused before any request;
          - the full request URL is never logged or stored: the release archive and every record keep the URL with the
            key removed (redacted_url), and every error, exception text and saved response passes through keys.redact;
          - a monthly query counter (data/raw/bills/watch/legiscan_counter.json, git-ignored, no key) stops at
            MONTHLY_STOP, under the 10,000 queries a month the key allows, and says so.
        Calls go through pipeline/http.py and pipeline/source_access.py like every other fetch; api.legiscan.com has a
        named robots exception there (Paul's ruling) and a recorded terms basis in pipeline/access_extra.yaml.
Usage:  used by bills/watch.py; no command of its own.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import re
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlparse

ROOT = Path(__file__).resolve().parent.parent
API = "https://api.legiscan.com/"
COUNTER = ROOT / "data" / "raw" / "bills" / "watch" / "legiscan_counter.json"
MONTHLY_LIMIT = 10_000
MONTHLY_STOP = 9_000
CREDIT = "LegiScan (legiscan.com), data under CC BY 4.0"
SOURCE = "d442_bill_watch"


class QuotaStop(RuntimeError):
    """This month's LegiScan queries reached MONTHLY_STOP; no call is made."""


def redacted_url(url: str) -> str:
    """The URL with the key parameter removed (what any record or archive may keep)."""
    p = urlparse(url)
    q = [(k, v) for k, v in parse_qsl(p.query) if k.lower() != "key"]
    return f"{p.scheme}://{p.netloc}{p.path}" + (f"?{urlencode(q)}" if q else "")


def _month() -> str:
    return dt.date.today().strftime("%Y-%m")


def used_this_month(counter: Path = COUNTER) -> int:
    if not counter.exists():
        return 0
    c = json.loads(counter.read_text())
    return int(c.get("queries", 0)) if c.get("month") == _month() else 0


def _count(counter: Path) -> int:
    n = used_this_month(counter) + 1
    counter.parent.mkdir(parents=True, exist_ok=True)
    counter.write_text(json.dumps({"month": _month(), "queries": n, "stop_at": MONTHLY_STOP, "monthly_limit": MONTHLY_LIMIT}) + "\n")
    return n


def ls_get(op: str, params: dict, key, transport=None, counter: Path = COUNTER) -> tuple[dict | None, dict]:
    """One LegiScan call. transport(url) -> bytes stands in for the guarded fetch in tests. The returned row holds the
    URL without the key; any failure reason is redacted."""
    from bills.keys import redact
    if used_this_month(counter) >= MONTHLY_STOP:
        raise QuotaStop(f"LegiScan: {MONTHLY_STOP} queries used this month (limit {MONTHLY_LIMIT}); no call made until next month")
    url = API + "?" + urlencode({"key": key._value, "op": op, **params})
    row = {"url": redacted_url(url), "accessed_utc": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")}
    if urlparse(url).scheme != "https":  # never reached with API above; kept so a changed constant cannot send http
        return None, row | {"verdict": "refused", "reason": "https only"}
    try:
        _count(counter)
        if transport is not None:
            body = transport(url)
        else:
            from pipeline import bandwidth, release_archive
            from pipeline.http import open_url
            with bandwidth.source(SOURCE), open_url(url, timeout=60) as r:
                body = r.read()
            release_archive.on_fetch(redacted_url(url), body.replace(key._value.encode(), b"[redacted]"), SOURCE)
        body = body.replace(key._value.encode(), b"[redacted]")
        d = json.loads(body)
        if d.get("status") != "OK":
            return None, row | {"verdict": "refused or error", "reason": redact(str(d.get("alert") or d.get("status"))[:200])}
        return d, row | {"verdict": "read", "bytes": len(body), "sha256": hashlib.sha256(body).hexdigest()}
    except Exception as e:  # an error's text can carry the full URL: redacted before it is kept anywhere
        return None, row | {"verdict": "refused or error", "reason": redact(f"{type(e).__name__}: {str(e)[:300]}")}


# Bill numbers as LegiScan publishes them, by the prefixes legislatures give their bills (not resolutions): HB and SB;
# H and S (Rhode Island, South Carolina, Idaho, Vermont); A and S (New York, New Jersey); AB (Nevada, Wisconsin,
# California); LD (Maine); LB (Nebraska); HF and SF (Iowa, Minnesota); B (the District of Columbia, as B26-0123).
# Until 2026-12-01 only HB and SB were read, so states numbering bills otherwise listed none (first daily run).
BILL_NUMBER = re.compile(r"(HB|SB|H|S|A|AB|LD|LB|HF|SF|B)(?:\d{2}-)?0*(\d+)")


def parse_masterlist(d: dict, abbr: str) -> list[dict]:
    """The watch's record shape from a getMasterList answer (bills only; status as LegiScan publishes it)."""
    ml = d.get("masterlist") or {}
    sess = ml.get("session") or {}
    out = []
    for k, b in ml.items():
        if k == "session" or not isinstance(b, dict):
            continue
        num = re.sub(r"\s+", "", (b.get("number") or "").upper())
        m = BILL_NUMBER.fullmatch(num)
        if not m:  # resolutions and other measures are not listed
            continue
        num = f"{m.group(1)} {int(m.group(2))}"
        out.append({
            "id": re.sub(r"[^a-z0-9]", "", num.lower()), "number": num, "session_year": str(sess.get("session_name") or ""),
            "title": re.sub(r"\s+", " ", b.get("title") or "").strip(), "plain_title": None,
            # LegiScan's description is a long title in some states and a summary in others; the written rule reads
            # titles only, so it is kept apart and never matched (coordinator, 2026-11-29; as Hawaii's summaries)
            "summary": re.sub(r"\s+", " ", b.get("description") or "").strip() or None,
            "sponsor": None, "chamber": {"H": "House", "S": "Senate", "A": "Assembly"}.get(num[0], "Legislature") if not num.startswith(("LD", "LB", "B ")) else "Legislature",
            "last_action": b.get("last_action"), "last_action_date": b.get("last_action_date"), "last_action_chamber": None,
            "printers_numbers": [], "final": {4: "enacted", 5: "vetoed", 6: "ended"}.get(b.get("status")),
            "subjects": [], "url": b.get("url"), "record_updated": b.get("status_date"),
        })
    return out


def cross_check(listed: list[dict], ls_records: list[dict], relevant) -> list[str]:
    """Notes where LegiScan and the list shown disagree (a housing bill in one and not the other, or a different last
    action date); nothing is merged."""
    shown = {b["id"]: b for b in listed}
    ls = {r["id"]: r for r in ls_records if relevant(r)}
    notes = []
    for i in sorted(set(ls) - set(shown)):
        notes.append(f"{ls[i]['number']}: listed by LegiScan as a housing bill, not in the list shown")
    for i in sorted(set(shown) & set(ls)):
        a, b = shown[i].get("last_action_date"), ls[i].get("last_action_date")
        if a and b and a != b:
            notes.append(f"{shown[i]['number']}: last action {a} here, {b} in LegiScan")
    return notes
