"""Part C parcel coverage audit, Pennsylvania's 67 counties (D-290 plan, D-297 rulings, D-301 run).

What:   For each county, reads terms pages, licence pages, dataset landing pages, FGDC metadata and REST layer metadata
        (field lists), and, only where the terms read clear the dataset (open or disclaimer-only), runs count-only
        queries (returnCountOnly) for the plan's sanity check and field completeness. Every request goes through
        pipeline.http (project User-Agent, no email in any header, bandwidth limits, the release archive) and
        pipeline.source_access.check() (terms basis, robots, the AI-agent rule, Crawl-delay). Each host is registered
        with register_gated() on the audit's basis; per-dataset terms rows live in pipeline/access_extra.yaml
        `datasets:`, which the guard never reads.
Never:  no parcel record, geometry or owner field is requested (no query returns features: count queries only); no
        login, token, form or click-through; no contact with any county; commercial aggregators, Esri restricted
        services and Paul's separate parcel product are excluded before any request.
Inputs: validation/accuracy/partC_candidates.yaml (hand-reviewed per county: candidate datasets, the terms reading,
        the field map from metadata aliases and definitions, and the residential detached clause, from
        validation/eligible_lots_truth.json where D-042 reviewed one).
Output: validation/accuracy/partC_coverage_audit.json (plan §4) and validation/accuracy/partC_evidence.json (every
        fetch: URL, UTC time, bytes, SHA-256, the same bytes the release archive keeps under data/archive/).
        Fetched bodies are cached under data/partc_audit/ (git-ignored) so a rerun repeats no request.
Usage:  uv run --frozen python -m pipeline.partc_coverage_audit fetch   # terms and metadata pages
        uv run --frozen python -m pipeline.partc_coverage_audit counts  # count queries where the terms clear
        uv run --frozen python -m pipeline.partc_coverage_audit build   # write the audit JSON
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import sys
import urllib.error
import urllib.parse
from pathlib import Path

import yaml

from pipeline import bandwidth, source_access
from pipeline.http import fetch_bytes

ROOT = Path(__file__).resolve().parent.parent
CANDIDATES = ROOT / "validation/accuracy/partC_candidates.yaml"
EVIDENCE = ROOT / "validation/accuracy/partC_evidence.json"
OUT = ROOT / "validation/accuracy/partC_coverage_audit.json"
CACHE = ROOT / "data/partc_audit"
SOURCE = "partc_coverage_audit"
BASIS = "Part C audit: terms, metadata and count queries only (D-290 plan, D-297, D-301)"
K_DETACHED = 0.930  # D-042: parcels per ACS single-family detached home
K_SINGLE_UNIT = 0.98  # D-042: single-unit truth, parcels per ACS single-unit home (detached + attached)
SANITY_BAND = 0.25  # plan §3: within ±25% (decision 2, D-297)
P1_SINCE, P2_SINCE = "2023-10-25", "2021-10-25"  # plan §3 vintage: published within 3 and 5 years of the audit
# D-302 (Paul, 2026-10-26): "Allegheny, Centre, Crawford, Dauphin and Washington are not allowed for Part C". A county
# tier, whatever its candidates' tiers; none of the five was usable before the ruling.
NOT_ALLOWED_D302 = {"42003": "Allegheny", "42027": "Centre", "42039": "Crawford", "42043": "Dauphin", "42125": "Washington"}
NOT_ALLOWED = "not allowed (D-302)"
# D-304 (Paul, 2026-10-26): "Franklin is not allowed for Part C, consistent with the other counties sold under signed
# terms". The county sells its GIS data under a signed Terms and Conditions of Use; it was not usable before the ruling.
NOT_ALLOWED_D304 = {"42055": "Franklin"}
NOT_ALLOWED_304 = "not allowed (D-304)"
# D-342 (2026-11-07, on the D-340 terms hunt): Philadelphia's OpenDataPhilly layer is removed. The City of Philadelphia
# License incorporates the City's Terms of Use, which prohibit commercial use without the City's prior written
# permission, so it fails the contest rule. It was P1 under the D-301 audit; its candidate is now classed restricted and
# its counts are removed from partC_counts.json, so the tier before the ruling reads "not usable (terms restricted)".
NOT_ALLOWED_D342 = {"42101": "Philadelphia"}
NOT_ALLOWED_342 = "not allowed (D-342)"
TIERS = ("P1", "P2", "not usable", NOT_ALLOWED, NOT_ALLOWED_304, NOT_ALLOWED_342)


def _sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def _now() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")


def _evidence() -> dict:
    return json.loads(EVIDENCE.read_text()) if EVIDENCE.exists() else {"decision": "D-301", "fetches": {}}


def get(url: str, ev: dict) -> dict:
    """One request through the guard, cached by URL. Returns {status, sha256, bytes, at, body?, refused?, error?}."""
    key = _sha(url.encode())
    path = CACHE / key
    old = ev["fetches"].get(url) or {}
    if (path.exists() and "sha256" in old) or "refused" in old or old.get("status") in (400, 403, 404, 410):
        r = dict(ev["fetches"][url])
        if path.exists():
            r["body"] = path.read_bytes()
        return r
    host = urllib.parse.urlparse(url).hostname or ""
    source_access.register_gated([host], BASIS)
    r: dict = {"at": _now()}
    try:
        with bandwidth.source(SOURCE):
            b = fetch_bytes(url, timeout=90)
        r.update(status=200, sha256=_sha(b), bytes=len(b))
        CACHE.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b)
    except source_access.AccessRefused as e:  # the guard's refusal stands: recorded, never worked around
        r["refused"] = str(e)[:400]
        b = None
    except urllib.error.HTTPError as e:
        r.update(status=e.code)
        b = None
    except Exception as e:  # noqa: BLE001 (network failures are recorded as not reachable)
        r["error"] = f"{type(e).__name__}: {str(e)[:200]}"
        b = None
    ev["fetches"][url] = dict(r)
    EVIDENCE.parent.mkdir(parents=True, exist_ok=True)
    EVIDENCE.write_text(json.dumps(ev, indent=1, sort_keys=True) + "\n")
    if b is not None:
        r["body"] = b
    return r


def _text(b: bytes) -> str:
    import html
    import io
    import re
    if b[:5] == b"%PDF-":
        from pypdf import PdfReader
        try:
            return "\n".join(p.extract_text() or "" for p in PdfReader(io.BytesIO(b)).pages)
        except Exception as e:  # noqa: BLE001 (e.g. an encrypted PDF): recorded as unreadable text
            return f"[PDF text not extracted: {type(e).__name__}]"
    t = b.decode("utf-8", errors="replace")
    t = re.sub(r"(?s)<script.*?</script>|<style.*?</style>", "", t)
    t = html.unescape(re.sub(r"<[^>]+>", "\n", t))
    return re.sub(r"\n\s*\n+", "\n", t)


FGDC_KEYS = ("Publication_Date", "Calendar_Date", "Access_Constraints", "Use_Constraints", "Purpose", "Distribution_Liability")


def fgdc(b: bytes) -> dict:
    """Terms, dates and attribute labels from a PASDA FullMetadataDisplay page (contact blocks are not read)."""
    import re
    lines = [x.strip() for x in _text(b).split("\n") if x.strip()]
    out: dict = {"attributes": []}
    for i, x in enumerate(lines):
        k = x.rstrip(":")
        if x.endswith(":") and k in FGDC_KEYS and k not in out and i + 1 < len(lines):
            nxt = lines[i + 1]
            out[k] = "" if re.fullmatch(r"[A-Za-z_/]+:", nxt) else nxt  # an empty element is followed by the next key
        if x == "Attribute_Label:" and i + 1 < len(lines):
            out["attributes"].append(lines[i + 1])
        if x == "Attribute_Definition:" and i + 1 < len(lines) and out["attributes"]:
            out.setdefault("definitions", {})[out["attributes"][-1]] = lines[i + 1][:160]
    out["purpose_terms"] = bool(re.search(r"(?i)illustrat|demonstrat|internal use|not for|non-?commercial|prohibit|redistribut", out.get("Purpose", "")))
    return out


def pasda(dataset: int, ev: dict) -> dict:
    """PASDA DataSummary -> FGDC metadata page and REST service -> layer field lists."""
    import re
    ds = f"https://www.pasda.psu.edu/uci/DataSummary.aspx?dataset={dataset}"
    r = get(ds, ev)
    rec: dict = {"dataset_url": ds, "dataset_sha256": r.get("sha256"), "dataset_read_at": r.get("at")}
    if "body" not in r:
        rec["error"] = r.get("refused") or r.get("error") or f"HTTP {r.get('status')}"
        return rec
    t = r["body"].decode("utf-8", errors="replace")
    title = re.search(r"Data Summary.*?Return to Search\s*(.*?)\s*Metadata", re.sub(r"\s+", " ", _text(r["body"])))
    rec["title"] = title.group(1).strip() if title else ""
    m = re.search(r'FullMetadataDisplay\.aspx\?file=([^"&]+)', t)
    if m:
        mu = f"https://www.pasda.psu.edu/uci/FullMetadataDisplay.aspx?file={m.group(1)}"
        mr = get(mu, ev)
        rec.update(metadata_url=mu, metadata_sha256=mr.get("sha256"), metadata_read_at=mr.get("at"))
        if "body" in mr:
            rec["fgdc"] = fgdc(mr["body"])
    s = re.search(r'href="(https://mapservices\.pasda\.psu\.edu/server/rest/services/pasda/[^"?]+/MapServer)"', t)
    if s:
        rec["service_root"] = s.group(1)
        sr = get(s.group(1) + "?f=json", ev)
        if "body" in sr:
            try:
                rec["layers"] = [{"id": x["id"], "name": x["name"]} for x in json.loads(sr["body"]).get("layers", [])]
            except ValueError:
                rec["layers_error"] = "not JSON"
    return rec


def layer(url: str, ev: dict) -> dict:
    """REST layer metadata: fields (name, type, alias), counts and statistics support, edit date. No features."""
    r = get(url.rstrip("/") + "?f=json", ev)
    rec: dict = {"service_url": url, "layer_sha256": r.get("sha256"), "layer_read_at": r.get("at")}
    if "body" not in r:
        rec["error"] = r.get("refused") or r.get("error") or f"HTTP {r.get('status')}"
        return rec
    try:
        j = json.loads(r["body"])
    except ValueError:
        rec["error"] = "not JSON"
        return rec
    if "error" in j:
        rec["error"] = f"service error {j['error'].get('code')}: {j['error'].get('message')}"
        return rec
    rec["name"] = j.get("name")
    rec["fields"] = [[f["name"], f.get("type", "").replace("esriFieldType", ""), f.get("alias", "")] for f in j.get("fields") or []]
    rec["supports_statistics"] = (j.get("advancedQueryCapabilities") or {}).get("supportsStatistics", j.get("supportsStatistics"))
    rec["max_record_count"] = j.get("maxRecordCount")
    edit = (j.get("editingInfo") or {}).get("lastEditDate") or (j.get("editingInfo") or {}).get("dataLastEditDate")
    if edit:
        rec["last_edit"] = dt.datetime.fromtimestamp(edit / 1000, dt.timezone.utc).date().isoformat()
    rec["copyright_text"] = (j.get("copyrightText") or "")[:200]
    rec["description"] = (j.get("description") or "")[:600]
    return rec


def item(item_id: str, ev: dict) -> dict:
    """ArcGIS Online item metadata: licence (licenseInfo), access information, owner, dates. Public items only."""
    u = f"https://www.arcgis.com/sharing/rest/content/items/{item_id}?f=json"
    r = get(u, ev)
    rec: dict = {"item_url": f"https://www.arcgis.com/home/item.html?id={item_id}", "item_json_url": u,
                 "item_sha256": r.get("sha256"), "item_read_at": r.get("at")}
    if "body" not in r:
        rec["error"] = r.get("refused") or r.get("error") or f"HTTP {r.get('status')}"
        return rec
    j = json.loads(r["body"])
    if "error" in j:
        rec["error"] = f"item error {j['error'].get('code')}: {j['error'].get('message')}"
        return rec
    for k in ("title", "owner", "type", "url", "access", "snippet"):
        rec[k] = j.get(k)
    rec["licenseInfo"] = _text((j.get("licenseInfo") or "").encode()).strip()[:800]
    rec["accessInformation"] = (j.get("accessInformation") or "")[:300]
    rec["description"] = _text((j.get("description") or "").encode()).strip()[:800]
    rec["modified"] = dt.datetime.fromtimestamp(j["modified"] / 1000, dt.timezone.utc).date().isoformat() if j.get("modified") else None
    return rec


def search(q: str, ev: dict, num: int = 25) -> list[dict]:
    """ArcGIS Online catalogue search (metadata only): id, title, owner, type, url."""
    u = "https://www.arcgis.com/sharing/rest/search?" + urllib.parse.urlencode({"q": q, "num": num, "f": "json"})
    r = get(u, ev)
    if "body" not in r:
        return []
    return [{k: x.get(k) for k in ("id", "title", "owner", "type", "url", "access")} for x in json.loads(r["body"]).get("results", [])]


def count(url: str, where: str, ev: dict) -> int | None | str:
    """returnCountOnly: a number, never a record. None when the query fails."""
    q = urllib.parse.urlencode({"where": where, "returnCountOnly": "true", "f": "json"})
    r = get(url.rstrip("/") + "/query?" + q, ev)
    if "body" not in r:
        return None
    try:
        j = json.loads(r["body"])
    except ValueError:
        return None
    return j.get("count") if isinstance(j.get("count"), int) else None


NUMERIC = {"Double", "Single", "Integer", "SmallInteger", "numeric"}
TARGETS = ("lot_size", "land_value", "building_value", "use", "year_built")
COUNTS = ROOT / "validation/accuracy/partC_counts.json"


def present(target: str, f: dict, carto: bool = False) -> str:
    """SQL condition for a non-missing value: 0 and empty strings are missing; year built at or before 1800 is a sentinel."""
    name, typ = f["field"], f["type"]
    if f.get("where"):  # a reviewed condition for a field stored in parts (e.g. century plus two-digit year)
        return f["where"]
    if carto and "+" in name:  # a sum of two value columns (Philadelphia: taxable + exempt)
        return "(" + " + ".join(f"coalesce({x.strip()}, 0)" for x in name.split("+")) + ") > 0"
    if typ in NUMERIC:
        if target == "use":
            return f"{name} IS NOT NULL"
        return f"{name} > {1800 if target == 'year_built' else 0}"
    s = f"{name} IS NOT NULL AND {name} <> '' AND {name} <> '0'"
    if target == "year_built":
        s += f" AND {name} > '1800'" + (f" AND {name} ~ '^[0-9]{{4}}$'" if carto else "")
    return s


def _carto(sql: str, ev: dict) -> dict | None:
    r = get("https://phl.carto.com/api/v2/sql?" + urllib.parse.urlencode({"q": sql}), ev)
    if "body" not in r:
        return None
    rows = json.loads(r["body"]).get("rows") or []
    return rows[0] if rows else None


def run_counts(c: dict, ev: dict) -> dict:
    """Count-only queries for one candidate: total, use present (all parcels), residential (the D-042 clause) and each
    other target present among residential parcels. Plus one max() statistic for the vintage where the layer has a date."""
    out: dict = {"at": _now()}
    resid = (c.get("residential") or {}).get("where")
    fields = c.get("fields") or {}
    if c["service_url"] == "https://phl.carto.com/api/v2/sql":
        parts = ["count(*) AS total", f"count(*) FILTER (WHERE {present('use', fields['use'], True)}) AS use_present",
                 f"count(*) FILTER (WHERE {resid}) AS residential", "max(assessment_date) AS latest_assessment"]
        parts += [f"count(*) FILTER (WHERE ({resid}) AND {present(t, fields[t], True)}) AS {t}" for t in TARGETS if t != "use" and t in fields]
        row = _carto("SELECT " + ", ".join(parts) + " FROM opa_properties_public", ev)
        if row is None:
            out["error"] = "count query failed"
            return out
        out.update({k: row[k] for k in row})
        return out
    u = c["service_url"]
    out["total"] = count(u, "1=1", ev)
    if c.get("vintage_field"):  # one aggregate statistic: the latest edit date in the layer
        st = json.dumps([{"statisticType": "max", "onStatisticField": c["vintage_field"], "outStatisticFieldName": "latest"}])
        r = get(u.rstrip("/") + "/query?" + urllib.parse.urlencode({"where": "1=1", "outStatistics": st, "f": "json"}), ev)
        try:
            ms = json.loads(r["body"])["features"][0]["attributes"]["latest"]
            out["latest_assessment"] = dt.datetime.fromtimestamp(ms / 1000, dt.timezone.utc).date().isoformat()
        except (KeyError, IndexError, TypeError, ValueError):
            out["latest_assessment"] = None
    if "use" in fields:
        out["use_present"] = count(u, present("use", fields["use"]), ev)
    if resid:
        out["residential"] = count(u, resid, ev)
        for t in TARGETS:
            if t != "use" and t in fields:
                out[t] = count(u, f"({resid}) AND {present(t, fields[t])}", ev)
    return out


def _acs() -> dict:
    import polars as pl
    return {r["geoid"]: r for r in pl.read_parquet(ROOT / "data/processed/acs5_housing.parquet").iter_rows(named=True)}


def _evid(url: str | None, ev: dict) -> dict | None:
    if not url:
        return None
    r = ev["fetches"].get(url) or ev["fetches"].get(url.rstrip("/") + "?f=json")
    if not r:
        return None
    return {k: r[k] for k in ("at", "sha256", "bytes", "status", "refused", "error") if k in r}


def tier(c: dict, n: dict | None) -> tuple[str, str, dict]:
    """(tier, reason, shares) under plan §3."""
    if c.get("not_checked"):
        return "not usable", f"not checked: {c['not_checked']}", {}
    if c["terms_class"] not in ("open", "disclaimer-only"):
        return "not usable", f"terms {c['terms_class']}", {}
    f = c.get("fields") or {}
    if "use" not in f or "lot_size" not in f:
        return "not usable", "fields: no " + " and ".join(x for x in ("use", "lot_size") if x not in f), {}
    if not n and not c.get("residential"):
        return "not usable", "no residential clause for the count queries (D-042 defined none)", {}
    if not n or n.get("total") in (None, 0) or not n.get("residential"):
        return "not usable", "count queries did not answer", {}
    sh = {"use": round(n["use_present"] / n["total"], 4)}
    for t in TARGETS:
        if t != "use" and t in f and n.get(t) is not None:
            sh[t] = round(n[t] / n["residential"], 4)
    v = c.get("vintage_checked") or c.get("vintage") or ""
    ok = lambda t, x: sh.get(t, 0) >= x  # noqa: E731
    if ok("use", 0.95) and all(ok(t, 0.90) for t in ("lot_size", "land_value", "building_value", "year_built")) and v >= P1_SINCE[:7]:
        return "P1", "all five fields pass; vintage within 3 years", sh
    if ok("use", 0.95) and ok("lot_size", 0.90) and v >= P2_SINCE[:7]:
        miss = [t for t in ("land_value", "building_value", "year_built") if not ok(t, 0.90)]
        why = ("P1 fails on " + ", ".join(miss)) if miss else "P1 fails on vintage (older than 3 years)"
        if miss and v < P1_SINCE[:7]:
            why += " and vintage"
        if "fallback" in (f["lot_size"].get("kind") or ""):
            why += "; lot size from geometry area (flagged fallback, plan §2)"
        return "P2", why, sh
    fails = [t for t, x in (("use", 0.95), ("lot_size", 0.90)) if not ok(t, x)]
    return "not usable", ("below the P2 cut-off on " + ", ".join(fails)) if fails else "vintage older than 5 years", sh


def build() -> dict:
    cand = yaml.safe_load(CANDIDATES.read_text())
    ev = _evidence()
    counts = json.loads(COUNTS.read_text()) if COUNTS.exists() else {}
    acs = _acs()
    rows = []
    for co in cand["counties"]:
        g = co["geoid"]
        cs, best = [], None
        for i, c in enumerate(co["candidates"]):
            key = f"{g}:{i}"
            n = counts.get(key)
            if n and n.get("latest_assessment"):
                c["vintage_checked"] = str(n["latest_assessment"])[:7]
            t, why, sh = tier(c, n)
            fields = {}
            for tg in TARGETS:
                f = (c.get("fields") or {}).get(tg)
                fields[tg] = None if not f else {"field": f["field"], **({"units": f["kind"]} if f.get("kind") else {}),
                                                 "nonnull_share": sh.get(tg)}
            rec = {"source": c["source"], "dataset_url": c.get("dataset_url"), "metadata_url": c.get("metadata_url"),
                   "service_url": c.get("service_url"), "terms_class": c["terms_class"], "terms_quote": c.get("terms_quote") or "",
                   "terms_basis": c.get("terms_basis"), "terms_url": c.get("terms_url"),
                   "terms_evidence": _evid(c.get("terms_url"), ev), "metadata_evidence": _evid(c.get("metadata_url"), ev),
                   "service_evidence": _evid((c.get("service_url") or "").rstrip("/") + "?f=json", ev) if c.get("service_url") else None,
                   "guard_basis": BASIS, "vintage": c.get("vintage_checked") or c.get("vintage") or "",
                   "residential_clause": c.get("residential"), "fields": fields,
                   "extra_fields": c.get("extra_fields") or [], "personal_fields_present": c.get("personal_fields_present") or [],
                   "counts": ({k: v for k, v in n.items() if k not in ("latest_assessment",)} if n else None),
                   "tier": t, "reason": why, "notes": c.get("notes") or ""}
            if c.get("not_checked"):
                rec["not_checked"] = c["not_checked"]
            rec["sanity"] = sanity(c, n, acs.get(g)) if c.get("counts") else {"status": "not run", "reason": why if t == "not usable" else ""}
            cs.append(rec)
            rank = {"P1": 0, "P2": 1}.get(t, 2)
            if best is None or rank < best[0]:
                best = (rank, i)
        ch = cs[best[1]]
        tier_final = ch["tier"]
        if tier_final != "not usable" and ch["sanity"]["status"] == "flagged" and not ch["sanity"].get("explained"):
            tier_final, ch["reason"] = "not usable", ch["reason"] + "; sanity check flagged (kept out until explained, plan §3)"
        reason = ch["reason"]
        if g in NOT_ALLOWED_D302:
            if tier_final != "not usable" or co["county"] != NOT_ALLOWED_D302[g]:
                raise SystemExit(f"{co['county']}: D-302 not-allowed county was {tier_final}; the ruling assumed none was usable")
            tier_final, reason = NOT_ALLOWED, f"not allowed for Part C (D-302, Paul 2026-10-26); before the ruling: not usable ({reason})"
        if g in NOT_ALLOWED_D304:
            if tier_final != "not usable" or co["county"] != NOT_ALLOWED_D304[g]:
                raise SystemExit(f"{co['county']}: D-304 not-allowed county was {tier_final}; the ruling assumed it was not usable")
            tier_final, reason = NOT_ALLOWED_304, ("not allowed for Part C (D-304, Paul 2026-10-26: sold under signed terms, consistent "
                                                   f"with the other counties sold under signed terms); before the ruling: not usable ({reason})")
        if g in NOT_ALLOWED_D342:
            if tier_final != "not usable" or co["county"] != NOT_ALLOWED_D342[g]:
                raise SystemExit(f"{co['county']}: D-342 county was {tier_final}; its candidate should be classed restricted")
            tier_final, reason = NOT_ALLOWED_342, ("not allowed for Part C (D-342, 2026-11-07: the City of Philadelphia License incorporates "
                                                   "the City's Terms of Use, which prohibit commercial use without prior written permission); "
                                                   f"P1 under the D-301 audit; now: not usable ({reason})")
        rows.append({"geoid": g, "county": co["county"], "candidates": cs, "chosen": best[1], "tier": tier_final,
                     "reason": reason, "checked_at": cand["read_at"]})
    out = {"description": "Part C parcel coverage audit, Pennsylvania (plan docs/ACCURACY-PARTC-AUDIT-PLAN.md §4; D-290, D-297, D-301, D-302, D-304, D-342). Terms, metadata and count queries only: no parcel record, owner value or address appears here. Evidence SHA-256 values are of the bytes as fetched, the same bytes the release archive keeps.",
           "audited_at": cand["read_at"], "k_detached": K_DETACHED, "k_single_unit": K_SINGLE_UNIT, "sanity_band": SANITY_BAND,
           "counties": rows, "totals": {t: sum(r["tier"] == t for r in rows) for t in TIERS},
           "not_allowed_d302": {"ruling": "Allegheny, Centre, Crawford, Dauphin and Washington are not allowed for Part C (Paul, 2026-10-26, D-302)",
                                "counties": sorted(NOT_ALLOWED_D302.values())},
           "not_allowed_d304": {"ruling": "Franklin is not allowed for Part C, consistent with the other counties sold under signed terms (Paul, 2026-10-26, D-304)",
                                "counties": sorted(NOT_ALLOWED_D304.values())},
           "not_allowed_d342": {"ruling": "Philadelphia is not allowed for Part C: the City's Terms of Use prohibit commercial use without prior written permission (D-342, 2026-11-07)",
                                "counties": sorted(NOT_ALLOWED_D342.values())},
           "usable": sorted(r["county"] for r in rows if r["tier"] in ("P1", "P2"))}
    return out


def sanity(c: dict, n: dict | None, a: dict | None) -> dict:
    """Plan §3: residential detached parcels within ±25% of ACS detached homes x k (D-042); single-unit clauses use the
    D-042 single-unit ratio against detached + attached homes."""
    if not n or not n.get("residential") or not a:
        return {"status": "not run", "reason": "no residential count" if a else "no ACS row"}
    su = (c.get("residential") or {}).get("definition") == "single_unit_any"
    acs_n = a["units_1_detached"] + (a["units_1_attached"] if su else 0)
    k = K_SINGLE_UNIT if su else K_DETACHED
    ratio = n["residential"] / (acs_n * k)
    rec = {"residential_parcels": n["residential"], "acs_homes": int(acs_n), "acs_measure": "1-unit detached + attached" if su else "1-unit detached",
           "acs_vintage": a.get("vintage"), "k": k, "ratio": round(ratio, 4),
           "status": "pass" if abs(ratio - 1) <= SANITY_BAND else "flagged"}
    if rec["status"] == "flagged" and a["units_1_attached"] >= 0.5 * (a["units_1_detached"] + a["units_1_attached"]):
        rec["explained"] = "rowhouse-dominant county (attached >= 50% of single-unit homes): ACS over-reports detached homes (D-042)"
    return rec


DOC = ROOT / "docs/ACCURACY-PARTC-AUDIT.md"
LABEL = {"lot_size": "Lot", "land_value": "Land", "building_value": "Bldg", "use": "Use", "year_built": "Year"}


def _cell(f: dict | None) -> str:
    if not f:
        return "no"
    return f"{f['nonnull_share']:.3f}" if f.get("nonnull_share") is not None else "listed"


def doc(out: dict) -> str:
    """docs/ACCURACY-PARTC-AUDIT.md: the 67-row table and totals, generated from the audit JSON (plan §4)."""
    L = ["# ACCURACY-PARTC-AUDIT.md: Part C parcel coverage audit, Pennsylvania (generated)", "",
         f"Generated by `uv run --frozen python -m pipeline.partc_coverage_audit build` from `validation/accuracy/partC_coverage_audit.json` (audit of {out['audited_at']}, D-301). "
         "Do not edit by hand. The summary, the needs-ruling list and the class changes are in `docs/ACCURACY-PARTC-AUDIT-REPORT.md`.", "",
         "Field cells: the non-null share among residential parcels (use: among all parcels) from count-only queries; "
         "\"listed\" = the field is in the published layer but no count was run (terms not cleared, or the tier cannot be met); \"no\" = no such field. "
         "Sanity: residential parcels over ACS homes x k (D-042), pass within 25%.", "",
         "| County | Source (chosen) | Terms class | Lot | Land | Bldg | Use | Year | Vintage | Tier | Sanity |", "|---|---|---|---|---|---|---|---|---|---|---|"]
    for r in out["counties"]:
        c = r["candidates"][r["chosen"]]
        s = c["sanity"]
        san = f"{s['status']} ({s['ratio']:.2f})" if s.get("ratio") is not None else s["status"]
        if s.get("explained"):
            san += ", explained (rowhouse county, D-042)"
        L.append(f"| {r['county']} | {c['source']} | {c['terms_class']} | " + " | ".join(_cell(c["fields"].get(t)) for t in LABEL)
                 + f" | {c['vintage'] or 'n/a'} | {r['tier']} | {san} |")
    t = out["totals"]
    L += ["", f"**Totals:** P1 {t['P1']}, P2 {t['P2']}, not usable {t['not usable']}, {NOT_ALLOWED} {t[NOT_ALLOWED]}, {NOT_ALLOWED_304} {t[NOT_ALLOWED_304]}, {NOT_ALLOWED_342} {t[NOT_ALLOWED_342]} (of {len(out['counties'])}).",
          "", f"**Usable ({len(out['usable'])}):** {', '.join(out['usable'])}.", ""]
    return "\n".join(L)


def main(argv: list[str]) -> int:
    cmd = argv[0] if argv else "build"
    cand = yaml.safe_load(CANDIDATES.read_text())
    ev = _evidence()
    if cmd == "fetch":  # terms, metadata and layer pages (cached: a rerun repeats no request)
        for co in cand["counties"]:
            for c in co["candidates"]:
                if c.get("not_checked") and "D-297" in c["not_checked"]:
                    continue  # WPRDC and York: no new request (D-297)
                for u in (c.get("terms_url"), c.get("metadata_url") if c.get("source") == "PASDA" else None, c.get("dataset_url")):
                    if u and u.startswith("https://") and "arcgis.com/home/item.html" not in u:
                        get(u, ev)
                s = c.get("service_url")
                if s and "/rest/services/" in s:
                    get(s.rstrip("/") + "?f=json", ev)
        return 0
    if cmd == "counts":
        done = json.loads(COUNTS.read_text()) if COUNTS.exists() else {}
        for co in cand["counties"]:
            for i, c in enumerate(co["candidates"]):
                if c.get("counts") and c["terms_class"] in ("open", "disclaimer-only") and (f"{co['geoid']}:{i}" not in done or "--force" in argv):
                    done[f"{co['geoid']}:{i}"] = run_counts(c, ev)
                    print(co["county"], done[f"{co['geoid']}:{i}"], flush=True)
                    COUNTS.write_text(json.dumps(done, indent=1, sort_keys=True) + "\n")
        return 0
    if cmd == "build":
        out = build()
        OUT.write_text(json.dumps(out, indent=1) + "\n")
        DOC.write_text(doc(out))
        print(out["totals"])
        return 0
    raise SystemExit(f"unknown command {cmd}")


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
