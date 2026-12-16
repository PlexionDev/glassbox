"""First reading of newly introduced housing bills in the working states (f7/record).

What:   The working states are Pennsylvania, New Hampshire, Kansas, Indiana and Oklahoma (the states with statewide and
        district results). Each newly introduced housing bill the bill watch lists (bills/watch.py: the written keyword
        and subject rule, no AI reads a bill) with no final action and no Glassbox definition gets a first reading:
          - its record fields as published (number, title, sponsor, chamber, status, last action, official link), the
            date it was introduced (the first action in the record) and the date the reading was posted (the day the
            watch first listed it; the daily run maps a new bill's printed text the same day);
          - the bill reader's found-clauses view: the written rules' mapping of its printed text to levers
            (app/scripts/map-watched-bills.ts, the same path as a pasted bill), and the clauses not modelled. Figures
            appear on screen for Pennsylvania only (Paul's rule); other states list the clauses and levers only;
          - the districts it reaches: a bill that names no county or city reaches every House and Senate district of
            its state; a bill whose title or quoted clauses name counties (or Pennsylvania's cities of the first and
            second class) reaches the districts that hold them, from the committed county table
            bills/watch/county_districts.json (Census TIGER/Line districts and 2020 block populations).
        Outputs: app/public/bundles/first_reading.json (the page /new-bills/ and its subscription list) and
        app/public/feeds/first-reading.xml (an Atom feed file with one entry per bill, tagged by state and by every
        district it reaches). Nothing is sent to anyone: no email, text or message of any kind; the subscription list
        lives in the reader's own browser.
          run        (network) for a working state whose current session has ended (bills/watch/housing_rule.yaml),
                     reads its next session (bills/watch/next_sessions.yaml) through the same channel and guard as the
                     watch (pipeline/source_access.py, pipeline/http.py) into bills/watch/next/<abbr>.json, reads each new
                     bill's printed text, maps it (node app/scripts/map-watched-bills.ts --next), then builds
          build      (no network) the bundle and the feed from the committed watch files
          check      (no network) fail if the bundle or the feed differs from a rebuild
          districts  (no network; needs data/processed) rebuild bills/watch/county_districts.json
Why:    A senator asked for analysis that arrives before the first committee meeting, and to be told when a bill touches
        their district. Paul's rule: alerts to people are his decision, so this builds a list and a feed file only.
Usage:  uv run --frozen python -m bills.first_reading build   (the daily run calls run after the watch)
"""

from __future__ import annotations

import argparse
import copy
import datetime as dt
import json
import re
import subprocess
import sys
from pathlib import Path
from xml.sax.saxutils import escape

import yaml

from bills import watch

ROOT = watch.ROOT
WORKING = ["pa", "nh", "ks", "in", "ok"]
FIPS = {"pa": "42", "nh": "33", "ks": "20", "in": "18", "ok": "40"}
NEXT = watch.WATCH / "next"
NEXT_RULE = watch.WATCH / "next_sessions.yaml"
COUNTIES = watch.WATCH / "county_districts.json"
BUNDLE = ROOT / "app" / "public" / "bundles" / "first_reading.json"
FEED = ROOT / "app" / "public" / "feeds" / "first-reading.xml"
FIGURES = {"pa"}  # Paul's rule: figures for Pennsylvania only
# Pennsylvania's classes of city that bills name by class (53 P.S.; the census place each class holds today)
PA_CLASSES = {"first class": ("Philadelphia", "4260000"), "second class": ("Pittsburgh", "4261000")}


def _today() -> str:
    return dt.date.today().isoformat()


# --------------------------------------------------------------------------- districts


def build_county_table() -> dict:
    """County (and Pennsylvania class city) -> House and Senate districts, from the shared district crosswalk."""
    import polars as pl
    cw = pl.read_parquet(ROOT / "data" / "processed" / "districts" / "sld_crosswalk.parquet")
    names = pl.read_parquet(ROOT / "data" / "processed" / "county_shapes.parquet")
    out = {"what": "County (and Pennsylvania class city) to House and Senate districts, for the first reading's reach "
                   "(bills/first_reading.py districts). A district is listed when any of its 2020 population lives in the "
                   "county or city.",
           "source": "U.S. Census Bureau TIGER/Line state legislative districts and 2020 blocks, via "
                     "data/processed/districts/sld_crosswalk.parquet (districts/build.py); county names from "
                     "data/processed/county_shapes.parquet",
           "states": {}}
    chamber = {"sldl": "house", "sldu": "senate"}
    for abbr in WORKING:
        f = FIPS[abbr]
        rows = cw.filter((pl.col("state_fips") == f) & ~pl.col("is_unassigned") & (pl.col("pop") > 0))
        alld = {c: sorted(rows.filter(pl.col("chamber") == k)["district"].unique().to_list()) for k, c in chamber.items()}
        st = {"all": alld, "counties": {}, "places": {}}
        nm = {r["geoid"]: r["name"] for r in names.filter(pl.col("state_fips") == f).iter_rows(named=True)}
        cty = rows.filter(pl.col("target_type") == "county")
        for geoid, name in sorted(nm.items(), key=lambda x: x[1]):
            sub = cty.filter(pl.col("target_geoid") == geoid)
            st["counties"][name] = {c: sorted(sub.filter(pl.col("chamber") == k)["district"].unique().to_list()) for k, c in chamber.items()}
        if abbr == "pa":
            for cls, (place, geoid) in PA_CLASSES.items():
                sub = rows.filter((pl.col("target_type") == "place") & (pl.col("target_geoid") == geoid))
                st["places"][cls] = {"name": place, **{c: sorted(sub.filter(pl.col("chamber") == k)["district"].unique().to_list()) for k, c in chamber.items()}}
        out["states"][abbr.upper()] = st
    return out


def reach(abbr: str, texts: list[str], table: dict) -> dict:
    """The districts a bill reaches, read from the places its title and quoted clauses name. No place named: the whole
    state. The reading is by name only; where reach turns on how a term is read, that is a question for counsel."""
    st = table["states"][abbr.upper()]
    blob = " ".join(t for t in texts if t)
    named: list[str] = []
    house: set[str] = set()
    senate: set[str] = set()
    for name, d in st["counties"].items():
        if re.search(rf"\b{re.escape(name)} County\b", blob, re.I) or re.search(rf"\bCounty of {re.escape(name)}\b", blob, re.I):
            named.append(f"{name} County")
            house |= set(d["house"])
            senate |= set(d["senate"])
    for cls, d in st.get("places", {}).items():
        if re.search(rf"\bcit(y|ies) of the {cls}\b", blob, re.I):
            named.append(f"{d['name']} (city of the {cls})")
            house |= set(d["house"])
            senate |= set(d["senate"])
    if not named:
        return {"statewide": True, "named": [], "house": st["all"]["house"], "senate": st["all"]["senate"]}
    return {"statewide": False, "named": named, "house": sorted(house), "senate": sorted(senate)}


# --------------------------------------------------------------------------- the reading


def _source_watch(abbr: str) -> tuple[dict | None, dict, str]:
    """The watch file a state's new bills come from: its next-session file once the current session has ended and the
    next one was read, else the bill watch's own file. Also the mapping for it and where it came from."""
    rule = watch.load_rule()
    cur = rule["sessions"].get(abbr) or {}
    nxt = NEXT / f"{abbr}.json"
    ended = bool(cur.get("ends")) and _today() > cur["ends"]
    if ended and nxt.exists():
        mp = NEXT / "mapped.json"
        w = json.loads(nxt.read_text())
        if not w.get("session"):  # a state not read: name the session that was asked for
            w["session"] = {"name": (yaml.safe_load(NEXT_RULE.read_text()) or {}).get(abbr, {}).get("name")}
        return w, (json.loads(mp.read_text())["bills"] if mp.exists() else {}), f"bills/watch/next/{abbr}.json"
    mp = watch.WATCH / "mapped.json"
    return watch.load_watch(abbr), (json.loads(mp.read_text())["bills"] if mp.exists() else {}), f"bills/watch/{abbr}.json"


def build() -> dict:
    rules = watch._copy_rules()
    table = json.loads(COUNTIES.read_text())
    states, bills = {}, []
    for abbr in WORKING:
        w, mapped, src = _source_watch(abbr)
        if w is None:
            continue
        st = {"name": watch.NAMES[abbr], "checked": w.get("check_date"), "verdict": w["verdict"],
              "session": (w.get("session") or {}).get("name"), "source": w.get("source") or "official", "file": src,
              "reason": w.get("reason_plain") or w.get("reason") if w["verdict"] != "read" else None, "figures": abbr in FIGURES,
              "house_total": len(table["states"][abbr.upper()]["all"]["house"]),
              "senate_total": len(table["states"][abbr.upper()]["all"]["senate"])}
        if w["verdict"] != "read" and w.get("reason") == NOT_YET:
            st["reason"] = f"the {st['session'] or 'new session'} is not published yet: LegiScan's list of {w.get('state_name') or abbr.upper()} sessions does not show it, and it is read as soon as it appears"
        elif w["verdict"] != "read" and "404" in str(w.get("reason") or ""):
            st["reason"] = f"the official record has no bill file for the {st['session'] or 'new session'} yet (the site answered that it was not found)"
        elif st["reason"]:
            st["reason"] = watch.screen(st["reason"], rules) or "refused under the project's access rules"
        states[abbr.upper()] = st
        for b in w.get("bills") or []:
            if not b.get("no_final_action") or b.get("encoded"):
                continue
            m = (mapped.get(abbr) or {}).get(b["id"])
            if m and m.get("text_sha256") != (b.get("text") or {}).get("sha256"):
                m = None
            mapping = None
            if m:
                mapping = {"printers_number": m["printers_number"], "clause_count": m["clause_count"], "not_modelled_total": m["not_modelled_total"],
                           "proposals": [p | {"quote": watch.screen(p["quote"], rules)} for p in m["proposals"]],
                           "not_modelled": [n | {"quote": watch.screen(n["quote"], rules)} for n in m["not_modelled"]]}
            quotes = [p.get("quote") for p in (mapping or {}).get("proposals", [])] + [n.get("quote") for n in (mapping or {}).get("not_modelled", [])]
            keep = ("number", "title", "plain_title", "sponsor", "chamber", "status", "last_action")
            row = {k: watch.screen(b.get(k), rules) for k in keep}
            t = b.get("text") or {}
            row |= {"id": f"{abbr}-{b['id']}", "state": abbr.upper(), "official_url": b["official_url"],
                    "last_action_date": b.get("last_action_date"), "introduced": b.get("introduced"),
                    "reading_posted": b.get("first_seen"), "text": "read" if t.get("verdict") == "read" else "refused" if t else "none",
                    "mapping": mapping, "figures": abbr in FIGURES,
                    "reach": reach(abbr, [b.get("title"), b.get("plain_title"), *quotes], table)}
            bills.append(row)
    bills.sort(key=lambda r: (r["reading_posted"] or "", r["state"], r["number"] or ""), reverse=True)
    return {"schema_version": 1,
            "about": "First reading of newly introduced housing bills in the working states (bills/first_reading.py). Record fields as "
                     "published, the written rules' mapping of each printed text, and the districts each bill reaches. Figures for "
                     "Pennsylvania only. Nothing is sent to anyone; the subscription list stays in the reader's browser.",
            "feed": "feeds/first-reading.xml", "states": states, "bills": bills}


def _when(iso: str | None) -> str:
    return f"{iso}T00:00:00Z" if iso and re.fullmatch(r"\d{4}-\d{2}-\d{2}", iso) else "1970-01-01T00:00:00Z"


def feed(b: dict) -> str:
    """An Atom feed file: one entry per bill, a category for its state and for each district it reaches
    (<state>-house-<district>, <state>-senate-<district>) or <state>-statewide. A file only: nothing is pushed."""
    updated = max([_when(x["reading_posted"]) for x in b["bills"]] + [_when(s.get("checked")) for s in b["states"].values()])
    out = ['<?xml version="1.0" encoding="utf-8"?>', '<feed xmlns="http://www.w3.org/2005/Atom">',
           "  <title>Glassbox: first reading of new housing bills</title>", "  <id>urn:glassbox:first-reading</id>",
           f"  <updated>{updated}</updated>",
           "  <subtitle>Newly introduced housing bills in Pennsylvania, New Hampshire, Kansas, Indiana and Oklahoma, with the districts each reaches. Subscribe in a feed reader; Glassbox sends nothing.</subtitle>"]
    for x in b["bills"]:
        st = x["state"]
        r = x["reach"]
        cats = [st, f"{st}-statewide"] if r["statewide"] else [st] + [f"{st}-house-{d}" for d in r["house"]] + [f"{st}-senate-{d}" for d in r["senate"]]
        title = x["plain_title"] or x["title"] or "title on the official page"
        where = "every House and Senate district" if r["statewide"] else f"{', '.join(r['named'])}: {len(r['house'])} House and {len(r['senate'])} Senate districts"
        clauses = f"{len(x['mapping']['proposals'])} clauses mapped to levers" if x["mapping"] else "no printed text read yet"
        summary = f"{watch.NAMES[st.lower()]}. Introduced {x['introduced'] or 'date not in the record'}. Reaches {where}. {clauses}."
        out += ["  <entry>", f"    <title>{escape(f'{x['number']}: {title}')}</title>",
                f"    <id>urn:glassbox:first-reading:{escape(x['id'])}</id>",
                f"    <link href=\"{escape(x['official_url'])}\" />", f"    <updated>{_when(x['reading_posted'])}</updated>",
                f"    <summary>{escape(summary)}</summary>"]
        out += [f"    <category term=\"{escape(c)}\" />" for c in cats]
        out.append("  </entry>")
    out.append("</feed>")
    return "\n".join(out) + "\n"


def write() -> None:
    b = build()
    watch.write_json(BUNDLE, b)
    FEED.parent.mkdir(parents=True, exist_ok=True)
    FEED.write_text(feed(b))
    print(f"wrote {BUNDLE.relative_to(ROOT)} ({len(b['bills'])} bills) and {FEED.relative_to(ROOT)}")


def check() -> list[str]:
    b = build()
    bad = []
    if not BUNDLE.exists() or json.loads(BUNDLE.read_text()) != json.loads(json.dumps(b, ensure_ascii=False)):
        bad.append(f"{BUNDLE.relative_to(ROOT)} differs from a rebuild (python -m bills.first_reading build)")
    if not FEED.exists() or FEED.read_text() != feed(b):
        bad.append(f"{FEED.relative_to(ROOT)} differs from a rebuild (python -m bills.first_reading build)")
    return bad


# --------------------------------------------------------------------------- the network step


NOT_YET = "not yet in LegiScan's session list"


def legiscan_session(abbr: str, cur: dict, transport=None) -> tuple[dict | None, dict]:
    """The session after `cur` from LegiScan's session list for the state (getSessionList, one query, through the guarded
    LegiScan access in bills/legiscan.py; key from the Keychain only, never printed). Returns the session block for
    next_sessions.yaml's place, or None when the list does not hold it yet. The official site's session parameter is
    "<first year>_<special>"; it is only built from LegiScan's list when the current session, built the same way, matches
    the value the bill watch already reads (housing_rule.yaml), so no format is assumed."""
    from bills import legiscan
    from bills.keys import get_key
    key = get_key("legiscan", env=False)
    if key is None:
        return None, {"verdict": "not read", "reason": "no LegiScan key in the Keychain"}
    d, row = legiscan.ls_get("getSessionList", {"state": abbr.upper()}, key, transport=transport)
    if d is None:
        return None, row
    sessions = [x for x in d.get("sessions") or [] if not x.get("special")]
    start = int(str(cur["record_session"])[:4])
    now = next((x for x in sessions if int(x.get("year_start", 0)) == start), None)
    if now is None or f"{now['year_start']}_{now.get('special', 0)}" != cur["record_session"]:
        return None, row | {"verdict": "not matched", "reason": "LegiScan's current session does not match the session the bill watch reads"}
    nxt = next((x for x in sessions if int(x.get("year_start", 0)) > start), None)
    if nxt is None:
        return None, row | {"note": NOT_YET}
    return {"name": f"{nxt['year_start']}-{nxt['year_end']} Regular Session", "record_session": f"{nxt['year_start']}_{nxt.get('special', 0)}",
            "legiscan_session_id": nxt.get("session_id"), "legiscan_session_name": nxt.get("session_name"),
            "ends": f"{nxt['year_end']}-11-30"}, row


def run(log: list | None = None) -> None:
    """For each working state whose current session has ended: read the next session through the watch's own channel
    and guard (one try, no retry loop), read new bills' printed texts, map them, then build. A refusal is recorded."""
    rule = watch.load_rule()
    nxt_rules = yaml.safe_load(NEXT_RULE.read_text()) or {}
    today = _today()
    for abbr in WORKING:
        cur = rule["sessions"].get(abbr) or {}
        if abbr not in nxt_rules or not cur.get("ends") or today <= cur["ends"]:
            continue
        r2 = copy.deepcopy(rule)
        r2["sessions"][abbr] = dict(nxt_rules[abbr])
        previous = json.loads((NEXT / f"{abbr}.json").read_text()) if (NEXT / f"{abbr}.json").exists() else None
        checked = watch.now_utc()
        try:
            if nxt_rules[abbr].get("session_from") == "legiscan":  # the session ID is taken from LegiScan's list, never typed in
                found, ls_row = legiscan_session(abbr, cur)
                if found is None:
                    w = watch.hand_watch(abbr, checked, {"legiscan_session_list": ls_row}, ls_row.get("note") or ls_row.get("reason") or "not read", previous)
                    w["session"] = {"name": nxt_rules[abbr]["name"]}
                    _keep(abbr, w, log, nxt_rules)
                    continue
                r2["sessions"][abbr].update(found)
            records, access, refusal = watch.FETCH[abbr](r2)
            if records is None:
                w = watch.hand_watch(abbr, checked, access, refusal or "not read", previous)
            else:
                w = watch.build_watch(abbr, records, r2, {"checked_utc": checked, "access": access}, previous, {})
                w["source"] = "official"
                watch.fetch_texts(abbr, w)
        except Exception as e:  # one state failing never stops the run
            from bills.keys import redact
            w = watch.hand_watch(abbr, checked, {"error": redact(str(e)[:300])}, redact(f"{type(e).__name__}"), previous)
        if r2["sessions"][abbr].get("legiscan_session_id"):
            w["session_source"] = {k: r2["sessions"][abbr][k] for k in ("record_session", "legiscan_session_id", "legiscan_session_name")}
        _keep(abbr, w, log, nxt_rules)
    if any((NEXT / f"{a}.json").exists() for a in WORKING):
        subprocess.run(["node", "app/scripts/map-watched-bills.ts", "--next"], cwd=ROOT, check=False)
    write()


def _keep(abbr: str, w: dict, log: list | None, nxt_rules: dict) -> None:
    NEXT.mkdir(parents=True, exist_ok=True)
    watch.write_json(NEXT / f"{abbr}.json", w)
    print(f"{abbr} next session: {w['verdict']}: {w.get('reason') if w['verdict'] != 'read' else w.get('summary')}", flush=True)
    if log is not None:
        log.append({"state": abbr, "session": nxt_rules[abbr]["name"], "verdict": w["verdict"], "bills": len(w.get("bills") or [])})


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("cmd", choices=["run", "build", "check", "districts"])
    a = ap.parse_args(argv)
    if a.cmd == "run":
        run()
    elif a.cmd == "build":
        write()
    elif a.cmd == "districts":
        watch.write_json(COUNTIES, build_county_table())
        print(f"wrote {COUNTIES.relative_to(ROOT)}")
    else:
        bad = check()
        for x in bad:
            print(x, file=sys.stderr)
        return 1 if bad else 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
