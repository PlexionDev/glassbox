"""Law ledger reads for the states beyond Pennsylvania, New Hampshire and Kansas (D-546; extends D-439, E-198).

What:   fetch <st>  (network) one state's screen and texts, every request through pipeline/source_access.py:
          1. LegiScan's official API (bills/legiscan.py ls_get; key from the Keychain, never shown or stored): the
             state's session list, then the master list of every session overlapping the screen window (2023 to 2026);
          2. the title screen: the bill watch's written housing rule (bills/watch/housing_rule.yaml, titles only), kept
             to bills LegiScan marks passed (status 4); every match and its last action is recorded;
          3. for each passed match, its LegiScan bill record (getBill), and the legislature's own final text (the
             latest chaptered, enrolled or act text the record links on the state's site), read through
             bills/law_ledger._read (pipeline.http, project User-Agent, no email header, robots, the AI-agent rule,
             Crawl-delay). A refusal (robots, 403) is recorded and final: no other copy of that text is read.
        Texts are kept as numbered lines ('p<page> l<line>: text') in data/raw/bills/ledger/<st>/ (git-ignored); the
        build promotes the texts a ledger cites to bills/sources/ with their SHA-256. The per-state record (no bodies,
        no key) is bills/sources/ledger_states/<st>.json.
        texts <st>  (no network) prints the screen's passed matches with their text paths, for the hand reading.
Why:    "Make sure all states are equally complete with data" (Paul, 2026-12-12): every working state not blocked by a
        final source refusal gets a law ledger by the same method and rules as Kansas. Readings stay hand-written
        (bills/ledger/rules/<st>.yaml); this module only reads, screens and keeps hashed texts.
Usage:  uv run python -m bills.ledger_states fetch az [--years 2023-2026]
        uv run python -m bills.ledger_states texts az
"""

from __future__ import annotations

import argparse
import datetime as dt
import gzip
import hashlib
import html
import json
import re
import sys
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parent.parent
STATE_MANIFESTS = ROOT / "bills" / "sources" / "ledger_states"
RAW = ROOT / "data" / "raw" / "bills" / "ledger"
WINDOW = (2023, 2026)
# Text types in order of preference: the final enacted text first.
# Hosts a legislature's own site redirects to for its older texts (same organisation's domain; robots still read there).
SAME_SITE_HOSTS = {"www.leg.state.nv.us": ["archive.leg.state.nv.us"]}
# The states this module serves: working states with no final source refusal (STATES-GAP.md step 3).
STATES = ("ak", "az", "co", "de", "fl", "hi", "ia", "ky", "la", "ma", "md", "me", "mi", "mn", "nc", "nd", "ne", "nv", "oh", "or",
          "ri", "sd", "vt", "wa", "wi", "wv", "wy")
# States whose own sites refuse this reader (robots or 403, final). `screen` reads only LegiScan's API for them (session
# list, master list, bill records with each official link) and touches no state site; the list is for Paul to save the
# official texts by hand. Their records go to bills/sources/ledger_states/screen_only/.
SCREEN_ONLY = ("al", "ar", "ca", "ct", "dc", "ga", "id", "il", "in", "ms", "mo", "nj", "nm", "ny", "ok", "sc", "tn", "tx", "ut", "va")
SCREEN_DIR = STATE_MANIFESTS / "screen_only"
# Official texts Paul saved by hand in his own browser for the refused states, one folder per state, named as the
# download list gives them (<ST>_<ref>.<ext>). Only read from there; never fetched.
SAVED_BY_HAND = Path.home() / "Downloads" / "glassbox-law-texts"
# A refused state joins the states this module serves once a hand-saved text has been taken in (its manifest moves up).
STATES = STATES + tuple(x for x in SCREEN_ONLY if (STATE_MANIFESTS / f"{x}.json").exists())


def _now() -> str:
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def sha256_text(t: str) -> str:
    return hashlib.sha256(t.encode()).hexdigest()


def html_lines(body: bytes) -> str:
    """Numbered lines of an HTML text: one line per block element (paragraph, row, break), page 1, whitespace collapsed."""
    page = body.decode("utf-8", errors="replace")
    page = re.sub(r"(?is)<script.*?</script>|<style.*?</style>|<!--.*?-->|<head.*?</head>", " ", page)
    page = re.sub(r"(?i)<br\s*/?>|</(p|div|tr|li|h\d|table|section|article|blockquote|pre|td|th)>", "\n", page)
    text = html.unescape(re.sub(r"<[^>]+>", " ", page)).replace("\xa0", " ")
    rows = [re.sub(r"\s+", " ", r).strip() for r in text.splitlines()]
    rows = [r for r in rows if r]
    return "".join(f"p1 l{n}: {r}\n" for n, r in enumerate(rows, start=1))


def text_lines(body: bytes, dest_pdf: Path) -> tuple[str, str]:
    """(numbered lines, format) of a fetched text: a PDF by its magic bytes, else HTML. A body a site serves
    gzip-compressed without saying so (South Dakota's older acts) is opened first."""
    if body[:2] == b"\x1f\x8b":
        body = gzip.decompress(body)
    if body[:5] == b"%PDF-":
        from bills.law_ledger import pdf_lines
        dest_pdf.write_bytes(body)
        return pdf_lines(dest_pdf), "pdf"
    return html_lines(body), "html"


def _bill_ref(number: str, session_year: int) -> str:
    return f"{session_year}-{re.sub(r'[^A-Z0-9]', '', number.upper())}"


FINAL_TYPES = ("Chaptered", "Enrolled", "Act", "Public Act", "Signed")


def pick_text(texts: list[dict]) -> dict | None:
    """The bill record's final text: the first final type (FINAL_TYPES order) present, the latest of that type; when
    the record lists no final type (Rhode Island's committee substitutes, for one), the latest-dated text."""
    for t in FINAL_TYPES:
        rows = [x for x in texts if (x.get("type") or "").lower() == t.lower() and x.get("state_link")]
        if rows:
            return sorted(rows, key=lambda x: (x.get("date") or "", x.get("doc_id") or 0))[-1]
    rows = [x for x in texts if x.get("state_link")]
    return sorted(rows, key=lambda x: (x.get("date") or "", x.get("doc_id") or 0))[-1] if rows else None


def refetch_final(abbr: str) -> list[str]:
    """Re-read every passed bill whose kept text is not the one pick_text now chooses (the rule above replaced a fixed
    type order on 2026-12-13, after Rhode Island's final committee substitutes were found unread)."""
    from bills.keys import get_key
    key = get_key("legiscan")
    if key is None:
        raise SystemExit("legiscan: no key in the Keychain (glassbox-legiscan); nothing read")
    rec = manifest(abbr)
    redo = []
    for ref, t in rec["texts"].items():
        p = pick_text([{"type": x["type"], "date": x["date"], "state_link": x["state_link"]} for x in t.get("texts_listed") or []])
        if p and t.get("url") != p["state_link"] and t.get("url") != p["state_link"].replace("http://", "https://", 1):
            redo.append(ref)
    for ref in redo:
        hit = [(s, x) for s in rec["sessions"] for x in s.get("passed", []) if _bill_ref(x["number"], s["year_start"]) == ref]
        if hit:
            s, x = hit[0]
            read_bill(abbr, rec, key, x, s, rec["texts"][ref].get("screened_by", "title screen"))
            print(ref, rec["texts"][ref].get("text_type"), rec["texts"][ref].get("verdict"), flush=True)
    rec.setdefault("extra_reads", []).append({"utc": _now(), "bills": redo, "why": "re-read with the final-text rule (latest text when no final type is listed)"})
    save(abbr, rec)
    return redo


def fetch_url(abbr: str, ref: str, url: str, why: str) -> None:
    """The legislature's own final text of a passed bill when LegiScan's record links none (Massachusetts acts,
    Minnesota session laws): only a host the state's reads already use or its law corpus source names; through the
    same guard."""
    from bills.keys import get_key  # noqa: F401  (no key is sent: an official page)
    from bills.law_ledger import _read, robots_verdict
    rec = manifest(abbr)
    host = urlparse(url).hostname or ""
    corpus = {j["abbr"]: j for j in json.loads((ROOT / "pipeline" / "law" / "jurisdictions.json").read_text())["jurisdictions"]}
    allowed = set(rec["robots"]) | {urlparse(u).hostname for j in [corpus.get(abbr.upper(), {})] for st in j.get("statutes", [])
                                      for u in ([st["url"]] if st.get("url") else []) + st.get("urls", [])}
    if host not in allowed:
        raise SystemExit(f"{abbr}: {host} is not a host of the state's own legislature in the reads ({sorted(h for h in allowed if h)})")
    t = rec["texts"].get(ref)
    if t is None:
        raise SystemExit(f"{abbr}: {ref} has no bill record; read it with fetch-extra first")
    if host not in rec["robots"]:
        rec["robots"][host] = robots_verdict(host)
    r = _read(url)
    body = r.pop("_body", None)
    t |= {"text_type": "session law (the legislature's page)", "text_date": None, "url": url, "accessed_utc": r["accessed_utc"], "verdict": r["verdict"],
          "screened_by": t.get("screened_by", "title screen") + "; final text from the legislature's own page: " + why}
    if body is None:
        t["reason"] = r.get("reason")
    else:
        stem = f"{abbr.upper()}_{ref.replace('-', '_')}"
        lines, fmt = text_lines(body, RAW / abbr / f"{stem}.pdf")
        if fmt == "html":
            (RAW / abbr / f"{stem}.html").write_bytes(body)
        tp = RAW / abbr / f"{stem}.txt"
        tp.write_text(lines)
        t |= {"format": fmt, "retrieved": r["accessed_utc"][:10], "body_sha256": r["sha256"], "bytes": r["bytes"], "raw_text": str(tp.relative_to(ROOT)),
              "text_sha256": sha256_text(lines), "lines": lines.count("\n"), "pages": len({x.split()[0] for x in lines.splitlines()})}
        t.pop("reason", None)
    rec["texts"][ref] = t
    rec.setdefault("extra_reads", []).append({"utc": _now(), "bills": [ref], "url": url, "why": why})
    save(abbr, rec)
    print(ref, t["verdict"], t.get("raw_text"), t.get("reason", ""))


def screen_masterlist(d: dict, abbr: str, rule: dict) -> tuple[int, list[dict], list[dict]]:
    """(bills in the master list, title-screen matches with LegiScan's status, every passed bill's title) of one
    getMasterList answer. The passed titles are kept so the hand reading can name a passed housing law the title rule
    missed (fetch-extra reads it the same way)."""
    from bills.legiscan import BILL_NUMBER
    from bills.watch import relevance
    ml = d.get("masterlist") or {}
    n, out, passed = 0, [], []
    for k, b in ml.items():
        if k == "session" or not isinstance(b, dict):
            continue
        num = re.sub(r"\s+", "", (b.get("number") or "").upper())
        m = BILL_NUMBER.fullmatch(num)
        if not m:
            continue
        n += 1
        title = re.sub(r"\s+", " ", b.get("title") or "").strip()
        why = relevance(rule, abbr.upper(), title, [])
        if b.get("status") == 4:
            passed.append({"number": f"{m.group(1)} {int(m.group(2))}", "bill_id": b.get("bill_id"), "title": title, "matched": bool(why)})
        if why:
            out.append({"number": f"{m.group(1)} {int(m.group(2))}", "bill_id": b.get("bill_id"), "title": title, "status": b.get("status"),
                        "passed": b.get("status") == 4, "last_action": b.get("last_action"), "last_action_date": b.get("last_action_date"), "matched": why})
    return n, out, passed


def read_bill(abbr: str, rec: dict, key, m: dict, s: dict, why: str, link_only: bool = False) -> None:
    """One passed bill: its LegiScan record and the state's own final text, into rec["texts"]."""
    from bills.keys import redact
    from bills.law_ledger import _read, robots_verdict
    from bills.legiscan import ls_get
    raw = RAW / abbr
    ref = _bill_ref(m["number"], s["year_start"])
    bd, brow = ls_get("getBill", {"id": m["bill_id"]}, key)
    rec["reads"].append(brow)
    t = {"number": m["number"], "session": s.get("session_name") or s.get("name"), "title": m["title"], "screened_by": why, "bill_record": brow["verdict"]}
    if bd is None:
        rec["texts"][ref] = t | {"reason": brow.get("reason")}
        return
    b = bd["bill"]
    t |= {"status_date": b.get("status_date"), "legiscan_url": b.get("url"), "state_url": b.get("state_link"),
          "history_last": [{"date": h.get("date"), "action": h.get("action")} for h in (b.get("history") or [])[-4:]],
          "texts_listed": [{"type": x.get("type"), "date": x.get("date"), "mime": x.get("mime"), "state_link": x.get("state_link")} for x in b.get("texts") or []]}
    pick = pick_text(b.get("texts") or [])
    if pick is None:
        rec["texts"][ref] = t | {"verdict": "no text linked on the state's site"}
        return
    if link_only:  # the official link only; the state's site is not touched
        rec["texts"][ref] = t | {"text_type": pick.get("type"), "text_date": pick.get("date"), "mime": pick.get("mime"), "url": pick["state_link"],
                                 "verdict": "not read: screen only (the state's site refuses this reader); for saving by hand"}
        return
    url = pick["state_link"]
    if url.startswith("http://"):  # the guard reads https only; the same address on https (no other copy)
        url = "https://" + url[len("http://"):]
    host = urlparse(url).hostname or ""
    if host in SAME_SITE_HOSTS:  # the site moves its older texts to a host of the same legislature: registered as well
        from pipeline import source_access
        from bills.law_ledger import BASIS
        source_access.register_gated(SAME_SITE_HOSTS[host], BASIS)
    if host and host not in rec["robots"]:
        rec["robots"][host] = robots_verdict(host)
    r = _read(url)
    body = r.pop("_body", None)
    t |= {"text_type": pick.get("type"), "text_date": pick.get("date"), "url": url, "accessed_utc": r["accessed_utc"], "verdict": r["verdict"]}
    if body is None:
        rec["texts"][ref] = t | {"reason": redact(r.get("reason") or "")}
        return
    stem = f"{abbr.upper()}_{ref.replace('-', '_')}"
    try:
        lines, fmt = text_lines(body, raw / f"{stem}.pdf")
    except Exception as e:  # not a readable PDF: recorded
        rec["texts"][ref] = t | {"verdict": "not a readable text", "reason": f"{type(e).__name__}: {str(e)[:200]}"}
        return
    if not lines.strip():  # an image-only signed copy: the next final text the record lists (same site), if any
        others = [x for x in (b.get("texts") or []) if x.get("state_link") and x is not pick and (x.get("type") or "") in FINAL_TYPES + ("Engrossed",)]
        for alt in sorted(others, key=lambda x: (FINAL_TYPES + ("Engrossed",)).index(x["type"])):
            ar = _read(alt["state_link"].replace("http://", "https://", 1))
            ab = ar.pop("_body", None)
            if ab is None:
                continue
            alines, afmt = text_lines(ab, raw / f"{stem}.pdf")
            if alines.strip():
                t |= {"image_only": {"type": pick.get("type"), "url": url}, "text_type": alt.get("type"), "text_date": alt.get("date"), "url": alt["state_link"],
                      "accessed_utc": ar["accessed_utc"], "verdict": ar["verdict"]}
                lines, fmt, r, body = alines, afmt, ar, ab
                break
        else:
            rec["texts"][ref] = t | {"verdict": "no text layer (an image-only file)"}
            return
    if fmt == "html":
        (raw / f"{stem}.html").write_bytes(body)
    tp = raw / f"{stem}.txt"
    tp.write_text(lines)
    rec["texts"][ref] = t | {"format": fmt, "retrieved": r["accessed_utc"][:10], "body_sha256": r["sha256"], "bytes": r["bytes"],
                             "raw_text": str(tp.relative_to(ROOT)), "text_sha256": sha256_text(lines), "lines": lines.count("\n"),
                             "pages": len({r.split()[0] for r in lines.splitlines()})}


def rebuild_stored(abbr: str) -> list[str]:
    """Re-make the numbered lines of texts already fetched whose stored body was gzip-compressed (kept as .html and
    read as HTML before text_lines opened it). Reads only the stored bytes: no network."""
    rec, done = manifest(abbr), []
    for ref, t in rec["texts"].items():
        rt = t.get("raw_text")
        if t.get("format") != "html" or not rt:
            continue
        stored = ROOT / rt.replace(".txt", ".html")
        if not stored.exists() or stored.read_bytes()[:2] != b"\x1f\x8b":
            continue
        body = stored.read_bytes()
        if hashlib.sha256(body).hexdigest() != t.get("body_sha256"):
            raise SystemExit(f"{abbr} {ref}: the stored body does not match its recorded hash; not rebuilt")
        lines, fmt = text_lines(body, stored.with_suffix(".pdf"))
        tp = ROOT / rt
        tp.write_text(lines)
        t |= {"format": fmt, "text_sha256": sha256_text(lines), "lines": lines.count("\n"), "pages": lines.count("\n") and len({l.split(" ")[0] for l in lines.splitlines() if l.startswith("p")}),
              "stored_compressed": "the body was served gzip-compressed; opened from the stored bytes"}
        stored.unlink()
        done.append(ref)
        print(ref, fmt, t["lines"], flush=True)
    save(abbr, rec)
    return done


def ingest_saved(abbr: str, saved_on: str | None = None) -> list[str]:
    """Take in the official texts Paul saved by hand for a refused state: each file's SHA-256 on the bytes as saved,
    numbered lines made as for a fetched text, and the guard's earlier refusal kept beside it. No network."""
    folder = SAVED_BY_HAND / abbr.upper()
    src = STATE_MANIFESTS / f"{abbr}.json"
    rec = json.loads((src if src.exists() else SCREEN_DIR / f"{abbr}.json").read_text())
    (RAW / abbr).mkdir(parents=True, exist_ok=True)
    done = []
    for f in sorted(folder.glob(f"{abbr.upper()}_*")):
        ref = f.stem[len(abbr) + 1:]
        t = rec["texts"].get(ref)
        if t is None:
            print(f.name, "not a bill on the list; not taken in", flush=True)
            continue
        body = f.read_bytes()
        sha = hashlib.sha256(body).hexdigest()
        if t.get("saved_file") == f.name and t.get("body_sha256") == sha:
            continue
        day = saved_on or dt.datetime.fromtimestamp(f.stat().st_mtime, dt.timezone.utc).date().isoformat()
        stem = f"{abbr.upper()}_{ref.replace('-', '_')}"
        lines, fmt = text_lines(body, RAW / abbr / f"{stem}.pdf")
        if not lines.strip():
            print(f.name, "no text layer (an image-only file); not taken in", flush=True)
            continue
        tp = RAW / abbr / f"{stem}.txt"
        tp.write_text(lines)
        refusal = {k: t[k] for k in ("verdict", "reason", "accessed_utc") if k in t}
        t |= {"source": f"official text, saved by hand by Paul on {day}", "saved_file": f.name, "format": fmt, "retrieved": day,
              "body_sha256": sha, "bytes": len(body), "raw_text": str(tp.relative_to(ROOT)), "text_sha256": sha256_text(lines),
              "lines": lines.count("\n"), "pages": len({x.split()[0] for x in lines.splitlines()}), "verdict": "read (saved by hand)",
              "guard_refusal": t.get("guard_refusal") or refusal}
        t.pop("reason", None)
        done.append(ref)
        print(ref, "read (saved by hand)", tp.relative_to(ROOT), flush=True)
    if done:
        rec.setdefault("extra_reads", []).append({"utc": _now(), "bills": done, "why": "official texts saved by hand by Paul (the state's site refuses this reader)"})
        src.write_text(json.dumps(clean(rec), indent=1) + "\n")
    return done


def fetch_extra(abbr: str, numbers: list[str], why: str) -> None:
    """Read passed bills the hand reading named from the kept passed titles ("2025-HB2" form), the same way."""
    from bills.keys import get_key
    key = get_key("legiscan")
    if key is None:
        raise SystemExit("legiscan: no key in the Keychain (glassbox-legiscan); nothing read")
    rec = manifest(abbr)
    for ref in numbers:
        hit = [(s, p) for s in rec["sessions"] for p in s.get("passed", []) if _bill_ref(p["number"], s["year_start"]) == ref]
        if not hit:
            raise SystemExit(f"{abbr}: {ref} is not a passed bill in the kept master lists")
        s, p = hit[0]
        read_bill(abbr, rec, key, p, s, why)
        print(ref, rec["texts"][ref].get("verdict"), rec["texts"][ref].get("raw_text"), flush=True)
    rec.setdefault("extra_reads", []).append({"utc": _now(), "bills": numbers, "why": why})
    save(abbr, rec)


def fetch(abbr: str, years: tuple[int, int] = WINDOW, link_only: bool = False) -> dict:
    from bills.keys import get_key
    from bills.legiscan import ls_get
    from bills.watch import load_rule
    key = get_key("legiscan")
    if key is None:
        raise SystemExit("legiscan: no key in the Keychain (glassbox-legiscan); nothing read")
    rule = load_rule()
    (RAW / abbr).mkdir(parents=True, exist_ok=True)
    SCREEN_DIR.mkdir(parents=True, exist_ok=True)
    STATE_MANIFESTS.mkdir(parents=True, exist_ok=True)
    rec: dict = {"state": abbr.upper(), "window": list(years), "fetched_utc": _now(), "rule_sha256": rule["_sha256"], "reads": [], "sessions": [],
                 "robots": {}, "texts": {}}
    d, row = ls_get("getSessionList", {"state": abbr.upper()}, key)
    rec["reads"].append(row)
    if d is None:
        raise SystemExit(f"{abbr}: LegiScan session list not read: {row.get('reason')}")
    sessions = [s for s in d.get("sessions", []) if s["year_end"] >= years[0] and s["year_start"] <= years[1]]
    for s in sorted(sessions, key=lambda s: (s["year_start"], s["session_id"])):
        md, mrow = ls_get("getMasterList", {"id": s["session_id"]}, key)
        rec["reads"].append(mrow)
        srec = {"session_id": s["session_id"], "name": s.get("session_name"), "year_start": s["year_start"], "year_end": s["year_end"],
                "special": bool(s.get("special")), "verdict": mrow["verdict"]}
        if md is None:
            srec["reason"] = mrow.get("reason")
            rec["sessions"].append(srec)
            continue
        n, matches, passed = screen_masterlist(md, abbr, rule)
        srec |= {"bills": n, "title_screen_matches": len(matches), "passed_matches": sum(m["passed"] for m in matches), "matches": matches,
                 "passed_bills": len(passed), "passed": passed}
        rec["sessions"].append(srec)
        print(abbr, s.get("session_name"), n, "bills,", len(matches), "matches,", srec["passed_matches"], "passed", flush=True)
        for m in matches:
            if m["passed"]:
                read_bill(abbr, rec, key, m, s, "title screen", link_only)
        save(abbr, rec, link_only)  # kept after each session
    rec["finished_utc"] = _now()
    save(abbr, rec, link_only)
    return rec


WITHHELD = "[word withheld under the repository rules]"


def clean(x):
    """Every text field with the words the repository rules keep out of committed files (tools/rules/config.yaml
    strategy_patterns, e.g. a bill title naming a program's promotion) replaced by WITHHELD; nothing else changes."""
    import yaml
    pats = [re.compile(p, re.I) for p in yaml.safe_load((ROOT / "tools" / "rules" / "config.yaml").read_text())["strategy_patterns"]]

    def go(v):
        if isinstance(v, str):
            for p in pats:
                v = p.sub(WITHHELD, v)
            return v
        if isinstance(v, list):
            return [go(i) for i in v]
        if isinstance(v, dict):
            return {k: go(i) for k, i in v.items()}
        return v
    return go(x)


def save(abbr: str, rec: dict, screen_only: bool = False) -> None:
    ((SCREEN_DIR if screen_only else STATE_MANIFESTS) / f"{abbr}.json").write_text(json.dumps(clean(rec), indent=1) + "\n")


def manifest(abbr: str) -> dict:
    return json.loads((STATE_MANIFESTS / f"{abbr}.json").read_text())


def main() -> int:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    sc = sub.add_parser("screen")
    sc.add_argument("state")
    f = sub.add_parser("fetch")
    f.add_argument("state")
    f.add_argument("--years", default=f"{WINDOW[0]}-{WINDOW[1]}")
    x = sub.add_parser("fetch-extra")
    x.add_argument("state")
    x.add_argument("bills", nargs="+")
    x.add_argument("--why", required=True)
    ig = sub.add_parser("ingest-saved")
    ig.add_argument("state")
    ig.add_argument("--saved-on")
    rs = sub.add_parser("rebuild-stored")
    rs.add_argument("state")
    rf = sub.add_parser("refetch-final")
    rf.add_argument("state")
    fu = sub.add_parser("fetch-url")
    fu.add_argument("state")
    fu.add_argument("ref")
    fu.add_argument("url")
    fu.add_argument("--why", required=True)
    t = sub.add_parser("texts")
    t.add_argument("state")
    t.add_argument("--all", action="store_true")
    a = ap.parse_args()
    abbr = a.state.lower()
    if a.cmd == "ingest-saved":
        if abbr not in SCREEN_ONLY + ("ak", "az", "de", "hi"):
            raise SystemExit(f"{abbr}: texts saved by hand are taken in only for the refused states")
        ingest_saved(abbr, a.saved_on)
        return 0
    if a.cmd == "screen":
        if abbr not in SCREEN_ONLY:
            raise SystemExit(f"{abbr}: screen is for the refused states only ({', '.join(SCREEN_ONLY)})")
        fetch(abbr, WINDOW, link_only=True)
        return 0
    if abbr not in STATES:
        raise SystemExit(f"{abbr}: not a state this module serves ({', '.join(STATES)})")
    if a.cmd == "fetch":
        y0, y1 = (int(x) for x in a.years.split("-"))
        fetch(abbr, (y0, y1))
        return 0
    if a.cmd == "rebuild-stored":
        rebuild_stored(abbr)
        return 0
    if a.cmd == "refetch-final":
        refetch_final(abbr)
        return 0
    if a.cmd == "fetch-url":
        fetch_url(abbr, a.ref, a.url, a.why)
        return 0
    if a.cmd == "fetch-extra":
        fetch_extra(abbr, a.bills, a.why)
        return 0
    m = manifest(abbr)
    for ref, x in sorted(m["texts"].items()):
        print(ref, "|", x["number"], "|", x["title"][:110], "|", x.get("verdict"), "|", x.get("raw_text"), "|", x.get("lines"))
    if "--all" in sys.argv:
        for s in m["sessions"]:
            for p in s.get("passed", []):
                print("passed", _bill_ref(p["number"], s["year_start"]), "|", p["title"][:150], "|", "screened" if p["matched"] else "")
    return 0


if __name__ == "__main__":
    sys.exit(main())
