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
STATES = ["pa", "nh", "in", "ks", "ok", "fl", "oh", "mi", "nc", "az", "wa", "ma", "mn", "co", "wi",
          # states whose own legislature sites refuse the guard (bills/watch/state_channels.json), read from Open States
          "ca", "tx", "ny", "il", "ga", "nj", "tn", "md", "mo", "sc", "al", "ct", "ms", "id", "wv", "dc",
          # batch 3: official channels (Oregon), and states whose bill hosts the guard refuses (Open States)
          "or", "ar", "nm", "va", "ia",
          # batch 4: official channels
          "nv", "la", "ky",
          # batch 6: small states
          "sd", "hi",
          # small states whose bill hosts the guard refuses (Open States, a labelled third party)
          "ak", "de", "ri",
          "vt", "wy", "me",
          # no official list yet: own site asked first every run, Open States as a labelled gap fill
          "ne", "nd"]
NAMES = {"pa": "Pennsylvania", "nh": "New Hampshire", "in": "Indiana", "ks": "Kansas", "ok": "Oklahoma",
         "fl": "Florida", "oh": "Ohio", "mi": "Michigan", "nc": "North Carolina", "az": "Arizona", "wa": "Washington", "ma": "Massachusetts",
         "mn": "Minnesota", "co": "Colorado", "wi": "Wisconsin",
         "ca": "California", "tx": "Texas", "ny": "New York", "il": "Illinois", "ga": "Georgia", "nj": "New Jersey",
         "tn": "Tennessee", "md": "Maryland", "mo": "Missouri", "sc": "South Carolina", "al": "Alabama", "ct": "Connecticut",
         "ms": "Mississippi", "id": "Idaho", "wv": "West Virginia", "dc": "District of Columbia",
         "or": "Oregon", "ar": "Arkansas", "nm": "New Mexico", "va": "Virginia", "ia": "Iowa", "nv": "Nevada", "la": "Louisiana", "ky": "Kentucky", "sd": "South Dakota", "hi": "Hawaii", "ak": "Alaska", "de": "Delaware", "ri": "Rhode Island", "vt": "Vermont", "wy": "Wyoming", "me": "Maine", "ne": "Nebraska", "nd": "North Dakota"}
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


def relevance_digest(rule: dict, abbr: str) -> str:
    """SHA-256 of the parts of the written rule that decide which of a state's bills are listed (the terms and that
    state's housing subjects); a change elsewhere in the rule file (another state's subjects or a session date) does not
    change which bills a state lists."""
    part = {k: rule[k] for k in ("include_terms", "exclude_terms", "subject_title_terms")} | {"subjects": rule["subjects"].get(abbr) or []}
    return hashlib.sha256(json.dumps(part, sort_keys=True).encode()).hexdigest()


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
            "introduced": _pa_date(acts[0].findtext("date")) if acts else None,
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


def parse_fl(page: bytes, session: str = "2027") -> list[dict]:
    """Every House and Senate bill in the Florida Senate's bill list for a session (number, title, filed by, last action
    with its date and chamber), as the page shows it."""
    t = page.decode("utf-8", errors="replace")
    out = []
    for m in re.finditer(r'<tr\s*>\s*<th scope="row"><a href="(/Session/Bill/\d+\w*/(\w+))">\s*(HB|SB)\s+(\d+)\s*</a></th>(.*?)</tr>', t, re.S):
        cells = [re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", c))).strip() for c in re.findall(r"<td[^>]*>(.*?)</td>", m.group(5), re.S)]
        if len(cells) < 3:
            continue
        la = re.match(r"Last Action:\s*(\d{1,2})/(\d{1,2})/(\d{4})\s+([HS])\s+(.*)$", cells[2])
        act = la.group(5).strip() if la else cells[2]
        out.append({
            "id": f"{m.group(3).lower()}{int(m.group(4))}", "number": f"{m.group(3)} {int(m.group(4))}", "session_year": session,
            "title": cells[0], "plain_title": None, "sponsor": cells[1] or None,
            "chamber": "House" if m.group(3) == "HB" else "Senate", "last_action": act or None,
            "last_action_date": f"{la.group(3)}-{int(la.group(1)):02d}-{int(la.group(2)):02d}" if la else None,
            "last_action_chamber": {"H": "House", "S": "Senate"}.get(la.group(4)) if la else None, "printers_numbers": [],
            "final": "enacted" if re.search(r"Chapter No\.|Approved by Governor", act) else "vetoed" if re.search(r"Vetoed", act) else None,
            "subjects": [], "url": f"https://www.flsenate.gov{m.group(1)}", "record_updated": None,
        })
    return out


def parse_wi_list(page: bytes, session: str = "2025") -> list[dict]:
    """Every bill in a Wisconsin proposal list page (Assembly or Senate bills): number, where it stands, title."""
    t = page.decode("utf-8", errors="replace")
    out = []
    for m in re.finditer(r'<a href="(/\d{4}/proposals/reg/(asm|sen)/bill/(ab|sb)(\d+))">[^<]*</a></div>\s*<div class="span3">([^<]*)</div>\s*<div class="span6">(.*?)</div>', t, re.S):
        kind = "AB" if m.group(3) == "ab" else "SB"
        title = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", m.group(6)))).strip()
        title = re.sub(r"^Relating to:\s*", "", title)
        out.append({
            "id": f"{m.group(3)}{int(m.group(4))}", "number": f"{kind} {int(m.group(4))}", "session_year": session,
            "title": title, "plain_title": None, "sponsor": None,
            "chamber": "Assembly" if kind == "AB" else "Senate", "status_text": html.unescape(m.group(5)).strip() or None,
            "last_action": None, "last_action_date": None, "last_action_chamber": None, "printers_numbers": [],
            "final": None, "subjects": [], "url": f"https://docs.legis.wisconsin.gov{m.group(1)}", "record_updated": None,
            "text_url": f"https://docs.legis.wisconsin.gov/document/proposaltext/{session}/REG/{kind}{int(m.group(4))}",
        })
    return out


def wi_status(rec: dict, page: bytes) -> dict:
    """A listed Wisconsin bill's history: last action, its date and chamber, prime sponsor, final action."""
    t = page.decode("utf-8", errors="replace")
    rows = []  # each history row: [date, chamber, action]; the page's first row repeats the last action
    for r in re.findall(r"<tr[^>]*>(.*?)</tr>", t, re.S):
        d = re.search(r'<td class="date">\s*(\d{1,2}/\d{1,2}/\d{4})\s*<abbr[^>]*>([^<]*)</abbr>', r)
        e = re.search(r'<td class="entry">(.*?)</td>', r, re.S)
        if d and e:
            rows.append([d.group(1), d.group(2).strip(), re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", e.group(1)))).strip()])
    if not rows:
        return rec
    def iso(d):
        mo, da, yr = d.split("/")
        return f"{yr}-{int(mo):02d}-{int(da):02d}"
    rows.sort(key=lambda c: iso(c[0]))
    last = rows[-1]
    words = " ".join(c[2] for c in rows)
    intro = next((c[2] for c in rows if c[2].startswith("Introduced by")), "")
    sponsor = re.match(r"Introduced by (?:Representatives?|Senators?|(?:the )?[A-Z][\w ]+?) ([A-Z][\w'-]+)", intro)
    act = last[2]
    return rec | {
        "last_action": act, "last_action_date": iso(last[0]),
        "last_action_chamber": {"Asm.": "Assembly", "Sen.": "Senate"}.get(last[1]),
        "sponsor": sponsor.group(1) if sponsor else None,
        "final": "enacted" if re.search(r"\bPublished\b|Approved by the Governor", words) and not re.search(r"Vetoed", act) else
                 "vetoed" if re.search(r"Vetoed by the Governor|notwithstanding the objections of the Governor", act) else
                 "ended" if re.search(r"Failed to (?:pass|concur|adopt)\b.*\bpursuant to", act) else None,
    }


def parse_or(measures: list[dict], session: str = "2026R1") -> list[dict]:
    """Every House and Senate bill in the Oregon Legislature's OData Measures for a session (title, where it stands,
    chapter or veto), as published; the last action comes from or_status for listed bills."""
    out = []
    for m in measures:
        if m.get("MeasurePrefix") not in ("HB", "SB") or m.get("SessionKey") != session:
            continue
        kind, num = m["MeasurePrefix"], int(m["MeasureNumber"])
        out.append({
            "id": f"{kind.lower()}{num}", "number": f"{kind} {num}", "session_year": session,
            "title": re.sub(r"\s+", " ", m.get("RelatingTo") or m.get("CatchLine") or "").strip(),
            "plain_title": re.sub(r"\s+", " ", m.get("CatchLine") or "").strip() or None,
            "sponsor": (m.get("AtTheRequestOf") or None), "chamber": "House" if kind == "HB" else "Senate",
            "status_text": m.get("CurrentLocation"), "last_action": None, "last_action_date": None, "last_action_chamber": None,
            "printers_numbers": [], "final": "enacted" if m.get("ChapterNumber") else "vetoed" if m.get("Vetoed") else None,
            "subjects": [], "url": f"https://olis.oregonlegislature.gov/liz/{session}/Measures/Overview/{kind}{num}", "record_updated": m.get("ModifiedDate"),
        })
    return out


def parse_ia_list(page: bytes, ga: str = "91") -> list[dict]:
    """Every House File and Senate File in the Iowa Legislature's all-bills list for a General Assembly (number,
    title, sponsor)."""
    t = page.decode("utf-8", errors="replace")
    out = []
    for r in re.findall(r"<tr>(.*?)</tr>", t, re.S):
        cells = [re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", c))).strip() for c in re.findall(r"<td[^>]*>(.*?)</td>", r, re.S)]
        if len(cells) < 6:
            continue
        m = re.fullmatch(r"(HF|SF)\s+(\d+)", cells[1])
        if not m:
            continue
        kind, num = m.group(1), int(m.group(2))
        out.append({
            "id": f"{kind.lower()}{num}", "number": f"{kind} {num}", "session_year": ga,
            "title": re.sub(r"^A bill for an act\s+", "", cells[2]).rstrip("."), "plain_title": None,
            "sponsor": cells[5].title() or None, "chamber": "House" if kind == "HF" else "Senate",
            "last_action": None, "last_action_date": None, "last_action_chamber": None, "printers_numbers": [],
            "final": None, "subjects": [], "url": f"https://www.legis.iowa.gov/legislation/BillBook?ga={ga}&ba={kind}%20{num}",
            "record_updated": None,
        })
    return out


def ia_status(rec: dict, page: bytes) -> dict:
    """A listed Iowa bill's own history (the first table of its Bill History page): last action and date, final action."""
    t = page.decode("utf-8", errors="replace")
    i = t.find('<table class="billActionTable')
    if i < 0:
        return rec
    table = t[i:t.find("</table>", i)]
    rows = []
    for r in re.findall(r"<tr>(.*?)</tr>", table, re.S):
        cells = [re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", c))).strip() for c in re.findall(r"<td[^>]*>(.*?)</td>", r, re.S)]
        if len(cells) >= 3 and cells[0]:
            try:
                day = dt.datetime.strptime(cells[0], "%B %d, %Y").date().isoformat()
            except ValueError:
                continue
            rows.append((day, cells[2]))
    if not rows:
        return rec
    day, act = rows[-1]
    words = " ".join(a for _, a in rows)
    return rec | {"last_action": act, "last_action_date": day,
                  "final": "enacted" if re.search(r"Signed by Governor|Became law", words) else "vetoed" if re.search(r"Vetoed by Governor", words) else None}


def parse_nv_list(page: bytes, session: str = "84th2027") -> list[dict]:
    """Every Assembly and Senate bill in a NELIS bill list page (number, NELIS key, summary, title)."""
    t = page.decode("utf-8", errors="replace")
    out = []
    for m in re.finditer(r'<a id="(AB|SB)(\d+)" href="/App/NELIS/REL/[^/]+/Bill/(\d+)/Overview">.*?</a>\s*</div>\s*<div class="col-md-10[^"]*">(.*?)</div>\s*</div>', t, re.S):
        kind, num, key, body = m.group(1), int(m.group(2)), m.group(3), m.group(4)
        title = re.search(r'Title:</span>(.*?)(?:</div>|$)', body, re.S)
        summary = re.sub(r"<div.*", "", body, flags=re.S)
        clean = lambda x: re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", x))).strip()
        out.append({
            "id": f"{kind.lower()}{num}", "number": f"{kind} {num}", "session_year": session, "nelis_key": key,
            "title": re.sub(r"\s*\(BDR\s[^)]*\)\s*$", "", clean(summary)).rstrip("."),
            "plain_title": clean(title.group(1)) if title else None,
            "sponsor": None, "chamber": "Assembly" if kind == "AB" else "Senate",
            "last_action": None, "last_action_date": None, "last_action_chamber": None, "printers_numbers": [],
            "final": None, "subjects": [], "url": f"https://www.leg.state.nv.us/App/NELIS/REL/{session}/Bill/{key}/Overview",
            "record_updated": None,
        })
    return out


def parse_la_list(page: bytes, session: str = "26RS") -> list[dict]:
    """Every House and Senate bill in the Louisiana Legislature's instrument list for a session (number, author,
    current status as published, subject and short title)."""
    t = page.decode("utf-8", errors="replace")
    clean = lambda x: re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", x.replace("&nbsp;", " ")))).strip()
    out = []
    for m in re.finditer(r'_HyperLink1" href="BillInfo\.aspx\?i=(\d+)"[^>]*>(HB|SB)(\d+)</a>(.*?)_LabelKWordAndSTitle">(.*?)</span>', t, re.S):
        key, kind, num, mid, title = m.groups()
        author = re.search(r'_LinkAuthor"[^>]*>(.*?)</a>', mid, re.S)
        status = re.search(r'_LabelStatus">(.*?)</span>', mid, re.S)
        st = clean(status.group(1)) if status else ""
        out.append({
            "id": f"{kind.lower()}{int(num)}", "number": f"{kind} {int(num)}", "session_year": session, "la_key": key,
            "title": clean(title), "plain_title": None, "sponsor": clean(author.group(1)).title() if author else None,
            "chamber": "House" if kind == "HB" else "Senate", "status_text": st or None,
            "last_action": None, "last_action_date": None, "last_action_chamber": None, "printers_numbers": [],
            "final": "enacted" if re.search(r"Signed by the Governor|Became Act|^Act \d+", st) else "vetoed" if re.search(r"Vetoed", st) else None,
            "subjects": [], "url": f"https://legis.la.gov/legis/BillInfo.aspx?i={key}", "record_updated": None,
        })
    return out


def parse_ky_list(page: bytes, session: str = "26RS") -> list[dict]:
    """Every bill in a Kentucky Legislative Record bills-with-title list (number, prime sponsor, title)."""
    t = page.decode("utf-8", errors="replace")
    clean = lambda x: re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", x))).strip()
    out = []
    for m in re.finditer(r'<td><a href="((hb|sb)(\d+))\.html">(?:House|Senate) Bill \d+</a></td>\s*<td>(.*?)</td>\s*<td>(.*?)</td>', t, re.S):
        slug, kind, num, sponsor, title = m.groups()
        out.append({
            "id": f"{kind}{int(num)}", "number": f"{kind.upper()} {int(num)}", "session_year": session,
            "title": re.sub(r"^AN ACT\s+", "", clean(title)).rstrip("."), "plain_title": None, "sponsor": clean(sponsor) or None,
            "chamber": "House" if kind == "hb" else "Senate",
            "last_action": None, "last_action_date": None, "last_action_chamber": None, "printers_numbers": [],
            "final": None, "subjects": [], "url": f"https://apps.legislature.ky.gov/record/{session.lower()}/{slug}.html",
            "record_updated": None,
        })
    return out


def ky_status(rec: dict, page: bytes) -> dict:
    """A listed Kentucky bill's Last Action row (its Legislative Record page): date, action, final action."""
    t = page.decode("utf-8", errors="replace")
    m = re.search(r"<th>Last Action</th>\s*<td>\s*(\d\d)/(\d\d)/(\d\d):\s*(.*?)</td>", t, re.S)
    if not m:
        return rec
    mo, d, y, act = m.groups()
    act = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", act))).strip()
    return rec | {"last_action": act, "last_action_date": f"20{y}-{mo}-{d}",
                  "final": "enacted" if re.search(r"\(Acts Ch\. \d+\)|became law without", act, re.I) else "vetoed" if re.search(r"\bvetoed\b", act, re.I) else None}


def parse_sd(rows: list[dict], session: str) -> list[dict]:
    """Every House and Senate bill in the South Dakota Legislature API's bill list for a session (number, title)."""
    out = []
    for x in rows:
        kind, num = (x.get("BillType") or "").upper(), x.get("BillNumberOnly")
        if kind not in ("HB", "SB") or not num:
            continue
        out.append({
            "id": f"{kind.lower()}{num}", "number": f"{kind} {num}", "session_year": session, "sd_bill_id": x.get("BillId"),
            "title": re.sub(r"\s+", " ", x.get("Title") or "").strip().rstrip("."), "plain_title": None, "sponsor": None,
            "chamber": "House" if kind == "HB" else "Senate",
            "last_action": None, "last_action_date": None, "last_action_chamber": None, "printers_numbers": [],
            "final": None, "subjects": [], "url": f"https://sdlegislature.gov/Session/Bill/{x.get('BillId')}", "record_updated": None,
        })
    return out


def parse_hi(page: bytes, year: str = "2026") -> list[dict]:
    """Every measure in a Hawaii State Legislature report of all House or Senate bills for a year (number, the
    official 'RELATING TO' title, the description kept apart as a summary, introducer, and the status line as
    published: chamber, date, action)."""
    t = page.decode("utf-8", errors="replace")
    lab = lambda n, i, blk: (lambda m: re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", m.group(1)))).strip() if m else "")(
        re.search(rf'id="GridViewReports_Label{n}_{i}"[^>]*>(.*?)</span>', blk, re.S))
    out = []
    parts = re.split(r'(?=<a id="GridViewReports_HyperLink1_\d+")', t)
    for blk in parts[1:]:
        m = re.match(r'<a id="GridViewReports_HyperLink1_(\d+)"[^>]*billtype=(HB|SB)&amp;billnumber=(\d+)&amp;year=(\d+)"[^>]*>', blk)
        if not m:
            continue
        i, kind, num, yr = m.groups()
        when, act = lab(5, i, blk), lab(4, i, blk)
        try:
            day = dt.datetime.strptime(when, "%m/%d/%Y").date().isoformat()
        except ValueError:
            day = None
        out.append({
            "id": f"{kind.lower()}{int(num)}", "number": f"{kind} {int(num)}", "session_year": yr,
            "title": re.sub(r"^RELATING TO\s+", "", lab(7, i, blk)).rstrip(".").capitalize(), "plain_title": None,
            # the report's description is a summary of the bill's contents, not a title: the written rule reads
            # titles only, so it is kept apart and never matched (it named housing words in passing: leaf blowers in
            # an urban land use district, insurers of cooperative housing corporations)
            "summary": lab(2, i, blk) or None,
            "sponsor": lab(27, i, blk).title() or None, "chamber": "House" if kind == "HB" else "Senate",
            "last_action": act or None, "last_action_date": day,
            "last_action_chamber": {"H": "House", "S": "Senate", "D": None}.get(lab(3, i, blk)),
            "printers_numbers": [], "subjects": [],
            "final": "enacted" if re.match(r"Act \d+", act) else "vetoed" if re.search(r"\bVetoed\b|Veto list", act) else None,
            "url": f"https://www.capitol.hawaii.gov/session/measure_indiv.aspx?billtype={kind}&billnumber={int(num)}&year={yr}",
            "record_updated": None,
        })
    return out


def parse_vt(rows: list[dict], year: str = "2026") -> list[dict]:
    """Every bill in the Vermont General Assembly's all-bills list for a chamber (number, title, introduction date,
    act number when enacted). Each bill's detailed status is served from a path its robots rules disallow, so the
    last action recorded is the act number when there is one, and nothing otherwise."""
    out = []
    for x in rows:
        m = re.fullmatch(r"([HS])\.(\d+)", (x.get("BillNumber") or "").strip())
        if not m:
            continue
        kind, num = m.group(1), int(m.group(2))
        act = (x.get("ActNo") or "").strip()
        out.append({
            "id": f"{kind.lower()}{num}", "number": f"{kind}. {num}", "session_year": year,
            "title": re.sub(r"^An act relating to\s+", "", re.sub(r"\s+", " ", x.get("Title") or "").strip()), "plain_title": None,
            "sponsor": None, "chamber": "House" if kind == "H" else "Senate",
            "last_action": f"Act {int(act)}" if act.isdigit() else None, "last_action_date": None, "last_action_chamber": None,
            "printers_numbers": [], "final": "enacted" if act.isdigit() else None, "subjects": [],
            "url": f"https://legislature.vermont.gov/bill/status/{year}/{kind}.{num}", "record_updated": None,
        })
    return out


def parse_wy(rows: list[dict]) -> list[dict]:
    """Every House and Senate bill (HB, SF) in the Wyoming Legislature's bill information service for a year (catch
    title, official title, sponsor, last action and date, chapter when enacted, veto)."""
    out = []
    for x in rows:
        m = re.fullmatch(r"(HB|SF)0*(\d+)", (x.get("bill") or "").strip())
        if not m:
            continue
        kind, num = m.group(1), int(m.group(2))
        act = re.sub(r"\s+", " ", x.get("lastAction") or "").strip()
        out.append({
            "id": f"{kind.lower()}{num}", "number": f"{kind} {num}", "session_year": str(x.get("year") or ""),
            "title": re.sub(r"\s+", " ", x.get("catchTitle") or "").strip().rstrip("."),
            "plain_title": re.sub(r"\s+", " ", x.get("billTitle") or "").strip() or None,
            "sponsor": (x.get("sponsor") or None), "chamber": "House" if kind == "HB" else "Senate",
            "last_action": act or None, "last_action_date": (x.get("lastActionDate") or "")[:10] or None,
            "last_action_chamber": {"H": "House", "S": "Senate"}.get(act[:1]) if re.match(r"[HS][ :]", act) else None,
            "printers_numbers": [], "subjects": [],
            "final": "enacted" if (x.get("chapter") or "").strip() or act.startswith("Assigned Chapter Number") else
                     "vetoed" if x.get("veto") or re.search(r"\bVetoed\b", act) else
                     "ended" if re.search(r"Failed|Did not [Cc]onsider|Died in Committee", act) else None,
            "url": f"https://wyoleg.gov/Legislation/{x.get('year')}/{x.get('bill')}", "record_updated": None,
        })
    return out


def sd_status(rec: dict, log: list[dict]) -> dict:
    """A listed South Dakota bill's action log (as published): last action, date, chamber, final action."""
    acts = sorted(log, key=lambda a: (a.get("ActionDate") or "", a.get("StatusSort") or 0))
    if not acts:
        return rec
    last = acts[-1]
    words = " ".join(a.get("Description") or "" for a in acts)
    body = ((last.get("ActionCommittee") or {}).get("Body") or "")
    return rec | {"last_action": re.sub(r"\s+", " ", last.get("Description") or "").strip() or None,
                  "last_action_date": (last.get("ActionDate") or "")[:10] or None,
                  "last_action_chamber": {"H": "House", "S": "Senate"}.get(body),
                  "final": "enacted" if re.search(r"Signed by the Governor|Governor's veto overridden", words) else
                           "vetoed" if re.search(r"Vetoed by the Governor", words) else
                           "ended" if re.search(r"Deferred to the 41st legislative day|Failed", last.get("Description") or "") else None}


def la_status(rec: dict, page: bytes, year: int) -> dict:
    """A listed Louisiana bill's history (its BillInfo page, newest first): last action, date and chamber."""
    t = page.decode("utf-8", errors="replace")
    i = t.find("ListViewHistory")
    for r in re.findall(r'<tr valign="top"[^>]*>(.*?)</tr>', t[i:] if i >= 0 else "", re.S):
        cells = [re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", c.replace("&nbsp;", " ")))).strip() for c in re.findall(r"<td[^>]*>(.*?)</td>", r, re.S)]
        m = re.fullmatch(r"(\d\d)/(\d\d)", cells[0]) if cells else None
        if m and len(cells) >= 4:
            return rec | {"last_action": cells[3] or None, "last_action_date": f"{year}-{m.group(1)}-{m.group(2)}",
                          "last_action_chamber": {"H": "House", "S": "Senate"}.get(cells[1])}
    return rec


def nv_status(rec: dict, page: bytes) -> dict:
    """A listed Nevada bill's own Bill History table (its NELIS overview): last action and date, final action."""
    t = page.decode("utf-8", errors="replace")
    i = t.find("Bill History")
    rows = []
    for r in re.findall(r"<tr[^>]*>(.*?)</tr>", t[i:] if i >= 0 else "", re.S):
        cells = [re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", c))).strip() for c in re.findall(r"<td[^>]*>(.*?)</td>", r, re.S)]
        if len(cells) >= 2:
            try:
                day = dt.datetime.strptime(cells[0], "%b %d, %Y").date().isoformat()
            except ValueError:
                continue
            rows.append((day, cells[1]))
    if not rows:
        return rec
    rows.sort(key=lambda x: x[0])
    day, act = rows[-1]
    words = " ".join(a for _, a in rows)
    return rec | {"last_action": act, "last_action_date": day,
                  "final": "enacted" if re.search(r"Approved by the Governor|Chapter \d+\.", words) else "vetoed" if re.search(r"Vetoed by the Governor", words) else None}


def or_status(rec: dict, history: list[dict]) -> dict:
    acts = sorted(history, key=lambda h: h.get("ActionDate") or "")
    if not acts:
        return rec
    last = acts[-1]
    act = re.sub(r"\s+", " ", last.get("ActionText") or "").strip()
    return rec | {"last_action": act or None, "last_action_date": (last.get("ActionDate") or "")[:10] or None,
                  "last_action_chamber": {"H": "House", "S": "Senate"}.get(last.get("Chamber")),
                  "final": rec["final"] or ("ended" if re.search(r"upon adjournment", act) else None)}


def parse_ma(docs: list[dict], court: int = 194) -> list[dict]:
    """Every House and Senate bill in the Massachusetts Legislature API's document list for a General Court (number,
    title, primary sponsor); status and text come later, for listed bills only (ma_status)."""
    out = []
    for d in docs:
        no = (d.get("BillNumber") or "").strip()
        m = re.fullmatch(r"([HS])(\d+)", no)
        if not m or d.get("IsDocketBookOnly"):
            continue
        out.append({
            "id": no.lower(), "number": f"{m.group(1)} {int(m.group(2))}", "session_year": str(court),
            "title": re.sub(r"\s+", " ", d.get("Title") or "").strip(), "plain_title": None,
            "sponsor": ((d.get("PrimarySponsor") or {}).get("Name") or None),
            "chamber": "House" if m.group(1) == "H" else "Senate",
            "last_action": None, "last_action_date": None, "last_action_chamber": None, "printers_numbers": [],
            "final": None, "subjects": [], "url": f"https://malegislature.gov/Bills/{court}/{no}", "record_updated": None,
        })
    return out


def ma_status(rec: dict, detail: dict, history: list[dict]) -> dict:
    """A listed Massachusetts bill's last action, date, final action and printed text from its document record and
    history (as published)."""
    acts = sorted((h for h in history if not h.get("IsStricken")), key=lambda h: h.get("Date") or "")
    last = acts[-1] if acts else {}
    words = " ".join(re.sub(r"\s+", " ", h.get("Action") or "") for h in acts)
    act = re.sub(r"\s+", " ", last.get("Action") or "").strip() or None
    return rec | {
        "last_action": act, "last_action_date": (last.get("Date") or "")[:10] or None, "last_action_chamber": last.get("Branch"),
        "final": "enacted" if re.search(r"Signed by the Governor|Chapter \d+ of the Acts", words) else
                 "vetoed" if re.search(r"\bVetoed\b", act or "") else None,
        "inline_text": (detail.get("DocumentText") or None),
    }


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
            "introduced": hist[0].get("session_date") if hist else None,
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
                **({"introduced": r["introduced"]} if r.get("introduced") else {}),
                "printers_numbers": r.get("printers_numbers", []), "official_url": r["url"], "text_url": r.get("text_url"), "matched": why or ["encoded bill"],
                **({"inline_text": r["inline_text"]} if r.get("inline_text") else {}),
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
        "rule": {"file": str(RULE.relative_to(ROOT)), "sha256": rule["_sha256"], "relevance_sha256": relevance_digest(rule, abbr)},
        "access": check["access"], "bills_in_record": len(records),
        "bills": bills, "encoded_checks": enc_checks,
        "summary": summary_line(abbr, bills, previous is None),
    }


def summary_line(abbr: str, bills: list[dict], first: bool) -> str:
    open_ = [b for b in bills if b["no_final_action"]]
    new_open = [b for b in open_ if not b["encoded"]]
    changed = [b for b in bills if b["change"] in ("new", "changed")]
    parts = [f"{len(bills)} housing bills in {NAMES[abbr]}'s current record under the written rule",
             # D-4xx (docs lane, judging panel): plain words, no double negative
             (f"{len(open_)} still pending, {len(new_open)} of them not yet read by Glassbox" if open_ else "none still pending")]
    if not first:
        parts.append(f"{len(changed)} new or changed since the last check")
    return "; ".join(parts) + "."


PLAIN_REFUSAL = {
    **{st: "the state's own legislature site refuses the project's access rules, and no Open States key was available for this run"
       for st in ("ca", "tx", "ny", "il", "ga", "nj", "tn", "md", "mo", "sc", "al", "ct", "ms", "id", "wv", "dc", "ar", "va", "ak", "de", "ri", "me")},
    "nm": "New Mexico's own legislature site did not answer (not a refusal; it is asked again on every run), and no Open States key was available for this run",
    "ne": "Nebraska's own legislature site publishes no list of all bills (it is asked again on every run), and no Open States key was available for this run",
    "nd": "North Dakota's own bill index was not readable under the project's access rules (it is asked again on every run), and no Open States key was available for this run",
    "fl": "the Florida Senate's bill list asked the project to slow down (too many requests) and did not answer after the wait it asked for",
    "mn": "Minnesota's 2025-2026 session has adjourned and the 2027 bill lists are not published yet; the Revisor's list names bills only by number and its status search is closed to automated access",
    "co": "Colorado's 2026 bills are all final and no list of 2027 bills is published yet, so no Colorado list is built yet",
    "wa": "the Legislature's bill status site and its web services disallow automated access in their robots rules",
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


FL_LIST = "https://www.flsenate.gov/Session/Bills/2027"
NO_RETRY = False  # the daily run (bills/daily.py): a source that fails is logged and the run moves on, no second try
FL_GAP_S = 10.0  # the Senate's site answered HTTP 429 to a single request; the watch keeps ten seconds between reads


def fetch_fl(rule: dict) -> tuple[list[dict] | None, dict, str | None]:
    """The Florida Senate's bill list for the session; an HTTP 429 is honoured once at its Retry-After (up to 300 s),
    never worked around."""
    import urllib.error
    from pipeline import bandwidth
    from pipeline.http import open_url
    access = {"robots": robots_row("www.flsenate.gov"), "reads": []}
    for attempt in (1, 2):
        row = {"url": FL_LIST, "accessed_utc": now_utc()}
        try:
            with bandwidth.source(SOURCE), open_url(FL_LIST, timeout=60) as r:
                body = r.read()
            access["reads"].append(row | {"verdict": "read", "bytes": len(body), "sha256": hashlib.sha256(body).hexdigest()})
            _keep("fl", "bills_2027.html", body, row["accessed_utc"][:10])
            time.sleep(FL_GAP_S)
            return parse_fl(body), access, None
        except urllib.error.HTTPError as e:
            ra = (e.headers.get("Retry-After") if e.headers else None) or ""
            access["reads"].append(row | {"verdict": "refused or error", "reason": f"HTTP {e.code}", "retry_after": ra or None})
            if attempt == 1 and not NO_RETRY and e.code == 429 and ra.strip().isdigit() and int(ra) <= 300:
                time.sleep(int(ra) + 1)
                continue
            return None, access, f"HTTP {e.code}" + (f" (Retry-After {ra})" if ra else "")
        except Exception as e:
            access["reads"].append(row | {"verdict": "refused or error", "reason": f"{type(e).__name__}: {str(e)[:200]}"})
            return None, access, f"{type(e).__name__}"
    return None, access, "not read"


MA_API = "https://malegislature.gov/api/GeneralCourts/194"
MA_GAP_S = 1.0  # no rate is stated; one request a second


def fetch_ma(rule: dict) -> tuple[list[dict] | None, dict, str | None]:
    """The document list (one request), then, for each bill the written rule lists, its record and history."""
    access = {"robots": robots_row("malegislature.gov"), "reads": []}
    body, row = _read(f"{MA_API}/Documents", MA_GAP_S)
    access["reads"].append(row)
    if body is None:
        return None, access, row["reason"]
    recs = parse_ma(json.loads(body))
    out, n = [], 0
    for r in recs:
        if not relevance(rule, "ma", r["title"], []):
            out.append(r)
            continue
        d, row1 = _read(f"{MA_API}/Documents/{r['id'].upper()}", MA_GAP_S)
        h, row2 = _read(f"{MA_API}/Documents/{r['id'].upper()}/DocumentHistoryActions", MA_GAP_S)
        n += 2
        if d is None or h is None:
            out.append(r | {"status_text": "Status not read: " + ((row1 if d is None else row2).get("reason") or "")[:120]})
            continue
        out.append(ma_status(r, json.loads(d), json.loads(h)))
    access["status_reads"] = n
    return out, access, None


OR_API = "https://api.oregonlegislature.gov/odata/odataservice.svc"
OR_SESSION = "2026R1"  # the latest regular session in the API's LegislativeSessions (read 2026-11-29)
OR_GAP_S = 1.0  # no rate is stated; one request a second


def fetch_or(rule: dict) -> tuple[list[dict] | None, dict, str | None]:
    """The Oregon Legislature's OData Measures for the session, then each listed bill's history actions."""
    from urllib.parse import quote
    access = {"robots": robots_row("api.oregonlegislature.gov"), "reads": []}
    f = quote(f"SessionKey eq '{OR_SESSION}'")
    body, row = _read(f"{OR_API}/Measures?$format=json&$filter={f}", OR_GAP_S)
    access["reads"].append(row)
    if body is None:
        return None, access, row["reason"]
    recs = parse_or(json.loads(body)["value"])
    out = []
    for r in recs:
        if not relevance(rule, "or", " ".join(x for x in (r["title"], r.get("plain_title")) if x), []):
            out.append(r)
            continue
        kind, num = r["number"].split()
        hf = quote(f"SessionKey eq '{OR_SESSION}' and MeasurePrefix eq '{kind}' and MeasureNumber eq {num}")
        h, row = _read(f"{OR_API}/MeasureHistoryActions?$format=json&$filter={hf}", OR_GAP_S)
        out.append(or_status(r, json.loads(h)["value"]) if h is not None else r | {"status_text": "Status not read: " + (row.get("reason") or "")[:120]})
    return out, access, None


IA_LIST = "https://www.legis.iowa.gov/legislation/findLegislation/allbills?ga=91"
IA_HISTORY = "https://www.legis.iowa.gov/legislation/billTracking/billHistory?billName={kind}%20{num}&ga=91"
IA_GAP_S = 1.0  # no rate is stated; one request a second


LA_SESSION = "26RS"  # the current session on the Legislature's Session Information page (read 2026-11-29)
LA_LIST = "https://legis.la.gov/legis/BillSearchListQ.aspx?s={s}&r={kind}{start}*"  # 100 instruments from number {start} on
LA_GAP_S = 1.0  # robots.txt answers HTTP 404 (no rules) and no rate is stated; one request a second


def fetch_la(rule: dict) -> tuple[list[dict] | None, dict, str | None]:
    """The Louisiana Legislature's House and Senate instrument lists for the session, then each listed bill's history."""
    access = {"robots": robots_row("legis.la.gov"), "reads": []}
    recs = []
    for kind in ("HB", "SB"):
        start, stated = 1, None
        for _ in range(60):  # the list shows 100 instruments from a starting number; read on from the last one listed
            body, row = _read(LA_LIST.format(s=LA_SESSION, kind=kind, start=start), LA_GAP_S)
            access["reads"].append(row)
            if body is None:
                return None, access, row["reason"]
            got = [g for g in parse_la_list(body, LA_SESSION) if g["number"].startswith(kind)]
            total = re.search(r"There are (\d+) Instruments", body.decode("utf-8", errors="replace"))
            stated = stated or (int(total.group(1)) if total else None)
            recs += got
            if len(got) < 100:
                break
            start = int(got[-1]["number"].split()[1]) + 1
        access[f"{kind.lower()}_instruments_stated"] = stated
        access[f"{kind.lower()}_bills_parsed"] = sum(r["number"].startswith(kind) for r in recs)
    out = []
    for r in recs:
        if not relevance(rule, "la", r["title"], []):
            out.append(r)
            continue
        p, row = _read(r["url"], LA_GAP_S)
        out.append(la_status(r, p, 2000 + int(LA_SESSION[:2])) if p is not None else r | {"status_text": "Status not read: " + (row.get("reason") or "")[:120]})
    return out, access, None


KY_SESSION = "26RS"  # the latest session on the Legislative Record page (read 2026-11-29); 27RS once published
KY_LISTS = ["https://apps.legislature.ky.gov/record/{s}/house_bills_title.html", "https://apps.legislature.ky.gov/record/{s}/senate_bills_title.html"]
KY_GAP_S = 1.0  # robots.txt answers HTTP 404 (no rules) and no rate is stated; one request a second


def fetch_ky(rule: dict) -> tuple[list[dict] | None, dict, str | None]:
    """The Kentucky Legislative Record's House and Senate bill lists with titles, then each listed bill's page."""
    access = {"robots": robots_row("apps.legislature.ky.gov"), "reads": []}
    recs = []
    for u in KY_LISTS:
        body, row = _read(u.format(s=KY_SESSION.lower()), KY_GAP_S)
        access["reads"].append(row)
        if body is None:
            return None, access, row["reason"]
        recs += parse_ky_list(body, KY_SESSION)
    out = []
    for r in recs:
        if not relevance(rule, "ky", r["title"], []):
            out.append(r)
            continue
        p, row = _read(r["url"], KY_GAP_S)
        out.append(ky_status(r, p) if p is not None else r | {"status_text": "Status not read: " + (row.get("reason") or "")[:120]})
    return out, access, None


HI_YEAR = "2026"  # the latest session year with reports (read 2026-11-29); 2027 once its bills are filed
HI_REPORT = "https://www.capitol.hawaii.gov/advreports/advreport.aspx?year={y}&report=deadline&active=false&rpt_type=&measuretype={t}"
HI_GAP_S = 2.0  # each report is a few megabytes; two seconds between reads


def fetch_hi(rule: dict) -> tuple[list[dict] | None, dict, str | None]:
    """The Hawaii State Legislature's reports of all House and Senate bills for the year (status line included)."""
    access = {"robots": robots_row("www.capitol.hawaii.gov"), "reads": []}
    recs = []
    for t in ("hb", "sb"):
        body, row = _read(HI_REPORT.format(y=HI_YEAR, t=t), HI_GAP_S)
        access["reads"].append(row)
        if body is None:
            return None, access, row["reason"]
        got = parse_hi(body, HI_YEAR)
        row["bills_parsed"] = len(got)
        recs += got
    return recs, access, None


VT_YEAR = "2026"  # the 2025-2026 session's lists (read 2026-11-29); 2028 for the 2027-2028 session once published
VT_LIST = "https://legislature.vermont.gov/bill/loadAllBillsByChamber/{y}/{c}"
VT_GAP_S = 1.0  # no rate is stated; one request a second


def fetch_vt(rule: dict) -> tuple[list[dict] | None, dict, str | None]:
    """The Vermont General Assembly's all-bills lists for the House and the Senate (title and act number)."""
    access = {"robots": robots_row("legislature.vermont.gov"), "reads": [],
              "note": "each bill's detailed status (bill/loadBillDetailedStatus) is disallowed by robots and not read"}
    recs = []
    for c in ("H", "S"):
        body, row = _read(VT_LIST.format(y=VT_YEAR, c=c), VT_GAP_S)
        access["reads"].append(row)
        if body is None:
            return None, access, row["reason"]
        recs += parse_vt(json.loads(body).get("data") or [], VT_YEAR)
    return recs, access, None


WY_YEAR = "2026"  # the latest session with bills in the service (read 2026-11-29); 2027 once its bills are filed
WY_API = "https://web.wyoleg.gov/LsoService/api/BillInformation/{y}"


def fetch_wy(rule: dict) -> tuple[list[dict] | None, dict, str | None]:
    """The Wyoming Legislature's bill information service: every bill of the year, one request."""
    access = {"robots": robots_row("web.wyoleg.gov"), "reads": []}
    body, row = _read(WY_API.format(y=WY_YEAR), 1.0)
    access["reads"].append(row)
    if body is None:
        return None, access, row["reason"]
    return parse_wy(json.loads(body)), access, None


SD_API = "https://sdlegislature.gov/api"
SD_GAP_S = 1.0  # no rate is stated; one request a second


def fetch_sd(rule: dict) -> tuple[list[dict] | None, dict, str | None]:
    """The South Dakota Legislature API: the current session (Sessions, CurrentSession), its bill list, then each
    listed bill's action log."""
    access = {"robots": robots_row("sdlegislature.gov"), "reads": []}
    body, row = _read(f"{SD_API}/Sessions", SD_GAP_S)
    access["reads"].append(row)
    if body is None:
        return None, access, row["reason"]
    cur = next((x for x in json.loads(body) if x.get("CurrentSession") and not x.get("SpecialSession")), None)
    if cur is None:
        return None, access, "no current regular session in the API's session list"
    access["current_session"] = {k: cur.get(k) for k in ("SessionId", "Year", "LongName", "StartDate")}
    rule["sessions"]["sd"]["record_session"] = str(cur["Year"])
    body, row = _read(f"{SD_API}/Bills/Session/{cur['SessionId']}", SD_GAP_S)
    access["reads"].append(row)
    if body is None:
        return None, access, row["reason"]
    out = []
    for r in parse_sd(json.loads(body), str(cur["Year"])):
        if not relevance(rule, "sd", r["title"], []):
            out.append(r)
            continue
        b, row = _read(f"{SD_API}/Bills/ActionLog/{r['sd_bill_id']}", SD_GAP_S)
        out.append(sd_status(r, json.loads(b)) if b is not None else r | {"status_text": "Status not read: " + (row.get("reason") or "")[:120]})
    return out, access, None


NV_BASE = "https://www.leg.state.nv.us/App/NELIS/REL/84th2027"
NV_LIST = NV_BASE + "/HomeBill/BillsTab?Page={page}&Filters.DisplayTitles=True&Filters.PageSize=200"
NV_OVERVIEW = NV_BASE + "/Bill/FillSelectedBillTab?selectedTab=Overview&billKey={key}"
NV_GAP_S = 1.0  # no rate is stated; one request a second


def fetch_nv(rule: dict) -> tuple[list[dict] | None, dict, str | None]:
    """NELIS's bill list for the 84th (2027) Session, 200 a page, then each listed bill's overview (its history)."""
    access = {"robots": robots_row("www.leg.state.nv.us"), "reads": []}
    recs, page = [], 1
    while True:
        body, row = _read(NV_LIST.format(page=page), NV_GAP_S)
        access["reads"].append(row)
        if body is None:
            return None, access, row["reason"]
        got = parse_nv_list(body)
        recs += got
        total = re.search(r"of (\d+) results", body.decode("utf-8", errors="replace"))
        if not got or not total or len(recs) >= int(total.group(1)) or page >= 50:
            break
        page += 1
    out = []
    for r in recs:
        if not relevance(rule, "nv", " ".join(x for x in (r["title"], r.get("plain_title")) if x), []):
            out.append(r)
            continue
        p, row = _read(NV_OVERVIEW.format(key=r["nelis_key"]), NV_GAP_S)
        out.append(nv_status(r, p) if p is not None else r | {"status_text": "Status not read: " + (row.get("reason") or "")[:120]})
    return out, access, None


def fetch_ia(rule: dict) -> tuple[list[dict] | None, dict, str | None]:
    """The Iowa Legislature's all-bills list for the 91st General Assembly, then each listed bill's history."""
    access = {"robots": robots_row("www.legis.iowa.gov"), "reads": []}
    body, row = _read(IA_LIST, IA_GAP_S)
    access["reads"].append(row)
    if body is None:
        return None, access, row["reason"]
    out = []
    for r in parse_ia_list(body):
        if not relevance(rule, "ia", r["title"], []):
            out.append(r)
            continue
        kind, num = r["number"].split()
        page, row = _read(IA_HISTORY.format(kind=kind, num=num), IA_GAP_S)
        out.append(ia_status(r, page) if page is not None else r | {"status_text": "Status not read: " + (row.get("reason") or "")[:120]})
    return out, access, None


WI_LISTS = ["https://docs.legis.wisconsin.gov/2025/proposals/reg/asm/bill", "https://docs.legis.wisconsin.gov/2025/proposals/reg/sen/bill"]
WI_GAP_S = 1.0  # no rate is stated; one request a second


def fetch_wi(rule: dict) -> tuple[list[dict] | None, dict, str | None]:
    """The Assembly and Senate bill lists, then each listed bill's history page."""
    access = {"robots": robots_row("docs.legis.wisconsin.gov"), "reads": []}
    recs = []
    for u in WI_LISTS:
        body, row = _read(u, WI_GAP_S)
        access["reads"].append(row)
        if body is None:
            return None, access, row["reason"]
        recs += parse_wi_list(body)
    out = []
    for r in recs:
        if not relevance(rule, "wi", r["title"], []):
            out.append(r)
            continue
        page, row = _read(r["url"], WI_GAP_S)
        out.append(wi_status(r, page) if page is not None else r | {"status_text": "Status not read: " + (row.get("reason") or "")[:120]})
    return out, access, None


def recorded_refusal(abbr: str) -> tuple[None, dict, str]:
    """A state whose legislature site the guard refused before (bills/watch/state_channels.json): not asked again."""
    p = WATCH / "state_channels.json"
    row = json.loads(p.read_text())["states"].get(abbr.upper(), {}) if p.exists() else {}
    why = row.get("reason") or "the state's legislature site refuses the project's access rules"
    return None, {"recorded_refusal": why, "reads": []}, why


NM_HOSTS = ("www.nmlegis.gov", "nmlegis.gov")


def fetch_nm() -> tuple[None, dict, str]:
    """New Mexico's own site did not resolve on 2026-11-29. A DNS failure is not a refusal (coordinator, 2026-11-29),
    so every run asks the site first; Open States fills the gap only while the site does not answer, or until an
    adapter for it is built."""
    rows = [robots_row(h) for h in NM_HOSTS]
    if any(r["verdict"] == "robots read" for r in rows):
        why = "New Mexico's own site answers again; no adapter for it yet, so Open States fills the gap until one is built"
    else:
        why = "New Mexico's own site did not answer (not a refusal; asked again on the next run)"
    return None, {"official_retry": rows, "reads": []}, why


ND_INDEX = "https://ndlegis.gov/assembly/70-2027/regular/bill-index"


def fetch_ne() -> tuple[None, dict, str]:
    """Nebraska's own site is asked first every run (robots, and its bills page for a list of all bills); it offers
    only per-bill and per-day search forms, so Open States fills the gap until a list is published (coordinator,
    2026-11-29)."""
    body, row = _read("https://nebraskalegislature.gov/bills/", 1.0)
    access = {"robots": robots_row("nebraskalegislature.gov"), "official_retry": [row], "reads": []}
    return None, access, "Nebraska's own site publishes no list of all bills (search forms only); asked again on the next run"


def fetch_nd() -> tuple[None, dict, str]:
    """North Dakota's own site is asked first every run (the 70th Assembly's bill index); Open States fills the gap
    while it is not published or answers only through an http address (coordinator, 2026-11-29)."""
    body, row = _read(ND_INDEX, 1.0)
    access = {"robots": robots_row("ndlegis.gov"), "official_retry": [row], "reads": []}
    why = ("North Dakota's 2027 bill index answers, but no adapter for it is built yet" if body is not None else
           "North Dakota's own bill index was not read (" + (row.get("reason") or "")[:120] + "); asked again on the next run")
    return None, access, why


def fetch_robots_only(abbr: str, host: str, why_not: str) -> tuple[None, dict, str]:
    r = robots_row(host)
    return None, {"robots": r, "reads": [], "note": why_not}, (f"robots refused: {r['reason']}" if r["verdict"] == "refused" else why_not)


TEXTS = RAW / "texts"  # git-ignored: the printed texts the mapping reads (each recorded in the watch file by SHA-256)


def text_lines_to_plain(numbered: str) -> str:
    """The bill's numbered lines ('p<page> l<line>: text', bills/reader.py) as plain lines for the written mapping rules."""
    return "\n".join(re.sub(r"^p\d+ l\d+: ?", "", l) for l in numbered.splitlines()) + "\n"


MI_TEXT_ORDER = ["billenrolled", "billconcurred", "billengrossed", "billsubstitute", "billintroduced"]
TEXT_GAP = {"mi": 1.0, "nc": 2.0, "fl": 10.0, "wi": 1.0}  # Michigan's policy: one request a second; North Carolina's robots: Crawl-delay 2 s


def text_links(abbr: str, page: str) -> list[tuple[str, str]]:
    """(URL, version label) of the printed texts a bill page links to, latest first, for states whose list names none."""
    if abbr == "mi":
        found = re.findall(r"documents/(\d{4}-\d{4})/(bill\w+)/(House|Senate)/htm/([\w.-]+)\.htm", page)
        return [(f"https://www.legislature.mi.gov/documents/{sess}/{k}/{ch}/htm/{name}.htm", name)
                for kind in MI_TEXT_ORDER for sess, k, ch, name in dict.fromkeys(found) if k == kind]
    if abbr == "fl":
        found = re.findall(r'href="(/Session/Bill/\d+\w*/\w+/BillText/([\w-]+)/PDF)"', page)
        return [(f"https://www.flsenate.gov{u}", v) for u, v in reversed(list(dict.fromkeys(found)))]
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
        inline = b.pop("inline_text", None)  # a text the state's record carries itself (Massachusetts): kept, not committed
        if not b["no_final_action"] or b["encoded"]:
            continue
        if inline:
            path = TEXTS / abbr / f"{b['id']}_record.txt"
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(inline.replace("\r\n", "\n").replace("\t", " ") + "\n")
            t = path.read_text()
            b["text"] = {"url": b["official_url"], "printers_number": "record", "verdict": "read", "path": str(path.relative_to(ROOT)),
                         "sha256": hashlib.sha256(t.encode()).hexdigest(), "chars": len(t)}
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
    "mi": fetch_mi, "nc": fetch_nc, "ma": fetch_ma, "wi": fetch_wi, "or": fetch_or, "ia": fetch_ia, "nv": fetch_nv, "la": fetch_la, "ky": fetch_ky, "sd": fetch_sd, "hi": fetch_hi, "vt": fetch_vt, "wy": fetch_wy,
    **{st: (lambda rule, st=st: recorded_refusal(st)) for st in ("ar", "va", "ak", "de", "ri", "me")},
    "nm": lambda rule: fetch_nm(),
    "ne": lambda rule: fetch_ne(),
    "nd": lambda rule: fetch_nd(),
    **{st: (lambda rule, st=st: recorded_refusal(st)) for st in ("ca", "tx", "ny", "il", "ga", "nj", "tn", "md", "mo", "sc", "al", "ct", "ms", "id", "wv", "dc")},
    "mn": lambda rule: fetch_robots_only("mn", "www.revisor.mn.gov", "the 2025-2026 session has adjourned and no 2027 list is published yet; the Revisor's bill list names bills only by number, and its status search is disallowed by robots"),
    "co": lambda rule: fetch_robots_only("co", "leg.colorado.gov", "the 2026 session's bills are all final and no list of 2027 bills is published yet; no adapter yet"),
    "fl": fetch_fl,
    "oh": lambda rule: fetch_robots_only("oh", "www.legislature.ohio.gov", "the guard cannot verify the certificate of www.legislature.ohio.gov, so its robots rules and terms were not read"),
    "wa": lambda rule: fetch_robots_only("wa", "app.leg.wa.gov", "app.leg.wa.gov and wslwebservices.leg.wa.gov, which hold Washington's bill status, disallow every path in their robots rules"),
    "az": lambda rule: fetch_robots_only("az", "www.azleg.gov", "www.azleg.gov asks for a Crawl-delay of 120 s, longer than the guard honours (60 s), and apps.azleg.gov disallows every path"),
}


# --------------------------------------------------------------------------- Open States API v3 (keyed; states with no allowed official channel)
# Terms read 2026-11-26 (docs/DATA_PROVENANCE.md, "Bill watch"): no copyright claimed over the data, no attribution
# required, no stated restriction on redistributing derived lists; the key goes in the X-API-KEY header (never in a URL).
# The pages read state no rate limit, so the watch keeps its own: one request every OS_GAP_S seconds (under ten a
# minute) and at most OS_RUN_CAP requests a run. A session too large for one run is read over several runs (its paging
# progress is kept with the raw records under data/raw, git-ignored); until a state's session is read in full, that
# state keeps its official channel. Used only with a key (bills/keys.py, read at run time from the Keychain) and only
# for OS_STATES, the states whose own sites refuse the guard, and for Florida where its official list is not read.
OS_API = "https://v3.openstates.org"
OS_GAP_S = 7.0
OS_PACE = {"gap": OS_GAP_S}  # doubled (up to 60 s) after an HTTP 429, for the rest of the run
OS_RUN_CAP = 450
OS_PER_PAGE = 20
OS_JURISDICTION = {a: f"ocd-jurisdiction/country:us/state:{a}/government" for a in STATES}
OS_RAW = RAW / "openstates"
# Coordinator ruling (2026-11-27): Indiana and Oklahoma stay "checked by hand", even with a key, until Paul rules on
# reading Open States' copies of records whose own sites refuse the guard.
OS_HELD: set[str] = set()  # Paul's ruling (2026-11-27): Indiana and Oklahoma are read from Open States
# Coordinator brief (2026-11-27): Open States only where no official channel is allowed; Florida only to fill a gap.
OS_STATES = {"oh", "az", "in", "ok", "wa", "ca", "tx", "ny", "il", "ga", "nj", "tn", "md", "mo", "sc", "al", "ct", "ms", "id", "wv", "dc",
             "ar", "va", "ak", "de", "ri", "me"}
OS_GAP_FILL = {"fl", "nm", "ne", "nd"}
OS_SOURCE = "Open States API v3 (openstates.org, a third party that gathers the records from the state's own site)"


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
            time.sleep(OS_PACE["gap"])
        row |= {"verdict": "read", "bytes": len(body), "sha256": hashlib.sha256(body).hexdigest()}
        return json.loads(body), row
    except Exception as e:  # a refusal, an HTTP error (401, 429): recorded redacted, never retried around
        ra = getattr(getattr(e, "headers", None), "get", lambda k: None)("Retry-After")
        if getattr(e, "code", None) == 429:  # the load stays high: every later request waits twice as long
            OS_PACE["gap"] = min(OS_PACE["gap"] * 2, 60.0)
        return None, row | {"verdict": "refused or error", "reason": redact(f"{type(e).__name__}: {str(e)[:300]}"),
                            **({"retry_after": str(ra)} if ra else {})}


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
            "introduced": next(((a.get("date") or "")[:10] for a in acts if "introduction" in (a.get("classification") or [])), (acts[0].get("date") or "")[:10] if acts else None) or None,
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
    access["session_info"] = {k: sessions[-1].get(k) for k in ("identifier", "name", "start_date", "end_date")}
    store_p = raw_dir / abbr / f"{re.sub(r'[^A-Za-z0-9_-]', '_', sess)}.json"
    fresh = {"session": sess, "complete": False, "next_page": 1, "updated_through": None, "bills": {}}
    try:
        store = json.loads(store_p.read_text()) if store_p.exists() else fresh
    except ValueError:  # a store cut short (a full disk, an interrupted run) is read again from the first page
        store, access["store_restarted"] = fresh, True
    started = now_utc()
    base = {"jurisdiction": jid, "session": sess, "include": ["sponsorships", "actions", "sources", "versions"], "per_page": OS_PER_PAGE, "sort": "updated_desc"}
    if store["complete"]:
        # Open States answered HTTP 400 to this update query on the first daily run (2026-12-01); the likely cause is
        # the trailing Z on the stored stamp, so it is sent as a plain date and time (to be confirmed by the next run)
        base["updated_since"] = (store["updated_through"] or "").rstrip("Z")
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
    """Every file the watch writes passes through the key redaction (bills/keys.py), so no key can reach one."""
    from bills.keys import redact
    p.write_text(redact(json.dumps(d, indent=1, ensure_ascii=False)) + "\n")


LS_SOURCE = "LegiScan (legiscan.com, a third party; data under CC BY 4.0)"


def legiscan_backup(abbr: str, key) -> tuple[list[dict] | None, dict]:
    """A state's current bills from LegiScan, where Open States and the official channel both failed (one query)."""
    from bills import legiscan
    access: dict = {"channel": "LegiScan API", "reads": []}
    try:
        d, row = legiscan.ls_get("getMasterList", {"state": abbr.upper()}, key)
    except legiscan.QuotaStop as e:
        access["reads"].append({"verdict": "not read", "reason": str(e)})
        return None, access
    access["reads"].append(row)
    if d is None:
        return None, access
    access["session"] = ((d.get("masterlist") or {}).get("session") or {}).get("session_name")
    return legiscan.parse_masterlist(d, abbr), access


def legiscan_cross_check(abbr: str, key, rule: dict, w: dict) -> dict:
    """LegiScan beside a state read from Open States: notes where they disagree, kept apart and never merged."""
    from bills import legiscan
    try:
        d, row = legiscan.ls_get("getMasterList", {"state": abbr.upper()}, key)
    except legiscan.QuotaStop as e:
        return {"source": legiscan.CREDIT, "checked": now_utc()[:10], "verdict": "not read", "reason": str(e), "notes": []}
    if d is None:
        return {"source": legiscan.CREDIT, "checked": now_utc()[:10], "verdict": row["verdict"], "reason": row.get("reason"), "notes": []}
    recs = legiscan.parse_masterlist(d, abbr)
    notes = legiscan.cross_check(w["bills"], recs, lambda r: bool(relevance(rule, abbr, " ".join(x for x in (r["title"], r.get("plain_title")) if x), [])))
    return {"source": legiscan.CREDIT, "checked": now_utc()[:10], "verdict": "read", "read": row, "notes": notes[:50], "notes_total": len(notes)}


def os_session_rule(rule: dict, abbr: str, access: dict) -> None:
    """The session rule for a state read from Open States: its session and end date as Open States lists them."""
    info = access.get("session_info") or {}
    rule["sessions"][abbr] = {"name": info.get("name") or info.get("identifier") or "current session",
                              "ends": (info.get("end_date") or None) and str(info["end_date"])[:10],
                              "basis": "Open States lists the session and its end date from the state's own records; the bills' own actions decide enactment and vetoes."}


RULE_CHANGE_2026_11_30 = ["security deposits?", "rent stabilization"]  # exclude terms added on the first daily run


def _listed(rule: dict, abbr: str, records: list[dict], extra_text: bool = False, drop_excludes: list[str] | None = None) -> int:
    """How many records the rule lists: as is; with each record's summary matched as well (the description check);
    or with some exclude terms left out (the before count of a rule change)."""
    r = rule if not drop_excludes else rule | {"exclude_terms": [t for t in rule["exclude_terms"] if t not in drop_excludes]}
    n = 0
    for x in records:
        text = " ".join(t for t in (x["title"], x.get("plain_title"), x.get("summary") if extra_text else None) if t)
        n += bool(relevance(r, abbr, text, x.get("subjects", [])))
    return n


def run(states: list[str], keyed: bool = True, log: list | None = None, keychain_only: bool = False) -> None:
    """With an Open States key (bills/keys.py, read at run time), the states whose own sites refuse the guard
    (OS_STATES) are read from Open States, and Florida from Open States only when its official list is not read;
    every other state keeps its official channel. Without a key nothing changes from the official-only run."""
    rule = load_rule()
    enc = encoded_bills()
    os_key = ls_key = None
    if keyed:
        from bills.keys import get_key
        os_key = get_key("openstates", env=not keychain_only)
        ls_key = get_key("legiscan", env=not keychain_only)
        print("Open States key:", "found" if os_key else "none (official channels only)", flush=True)
        print("LegiScan key:", "found (backup and cross-check only)" if ls_key else "none", flush=True)
    budget = OsBudget()
    for abbr in states:
        try:
            _run_state(abbr, rule, enc, os_key, ls_key, budget, log)
        except Exception as e:  # one source failing never stops the run: logged, recorded, the run moves on
            from bills.keys import redact
            reason = redact(f"{type(e).__name__}: {str(e)[:300]}")
            previous = load_watch(abbr)
            write_json(WATCH / f"{abbr}.json", hand_watch(abbr, now_utc(), {"error": reason}, reason, previous))
            print(f"{abbr}: failed: {reason}", flush=True)
            if log is not None:
                log.append({"state": abbr, "verdict": "failed", "reason": reason})
    write_json(APP_FILE, app_file())
    print("wrote", APP_FILE.relative_to(ROOT))


def _run_state(abbr: str, rule: dict, enc: dict, os_key, ls_key, budget, log: list | None) -> None:
        previous = load_watch(abbr)
        checked = now_utc()
        records, os_access = None, None
        if os_key is not None and abbr in OS_STATES - OS_HELD:
            records, os_access, refusal = fetch_openstates(abbr, os_key, budget)
            access = os_access
        if records is None:
            records, access, refusal = FETCH[abbr](rule)
            if os_key is not None and records is None and abbr in OS_GAP_FILL:
                records, os_access, refusal = fetch_openstates(abbr, os_key, budget)
                access = os_access | {"official_channel": access} if records is not None else access | {"open_states": os_access}
            elif os_access is not None:
                access["open_states"] = os_access
        if records is None and ls_key is not None and abbr in OS_STATES | OS_GAP_FILL:
            ls_records, ls_access = legiscan_backup(abbr, ls_key)
            if ls_records is not None:
                records, access = ls_records, ls_access | {"earlier_channels": access}
        if records is not None and access.get("channel") == "Open States API v3":
            access["source"] = OS_SOURCE
            os_session_rule(rule, abbr, access)
        if records is not None and access.get("channel") == "LegiScan API":
            access["source"] = LS_SOURCE
            rule["sessions"][abbr] = {"name": access.get("session") or "current session", "ends": None,
                                      "basis": "LegiScan's status codes decide enactment, vetoes and failure."}
        if records is None:
            w = hand_watch(abbr, checked, access, refusal or "not read", previous)
        else:
            w = build_watch(abbr, records, rule, {"checked_utc": checked, "access": access}, previous, enc.get(abbr, {}))
            w["last_read"] = checked
            if previous and previous.get("verdict") == "read" and (previous.get("rule") or {}).get("relevance_sha256") != w["rule"]["relevance_sha256"]:
                w["rule_change"] = {"before": _listed(rule, abbr, records, drop_excludes=RULE_CHANGE_2026_11_30), "after": _listed(rule, abbr, records),
                                    "terms": RULE_CHANGE_2026_11_30}
            if access.get("channel") == "LegiScan API":
                w["description_check"] = {"listed_with_description": _listed(rule, abbr, records, extra_text=True), "listed_title_only": _listed(rule, abbr, records)}
            w["source"] = access.get("source") or "official"
            if ls_key is not None and access.get("channel") == "Open States API v3":
                w["cross_check"] = legiscan_cross_check(abbr, ls_key, rule, w)
            fetch_texts(abbr, w)
        write_json(WATCH / f"{abbr}.json", w)
        print(f"{abbr}: {w['verdict']}: {w['summary']}", flush=True)
        for e in w.get("encoded_checks", []):
            if e.get("new_printers_number"):
                print(f"  {e['bill']}: NEW PRINTER'S NUMBER {e['current_printers_number']} (encoded {e['encoded_printers_number']}); not re-encoded", flush=True)
        if log is not None:
            log.append({"state": abbr, "verdict": w["verdict"], "channel": w.get("source") if w["verdict"] == "read" else None,
                        "reason": w.get("reason"), "bills": len(w.get("bills") or []),
                        "open": sum(1 for b in w.get("bills") or [] if b.get("no_final_action")),
                        "reads": len((w.get("access") or {}).get("reads") or []),
                        "failed_reads": sum(1 for r in (w.get("access") or {}).get("reads") or [] if r.get("verdict") not in ("read",)),
                        **({"rule_change": w["rule_change"]} if w.get("rule_change") else {}),
                        **({"description_check": w["description_check"]} if w.get("description_check") else {})})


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
                "not_modelled": [n | {"quote": screen(n["quote"], rules)} for n in m["not_modelled"]]} | (
                    # r6fix (D-557): the sentences the written rules did not read, with the count line's totals
                    {"sentence_count": m["sentence_count"], "unread_total": m["unread_total"],
                     "unread": [u | {"text": screen(u["text"], rules)} for u in m["unread"]]} if "unread" in m else {})

    def outcome_of(e: dict) -> str | None:
        d = json.loads((ROOT / e["definition"]).read_text()) if e.get("definition") else {}
        return (d.get("status") or {}).get("outcome")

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
            "source": w.get("source") or "official",
            "cross_check": ({"source": w["cross_check"]["source"], "checked": w["cross_check"]["checked"],
                             "notes": [screen(n, rules) for n in w["cross_check"].get("notes", [])],
                             "notes_total": w["cross_check"].get("notes_total", 0)} if w.get("cross_check") else None),
            "session": (w.get("session") or {}).get("name"), "summary": w["summary"],
            "new_bills": [{k: screen(b.get(k), rules) if k not in ("official_url", "last_action_date") else b.get(k) for k in keep}
                          | {"text_url": b.get("text_url"), "text": text_state(b), "mapping": mapping(w["state"], b)}
                          for b in w["bills"] if b["no_final_action"] and not b["encoded"]],
            "encoded": [{"bill": e["bill"], "last_action": screen(e.get("last_action"), rules), "last_action_date": e.get("last_action_date"),
                         "checked": e.get("checked") or w["check_date"], "new_printers_number": e.get("new_printers_number", False),
                         "current_printers_number": e.get("current_printers_number"), "encoded_printers_number": e.get("encoded_printers_number"),
                         # Paul's ruling of 2026-12-10: a bill that died is said so in the definition's exact words (status.outcome)
                         "outcome": outcome_of(e)}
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
            stamp = w["rule"].get("relevance_sha256")
            if (stamp or w["rule"]["sha256"]) != (relevance_digest(rule, abbr) if stamp else rule["_sha256"]):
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


def restamp() -> list[str]:
    """For watch files made before the relevance stamp: find the rule file they were made under in git history and, when
    its listing terms and the state's subjects equal today's, record today's relevance stamp (no bill changes). A file
    whose listing rule differs is left as is and still needs a rerun."""
    import subprocess
    rule = load_rule()
    hist: dict[str, dict] = {}
    for c in subprocess.run(["git", "log", "--format=%H", "--", str(RULE.relative_to(ROOT))], cwd=ROOT, capture_output=True, text=True, check=True).stdout.split():
        body = subprocess.run(["git", "show", f"{c}:{RULE.relative_to(ROOT)}"], cwd=ROOT, capture_output=True, check=True).stdout
        hist.setdefault(hashlib.sha256(body).hexdigest(), yaml.safe_load(body))
    hist.setdefault(rule["_sha256"], rule)
    done = []
    for abbr in STATES:
        w = load_watch(abbr)
        if not w or w["verdict"] != "read" or w["rule"].get("relevance_sha256"):
            continue
        old = hist.get(w["rule"]["sha256"])
        if old is not None and relevance_digest(old, abbr) == relevance_digest(rule, abbr):
            w["rule"]["relevance_sha256"] = relevance_digest(rule, abbr)
            w["rule"]["restamped"] = f"listing terms and subjects unchanged from the rule file {w['rule']['sha256'][:12]} this file was made under"
            write_json(WATCH / f"{abbr}.json", w)
            done.append(abbr)
    return done


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("cmd", choices=["run", "app", "check", "restamp", "daily"])
    ap.add_argument("--state", action="append", choices=STATES)
    ap.add_argument("--offline", action="store_true", help="no network, no key: rebuild from the committed watch files")
    ap.add_argument("--no-keyed", action="store_true", help="official channels only, even with an Open States key")
    a = ap.parse_args(argv)
    if a.cmd == "run":
        if a.offline:
            offline()
        else:
            run(a.state or STATES, keyed=not a.no_keyed)
        return 0
    if a.cmd == "daily":
        from bills import daily
        return daily.main()
    if a.cmd == "restamp":
        print("restamped:", ", ".join(restamp()) or "none")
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
