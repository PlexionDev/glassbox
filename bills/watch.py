"""Bill watch (D-442): new or changed housing bills in each build state's official legislative record.

What:   For each build state (Makefile FISCAL_STATES: Pennsylvania, New Hampshire, Indiana, Kansas, Oklahoma) the watch
        reads the state's official legislative record through pipeline/source_access.py and pipeline/http.py only
        (project User-Agent, robots, the AI-agent rule, Crawl-delay, release archive), lists the session's housing
        bills under the written rule in bills/watch/housing_rule.yaml (keywords and subjects; no AI reads a bill), and
        writes bills/watch/<abbr>.json: each bill's number, title, prime sponsor, chamber, status, last action and its
        date, official link, whether a bill definition exists (encoded), and what changed since the last check.
          Pennsylvania  palegis.us Bill History data (one ZIP of XML for the 2025-2026 session, updated hourly).
          New Hampshire gc.nh.gov dynamic data files (bill table, docket, sponsors, members, status codes; 11 s apart).
          Kansas        the Legislature's read-only API (biennia, then the open biennium's bill list; 2.5 s apart).
          Indiana       iga.in.gov: robots rules are an HTML page, refused by the guard (final): checked by hand.
          Oklahoma      oklegislature.gov: no recorded terms basis, and its robots rules cannot be read by the guard
                        (certificate not verified): checked by hand.
        A refusal is recorded with its reason and the state is marked "checked by hand"; it is never worked around.
        For each encoded bill (bills/definitions/<id>.json) the watch compares the record with what was encoded: a new
        printer's number is flagged (never re-encoded here), and the last action and the check date are recorded.
          run    (network) read every state, write the watch files and the app's file app/public/bundles/bill_watch.json
          app    (no network) rebuild the app's file from the committed watch files
          check  (no network) fail if the app's file differs from a rebuild, or a watch file breaks the rules below
Why:    Real legislators use the tool first: a bill filed after the last encoding must show up, plainly marked as not
        yet modelled and with no figures, and every encoded bill must show when its status was last checked.
Usage:  make bill-watch   (uv run --frozen python -m bills.watch run)
        Designed to run once a day (docs/ENCODING-A-BILL.md, "Running the watch daily"); no scheduled job is set up.
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import html
import io
import json
import re
import sys
import time
import zipfile
from pathlib import Path
from urllib.parse import urlparse

import yaml

ROOT = Path(__file__).resolve().parent.parent
WATCH = ROOT / "bills" / "watch"
RULE = WATCH / "housing_rule.yaml"
DEFS = ROOT / "bills" / "definitions"
APP_FILE = ROOT / "app" / "public" / "bundles" / "bill_watch.json"
RAW = ROOT / "data" / "raw" / "bills" / "watch"  # git-ignored; the watch files keep each read's SHA-256
SOURCE = "d442_bill_watch"
STATES = ["pa", "nh", "in", "ks", "ok", "fl", "oh", "mi", "nc", "az"]
NAMES = {"pa": "Pennsylvania", "nh": "New Hampshire", "in": "Indiana", "ks": "Kansas", "ok": "Oklahoma",
         "fl": "Florida", "oh": "Ohio", "mi": "Michigan", "nc": "North Carolina", "az": "Arizona"}
# Montana stays sealed (D-284 kept its seal): no bill watch entry in the app file. Michigan, North Carolina and
# Washington are in it under the coordinator's exemption (tests/app/no-inspection.test.ts, D-442, 2026-11-27).
APP_HELD = {"mt"}

PA_DATA = "https://www.palegis.us/data/file?documentType=BillHistoryData&session={s}"
PA_BILL = "https://www.palegis.us/legislation/bills/{year}/{kind}{num}"
NH_DUMP = "https://gc.nh.gov/dynamicdatadump/"
NH_FILES = ["LSRs.txt", "Docket.txt", "LsrsOnly.txt", "legislators.txt", "BodyStatusCodes.txt", "GeneralCodes.txt"]
NH_BILL = "https://gc.nh.gov/bill_status/legacy/bs2016/bill_status.aspx?lsr={lsr}&sy={sy}&txtFormat=html"
KS = "https://www.kslegislature.gov"
KS_BILL = KS + "/li/{bien}/measures/{no}/"
KS_GAP_S = 2.5  # the Kansas API allows 30 anonymous requests a minute
KS_BASIS = ("D-442 bill watch: the Kansas Legislature's read-only API, published for downstream tools on its own pages "
            "(terms pages read and recorded under D-372, bills/sources/pending_manifest.json)")
HAND = "checked by hand"
# Fields compared between two checks of the same bill (anything else is bookkeeping).
TRACKED = ("title", "sponsor", "chamber", "status", "last_action", "last_action_date", "printers_numbers")


def now_utc() -> str:
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


# --------------------------------------------------------------------------- the written rule

def load_rule(path: Path = RULE) -> dict:
    r = yaml.safe_load(path.read_text())
    r["_sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
    return r


def _terms(terms: list[str]) -> list[tuple[str, re.Pattern]]:
    return [(t, re.compile(rf"(?<![\w-])(?:{t})(?![\w-])", re.I)) for t in terms]


def relevance(rule: dict, state: str, text: str, subjects: list[str]) -> list[str]:
    """Why a bill is listed under the written rule (empty: not listed). Pure function of the rule and the record."""
    if any(p.search(text) for _, p in _terms(rule["exclude_terms"])):
        return []
    why = [f"title: {t}" for t, p in _terms(rule["include_terms"]) if p.search(text)]
    housing_subjects = [s for s in subjects if s in (rule["subjects"].get(state) or [])]
    if housing_subjects:
        hits = [t for t, p in _terms(rule["subject_title_terms"]) if p.search(text)]
        if hits:
            why += [f"subject: {s} with title: {hits[0]}" for s in housing_subjects]
    return why


# --------------------------------------------------------------------------- parsers (pure; tested on saved fixtures)

def _pa_date(s: str | None) -> str | None:
    m = re.fullmatch(r"(\d\d)/(\d\d)/(\d\d)", (s or "").strip())
    return f"20{m.group(3)}-{m.group(1)}-{m.group(2)}" if m else None


def _kids(el, tag: str) -> list:
    c = el.find(tag)
    return list(c) if c is not None else []


def parse_pa(xml_bytes: bytes) -> list[dict]:
    """Every House and Senate bill (not resolutions) in a palegis.us Bill History XML file."""
    import xml.etree.ElementTree as ET
    root = ET.fromstring(xml_bytes)
    out = []
    for b in root.iter("bill"):
        if (b.findtext("type") or "").strip() != "B":
            continue
        body, num, year = b.findtext("body"), int(b.findtext("number")), b.findtext("sessionYear")
        kind = "hb" if body == "H" else "sb"
        acts = [a for a in _kids(b, "actionHistory") if not (a.findtext("verb") or "").startswith("(Remarks")]
        last = acts[-1] if acts else None
        sponsors = [s.text.strip() for s in _kids(b, "sponsors") if s.text]
        pns = [n.text.strip() for n in _kids(b, "printersNumberHistory") if n.text]
        pdfs = [n.get("billTextPdfUrl") for n in _kids(b, "printersNumberHistory") if n.text]
        full = [re.sub(r"\s+", " ", (a.findtext("fullAction") or "")).strip() for a in acts]
        enacted = any(re.search(r"Approved by the Governor|Act No\. \d+", f) for f in full)
        vetoed = any(re.search(r"Vetoed", f) for f in full)
        memo = b.find("cosponsorshipMemo")
        out.append({
            "id": f"{kind}{num}", "number": f"{body}B {num}", "session_year": year,
            "title": re.sub(r"\s+", " ", b.findtext("shortTitle") or "").strip(),
            "plain_title": re.sub(r"\s+", " ", html.unescape(memo.text)).strip() if memo is not None and memo.text else None,
            "sponsor": sponsors[0].title() if sponsors else None,
            "chamber": "House" if body == "H" else "Senate",
            "last_action": re.sub(r"\s+,", ",", full[-1]) if full else None,
            "last_action_date": _pa_date(last.findtext("date")) if last is not None else None,
            "last_action_chamber": {"H": "House", "S": "Senate"}.get(last.get("actionChamber")) if last is not None else None,
            "printers_numbers": pns,
            "final": "enacted" if enacted else "vetoed" if vetoed else None,
            "subjects": [s for s in ("Pennsylvania Municipalities Planning Code", "Pennsylvania Construction Code Act")
                         if s.lower() in (b.findtext("shortTitle") or "").lower()],
            "url": PA_BILL.format(year=year, kind=kind, num=num),
            "record_updated": b.get("lastUpdate"),
            "text_url": pdfs[0] if pdfs else None,
        })
    return out


def _nh_date(s: str) -> str | None:
    m = re.match(r"(\d{1,2})/(\d{1,2})/(\d{4})", (s or "").strip())
    return f"{m.group(3)}-{int(m.group(1)):02d}-{int(m.group(2)):02d}" if m else None


def _rows(text: str) -> list[list[str]]:
    return [line.split("|") for line in text.lstrip("﻿").splitlines() if line.strip()]


def parse_nh(files: dict[str, str], session: dict) -> list[dict]:
    """Every House and Senate bill in the General Court's bill table, with its docket's last entry, the prime sponsor
    (LsrsOnly.txt and legislators.txt) and its status in words (status code tables). Member contact fields are never read."""
    body_codes = {c[0]: c[1] for c in _rows(files["BodyStatusCodes.txt"]) if len(c) > 1}
    gen_codes = {c[0]: c[1] for c in _rows(files["GeneralCodes.txt"]) if len(c) > 1}
    names = {c[0]: f"{c[2]} {c[1]}".strip() for c in _rows(files["legislators.txt"]) if len(c) > 4}
    prime: dict[str, str] = {}
    for c in _rows(files["LsrsOnly.txt"]):
        if len(c) >= 8 and c[4] == "Prime" and c[5]:
            prime.setdefault(c[5], names.get(c[1], ""))
    docket: dict[tuple[str, int], tuple[str, str]] = {}
    for c in _rows(files["Docket.txt"]):
        if len(c) < 6 or not c[1].isdigit():
            continue
        key, when = (c[0], int(c[1])), dt.datetime.strptime(c[2].strip(), "%m/%d/%Y %I:%M:%S %p")
        if key not in docket or when >= docket[key][0]:
            docket[key] = (when, re.sub(r"\s+", " ", c[5]).strip())
    out = []
    for c in _rows(files["LSRs.txt"]):
        if len(c) < 30 or not re.fullmatch(r"(HB|SB)\d+", c[10]) or c[0] != session["record_session"]:
            continue
        sy, lsr, bill = c[0], int(c[1]), c[10]
        gen, house, senate = c[29], c[16], c[24]
        here = "House" if gen == "02" else "Senate" if gen == "03" else None
        code = house if here == "House" else senate if here == "Senate" else ""
        final = ("enacted" if gen in session["enacted_codes"] else "vetoed" if gen in session["vetoed_codes"]
                 else "ended" if code in session["final_body_codes"] else None)
        status = gen_codes.get(gen, "").capitalize() if not here else f"In the {here}" + (f": {body_codes[code].lower()}" if code in body_codes else "")
        when, what = docket.get((sy, lsr), (None, None))
        out.append({
            "id": bill.lower(), "number": re.sub(r"^(HB|SB)(\d+)$", r"\1 \2", bill), "session_year": sy,
            "title": re.sub(r"\s+", " ", c[2]).strip(), "plain_title": None,
            "sponsor": prime.get(bill) or None,
            "chamber": "House" if bill.startswith("HB") else "Senate",
            "status_text": status,
            "last_action": what, "last_action_date": when.date().isoformat() if when else None, "last_action_chamber": None,
            "printers_numbers": [], "final": final, "subjects": [c[12]] if c[12] else [],
            "url": NH_BILL.format(lsr=lsr, sy=sy), "record_updated": None,
        })
    return out


def _xlsx_rows(xlsx: bytes) -> list[list[str]]:
    """The first sheet of an .xlsx file as rows of strings (standard library only: zip and XML)."""
    import xml.etree.ElementTree as ET
    ns = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
    z = zipfile.ZipFile(io.BytesIO(xlsx))
    shared = [] if "xl/sharedStrings.xml" not in z.namelist() else \
        ["".join(t.text or "" for t in si.iter(ns + "t")) for si in ET.fromstring(z.read("xl/sharedStrings.xml")).findall(ns + "si")]
    out = []
    for r in ET.fromstring(z.read("xl/worksheets/sheet1.xml")).iter(ns + "row"):
        row: dict[int, str] = {}
        for c in r.findall(ns + "c"):
            col = re.match(r"[A-Z]+", c.get("r", "A"))[0]
            idx = sum((ord(ch) - 64) * 26 ** i for i, ch in enumerate(reversed(col))) - 1
            v = c.find(ns + "v")
            row[idx] = (shared[int(v.text)] if c.get("t") == "s" else v.text) if v is not None else "".join(t.text or "" for t in c.iter(ns + "t"))
        out.append([row.get(i, "") or "" for i in range(max(row) + 1)] if row else [])
    return out


def parse_mi(xlsx: bytes, session: str = "2025") -> list[dict]:
    """Every House and Senate bill in the Michigan Legislature's Bill Summary report (an .xlsx: type, bill number,
    public act number and year, subject, date and text of the last history action, primary sponsor)."""
    rows = _xlsx_rows(xlsx)
    head = next(i for i, r in enumerate(rows) if r[:2] == ["Type", "Bill #"])
    out = []
    for r in rows[head + 1:]:
        if len(r) < 8 or r[0] not in ("House Bill", "Senate Bill"):
            continue
        kind = "HB" if r[0] == "House Bill" else "SB"
        num = int(float(r[1]))
        try:
            day = (dt.date(1899, 12, 30) + dt.timedelta(days=float(r[5]))).isoformat()
        except ValueError:
            day = None
        subject = r[4].split(":", 1)[0].strip() if ":" in r[4] else ""
        act = re.sub(r"\s+", " ", r[6]).strip()
        enacted = r[2].strip() not in ("", "0")
        out.append({
            "id": f"{kind.lower()}{num}", "number": f"{kind} {num}", "session_year": session,
            "title": re.sub(r"\s+", " ", r[4]).strip(), "plain_title": None, "sponsor": r[7].strip() or None,
            "chamber": "House" if kind == "HB" else "Senate", "last_action": act or None, "last_action_date": day,
            "last_action_chamber": None, "printers_numbers": [],
            "final": "enacted" if enacted else "vetoed" if re.search(r"\bvetoed\b", act, re.I) else None,
            "subjects": [subject] if subject else [],
            "url": f"https://www.legislature.mi.gov/Bills/Bill?ObjectName={session}-{kind}-{num:04d}", "record_updated": None,
        })
    return out


def parse_nc(rss: bytes, session: str = "2025") -> list[dict]:
    """Every House and Senate bill in the North Carolina General Assembly's 'all bills by last action' feed (title,
    last action with its chamber, date, link). The feed names no sponsor."""
    import email.utils
    import xml.etree.ElementTree as ET
    out = []
    for it in ET.fromstring(rss).iter("item"):
        title = re.sub(r"\s+", " ", it.findtext("title") or "").strip()
        m = re.match(r"(HB|SB)\s+(\d+)\s+-\s+(.*)$", title)
        if not m:
            continue
        desc = re.sub(r"\s+", " ", it.findtext("description") or "").strip()
        dm = re.match(r"Last action:\s*(.*?)(?:\s*\((House|Senate) action\))?$", desc)
        act, chamber = (dm.group(1), dm.group(2)) if dm else (desc, None)
        when = email.utils.parsedate_to_datetime(it.findtext("pubDate")) if it.findtext("pubDate") else None
        out.append({
            "id": f"{m.group(1).lower()}{int(m.group(2))}", "number": f"{m.group(1)} {int(m.group(2))}", "session_year": session,
            "title": m.group(3).rstrip("."), "plain_title": None, "sponsor": None,
            "chamber": "House" if m.group(1) == "HB" else "Senate", "last_action": act or None,
            "last_action_date": when.date().isoformat() if when else None, "last_action_chamber": chamber, "printers_numbers": [],
            "final": "enacted" if re.match(r"Ch\.\s*(SL|Res)", act) else "vetoed" if re.match(r"Vetoed", act) else None,
            "subjects": [], "url": it.findtext("link"), "record_updated": None,
        })
    return out


def parse_ks(rows: list[dict], biennium: str) -> list[dict]:
    """Every House and Senate bill in the Kansas API's bill_status list (as published)."""
    out = []
    for x in rows:
        no = x.get("BILLNO") or ""
        if not re.fullmatch(r"(HB|SB)\d+", no):
            continue
        hist = sorted(x.get("HISTORY") or [], key=lambda h: (h.get("occurred_datetime") or "", h.get("session_date") or ""))
        last = hist[-1] if hist else {}
        state = x.get("measure_state")
        out.append({
            "id": no.lower(), "number": re.sub(r"^(HB|SB)(\d+)$", r"\1 \2", no), "session_year": biennium,
            "title": re.sub(r"\s+", " ", f"{x.get('SHORTTITLE') or ''}").strip(),
            "plain_title": re.sub(r"\s+", " ", x.get("LONGTITLE") or "").strip() or None,
            "sponsor": ", ".join(x.get("ORIGINAL_SPONSOR") or []) or None,
            "chamber": "House" if no.startswith("HB") else "Senate",
            "status_text": x.get("STATUS"),
            "last_action": last.get("status"), "last_action_date": last.get("session_date"),
            "last_action_chamber": last.get("chamber"),
            "printers_numbers": [], "final": "enacted" if state == "enacted" else "ended" if state == "dead" else None,
            "subjects": [], "url": KS_BILL.format(bien=biennium, no=no.lower()), "record_updated": None,
        })
    return out


# --------------------------------------------------------------------------- the watch file

def status_of(rec: dict, session: dict, check_date: str) -> tuple[str, bool]:
    """(status in words, whether the record shows no final action). Only the record and the session rule decide."""
    final = rec.get("final")
    if not final and session.get("final_last_action") and re.search(session["final_last_action"], rec.get("last_action") or ""):
        return (f"Did not pass: {rec['last_action'][0].lower()}{rec['last_action'][1:]}", False)
    ended = bool(session.get("ends")) and check_date > session["ends"]
    words = {"enacted": "Enacted", "vetoed": "Vetoed", "ended": "Did not pass"}
    if final:
        return (f"{words[final]}" + (f" ({rec['status_text'].lower()})" if final == "ended" and rec.get("status_text") else ""), False)
    if ended:
        return ("Did not pass: the session ended", False)
    base = rec.get("status_text") or (f"In the {rec['last_action_chamber']}" if rec.get("last_action_chamber") else "In the legislature")
    return (base[0].upper() + base[1:], True)


def encoded_bills() -> dict[str, dict]:
    """state -> bill id -> what was encoded (bills/definitions/<id>.json): printer's number and status as encoded."""
    out: dict[str, dict] = {"pa": {}}
    for p in sorted(DEFS.glob("*.json")):
        d = json.loads(p.read_text())
        if "printers_number" not in d or "status" not in d:
            continue
        num = re.sub(r"\s+", "", d["bill"]).lower()
        out["pa"][num] = {"definition": str(p.relative_to(ROOT)), "printers_number": str(d["printers_number"]),
                          "status_as_of": d["status"].get("as_of"), "last_action": d["status"].get("last_action")}
    return out


def _strategy_rules() -> list[re.Pattern]:
    """The Rules Gate's R13 patterns (tools/rules/config.yaml): words a committed file may not hold. An official title
    that happens to use one (a condominium reserve bill's title, for one) is left to the official page, never reworded."""
    cfg = yaml.safe_load((ROOT / "tools" / "rules" / "config.yaml").read_text())
    return [re.compile(p, re.I) for p in cfg["strategy_patterns"]]


def build_watch(abbr: str, records: list[dict], rule: dict, check: dict, previous: dict | None, encoded: dict) -> dict:
    """The watch file for a state that was read: housing bills under the rule, compared with the previous check and
    with what was encoded. `check` holds checked_utc and the access record."""
    session = rule["sessions"][abbr]
    day = check["checked_utc"][:10]
    prev = {b["id"]: b for b in (previous or {}).get("bills", [])}
    strategy = _strategy_rules()
    bills = []
    for r in records:
        text = " ".join(x for x in (r["title"], r.get("plain_title")) if x)
        why = relevance(rule, abbr, text, r.get("subjects", []))
        if not why and r["id"] not in encoded:
            continue
        status, open_ = status_of(r, session, day)
        row = {k: r.get(k) for k in ("id", "number", "title", "plain_title", "sponsor", "chamber")}
        for k in ("title", "plain_title"):
            if row[k] and any(p.search(row[k]) for p in strategy):
                row[k], row["title_on_official_page"] = None, True
        row |= {"status": status, "no_final_action": open_, "last_action": r.get("last_action"), "last_action_date": r.get("last_action_date"),
                "printers_numbers": r.get("printers_numbers", []), "official_url": r["url"], "text_url": r.get("text_url"), "matched": why or ["encoded bill"],
                "encoded": encoded.get(r["id"], {}).get("definition")}
        old = prev.get(r["id"])
        if previous is None:
            row["change"], row["changed_fields"] = "first check", []
        elif old is None:
            row["change"], row["changed_fields"] = "new", []
        else:
            diff = [k for k in TRACKED if old.get(k) != row.get(k)]
            row["change"], row["changed_fields"] = ("changed" if diff else "unchanged"), diff
        row["first_seen"] = (old or {}).get("first_seen") or day
        bills.append(row)
    bills.sort(key=lambda b: (b["chamber"], int(re.sub(r"\D", "", b["number"]) or 0)))
    enc_checks = []
    for bid, e in sorted(encoded.items()):
        cur = next((b for b in bills if b["id"] == bid), None)
        if cur is None:
            enc_checks.append({"bill": bid, "definition": e["definition"], "found": False})
            continue
        latest = cur["printers_numbers"][0] if cur["printers_numbers"] else None
        enc_checks.append({
            "bill": bid, "definition": e["definition"], "found": True,
            "encoded_printers_number": e["printers_number"], "current_printers_number": latest,
            "new_printers_number": bool(latest) and latest != e["printers_number"],
            "encoded_status_as_of": e["status_as_of"], "encoded_last_action": e["last_action"],
            "last_action": cur["last_action"], "last_action_date": cur["last_action_date"], "checked": day,
        })
    return {
        "schema_version": 1, "state": abbr.upper(), "state_name": NAMES[abbr], "checked_utc": check["checked_utc"], "check_date": day,
        "verdict": "read", "session": {k: session[k] for k in ("name", "ends", "basis")},
        "rule": {"file": str(RULE.relative_to(ROOT)), "sha256": rule["_sha256"]},
        "access": check["access"], "bills_in_record": len(records),
        "bills": bills, "encoded_checks": enc_checks,
        "summary": summary_line(abbr, bills, previous is None),
    }


def summary_line(abbr: str, bills: list[dict], first: bool) -> str:
    open_ = [b for b in bills if b["no_final_action"]]
    new_open = [b for b in open_ if not b["encoded"]]
    changed = [b for b in bills if b["change"] in ("new", "changed")]
    parts = [f"{len(bills)} housing bills in {NAMES[abbr]}'s current record under the written rule",
             f"{len(open_)} with no final action recorded ({len(new_open)} not reviewed by Glassbox)"]
    if not first:
        parts.append(f"{len(changed)} new or changed since the last check")
    return "; ".join(parts) + "."


PLAIN_REFUSAL = {
    "fl": "the Florida Senate's bill list asked the project to slow down (too many requests) on its first read, on November 27, 2026, and no Florida adapter is built yet",
    "oh": "the Ohio General Assembly's site could not be reached under the project's access rules (its security certificate could not be verified)",
    "az": "the Arizona Legislature's site asks for a two-minute gap between requests, longer than the project's access rules allow, and its data service disallows every path",
    "in": "the General Assembly's site answers its robots rules with a web page, which the project's access rules refuse, and its "
          "data service needs a key; no other permitted official bulk channel was found",
    "ok": "the Legislature's site could not be reached under the project's access rules (its security certificate could not be "
          "verified, so its robots rules were not read), no terms basis is recorded for it, and no other permitted official bulk "
          "channel was found",
}


def hand_watch(abbr: str, checked_utc: str, access: dict, reason: str, previous: dict | None) -> dict:
    """The watch file for a state whose record the guard refused: no bills, the refusal kept as recorded."""
    return {
        "schema_version": 1, "state": abbr.upper(), "state_name": NAMES[abbr], "checked_utc": checked_utc, "check_date": checked_utc[:10],
        "verdict": HAND, "reason": reason, "reason_plain": PLAIN_REFUSAL.get(abbr, "the record could not be read under the project's access rules"),
        "access": access, "bills": [], "encoded_checks": [], "last_read": (previous or {}).get("last_read"),
        "summary": f"{NAMES[abbr]}'s official legislative record was not read: {PLAIN_REFUSAL.get(abbr, 'refused under the project access rules')}. "
                   "Its bills are checked by hand; none is listed or guessed.",
    }


# --------------------------------------------------------------------------- network (run)

def _read(url: str, gap: float = 0.0) -> tuple[bytes | None, dict]:
    """One guarded GET; a refusal or HTTP error is recorded, never worked around."""
    from pipeline import bandwidth
    from pipeline.http import fetch_bytes
    row = {"url": url, "accessed_utc": now_utc()}
    try:
        with bandwidth.source(SOURCE):
            body = fetch_bytes(url, timeout=120)
        row |= {"verdict": "read", "bytes": len(body), "sha256": hashlib.sha256(body).hexdigest()}
    except Exception as e:  # AccessRefused, an HTTP 403, a bandwidth stop: recorded as is
        body = None
        row |= {"verdict": "refused or error", "reason": f"{type(e).__name__}: {str(e)[:300]}"}
    if gap:
        time.sleep(gap)
    return body, row


def robots_row(host: str) -> dict:
    from pipeline import source_access
    row = {"host": host, "robots_url": f"https://{host}/robots.txt", "checked_utc": now_utc()}
    try:
        row |= {"verdict": "robots read", "root_allowed": source_access.robots_allows(f"https://{host}/")}
    except Exception as e:
        cause = f" ({type(e.__cause__).__name__}: {str(e.__cause__)[:160]})" if e.__cause__ else ""
        row |= {"verdict": "refused", "reason": f"{type(e).__name__}: {str(e)[:240]}{cause}"}
    return row


def _keep(abbr: str, name: str, body: bytes, day: str) -> None:
    d = RAW / abbr / day
    d.mkdir(parents=True, exist_ok=True)
    (d / name).write_bytes(body)


def fetch_pa(rule: dict) -> tuple[list[dict] | None, dict, str | None]:
    url = PA_DATA.format(s=rule["sessions"]["pa"]["record_session"])
    access = {"robots": robots_row(urlparse(url).hostname), "reads": []}
    body, row = _read(url)
    access["reads"].append(row)
    if body is None:
        return None, access, row["reason"]
    _keep("pa", "bill_history.zip", body, row["accessed_utc"][:10])
    with zipfile.ZipFile(io.BytesIO(body)) as z:
        name = next(n for n in z.namelist() if n.lower().endswith(".xml"))
        xml = z.read(name)
    row["xml_file"], row["xml_sha256"] = name, hashlib.sha256(xml).hexdigest()
    return parse_pa(xml), access, None


def fetch_nh(rule: dict) -> tuple[list[dict] | None, dict, str | None]:
    access = {"robots": robots_row("gc.nh.gov"), "reads": []}
    files = {}
    for n in NH_FILES:
        body, row = _read(NH_DUMP + n)
        access["reads"].append(row)
        if body is None:
            return None, access, row["reason"]
        if n != "legislators.txt":  # members' contact fields are not kept, even in the git-ignored copy
            _keep("nh", n, body, row["accessed_utc"][:10])
        files[n] = body.decode("utf-8", errors="replace")
    return parse_nh(files, rule["sessions"]["nh"]), access, None


def fetch_ks(rule: dict) -> tuple[list[dict] | None, dict, str | None]:
    from pipeline import source_access
    source_access.register_gated(["www.kslegislature.gov"], KS_BASIS)
    access = {"robots": robots_row("www.kslegislature.gov"), "reads": []}
    body, row = _read(f"{KS}/api/v1/biennia/", KS_GAP_S)
    access["reads"].append(row)
    if body is None:
        return None, access, row["reason"]
    bien = json.loads(body)["active"]["biennium"]
    access["active_biennium"] = bien
    rows, url = [], f"{KS}/api/v1/bill_status/?biennium={bien}&limit=200&offset=0"
    while url:
        body, row = _read(url, KS_GAP_S)
        access["reads"].append(row)
        if body is None:
            return None, access, row["reason"]
        d = json.loads(body)
        rows += d["results"]
        url = d.get("next")
    _keep("ks", f"bill_status_{bien}.json", json.dumps(rows).encode(), access["reads"][-1]["accessed_utc"][:10])
    rule["sessions"]["ks"]["record_session"] = bien
    return parse_ks(rows, bien), access, None


MI_REPORT = "https://www.legislature.mi.gov/Reports/BillSummary?sessionID=16&amendsLine=False"  # 2025-2026
NC_FEED = "https://www.ncleg.gov/Legislation/Bills/LastActionByYear/2025/All/RSS"


def fetch_mi(rule: dict) -> tuple[list[dict] | None, dict, str | None]:
    access = {"robots": robots_row("www.legislature.mi.gov"), "reads": []}
    body, row = _read(MI_REPORT, 1.0)  # the Legislature's policy: at most one request a second
    access["reads"].append(row)
    if body is None:
        return None, access, row["reason"]
    _keep("mi", "bill_summary.xlsx", body, row["accessed_utc"][:10])
    return parse_mi(body), access, None


def fetch_nc(rule: dict) -> tuple[list[dict] | None, dict, str | None]:
    access = {"robots": robots_row("www.ncleg.gov"), "reads": []}
    body, row = _read(NC_FEED, 2.0)  # robots Crawl-delay 2 s
    access["reads"].append(row)
    if body is None:
        return None, access, row["reason"]
    _keep("nc", "last_action_2025.rss", body, row["accessed_utc"][:10])
    return parse_nc(body), access, None


def fetch_robots_only(abbr: str, host: str, why_not: str) -> tuple[None, dict, str]:
    r = robots_row(host)
    return None, {"robots": r, "reads": [], "note": why_not}, (f"robots refused: {r['reason']}" if r["verdict"] == "refused" else why_not)


TEXTS = RAW / "texts"  # git-ignored: the printed texts the mapping reads (each recorded in the watch file by SHA-256)


def text_lines_to_plain(numbered: str) -> str:
    """The bill's numbered lines ('p<page> l<line>: text', bills/reader.py) as plain lines for the written mapping rules."""
    return "\n".join(re.sub(r"^p\d+ l\d+: ?", "", l) for l in numbered.splitlines()) + "\n"


MI_TEXT_ORDER = ["billenrolled", "billconcurred", "billengrossed", "billsubstitute", "billintroduced"]
TEXT_GAP = {"mi": 1.0, "nc": 2.0}  # Michigan's policy: one request a second; North Carolina's robots: Crawl-delay 2 s


def text_links(abbr: str, page: str) -> list[tuple[str, str]]:
    """(URL, version label) of the printed texts a bill page links to, latest first, for states whose list names none."""
    if abbr == "mi":
        found = re.findall(r"documents/(\d{4}-\d{4})/(bill\w+)/(House|Senate)/htm/([\w.-]+)\.htm", page)
        return [(f"https://www.legislature.mi.gov/documents/{sess}/{k}/{ch}/htm/{name}.htm", name)
                for kind in MI_TEXT_ORDER for sess, k, ch, name in dict.fromkeys(found) if k == kind]
    if abbr == "nc":
        vs = sorted(set(re.findall(r"/Sessions/(\d{4})/Bills/(House|Senate)/PDF/([HS]\d+)v(\d+)\.pdf", page)), key=lambda x: -int(x[3]))
        return [(f"https://www.ncleg.gov/Sessions/{y}/Bills/{ch}/PDF/{b}v{v}.pdf", f"{b}v{v}") for y, ch, b, v in vs]
    return []


def visible_text(body: bytes) -> str:
    """A text page's words, one block per line (scripts, styles and tags removed)."""
    t = body.decode("utf-8", errors="replace")
    t = re.sub(r"(?is)<script.*?</script>|<style.*?</style>|<!--.*?-->", " ", t)
    t = re.sub(r"(?i)<\s*(br|/p|/div|/li|/tr|/h\d)\b[^>]*>", "\n", t)
    t = html.unescape(re.sub(r"<[^>]+>", " ", t))
    return "\n".join(l for l in (re.sub(r"[ \t\xa0]+", " ", x).strip() for x in t.splitlines()) if l) + "\n"


def pdf_text(path: Path) -> str:
    """A bill PDF's text: its numbered lines where it has them (bills/reader.py), else every line."""
    from bills.reader import pdf_to_lines
    t = text_lines_to_plain(pdf_to_lines(path))
    if len(t.strip()) < 200:
        import pypdf
        t = "\n".join((pg.extract_text() or "") for pg in pypdf.PdfReader(str(path)).pages) + "\n"
    return t


def fetch_texts(abbr: str, w: dict) -> None:
    """The current printed text of each listed bill with no final action and no definition, read through the guard at
    the state's stated rate (a text already read for the same version is not read again); the mapping
    (app/scripts/map-watched-bills.ts) then applies the same written rules an uploaded bill gets. Where the state's
    list names no text, the bill's official page is read for its latest version. A refusal is recorded on the bill."""
    gap = TEXT_GAP.get(abbr, 0.0)
    for b in w["bills"]:
        if not b["no_final_action"] or b["encoded"]:
            continue
        url, label = b.get("text_url"), (b["printers_numbers"][0] if b["printers_numbers"] else None)
        if not url and abbr in TEXT_GAP:
            page, row = _read(b["official_url"], gap)  # the bill page names its latest printed version
            if page is None:
                b["text"] = {"url": b["official_url"], "verdict": row["verdict"], "reason": row.get("reason")}
                continue
            cands = text_links(abbr, page.decode("utf-8", errors="replace"))
            if not cands:
                b["text"] = {"url": b["official_url"], "verdict": "no text linked"}
                continue
        else:
            cands = [(url, label)] if url else []
        if not cands:
            continue
        got = None
        for url, label in cands:  # the latest version first; a version the page links but the server lacks (404) is skipped
            label = label or "text"
            path = TEXTS / abbr / f"{b['id']}_{'PN' if abbr == 'pa' else ''}{label}.txt"
            if path.exists():
                got = (url, label, path, None)
                break
            body, row = _read(url, gap)
            if body is not None:
                got = (url, label, path, body)
                break
            if "404" not in (row.get("reason") or ""):
                break
        if got is None:
            b["text"] = {"url": url, "verdict": row["verdict"], "reason": row.get("reason")}
            continue
        url, label, path, body = got
        if body is not None:
            path.parent.mkdir(parents=True, exist_ok=True)
            if url.lower().endswith(".pdf") or body[:4] == b"%PDF":
                pdf = path.with_suffix(".pdf")
                pdf.write_bytes(body)
                path.write_text(pdf_text(pdf))
            else:
                path.write_text(visible_text(body))
        t = path.read_text()
        b["text"] = {"url": url, "printers_number": label, "verdict": "read", "path": str(path.relative_to(ROOT)),
                     "sha256": hashlib.sha256(t.encode()).hexdigest(), "chars": len(t)}


FETCH = {
    "pa": fetch_pa, "nh": fetch_nh, "ks": fetch_ks,
    "in": lambda rule: fetch_robots_only("in", "iga.in.gov", "the guard refuses iga.in.gov's robots rules"),
    "ok": lambda rule: fetch_robots_only("ok", "www.oklegislature.gov",
                                         "no terms basis is recorded for oklegislature.gov, so no record is read"),
    "mi": fetch_mi, "nc": fetch_nc,
    # Florida: the Senate's bill list answered HTTP 429 (too many requests) on its first read, 2026-11-27; not retried
    # around; the next daily run reads it again (an adapter is to follow once a list read succeeds).
    "fl": lambda rule: fetch_robots_only("fl", "www.flsenate.gov", "the Florida Senate's bill list answered HTTP 429 (too many requests) on 2026-11-27; no adapter yet"),
    "oh": lambda rule: fetch_robots_only("oh", "www.legislature.ohio.gov", "the guard cannot verify the certificate of www.legislature.ohio.gov, so its robots rules and terms were not read"),
    "az": lambda rule: fetch_robots_only("az", "www.azleg.gov", "www.azleg.gov asks for a Crawl-delay of 120 s, longer than the guard honours (60 s), and apps.azleg.gov disallows every path"),
}


# --------------------------------------------------------------------------- Open States API v3 (keyed; off by default)
# Terms read 2026-11-26 (docs/DATA_PROVENANCE.md, "Bill watch"): no copyright claimed over the data, no attribution
# required, no stated restriction on redistributing derived lists; the key goes in the X-API-KEY header (never in a URL).
# The pages read state no rate limit, so the watch keeps its own: one request every OS_GAP_S seconds (under ten a
# minute) and at most OS_RUN_CAP requests a run. A session too large for one run is read over several runs (its paging
# progress is kept with the raw records under data/raw, git-ignored); until a state's session is read in full, that
# state keeps its official channel. Used only with --keyed and a key (bills/keys.py).
OS_API = "https://v3.openstates.org"
OS_GAP_S = 7.0
OS_RUN_CAP = 450
OS_PER_PAGE = 20
OS_JURISDICTION = {a: f"ocd-jurisdiction/country:us/state:{a}/government" for a in STATES}
OS_RAW = RAW / "openstates"
# Coordinator ruling (2026-11-27): Indiana and Oklahoma stay "checked by hand", even with a key, until Paul rules on
# reading Open States' copies of records whose own sites refuse the guard.
OS_HELD = {"in", "ok"}


class OsBudget:
    def __init__(self, cap: int = OS_RUN_CAP):
        self.left = cap


def os_get(path: str, params: dict, key, budget: OsBudget, transport=None) -> tuple[dict | None, dict]:
    """One Open States request with the key in its header. transport(url, headers) -> bytes stands in for the guarded
    open_url in tests. The row recorded holds the URL (no key in it) and, on failure, a redacted reason."""
    from urllib.parse import urlencode
    from bills.keys import redact
    url = f"{OS_API}{path}?{urlencode(params, doseq=True)}"
    row = {"url": url, "accessed_utc": now_utc()}
    if budget.left <= 0:
        return None, row | {"verdict": "not read", "reason": "this run's request cap is used"}
    budget.left -= 1
    try:
        if transport is not None:
            body = transport(url, key.header())
        else:
            from pipeline import bandwidth, release_archive
            from pipeline.http import open_url
            with bandwidth.source(SOURCE), open_url(url, timeout=60, extra_headers=key.header()) as r:
                body = r.read()
            release_archive.on_fetch(url, body, SOURCE)
            time.sleep(OS_GAP_S)
        row |= {"verdict": "read", "bytes": len(body), "sha256": hashlib.sha256(body).hexdigest()}
        return json.loads(body), row
    except Exception as e:  # a refusal, an HTTP error (401, 429): recorded redacted, never retried around
        return None, row | {"verdict": "refused or error", "reason": redact(f"{type(e).__name__}: {str(e)[:300]}")}


def parse_openstates(bills: list[dict]) -> list[dict]:
    """Every bill (not resolution) in Open States API v3 bill records, in the watch's record shape."""
    out = []
    for b in bills:
        ident = re.sub(r"\s+", " ", b.get("identifier") or "").strip()
        if "bill" not in (b.get("classification") or []):
            continue
        org = (b.get("from_organization") or {}).get("classification")
        prime = next((sp.get("name") for sp in b.get("sponsorships") or [] if sp.get("primary")), None)
        acts = sorted(b.get("actions") or [], key=lambda a: (a.get("date") or "", a.get("order") or 0))
        kinds = {c for a in acts for c in (a.get("classification") or [])}
        src = next((x.get("url") for x in b.get("sources") or [] if (x.get("url") or "").startswith("https://")), None)
        ver = next((l.get("url") for v in reversed(b.get("versions") or []) for l in v.get("links") or [] if (l.get("url") or "").startswith("https://")), None)
        out.append({
            "id": re.sub(r"[^a-z0-9]", "", ident.lower()), "number": ident, "session_year": b.get("session"),
            "title": re.sub(r"\s+", " ", b.get("title") or "").strip(), "plain_title": None,
            "sponsor": prime, "chamber": {"upper": "Senate", "lower": "House"}.get(org, "Legislature"),
            "last_action": b.get("latest_action_description"), "last_action_date": (b.get("latest_action_date") or "")[:10] or None,
            "last_action_chamber": None, "printers_numbers": [],
            "final": "enacted" if kinds & {"became-law", "executive-signature"} else "vetoed" if "executive-veto" in kinds else None,
            "subjects": list(b.get("subject") or []), "url": src or b.get("openstates_url"), "record_updated": b.get("updated_at"),
            "text_url": ver,
        })
    return out


def fetch_openstates(abbr: str, key, budget: OsBudget, transport=None, raw_dir: Path | None = None) -> tuple[list[dict] | None, dict, str | None]:
    """A state's current session from Open States, paged over as many runs as its size needs; then kept current with
    updated_since. Returns records only once the session has been read in full."""
    raw_dir = raw_dir or OS_RAW
    jid = OS_JURISDICTION[abbr]
    access: dict = {"channel": "Open States API v3", "reads": []}
    j, row = os_get(f"/jurisdictions/{jid}", {"include": "legislative_sessions"}, key, budget, transport)
    access["reads"].append(row)
    if j is None:
        return None, access, row.get("reason")
    sessions = sorted(j.get("legislative_sessions") or [], key=lambda x: (x.get("start_date") or "", x.get("identifier") or ""))
    if not sessions:
        return None, access, "Open States lists no session"
    sess = sessions[-1]["identifier"]
    access["session"] = sess
    store_p = raw_dir / abbr / f"{re.sub(r'[^A-Za-z0-9_-]', '_', sess)}.json"
    store = json.loads(store_p.read_text()) if store_p.exists() else {"session": sess, "complete": False, "next_page": 1, "updated_through": None, "bills": {}}
    started = now_utc()
    base = {"jurisdiction": jid, "session": sess, "include": ["sponsorships", "actions", "sources", "versions"], "per_page": OS_PER_PAGE, "sort": "updated_desc"}
    if store["complete"]:
        base["updated_since"] = store["updated_through"]
        page = 1
    else:
        page = store["next_page"]
    finished = False
    while True:
        d, row = os_get("/bills", base | {"page": page}, key, budget, transport)
        access["reads"].append(row)
        if d is None:
            break
        for b in d.get("results") or []:
            store["bills"][b["id"]] = b
        maxp = (d.get("pagination") or {}).get("max_page") or page
        if page >= maxp:
            finished = True
            break
        page += 1
    if finished:
        store["complete"], store["next_page"], store["updated_through"] = True, 1, started
    elif not store["complete"]:
        store["next_page"] = page
    store_p.parent.mkdir(parents=True, exist_ok=True)
    store_p.write_text(json.dumps(store))
    access["progress"] = {"complete": store["complete"], "bills": len(store["bills"]), "next_page": store["next_page"]}
    if not store["complete"]:
        return None, access, "Open States session not yet read in full (continues next run)"
    return parse_openstates(list(store["bills"].values())), access, None


def load_watch(abbr: str) -> dict | None:
    p = WATCH / f"{abbr}.json"
    return json.loads(p.read_text()) if p.exists() else None


def write_json(p: Path, d: dict) -> None:
    p.write_text(json.dumps(d, indent=1, ensure_ascii=False) + "\n")


def run(states: list[str], keyed: bool = False) -> None:
    """keyed: try Open States first for every state (needs a key, bills/keys.py); a state Open States cannot give in
    full keeps its official channel (LegiScan is not used: its robots files refuse the guard)."""
    rule = load_rule()
    enc = encoded_bills()
    os_key = None
    if keyed:
        from bills.keys import get_key
        os_key = get_key("openstates")
        print("Open States key:", "found" if os_key else "none (official channels only)", flush=True)
    budget = OsBudget()
    for abbr in states:
        previous = load_watch(abbr)
        checked = now_utc()
        records = None
        if os_key is not None and abbr not in OS_HELD:
            records, access, refusal = fetch_openstates(abbr, os_key, budget)
            os_access = access
        if records is None:
            records, access, refusal = FETCH[abbr](rule)
            if os_key is not None and abbr not in OS_HELD:
                access["open_states"] = os_access
        else:
            access["channel"] = "Open States API v3"
        if records is None:
            w = hand_watch(abbr, checked, access, refusal or "not read", previous)
        else:
            w = build_watch(abbr, records, rule, {"checked_utc": checked, "access": access}, previous, enc.get(abbr, {}))
            w["last_read"] = checked
            fetch_texts(abbr, w)
        write_json(WATCH / f"{abbr}.json", w)
        print(f"{abbr}: {w['verdict']}: {w['summary']}", flush=True)
        for e in w.get("encoded_checks", []):
            if e.get("new_printers_number"):
                print(f"  {e['bill']}: NEW PRINTER'S NUMBER {e['current_printers_number']} (encoded {e['encoded_printers_number']}); not re-encoded", flush=True)
    write_json(APP_FILE, app_file())
    print("wrote", APP_FILE.relative_to(ROOT))


# --------------------------------------------------------------------------- the app's file

CODE_ON_SCREEN = re.compile(r"\b[DER]-\d{2,4}[a-z]?\b")


def _copy_rules() -> list[re.Pattern]:
    """The Rules Gate's copy patterns (tools/rules/config.yaml, R19): words kept off screen in every app file."""
    cfg = yaml.safe_load((ROOT / "tools" / "rules" / "config.yaml").read_text())
    return ([re.compile(p, re.I) for p in cfg["banned_copy_patterns"]] + [re.compile(p) for p in cfg["banned_copy_case_sensitive"]]
            + [CODE_ON_SCREEN])


def screen(value: str | None, rules: list[re.Pattern]) -> str | None:
    """A record field as published, or None when it holds a word the copy rules keep off screen (or a text that reads as
    an internal code): the field is then left to the official page the row links to, never reworded."""
    if value is None or any(p.search(value) for p in rules):
        return None
    return value


def app_file() -> dict:
    """What the bill pickers read: per state, the check date and verdict, each housing bill with no final action and no
    definition ("New: not yet modelled"), each encoded bill's last action and check date, and the ended bills by
    count. Only record fields and dates: no figure of any kind."""
    states = {}
    rules = _copy_rules()
    mp = ROOT / "bills" / "watch" / "mapped.json"
    mapped = json.loads(mp.read_text())["bills"] if mp.exists() else {}

    def mapping(st: str, b: dict) -> dict | None:
        """The written rules' mapping of the bill's printed text (app/scripts/map-watched-bills.ts); quotes as published,
        or None where a quote holds a word the copy rules keep off screen."""
        m = mapped.get(st, {}).get(b["id"])
        if not m or m["text_sha256"] != (b.get("text") or {}).get("sha256"):
            return None
        return {"printers_number": m["printers_number"], "clause_count": m["clause_count"], "not_modelled_total": m["not_modelled_total"],
                "proposals": [p | {"quote": screen(p["quote"], rules)} for p in m["proposals"]],
                "not_modelled": [n | {"quote": screen(n["quote"], rules)} for n in m["not_modelled"]]}

    def text_state(b: dict) -> str:
        t = b.get("text") or {}
        return "read" if t.get("verdict") == "read" else "refused" if t else "none"
    for abbr in STATES:
        w = load_watch(abbr)
        if w is None or abbr in APP_HELD:
            continue
        keep = ("number", "title", "plain_title", "sponsor", "chamber", "status", "last_action", "last_action_date", "official_url", "change")
        states[w["state"]] = {
            "name": w["state_name"], "checked": w["check_date"], "verdict": w["verdict"], "reason": w.get("reason_plain"),
            "session": (w.get("session") or {}).get("name"), "summary": w["summary"],
            "new_bills": [{k: screen(b.get(k), rules) if k not in ("official_url", "last_action_date") else b.get(k) for k in keep}
                          | {"text_url": b.get("text_url"), "text": text_state(b), "mapping": mapping(w["state"], b)}
                          for b in w["bills"] if b["no_final_action"] and not b["encoded"]],
            "encoded": [{"bill": e["bill"], "last_action": screen(e.get("last_action"), rules), "last_action_date": e.get("last_action_date"),
                         "checked": e.get("checked") or w["check_date"], "new_printers_number": e.get("new_printers_number", False),
                         "current_printers_number": e.get("current_printers_number"), "encoded_printers_number": e.get("encoded_printers_number")}
                        for e in w["encoded_checks"] if e.get("found")],
            "ended_count": sum(1 for b in w["bills"] if not b["no_final_action"] and not b["encoded"]),
        }
    return {"schema_version": 1, "about": "Bill watch (bills/watch.py, D-442): built from bills/watch/<state>.json by `python -m bills.watch app`. "
            "Record fields, dates and, for each new bill, the written rules' mapping of its printed text to lever settings (the "
            "figures come from the stored lever grid on screen). A field holding a word the copy rules keep off screen is left "
            "out (null) and read on the official page.", "states": states}


def check() -> list[str]:
    bad = []
    rule = load_rule()
    for abbr in STATES:
        w = load_watch(abbr)
        if w is None:
            bad.append(f"{abbr}: no watch file")
            continue
        if w["verdict"] == "read":
            if w["rule"]["sha256"] != rule["_sha256"]:
                bad.append(f"{abbr}: watch file made under an older housing rule; rerun make bill-watch")
            for b in w["bills"]:
                if not b.get("official_url", "").startswith("https://"):
                    bad.append(f"{abbr}: {b['number']} has no official link")
        elif w["verdict"] != HAND or not w.get("reason"):
            bad.append(f"{abbr}: a state not read must be '{HAND}' with its reason")
    mp = ROOT / "bills" / "watch" / "mapped.json"
    if mp.exists():
        m = json.loads(mp.read_text())
        if m["mapper"]["sha256"] != hashlib.sha256((ROOT / m["mapper"]["file"]).read_bytes()).hexdigest():
            bad.append("bills/watch/mapped.json was made with older mapping rules; rerun make bill-watch")
    if not APP_FILE.exists() or json.loads(APP_FILE.read_text()) != json.loads(json.dumps(app_file(), ensure_ascii=False)):
        bad.append(f"{APP_FILE.relative_to(ROOT)} differs from a rebuild (python -m bills.watch app)")
    return bad


def offline() -> None:
    """No network and no key: the committed watch files stand, each state labelled with its check date."""
    for abbr in STATES:
        w = load_watch(abbr)
        if w is None:
            print(f"{abbr}: no watch file", flush=True)
        else:
            print(f"{abbr}: saved check of {w['check_date']} ({w['verdict']})", flush=True)
    write_json(APP_FILE, app_file())
    print("wrote", APP_FILE.relative_to(ROOT), "from the saved watch files")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("cmd", choices=["run", "app", "check"])
    ap.add_argument("--state", action="append", choices=STATES)
    ap.add_argument("--offline", action="store_true", help="no network, no key: rebuild from the committed watch files")
    ap.add_argument("--keyed", action="store_true", help="try Open States first (needs a key); off unless asked")
    a = ap.parse_args(argv)
    if a.cmd == "run":
        if a.offline:
            offline()
        else:
            run(a.state or STATES, keyed=a.keyed)
        return 0
    if a.cmd == "app":
        write_json(APP_FILE, app_file())
        return 0
    bad = check()
    for b in bad:
        print(b, file=sys.stderr)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
