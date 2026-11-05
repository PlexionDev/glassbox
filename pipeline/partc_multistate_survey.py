"""Part C multistate terms survey (D-306): open statewide parcel layers outside Pennsylvania, terms and fields only.

What:   For each candidate state (validation/accuracy/partC_multistate_candidates.yaml, hand-reviewed from the pages
        read here), reads terms, licence and metadata pages and REST layer metadata (field lists), and, only where the
        terms read clear the layer (open or disclaimer-only), runs count-only queries (returnCountOnly) for coverage
        and the D-042 sanity check. Every request goes through pipeline.http (project User-Agent, no email in any
        header, bandwidth limits, the release archive) and pipeline.source_access.check() (terms basis, robots, the
        AI-agent rule, Crawl-delay). Each host is registered with register_gated() on the survey's basis. A refusal
        by the guard is recorded and stands: the services*.arcgis.com hosts answer robots.txt with HTTP 403, which
        the guard treats as a refusal, so a layer served only there is not reachable.
Never:  no parcel record, geometry or owner field is requested (count queries only); no login, token, form or
        click-through; no staff contact detail copied; commercial aggregators, Esri restricted services and Paul's
        separate parcel product are excluded before any request; no sealed or locked path is opened.
Output: validation/accuracy/partC_multistate_evidence.json (every fetch: URL, UTC time, bytes, SHA-256) and
        validation/accuracy/partC_multistate_survey.json (the survey table, built from the candidates file and the
        evidence). Fetched bodies are cached under data/partc_multistate_survey/ (git-ignored).
Usage:  uv run --frozen python -m pipeline.partc_multistate_survey get <url>     # one guarded read, cached
        uv run --frozen python -m pipeline.partc_multistate_survey counts       # count queries where terms clear
        uv run --frozen python -m pipeline.partc_multistate_survey build        # write the survey JSON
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

ROOT = Path(__file__).resolve().parent.parent
CANDIDATES = ROOT / "validation/accuracy/partC_multistate_candidates.yaml"
EVIDENCE = ROOT / "validation/accuracy/partC_multistate_evidence.json"
OUT = ROOT / "validation/accuracy/partC_multistate_survey.json"
CACHE = ROOT / "data/partc_multistate_survey"
SOURCE = "partc_multistate_survey"
BASIS = "Part C multistate survey: terms, licence, metadata, field lists and count queries only (D-306)"
FIVE = ("lot_size", "land_value", "building_value", "use", "year_built")


def _sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def _now() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")


def _evidence() -> dict:
    return json.loads(EVIDENCE.read_text()) if EVIDENCE.exists() else {"decision": "D-306", "fetches": {}}


def get(url: str, ev: dict | None = None, *, again: bool = False) -> dict:
    """One request through the guard, cached by URL. Returns {status, sha256, bytes, at, body?, refused?, error?}.
    again=True reads a refused URL again after a guard change (D-310); the earlier answer is kept under `earlier`."""
    ev = ev if ev is not None else _evidence()
    path = CACHE / _sha(url.encode())
    old = ev["fetches"].get(url) or {}
    if again and old and "sha256" not in old:
        prior = {k: v for k, v in old.items() if k != "earlier"}
        ev["fetches"][url] = {"earlier": [*old.get("earlier", []), prior]}
        old = {}
    if (path.exists() and "sha256" in old) or "refused" in old or old.get("status") in (400, 403, 404, 410):
        r = dict(old)
        if path.exists():
            r["body"] = path.read_bytes()
        return r
    host = urllib.parse.urlparse(url).hostname or ""
    r: dict = {"at": _now(), **({"earlier": ev["fetches"][url]["earlier"]} if "earlier" in (ev["fetches"].get(url) or {}) else {})}
    b = None
    try:
        source_access.register_gated([host], BASIS)
        with bandwidth.source(SOURCE):
            b, hops = _fetch_within_organisation(url)
        if hops:
            r["redirects"] = hops
        r.update(status=200, sha256=_sha(b), bytes=len(b))
        CACHE.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b)
    except source_access.AccessRefused as e:  # the guard's refusal stands: recorded, never worked around
        r["refused"] = str(e)[:400]
    except urllib.error.HTTPError as e:
        r.update(status=e.code)
    except Exception as e:  # noqa: BLE001 (network failures are recorded as not reachable)
        r["error"] = f"{type(e).__name__}: {str(e)[:200]}"
    ev["fetches"][url] = dict(r)
    EVIDENCE.write_text(json.dumps(ev, indent=1, sort_keys=True) + "\n")
    if b is not None:
        r["body"] = b
    return r


def _fetch_within_organisation(url: str) -> tuple[bytes, list[dict]]:
    """GET through the guard, following a redirect by hand for up to 5 hops within the same organisation's domain
    (D-310: the survey may read terms this way; it admits no state). Each hop's host is registered on the survey's
    basis and passes the guard (robots, the AI-agent rule) before it is read; every hop is returned for the evidence
    file; a hop that leaves the domain or a longer chain is refused."""
    from urllib.parse import urljoin

    from pipeline import release_archive
    from pipeline.http import open_url
    origin = urllib.parse.urlparse(url).hostname or ""
    hops: list[dict] = []
    cur = url
    while True:
        try:
            with open_url(cur, timeout=90, follow_redirects=False) as resp:
                body = resp.read()
            release_archive.on_fetch(cur, body, bandwidth.current_source())  # as pipeline.http.fetch_bytes() does
            return body, hops
        except urllib.error.HTTPError as e:
            loc = e.headers.get("Location") if e.headers else None
            if e.code not in (301, 302, 303, 307, 308) or not loc:
                raise
            nxt = urljoin(cur, loc)
            nh = urllib.parse.urlparse(nxt).hostname or ""
            why = ("more than 5 redirects" if len(hops) >= source_access.MAX_REDIRECTS else
                   None if source_access.same_organisation(origin, nh) else "leaves the organisation's domain")
            hops.append({"from": cur, "to": nxt, "verdict": f"refused: {why}" if why else "followed"})
            if why:
                raise source_access.AccessRefused(f"{url}: redirect refused ({why}: {nxt}); hops {hops}") from e
            source_access.register_gated([nh], BASIS)
            cur = nxt


def count(service: str, where: str = "1=1", ev: dict | None = None) -> int | None:
    """returnCountOnly on an ArcGIS layer: a number, never a record."""
    q = urllib.parse.urlencode({"where": where, "returnCountOnly": "true", "f": "json"})
    r = get(f"{service.rstrip('/')}/query?{q}", ev)
    if "body" not in r:
        return None
    try:
        return int(json.loads(r["body"])["count"])
    except (ValueError, KeyError, TypeError):
        return None


def group_counts(service: str, field: str, where: str = "1=1", ev: dict | None = None) -> dict[str, int] | None:
    """Count by one field's values (outStatistics with groupByFieldsForStatistics): numbers per value, never a record."""
    stat = json.dumps([{"statisticType": "count", "onStatisticField": field, "outStatisticFieldName": "n"}])
    out: dict[str, int] = {}
    off = 0
    while True:
        q = urllib.parse.urlencode({"where": where, "outStatistics": stat, "groupByFieldsForStatistics": field,
                                    "orderByFields": field, "resultOffset": off, "resultRecordCount": 1000,
                                    "returnGeometry": "false", "f": "json"})
        r = get(f"{service.rstrip('/')}/query?{q}", ev)
        try:
            d = json.loads(r["body"])
            feats = d["features"]
        except (KeyError, ValueError, TypeError):
            return out or None
        new = 0
        for ft in feats:
            a = {k.lower(): v for k, v in ft["attributes"].items()}
            key = str(a.get(field.lower()))
            new += key not in out
            out[key] = int(a.get("n") or 0)
        if not new:  # a server that ignores resultOffset for statistics repeats its page: stop, the counts are partial
            out["__partial__"] = 1
            return out
        if len(feats) < 1000 or not d.get("exceededTransferLimit", len(feats) == 1000):
            return out
        off += len(feats)


def candidates() -> dict:
    return yaml.safe_load(CANDIDATES.read_text())


def run_counts(only: list[str] | None = None) -> None:
    """Count queries for every state whose terms clear: per county, the total, each field's non-null count (the
    candidate's nonnull clause) and, where a D-042 clause exists, the residential count. Numbers only."""
    ev = _evidence()
    c = candidates()
    old = json.loads(OUT.read_text()) if OUT.exists() else {}
    out = old.get("counts", {})
    for st in c["states"]:
        lay = st.get("layer") or {}
        if st.get("terms_class") not in ("open", "disclaimer-only") or not st.get("counts") or (only and st["state"] not in only):
            continue
        svc, cf = lay["service"], lay.get("county_field")
        rec: dict = {"total": count(svc, ev=ev)}

        def by(where: str) -> dict | int | None:
            return group_counts(svc, cf, where, ev) if cf else count(svc, where, ev)
        rec["by_county_total"] = by("1=1")
        for f in FIVE:
            fld = (st.get("fields") or {}).get(f)
            if fld:
                rec[f"by_county_nonnull_{f}"] = by(fld["nonnull"])
        res = st.get("residential")
        if res:
            rec["by_county_residential"] = by(res["where"])
            for f in FIVE:
                fld = (st.get("fields") or {}).get(f)
                if fld and f != "use":
                    rec[f"by_county_residential_nonnull_{f}"] = by(f"({res['where']}) AND ({fld['nonnull']})")
        out[st["state"]] = rec
        print(st["state"], rec["total"], flush=True)
    OUT.write_text(json.dumps({**old, "counts": out}, indent=1) + "\n")


MD_JURS = {"ALLE": "24001", "ANNE": "24003", "BACO": "24005", "CALV": "24009", "CARO": "24011", "CARR": "24013",
           "CECI": "24015", "CHAR": "24017", "DORC": "24019", "FRED": "24021", "GARR": "24023", "HARF": "24025",
           "HOWA": "24027", "KENT": "24029", "MONT": "24031", "PRIN": "24033", "QUEE": "24035", "STMA": "24037",
           "SOME": "24039", "TALB": "24041", "WASH": "24043", "WICO": "24045", "WORC": "24047", "BACI": "24510"}
# Sealed (D-294, pipeline/sealed.py) and tuning-retrocast counties, excluded whole as E-184 excludes them.
EXCLUDED = {"37183": "Wake (Raleigh case, sealed, D-294)", "37063": "Durham (Raleigh case, sealed, D-294)",
            "26081": "Kent (Grand Rapids case, sealed, D-294)", "27053": "Hennepin (tuning retrocast, outcomes seen)",
            "48453": "Travis (tuning retrocast, outcomes seen)", "41051": "Multnomah (tuning retrocast, outcomes seen)",
            "48201": "Harris (tuning retrocast, outcomes seen)"}
P1_SINCE, P2_SINCE = "2023-10-26", "2021-10-26"  # audit plan section 3 vintage: within 3 and 5 years of the survey
K_DETACHED, K_SINGLE_UNIT, BAND = 0.930, 0.98, 0.25  # D-042


def _norm(s: str) -> str:
    import re
    s = re.sub(r"(?i)\b(county|parish|city and borough)\b", "", str(s)).upper().replace("SAINT", "ST")
    return re.sub(r"[^A-Z]", "", s)


def county_fips(state: dict, key: str) -> str | None:
    """The 5-digit county FIPS for a layer's county value (name, NJ municipal code, 3-digit FIPS, MD code)."""
    kind, sf = state["layer"].get("county_key"), state["state_fips"]
    if kind == "dc":
        return "11001"
    if key in (None, "None", ""):
        return None
    if kind == "fips5":
        return key.zfill(5)
    if kind == "fips3":
        return sf + key.zfill(3)[-3:]
    if kind == "md_jurscode":
        return MD_JURS.get(key)
    if kind == "nj_mun_code":
        return f"34{2 * int(key[:2]) - 1:03d}" if key[:2].isdigit() and 1 <= int(key[:2]) <= 21 else None
    if kind == "name":
        import polars as pl
        names = pl.read_parquet(ROOT / "data/processed/county_land_area.parquet").filter(pl.col("state_fips") == sf)
        m = {_norm(n): g for g, n in zip(names["geoid"], names["county_name"])}
        return m.get(_norm(key))
    raise ValueError(kind)


def _by_fips(state: dict, d) -> dict[str, int]:
    if isinstance(d, int) or d is None:
        return {"11001": d or 0} if state["layer"].get("county_key") == "dc" else {}
    out: dict[str, int] = {}
    for k, v in d.items():
        f = county_fips(state, k)
        if f:
            out[f] = out.get(f, 0) + v
    return out


def build() -> dict:
    """The survey table: per state the layer, terms, the five fields, coverage, vintage and whether it qualifies; per
    county in a qualifying state the field shares (among all parcels), the tier and the D-042 sanity where a clause
    exists. Count queries only; no record."""
    import polars as pl
    c = candidates()
    old = json.loads(OUT.read_text()) if OUT.exists() else {}
    counts = old.get("counts", {})
    acs = pl.read_parquet(ROOT / "data/processed/acs5_housing.parquet")
    acs = {g: (d, a) for g, d, a in zip(acs["geoid"], acs["units_1_detached"], acs["units_1_attached"])}
    land = pl.read_parquet(ROOT / "data/processed/county_land_area.parquet")
    names = dict(zip(land["geoid"], land["county_name"]))
    states = []
    for st in c["states"]:
        flds = st.get("fields") or {}
        row = {"state": st["state"], "state_fips": st["state_fips"], "named": bool(st.get("named")),
               "layer": (st.get("layer") or {}).get("name"), "service": (st.get("layer") or {}).get("service"),
               "reachable": st.get("reachable"), "terms_class": st.get("terms_class"), "terms_quote": st.get("terms_quote"),
               "fields": {f: (flds.get(f) or {}).get("field") for f in FIVE} if flds else st.get("fields_from_layer") or st.get("fields_from_item"),
               "coverage": st.get("coverage"), "vintage": st.get("vintage")}
        clear = st.get("terms_class") in ("open", "disclaimer-only")
        reach = str(st.get("reachable", "")).startswith("yes")
        has_use = bool(flds.get("use")) and bool(flds.get("lot_size"))
        cnt = counts.get(st["state"])
        counties = {}
        if clear and reach and has_use and cnt:
            tot = _by_fips(st, cnt["by_county_total"])
            nn = {f: _by_fips(st, cnt.get(f"by_county_nonnull_{f}")) for f in FIVE if flds.get(f)}
            res = _by_fips(st, cnt["by_county_residential"]) if "by_county_residential" in cnt else {}
            rnn = {f: _by_fips(st, cnt[f"by_county_residential_nonnull_{f}"]) for f in FIVE if f"by_county_residential_nonnull_{f}" in cnt}
            recent = str(st.get("vintage", ""))[:4] >= P1_SINCE[:4]
            for g in sorted(tot):
                n = tot[g]
                # PA's rule (audit plan section 3): use among all parcels, the other fields among residential parcels;
                # where no uniform residential clause exists (NC, MN) every share is among all parcels (stricter)
                sh = {f: (round(rnn[f].get(g, 0) / res[g], 4) if f in rnn and res.get(g) else
                          round(nn[f].get(g, 0) / n, 4) if n else 0.0) for f in nn}
                p2 = sh.get("use", 0) >= 0.95 and sh.get("lot_size", 0) >= 0.90
                p1 = p2 and recent and all(sh.get(f, 0) >= 0.90 for f in ("land_value", "building_value", "year_built"))
                tier = "P1" if p1 else ("P2" if p2 else "not usable")
                e = {"county": names.get(g), "parcels": n, "shares": sh, "tier": tier}
                if g in EXCLUDED:
                    e["tier"], e["excluded"] = "excluded", EXCLUDED[g]
                if res and g in acs:
                    d_, a_ = acs[g]
                    single = st["residential"]["definition"] != "single_family_detached"
                    homes, k = (d_ + a_, K_SINGLE_UNIT) if single else (d_, K_DETACHED)
                    ratio = res.get(g, 0) / (homes * k) if homes else None
                    e["sanity"] = {"residential": res.get(g, 0), "acs_homes": homes, "k": k,
                                   "acs_measure": "1-unit detached + attached" if single else "1-unit detached",
                                   "ratio": None if ratio is None else round(ratio, 4),
                                   "status": "pass" if ratio is not None and abs(ratio - 1) <= BAND else "flagged"}
                counties[g] = e
        # D-042 (audit plan section 3): a county whose sanity check is flagged is kept out until explained
        for e in counties.values():
            if e["tier"] in ("P1", "P2") and (e.get("sanity") or {}).get("status") == "flagged":
                e["kept_out"] = "D-042 sanity flagged (outside +/-25%); kept out until explained"
        usable = [g for g, e in counties.items() if e["tier"] in ("P1", "P2") and not e.get("kept_out")]
        row["counties_in_layer"] = len(counties) or None
        row["usable_counties"] = len(usable)
        row["qualifies"] = bool(clear and reach and has_use and usable)
        if row["qualifies"]:
            row["why"] = f"clear terms, reachable keyless layer, land-use and lot-size fields; {len(usable)} counties usable (P2 or better, D-042 sanity not flagged)"
        elif not reach:
            row["why"] = "not reachable through the guard" + ("" if clear else f" (terms {st.get('terms_class')})")
        elif not clear and st.get("terms_class") != "not read":
            row["why"] = f"terms {st.get('terms_class')}"
        elif not has_use:
            row["why"] = "no land-use field in the layer"
        else:
            row["why"] = "no county at P2"
        row["counties"] = counties
        states.append(row)
    out = {"label": "survey, counts only (no parcel record)", "decision": "D-306", "read_at": c["read_at"],
           "candidates": "validation/accuracy/partC_multistate_candidates.yaml",
           "evidence": "validation/accuracy/partC_multistate_evidence.json",
           "tier_rule": "audit plan section 3, as the PA audit applied it: P2 needs use non-null >= 0.95 among all parcels and lot size >= 0.90 among residential parcels; P1 adds land value, building value and year built >= 0.90 among residential parcels and a vintage within 3 years. In NC and MN, whose use codes are set by each county (no uniform residential clause), every share is among all parcels, which is stricter",
           "excluded_counties": EXCLUDED, "states": states, "counts": counts}
    OUT.write_text(json.dumps(out, indent=1) + "\n")
    return out


def main(argv: list[str]) -> int:
    cmd = argv[0] if argv else ""
    if cmd in ("get", "get-again"):
        r = get(argv[1], again=cmd == "get-again")
        body = r.pop("body", b"")
        print(json.dumps(r))
        print(body[: int(argv[2]) if len(argv) > 2 else 4000].decode("utf-8", errors="replace"))
        return 0
    if cmd == "counts":
        run_counts(argv[1:] or None)
        return 0
    if cmd == "build":
        for s in build()["states"]:
            print(s["state"], s["terms_class"], "qualifies" if s["qualifies"] else "no", s["usable_counties"], s["why"])
        return 0
    raise SystemExit("usage: python -m pipeline.partc_multistate_survey get <url> [n] | counts | build")


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
