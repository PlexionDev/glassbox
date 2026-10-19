"""Keeping the law corpus current (LAW-MOTOR-BUILD.md §3e, L9; D-199): scheduled re-pull, diff reports, history.

What:   run      one re-pull pass (pipeline/law/repull.json): every jurisdiction whose latest snapshot is older than
                 its interval is acquired again under a new snapshot date. Before any download, each source is
                 re-checked (mandatory): its robots files against the reviewed hashes recorded in sources.json, its
                 terms excerpt (access.Gate), and the AI-agent rule against every URL the last acquisition fetched.
                 A changed robots or terms file, or an AI-agent block, demotes the jurisdiction: a snapshot for the
                 new date with tier "limited" and the reason, nothing downloaded, until a person re-reviews the
                 source. The bandwidth limits, monthly budget and schedule window (pipeline/bandwidth.yaml) apply to
                 every request through pipeline.http; a pass that is deferred or paused stops cleanly and says so.
                 There is no daemon: `make law-repull` runs one pass and exits (see README "Keeping current" for a
                 cron or CI example; none is installed).
        diff     the diff report between two snapshots of a jurisdiction: statute sections added, removed or changed
                 (by text checksum), bills added or removed, versions added, status history added, clause and tier
                 changes -> data/law/<st>/diffs/<old>_<new>.json and .md.
        history  data/law/<st>/history.json: every dated snapshot kept under data/law/<st>/<date>/, with its checksum,
                 tier, record counts and whether it was a demotion. Old snapshots are never overwritten by a later date.
Why:    §3e: scheduled re-pull (configurable), diff report of changed sections and bills, snapshot history by date.
Usage:  uv run python -m pipeline.law.repull run [--label YYYY-MM-DD] [--only PA,NH] [--dry-run]
        uv run python -m pipeline.law.repull diff --state pa [--from DATE] [--to DATE]
        uv run python -m pipeline.law.repull history [--state pa]
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import re
import sys
from pathlib import Path
from urllib.parse import urljoin, urlparse

from pipeline import bandwidth
from pipeline.law import access, jurisdictions as J
from pipeline.law.pa import ROOT, SOURCES, coverage_tier, dumps, law_version, sha

HERE = Path(__file__).resolve().parent
CONFIG = HERE / "repull.json"
LAW = ROOT / "data" / "law"


def load_config() -> dict:
    return json.loads(CONFIG.read_text())


# --------------------------------------------------------------------------- history


def snapshot_dates(st: str) -> list[str]:
    d = LAW / st
    return sorted(p.name for p in d.iterdir() if p.is_dir() and (p / "snapshot.json").exists() and len(p.name) == 10) if d.exists() else []


def history(st: str) -> dict:
    """Index of a jurisdiction's dated snapshots (written to data/law/<st>/history.json)."""
    rows = []
    for date in snapshot_dates(st):
        body = (LAW / st / date / "snapshot.json").read_bytes()
        snap = json.loads(body)
        rows.append({"snapshot_date": date, "snapshot_sha256": hashlib.sha256(body).hexdigest(), "tier": snap["coverage"]["tier"],
                     "demoted": snap["coverage"].get("demoted"), "counts": {k: len(v) for k, v in snap["records"].items()}})
    latest = json.loads((LAW / st / "latest.json").read_text())["snapshot_date"] if (LAW / st / "latest.json").exists() else None
    out = {"jurisdiction": st.upper(), "latest": latest, "snapshots": rows}
    (LAW / st).mkdir(parents=True, exist_ok=True)
    (LAW / st / "history.json").write_text(dumps(out))
    return out


# --------------------------------------------------------------------------- diff


BILL_FIELDS = ("title", "number", "session", "sponsors", "tags", "enacted")


def _by_id(snap: dict, kind: str) -> dict:
    return {r["id"]: r for r in snap["records"].get(kind, [])}


def _records_diff(o: dict, n: dict) -> dict:
    """Records compared whole, by id (drafting rules, reach rows): provenance dates aside."""
    strip = lambda r: {k: v for k, v in r.items() if k != "provenance"}  # noqa: E731
    return {"added": sorted(n.keys() - o.keys()), "removed": sorted(o.keys() - n.keys()), "changed": sorted(k for k in o.keys() & n.keys() if strip(o[k]) != strip(n[k]))}


def diff(old: dict, new: dict) -> dict:
    """What changed between two snapshots of one jurisdiction. A demotion is labelled as such (its empty records
    are not reported as removals)."""
    if new["coverage"].get("demoted"):
        return {"jurisdiction": new["jurisdiction"]["abbr"], "from": old["snapshot_date"], "to": new["snapshot_date"], "tier": [old["coverage"]["tier"], new["coverage"]["tier"]],
                "demoted": new["coverage"]["demoted"], "sections": {"added": [], "removed": [], "changed": [], "heading_changed": []},
                "bills": {"added": [], "removed": [], "changed": []}, "clauses": {"added": 0, "removed": 0},
                "drafting_rules": {"added": [], "removed": [], "changed": []}, "reach": {"added": [], "removed": [], "changed": []}}
    so, sn = _by_id(old, "statute_section"), _by_id(new, "statute_section")
    bo, bn = _by_id(old, "bill"), _by_id(new, "bill")
    co, cn = set(_by_id(old, "clause")), set(_by_id(new, "clause"))
    common = so.keys() & sn.keys()
    bills = []
    for k in sorted(bo.keys() & bn.keys()):
        vo, vn = {v["version"]: v for v in bo[k]["versions"]}, {v["version"]: v for v in bn[k]["versions"]}
        ch = {"id": k, "number": bn[k]["number"], "versions_added": sorted(set(vn) - set(vo)), "versions_removed": sorted(set(vo) - set(vn)),
              "versions_changed": sorted(v for v in set(vo) & set(vn) if vo[v]["text_sha256"] != vn[v]["text_sha256"]),
              "status_added": [h for h in bn[k]["status_history"] if h not in bo[k]["status_history"]],
              "status_removed": [h for h in bo[k]["status_history"] if h not in bn[k]["status_history"]],
              "fields_changed": [f for f in BILL_FIELDS if bo[k].get(f) != bn[k].get(f)]}
        if any(ch[x] for x in ch if x not in ("id", "number")):
            bills.append(ch)
    return {"jurisdiction": new["jurisdiction"]["abbr"], "from": old["snapshot_date"], "to": new["snapshot_date"],
            "tier": [old["coverage"]["tier"], new["coverage"]["tier"]], "demoted": None,
            "sections": {"added": sorted(sn.keys() - so.keys()), "removed": sorted(so.keys() - sn.keys()),
                         "changed": sorted(k for k in common if so[k]["text_sha256"] != sn[k]["text_sha256"]),
                         "heading_changed": sorted(k for k in common if (so[k].get("heading"), so[k].get("effective")) != (sn[k].get("heading"), sn[k].get("effective")))},
            "bills": {"added": sorted(bn.keys() - bo.keys()), "removed": sorted(bo.keys() - bn.keys()), "changed": bills},
            "clauses": {"added": len(cn - co), "removed": len(co - cn)},
            "drafting_rules": _records_diff(_by_id(old, "drafting_rule"), _by_id(new, "drafting_rule")),
            "reach": _records_diff(_by_id(old, "reach"), _by_id(new, "reach"))}


def diff_markdown(d: dict) -> str:
    s, b = d["sections"], d["bills"]
    lines = [f"# Law snapshot diff: {d['jurisdiction']} {d['from']} to {d['to']}", "",
             f"Tier: {d['tier'][0]} to {d['tier'][1]}" + (f" (demoted: {d['demoted']['reason']})" if d.get("demoted") else ""), "",
             f"Statute sections: {len(s['added'])} added, {len(s['removed'])} removed, {len(s['changed'])} changed.",
             f"Bills: {len(b['added'])} added, {len(b['removed'])} removed, {len(b['changed'])} changed.",
             f"Clauses: {d['clauses']['added']} added, {d['clauses']['removed']} removed.", ""]
    if d.get("demoted"):
        lines += ["Demotion: nothing was downloaded; the previous snapshot stays in history until the source is re-reviewed.", ""]
    lines += [f"Drafting rules: {len(d['drafting_rules']['added'])} added, {len(d['drafting_rules']['removed'])} removed, {len(d['drafting_rules']['changed'])} changed. "
              f"Reach rows: {len(d['reach']['added'])} added, {len(d['reach']['removed'])} removed, {len(d['reach']['changed'])} changed.", ""]
    for title, ids in (("Sections added", s["added"]), ("Sections removed", s["removed"]), ("Sections changed", s["changed"]), ("Section headings or history notes changed", s["heading_changed"]),
                       ("Bills added", b["added"]), ("Bills removed", b["removed"])):
        if ids:
            lines += [f"## {title}", ""] + [f"- {x}" for x in ids] + [""]
    if b["changed"]:
        lines += ["## Bills changed", ""] + [f"- {x['number']}: versions added {', '.join(x['versions_added']) or 'none'}; removed {', '.join(x['versions_removed']) or 'none'}; "
                                            f"changed {', '.join(x['versions_changed']) or 'none'}; status entries +{len(x['status_added'])} -{len(x['status_removed'])}; "
                                            f"fields changed {', '.join(x['fields_changed']) or 'none'}" for x in b["changed"]] + [""]
    return "\n".join(lines)


def write_diff(st: str, old_date: str, new_date: str) -> dict:
    old = json.loads((LAW / st / old_date / "snapshot.json").read_text())
    new = json.loads((LAW / st / new_date / "snapshot.json").read_text())
    d = diff(old, new)
    out = LAW / st / "diffs"
    out.mkdir(parents=True, exist_ok=True)
    (out / f"{old_date}_{new_date}.json").write_text(dumps(d))
    (out / f"{old_date}_{new_date}.md").write_text(diff_markdown(d))
    return d


# --------------------------------------------------------------------------- re-check before a re-pull (mandatory)


def sources_of(j: dict, sources_doc: dict) -> list[dict]:
    ids = {"pa": ["palegis"], "nh": ["nh_gc"]}.get(j["adapter"], [j.get("source")])
    ref = next((s for s in json.loads(J.REFERENCE.read_text())["states"] if s["abbr"] == j["abbr"]), None)
    if ref and ref.get("docs") and ref["source"] not in ids:
        ids.append(ref["source"])
    return [s for s in sources_doc["sources"] if s["id"] in ids]


POLICY_LINKS = LAW / "_review" / "policy_links.json"
POLICY_WORDS = re.compile(r"terms|conditions|polic(?:y|ies)|privacy|disclaimer|copyright|legal|licen[cs]e|reuse|\buse of\b", re.I)


def policy_links(page: str, base: str) -> list[str]:
    """The policy links of a home page ('text -> absolute URL'), sorted: links whose text or address names terms,
    conditions, a policy, privacy, a disclaimer, copyright, legal notices, a licence or reuse."""
    out = set()
    for m in re.finditer(r"(?is)<a\b[^>]*href=[\"']([^\"'#]+)[\"'][^>]*>(.*?)</a>", page):
        href, text = m.group(1).strip(), access.visible_text(m.group(2))
        if POLICY_WORDS.search(text) or POLICY_WORDS.search(href):
            out.add(f"{text[:80]} -> {urljoin(base, href)}")
    return sorted(out)


def policy_check(src: dict, gate: access.Gate, record: bool, fetch=None) -> tuple[list[str], list[str]]:
    """The home page of each of the source's hosts, scanned for policy links and compared with the links recorded at
    the last pass (data/law/_review/policy_links.json; D-201): a link added or removed is a reason to demote (a new
    or moved policy page must be read before downloading). The first pass records the links. A home page the robots
    rules or the AI-agent rule refuse is not fetched and is noted. Returns (reasons, notes)."""
    known = json.loads(POLICY_LINKS.read_text()) if POLICY_LINKS.exists() else {}
    reasons, notes = [], []
    exceptions = {e["host"]: e["reason"] for e in src.get("policy_scan_exceptions") or []}
    for host in src["hosts"]:
        url = f"https://{host}/"
        try:
            try:
                page = gate.fetch(src["id"], url, retries=1, getter=fetch).decode("utf-8", "replace")
            except PermissionError as exc:
                # One redirect is followed, within the same https host only (many sites send / to /home).
                m = re.search(r"redirected to (\S+?); not followed", str(exc))
                nxt = urljoin(url, m.group(1)) if m else None
                if not nxt or urlparse(nxt).scheme != "https" or urlparse(nxt).netloc != host:
                    raise
                url = nxt
                page = gate.fetch(src["id"], url, retries=1, getter=fetch).decode("utf-8", "replace")
        except PermissionError as exc:  # fail closed (D-201): the policy links cannot be re-checked
            msg = str(exc)
            # A reviewed exception excuses only a robots refusal, never an AI signal or a redirect (D-201 review).
            if host in exceptions and "AI-agent rule" not in msg and "redirected" not in msg:
                notes.append(f"{host}: home page not scanned ({msg[:120]}); reviewed exception: {exceptions[host]}")
                continue
            if "AI-agent rule" in msg:
                reasons.append(f"{host}: the home page signals an AI or text-and-data-mining reservation ({msg[:160]})")
            elif "redirected" in msg:
                raise RecheckFailed(f"{host}: home page redirects off the host or more than once ({msg[:160]}); policy links not re-checked") from exc
            else:
                reasons.append(f"{host}: home page not scannable ({msg[:160]}); policy links cannot be re-checked: review the host and record an exception in sources.json (policy_scan_exceptions) if it is acceptable")
            continue
        links = policy_links(page, url)
        digest = hashlib.sha256("\n".join(links).encode("utf-8")).hexdigest()
        if host not in known:
            notes.append(f"{host}: {len(links)} policy link(s) recorded (first scan)")
            if record:
                known[host] = {"links": links, "sha256": digest, "recorded": dt.date.today().isoformat()}
        elif known[host]["sha256"] != digest:
            added = sorted(set(links) - set(known[host]["links"])); removed = sorted(set(known[host]["links"]) - set(links))
            reasons.append(f"policy links on {url} changed since {known[host]['recorded']} (added: {'; '.join(added) or 'none'}; removed: {'; '.join(removed) or 'none'}); read the new or moved policy pages before re-pulling")
    if record and known:
        POLICY_LINKS.parent.mkdir(parents=True, exist_ok=True)
        POLICY_LINKS.write_text(dumps(known))
    return reasons, notes


class RecheckFailed(RuntimeError):
    """The re-check could not be completed (robots or terms unreadable, network error): not a change, so nothing is
    demoted and the current snapshot stays; the pass records the failure and exits non-zero."""


def recheck(j: dict, sources_doc: dict, gate: access.Gate, urls: list[str], record: bool = False, fetch=None, notes: list[str] | None = None) -> list[str]:
    """Reasons to demote (empty = the source may be re-pulled), checked before any download:
      - a robots file that differs from the reviewed one, or a host with no reviewed hash (fail closed);
      - a terms excerpt that changed, or terms that cannot be read (access.TermsChanged, access.TermsUnreadable);
      - the policy links on each host's home page added or removed since the last pass (D-201);
      - the AI-agent rule blocking any URL the re-pull will fetch (the last acquisition's URLs and the planned ones).
    Raises RecheckFailed when robots cannot be read or the network fails, and lets bandwidth stops through (the pass
    is deferred)."""
    reasons = []
    srcs = sources_of(j, sources_doc)
    if not srcs:
        raise RecheckFailed(f"{j['abbr']}: no source in pipeline/law/sources.json to re-check")
    for src in srcs:
        try:
            gate.check(src)  # robots and terms, as at every acquisition
        except bandwidth.BandwidthStop:
            raise
        except access.TermsUnreadable as exc:
            reasons.append(f"terms unreadable: {exc}")
            continue
        except access.TermsChanged as exc:
            reasons.append(f"terms changed: {exc}")
            continue
        except Exception as exc:  # unreadable robots or terms, or the network: a failure, not a change
            raise RecheckFailed(f"{src['id']}: {type(exc).__name__}: {exc}") from exc
        reviewed = {r["host"]: r["sha256"] for r in src.get("robots_reviewed") or []}
        for host in src["hosts"]:
            got = access.sha256_text(gate.robots_text.get(host, ""))
            if host not in reviewed:
                reasons.append(f"robots.txt of {host} has no reviewed hash in pipeline/law/sources.json (fail closed)")
            elif got != reviewed[host]:
                reasons.append(f"robots.txt of {host} changed since review (SHA-256 {got[:12]} vs reviewed {reviewed[host][:12]})")
            us = [u for u in urls if urlparse(u).netloc == host]
            reasons += [f"{host}: AI-agent rule: {x}" for x in access.ai_agent_block(gate.robots_text.get(host, ""), us)] if us else []
        if not reasons:
            try:
                more, note = policy_check(src, gate, record, fetch)
            except bandwidth.BandwidthStop:
                raise
            except Exception as exc:  # the home page could not be read: a failure, not a change
                raise RecheckFailed(f"{src['id']}: home page policy scan: {type(exc).__name__}: {exc}") from exc
            reasons += more
            if notes is not None:
                notes += note
    return reasons


def planned_urls(j: dict) -> list[str]:
    """URLs the jurisdiction's config names (generic adapters; PA and NH name theirs in their curated files)."""
    out = [u for doc in j.get("statutes", []) for u in (doc.get("urls") or [doc["url"]])]
    if j["adapter"] == "pa":
        cur = json.loads((HERE / "pa_curated.json").read_text())
        out += [st["url"] for st in cur["statutes"]] + [a["url"] for a in cur.get("enacted_acts", {}).get("acts", [])]
    if j["adapter"] == "nh":
        cur = json.loads((HERE / "nh_curated.json").read_text())
        out += [st["url"] for st in cur["statutes"]] + [cur["bill_table"]["url"]]
    return out


def demoted_snapshot(j: dict, prev: dict, date: str, reasons: list[str]) -> dict:
    """The jurisdiction's snapshot for `date` after a demotion: no records carried over as current, every item
    limited with the reason, the previous snapshot kept in history. A repeated demotion keeps the original tier and
    the last snapshot before the first demotion."""
    why = "; ".join(reasons)
    items = {k: {"status": "limited", "note": f"demoted on {date}: {why}; re-review the source in pipeline/law/sources.json"}
             for k in ("zoning_enabling_statutes", "enacted_reforms", "introduced_bills", "drafting_rules", "reach_map")}
    before = prev["coverage"].get("demoted")
    return {"schema_version": 1, "kind": "glassbox.law_snapshot", "jurisdiction": prev["jurisdiction"], "snapshot_date": date, "law_package_version": law_version(),
            "sources": prev["sources"], "records": {k: [] for k in prev["records"]},
            "coverage": {"tier": coverage_tier(items), "items": items, "demoted": {"date": date, "from_tier": before["from_tier"] if before else prev["coverage"]["tier"],
                                                                                  "previous_snapshot": before["previous_snapshot"] if before else prev["snapshot_date"], "reason": why}}}


def write_snapshot(st: str, date: str, snap: dict, prov: dict | None = None) -> None:
    out = LAW / st / date
    if (out / "snapshot.json").exists():
        raise FileExistsError(f"{out}/snapshot.json exists: a dated snapshot is never overwritten")
    out.mkdir(parents=True, exist_ok=True)
    body = dumps(snap)
    with open(out / "snapshot.json", "x") as f:  # exclusive create: two runs cannot both write one date
        f.write(body)
    if prov is not None:
        (out / "provenance.json").write_text(dumps(prov))
    (LAW / st / "latest.json").write_text(dumps({"snapshot_date": date, "snapshot": f"{date}/snapshot.json", "snapshot_sha256": sha(body)}))


# --------------------------------------------------------------------------- one pass


def due(j: dict, cfg: dict, today: str) -> bool:
    st = j["abbr"].lower()
    latest = LAW / st / "latest.json"
    if not latest.exists():
        return True
    last = dt.date.fromisoformat(json.loads(latest.read_text())["snapshot_date"])
    days = cfg.get("interval_days_by_jurisdiction", {}).get(j["abbr"], cfg["interval_days"])
    return (dt.date.fromisoformat(today) - last).days >= days


def acquire(j: dict, sources_doc: dict, gate: access.Gate, date: str) -> dict:
    """The jurisdiction's own adapter, for the new date."""
    if j["adapter"] == "pa":
        from pipeline.law import pa
        pa.main_acquire(date)
    elif j["adapter"] == "nh":
        from pipeline.law import nh
        nh.cmd_acquire(date)  # status recorded by cmd_run
    else:
        J.acquire_one(j, sources_doc, gate, date)
    return json.loads((LAW / j["abbr"].lower() / date / "snapshot.json").read_text())


def cmd_run(date: str, only: set[str] | None, dry: bool) -> int:
    cfg = load_config()
    sources_doc = json.loads(SOURCES.read_text())
    bcfg = bandwidth.load_config()
    if not bandwidth.in_window(bcfg["schedule"], dt.datetime.now()) and not bandwidth.meter().override:
        print(f"law-repull: outside the acquisition window ({bcfg['schedule']}); nothing done. Run again inside it.")
        return 0
    report = {"date": date, "config": cfg, "jurisdictions": {}}
    gate = access.Gate()
    rc = 0
    demotions = 0
    for j in J.load_config()["jurisdictions"]:
        st = j["abbr"].lower()
        if (only and j["abbr"] not in only) or j["adapter"] == "limited" or not due(j, cfg, date):
            continue
        prev_date = json.loads((LAW / st / "latest.json").read_text())["snapshot_date"] if (LAW / st / "latest.json").exists() else None
        if prev_date == date or (LAW / st / date / "snapshot.json").exists():
            continue  # this date's snapshot exists: history is never overwritten
        prov = json.loads((LAW / st / prev_date / "provenance.json").read_text()) if prev_date else {"downloads": []}
        try:
            notes: list[str] = []
            reasons = recheck(j, sources_doc, gate, [d["url"] for d in prov["downloads"]] + planned_urls(j), record=not dry, notes=notes)
        except bandwidth.BandwidthStop as exc:
            report["jurisdictions"][j["abbr"]] = {"result": "deferred", "detail": str(exc)[:300]}
            print(f"{j['abbr']}: deferred ({exc})")
            break
        except RecheckFailed as exc:
            J.record_status(j["abbr"], date, False, f"re-check failed: {exc}")
            report["jurisdictions"][j["abbr"]] = {"result": "failed", "detail": str(exc)[:300]}
            print(f"{j['abbr']}: re-check FAILED (kept the current snapshot): {exc}")
            rc = 1
            continue
        if dry:
            report["jurisdictions"][j["abbr"]] = {"result": "due", "recheck": reasons or "pass", **({"notes": notes} if notes else {})}
            print(f"{j['abbr']}: due; re-check {'pass' if not reasons else 'DEMOTE: ' + '; '.join(reasons)}")
            continue
        if reasons:
            prev = json.loads((LAW / st / prev_date / "snapshot.json").read_text())
            write_snapshot(st, date, demoted_snapshot(j, prev, date, reasons),
                           {"snapshot_date": date, "user_agent": access.http.USER_AGENT, "demoted": True, "reasons": reasons, "downloads": []})
            J.record_status(j["abbr"], date, True, "demoted: " + "; ".join(reasons))
            result = {"result": "demoted", "reasons": reasons}
            demotions += 1
        else:
            try:
                acquire(j, sources_doc, gate, date)
                J.record_status(j["abbr"], date, True, "re-pull")
                result = {"result": "re-pulled"}
            except bandwidth.BandwidthStop as exc:
                report["jurisdictions"][j["abbr"]] = {"result": "deferred", "detail": str(exc)[:300]}
                print(f"{j['abbr']}: deferred ({exc})")
                break
            except Exception as exc:
                J.record_status(j["abbr"], date, False, f"re-pull failed: {type(exc).__name__}: {exc}")
                report["jurisdictions"][j["abbr"]] = {"result": "failed", "detail": f"{type(exc).__name__}: {exc}"[:300]}
                print(f"{j['abbr']}: FAILED {exc}")
                rc = 1
                continue
        if prev_date:
            d = write_diff(st, prev_date, date)
            result["diff"] = {"sections": {k: len(v) for k, v in d["sections"].items()}, "bills": {k: len(v) for k, v in d["bills"].items()}, "tier": d["tier"]}
        history(st)
        report["jurisdictions"][j["abbr"]] = result
        print(f"{j['abbr']}: {result['result']}" + (f"; diff {result['diff']}" if "diff" in result else ""))
    if any(v.get("result") == "re-pulled" for v in report["jurisdictions"].values()):
        J.cmd_ai_check(date)  # the AI-agent rule's record for the new acquisitions (law-health requires it)
    changed = {k for k, v in report["jurisdictions"].items() if v.get("result") in ("re-pulled", "demoted")}
    if changed:  # the committed text-hash manifests follow the new snapshots (commit them; make law-replicate checks)
        from pipeline.law import replicate
        replicate.cmd_manifest(changed)
    rep = LAW / "_review" / "repull"
    rep.mkdir(parents=True, exist_ok=True)
    (rep / f"{date}.json").write_text(dumps(report))
    if rc == 0 and demotions:
        print(f"law-repull: {demotions} jurisdiction(s) demoted; re-review their sources (exit 3)")
        return 3  # a scheduled run alerts on a demotion
    return rc


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("command", choices=["run", "diff", "history"])
    ap.add_argument("--label", "--date", dest="date", default=dt.date.today().isoformat(),
                    help="the snapshot's label, a date YYYY-MM-DD (--date is the former name)")
    ap.add_argument("--only")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--state")
    ap.add_argument("--from", dest="from_date")
    ap.add_argument("--to", dest="to_date")
    a = ap.parse_args(argv)
    if a.command == "run":
        return cmd_run(a.date, set(a.only.split(",")) if a.only else None, a.dry_run)
    states = [a.state.lower()] if a.state else sorted(p.parent.name for p in LAW.glob("*/latest.json"))
    if a.command == "history":
        for st in states:
            h = history(st)
            print(f"{st.upper()}: {len(h['snapshots'])} snapshot(s); latest {h['latest']}")
        return 0
    for st in states:
        dates = snapshot_dates(st)
        f, t = a.from_date or (dates[-2] if len(dates) > 1 else None), a.to_date or (dates[-1] if dates else None)
        if not f or not t or f == t:
            print(f"{st.upper()}: one snapshot only; no diff")
            continue
        d = write_diff(st, f, t)
        print(f"{st.upper()} {f} to {t}: sections +{len(d['sections']['added'])} -{len(d['sections']['removed'])} ~{len(d['sections']['changed'])}; bills +{len(d['bills']['added'])} -{len(d['bills']['removed'])} ~{len(d['bills']['changed'])}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
