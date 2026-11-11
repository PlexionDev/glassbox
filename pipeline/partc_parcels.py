"""Part C record-level parcel acquisition for the 11 usable Pennsylvania counties, and the year-built reader gate (D-304).

What:   Acquires each usable county's parcel records (docs/ACCURACY-PARTC-PLAN.md section 10), as the coverage audit
        allows them at record level (D-297 clarification 2, D-301, D-302, D-304):
          - only the non-personal fields listed in the registration (validation/registrations/e186_registration.json
            `acquisition`; the draft until D-305) are requested, by ArcGIS outFields or the Carto SELECT list, so owner, mailing and sale-party
            fields never leave the server; keep_fields() also filters at write time and refuses any listed name that
            looks personal (tested);
          - polygons are read in memory only and reduced to a centroid and an area in square feet; no polygon is written;
          - year built is requested in a separate pass (key and year only), not copied to the release archive, and
            written only to the gated folder; read_year_built() withholds every year at or after the window start
            (2010) until the registered E-186 file records `scoring_commit` (tested);
          - every request goes through pipeline.http and pipeline.source_access.check() (project User-Agent, no email
            in any header, https only, robots.txt, the AI-agent rule, Crawl-delay, the bandwidth limits).
Never:  no owner, mailing or sale-party name or address; no login, token, form or click-through; no record committed.
Stops:  a refusal by the guard, an HTTP 401/403, a token or login answer, or a stored county over 2 GB stops that
        county; the stop is written to the manifest and reported.
Inputs: validation/registrations/e186_registration.json (fields, services; the draft until D-305), validation/accuracy/partC_coverage_audit.json
        (residential clauses and ACS figures for the D-042 sanity check).
Output: data/partc_parcels/<geoid>/parcels.csv.gz and data/partc_parcels/gated/<geoid>_year_built.csv.gz (git-ignored);
        validation/accuracy/partC_parcels_manifest.json (rows, fields, bytes, SHA-256 of every page and file, sanity).
        D-306: the states added by the multistate survey (E-187 draft, `acquisition_multistate`) go through the same
        guard, field filter and year-built gate, county by county: no geometry for polygon layers (lot size from the
        layer's acreage or area attributes), points kept for point layers, pages by object-id ranges, one release
        archive label per state; a terms change, or an estimated fetch over about 2 GB for a state or 10 GB in all,
        stops the state (validation/accuracy/partC_multistate_manifest.json).
Usage:  uv run --frozen python -m pipeline.partc_parcels acquire [geoid ...]
        uv run --frozen python -m pipeline.partc_parcels sanity
        uv run --frozen python -m pipeline.partc_parcels acquire-states [ST ...]
        uv run --frozen python -m pipeline.partc_parcels sanity-states
"""

from __future__ import annotations

import csv
import datetime as dt
import gzip
import hashlib
import io
import json
import math
import re
import sys
import urllib.error
import urllib.parse
from pathlib import Path

from pipeline import e192_closed  # D-394

ROOT = Path(__file__).resolve().parent.parent
DRAFT = ROOT / "validation/registrations/e186_registration.json"  # the draft, registered as E-186 by D-305
REGISTERED = ROOT / "validation/registrations/e186_registration.json"  # exists only once E-186 is registered
AUDIT = ROOT / "validation/accuracy/partC_coverage_audit.json"
MANIFEST = ROOT / "validation/accuracy/partC_parcels_manifest.json"
DATA = ROOT / "data/partc_parcels"
GATED = DATA / "gated"
SOURCE = "partc_parcels"
BASIS = "Part C record-level acquisition: non-personal fields only, records local (D-297 clarification 2; D-301 audit; D-304 plan)"
WINDOW_START = 2010  # E-186 window: fit outcome years 1995-2009, test 2010-2025 (plan section 7.2)
MAX_COUNTY_BYTES = 2 << 30  # plan section 10: report before continuing past 2 GB stored
CARTO = "https://phl.carto.com/api/v2/sql"
CARTO_PAGE = 50000
EARTH_R_FT = 6371008.8 * 3.280839895  # mean Earth radius, feet
# D-306: the states added by the multistate survey (E-187 draft registration, pushed before any of their records).
MS_DRAFT = ROOT / "validation/accuracy/partC_multistate_registration_DRAFT.json"
MS_REGISTERED = ROOT / "validation/registrations/e187_registration.json"  # exists only once E-187 is registered
MS_MANIFEST = ROOT / "validation/accuracy/partC_multistate_manifest.json"
MS_BASIS = "Part C multistate acquisition: non-personal fields only, records local (D-306; E-187 draft registration)"
MS_SURVEY_CACHE = ROOT / "data/partc_multistate_survey"
MS_AMEND = ROOT / "validation/accuracy/e187_amendment_1.json"  # dated pre-score amendment: the D-042 residential mapping
MS_AMEND2 = ROOT / "validation/accuracy/e187_amendment_2.json"  # building-value condition only where published
MS_AMEND3 = ROOT / "validation/accuracy/e187_amendment_3.json"  # D-310: states added after the guard change (NE)
MS_AMEND_CHECK = ROOT / "validation/accuracy/e187_amendment_1_sanity.json"  # its count-query check (counties to acquire)
MAX_STATE_FETCH = 2 << 30  # D-306: report before fetching about 2 GB for one state
MAX_TOTAL_FETCH = 10 << 30  # D-306: or 10 GB in all

# Names that look like personal data (owner, mailing, site address, sale parties). A kept field must match none.
PERSONAL = re.compile(r"(?i)(owner|^own\d|care_?of|careof|name|addr|mail|grantor|grantee|buyer|seller|situs|street|"
                      r"house_?num|^location|zip|city|phone|email|sale)")
# Fields the gated pass may carry: year built only.
YEAR_FIELD = re.compile(r"(?i)^(year_?built(_estimate)?|year_blt|century_bu|yr_constr|structyear|yearblt|yr_blt|buildingyear)$")


class Stop(RuntimeError):
    """A county stop (plan section 10): recorded, never worked around."""


def _now() -> str:
    return dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat()


def _sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def field_name(spec: str) -> str:
    """'lon (ST_X of the_geom)' -> 'lon': the stored column name of a kept-field entry."""
    return spec.split(" (")[0].strip()


def plan() -> dict[str, dict]:
    reg = json.loads(DRAFT.read_text())
    return {a["geoid"]: a for a in reg["acquisition"]}


def check_field_lists(a: dict) -> None:
    """Refuse a county plan whose kept list has a personal-looking name, or whose gated list holds anything but year built."""
    bad = [f for f in map(field_name, a["fields_kept"]) if PERSONAL.search(f)]
    if bad:
        raise Stop(f"{a['county']}: kept fields look personal: {bad}")
    bad = [f for f in a["fields_gated"] if not YEAR_FIELD.match(f)]
    if bad:
        raise Stop(f"{a['county']}: gated fields other than year built: {bad}")


def keep_fields(attrs: dict, keep: list[str]) -> dict:
    """Write-time filter: only the kept names, in order; anything else the server sent is dropped here, in memory."""
    if any(PERSONAL.search(k) for k in keep):
        raise Stop(f"kept fields look personal: {[k for k in keep if PERSONAL.search(k)]}")
    return {k: attrs.get(k) for k in keep}


def ring_area_centroid(rings: list[list[list[float]]]) -> tuple[float | None, float | None, float]:
    """Centroid (lon, lat) and area (sq ft) of a polygon given as lon/lat rings, on a local equal-distance projection
    at the polygon's mean latitude. Holes have the opposite winding, so the signed sum subtracts them."""
    pts = [p for r in rings for p in r]
    if not pts:
        return None, None, 0.0
    ox, oy = pts[0][0], pts[0][1]  # local origin: coordinates relative to it keep the products small (no precision loss)
    lat0 = math.radians(sum(p[1] for p in pts) / len(pts))
    kx, ky = EARTH_R_FT * math.cos(lat0) * math.pi / 180, EARTH_R_FT * math.pi / 180
    a_sum = cx = cy = 0.0
    for r in rings:
        for (x1, y1), (x2, y2) in zip(r, r[1:] + r[:1]):
            X1, Y1, X2, Y2 = (x1 - ox) * kx, (y1 - oy) * ky, (x2 - ox) * kx, (y2 - oy) * ky
            c = X1 * Y2 - X2 * Y1
            a_sum += c
            cx += (X1 + X2) * c
            cy += (Y1 + Y2) * c
    if abs(a_sum) < 1e-9:
        return sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts), 0.0
    return ox + cx / (3 * a_sum) / kx, oy + cy / (3 * a_sum) / ky, abs(a_sum) / 2


# --------------------------------------------------------------------------- the year-built reader gate


def scoring_commit(geoid: str | None = None) -> str | None:
    """The scoring commit recorded in the registered file of the test that owns the county (E-186 for Pennsylvania,
    E-187 for the added states, D-306); None while that test is unregistered or unscored."""
    reg = REGISTERED if geoid is None or str(geoid).startswith("42") else MS_REGISTERED
    if not reg.exists():
        return None
    return json.loads(reg.read_text()).get("scoring_commit") or None


def read_year_built(geoid: str, path: Path | None = None) -> dict[str, int | None]:
    """Year built by parcel key. Before the scoring commit, a year at or after WINDOW_START comes back as None, the same
    as a missing year, and nothing reports how many were withheld (plan section 7.3, rule 1)."""
    p = path or GATED / f"{geoid}_year_built.csv.gz"
    e192_closed.refuse_geoid(geoid, "read_year_built")  # D-394: MN and NC records stay unread
    e192_closed.refuse_path(p, "read_year_built")
    open_all = scoring_commit(geoid) is not None
    out: dict[str, int | None] = {}
    with gzip.open(p, "rt", newline="") as f:
        for row in csv.DictReader(f):
            y = row.get("year_built")
            y = int(y) if y and y.lstrip("-").isdigit() and int(y) > 0 else None
            out[row["key"]] = y if (y is not None and (open_all or y < WINDOW_START)) else None
    return out


# --------------------------------------------------------------------------- the residential clause (D-042), evaluated locally


_TERM = re.compile(r"^\s*(?P<f>[A-Za-z_][A-Za-z0-9_]*)\s*(?P<op>NOT IN|IN|=|LIKE|>)\s*(?P<v>.+?)\s*$", re.I)


def _vals(v: str) -> list:
    v = v.strip()
    if v.startswith("("):
        v = v[1:-1]
    out = []
    for x in re.findall(r"'((?:[^']|'')*)'|([-0-9.]+)", v):
        out.append(x[0].replace("''", "'") if x[1] == "" else x[1])
    return out


def clause_fn(where: str):
    """A predicate for the audit's residential clauses: terms joined by AND, each IN, NOT IN, = or LIKE (prefix%)."""
    terms = []
    for t in re.split(r"\s+AND\s+", where.strip(), flags=re.I):
        m = _TERM.match(t)
        if not m:
            raise ValueError(f"clause term not understood: {t}")
        terms.append((m["f"], m["op"].upper(), _vals(m["v"])))

    def norm(x) -> str:
        if x is None:
            return ""
        x = str(x)
        return x[: x.index(".")] if re.fullmatch(r"-?\d+\.0+", x) else x

    def ok(rec: dict) -> bool:
        for f, op, vs in terms:
            x = norm(rec.get(f))
            if op == "IN" and x not in vs:
                return False
            if op == "NOT IN" and x in vs:
                return False
            if op == "=" and x != vs[0]:
                return False
            if op == "LIKE" and not x.startswith(vs[0].rstrip("%")):
                return False
            if op == ">" and not (re.fullmatch(r"-?\d+(\.\d+)?", x) and float(x) > float(vs[0])):
                return False
        return True
    return ok


# --------------------------------------------------------------------------- acquisition


def _get(url: str, *, archive: bool, source: str = SOURCE) -> bytes:
    """One GET through the guard. archive=False (year-built pages) keeps the bytes out of the release archive."""
    from pipeline import bandwidth
    from pipeline.http import fetch_bytes, open_url
    with bandwidth.source(source):
        if archive:
            return fetch_bytes(url, timeout=180)
        with open_url(url, timeout=180) as r:
            return r.read()


def _get_checked(url: str, *, archive: bool, tries: int = 3, source: str = SOURCE) -> bytes:
    from pipeline import source_access
    last = None
    for i in range(tries):
        try:
            b = _get(url, archive=archive, source=source)
        except source_access.AccessRefused as e:
            raise Stop(f"guard refused: {str(e)[:300]}") from e
        except urllib.error.HTTPError as e:
            if e.code in (401, 403, 407, 451):
                raise Stop(f"HTTP {e.code}: access refused by the service") from e
            last = e
            continue
        except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
            last = e
            continue
        if re.search(rb"(?i)<html|<!doctype|<form", b[:2000]):
            raise Stop("the service answered with a web page (login, form or acceptance), not data")
        return b
    raise Stop(f"not reachable after {tries} tries: {type(last).__name__}: {str(last)[:200]}")


def _arcgis_meta(a: dict) -> dict:
    m = json.loads(_get_checked(a["service"].removesuffix("/query") + "?f=json", archive=True))
    if "error" in m:
        raise Stop(f"layer metadata error: {m['error']}")
    return m


def _arcgis_pages(a: dict, oid: str, fields: list[str], *, geometry: bool, archive: bool, page: int, total: int, pages: list):
    off = 0
    while off < total + page:
        q = {"where": "1=1", "outFields": ",".join([oid, *fields]), "returnGeometry": "true" if geometry else "false",
             "orderByFields": oid, "resultOffset": off, "resultRecordCount": page, "f": "json"}
        if geometry:
            q |= {"outSR": "4326", "geometryPrecision": "6"}
        url = a["service"] + "?" + urllib.parse.urlencode(q)
        b = _get_checked(url, archive=archive)
        try:
            d = json.loads(b)
        except json.JSONDecodeError as e:
            raise Stop("the service answered with something other than JSON") from e
        if "error" in d:  # a token or login requirement comes back here (code 498 or 499)
            raise Stop(f"query error: {str(d['error'])[:300]}")
        feats = d.get("features") or []
        if not pages or "url_template" not in pages[0]:
            pages.insert(0, {"url_template": a["service"] + "?" + urllib.parse.urlencode({**q, "resultOffset": "<offset>"})})
        pages.append({"offset": off, "sha256": _sha(b), "bytes": len(b), "rows": len(feats)})
        yield feats
        if not feats or (len(feats) < page and not d.get("exceededTransferLimit")):
            return
        off += len(feats)


def _carto_pages(sel: str, *, archive: bool, total: int, pages: list):
    off = 0
    while off < total + CARTO_PAGE:
        q = f"SELECT {sel} FROM opa_properties_public ORDER BY cartodb_id LIMIT {CARTO_PAGE} OFFSET {off}"
        url = CARTO + "?" + urllib.parse.urlencode({"q": q, "format": "csv"})
        b = _get_checked(url, archive=archive)
        want = [x.strip().split(" AS ")[-1] for x in sel.split(",")]
        rd = csv.DictReader(io.StringIO(b.decode("utf-8")))
        if rd.fieldnames != want:
            raise Stop(f"unexpected answer: columns {str(rd.fieldnames)[:200]}")
        rows = list(rd)
        if not pages or "url_template" not in pages[0]:
            pages.insert(0, {"url_template": CARTO + "?" + urllib.parse.urlencode({"q": q.replace(f"OFFSET {off}", "OFFSET <offset>"), "format": "csv"})})
        pages.append({"offset": off, "sha256": _sha(b), "bytes": len(b), "rows": len(rows)})
        yield rows
        if len(rows) < CARTO_PAGE:
            return
        off += len(rows)


def _write_gz(path: Path, header: list[str], rows) -> dict:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".part")
    n = 0
    with gzip.open(tmp, "wt", newline="", compresslevel=6) as f:
        w = csv.writer(f)
        w.writerow(header)
        for r in rows:
            w.writerow(r)
            n += 1
    if tmp.stat().st_size > MAX_COUNTY_BYTES:
        tmp.unlink()
        raise Stop(f"{path.name}: stored size over 2 GB; reported before continuing")
    tmp.replace(path)
    b = path.read_bytes()
    return {"path": path.relative_to(ROOT).as_posix(), "rows": n, "bytes": len(b), "sha256": _sha(b)}


def acquire(geoid: str) -> dict:
    """Acquire one county. Returns its manifest entry (a stop is recorded in it, not raised)."""
    from pipeline import source_access
    a = plan()[geoid]
    rec: dict = {"geoid": geoid, "county": a["county"], "tier": a["tier"], "service": a["service"], "started_at": _now(),
                 "fields_kept": [field_name(f) for f in a["fields_kept"]], "fields_gated": a["fields_gated"],
                 "pages": [], "gated_pages": []}
    try:
        check_field_lists(a)
        source_access.register_gated([urllib.parse.urlparse(a["service"]).hostname], BASIS)
        keep = rec["fields_kept"]
        if a["service"].startswith(CARTO):
            sel_fields = [f for f in keep if f not in ("lon", "lat")]
            sel = ", ".join(sel_fields) + ", ST_X(the_geom) AS lon, ST_Y(the_geom) AS lat"
            rows = (keep_fields(r, keep) for pg in _carto_pages(sel, archive=True, total=a["parcels_total_audit"], pages=rec["pages"]) for r in pg)
            rec["file"] = _write_gz(DATA / geoid / "parcels.csv.gz", keep, ([r[k] for k in keep] for r in rows))
            if a["fields_gated"]:
                gsel = "parcel_number AS key, year_built, year_built_estimate"
                grow = ((r["key"], r["year_built"], r["year_built_estimate"]) for pg in _carto_pages(gsel, archive=False, total=a["parcels_total_audit"], pages=rec["gated_pages"]) for r in pg)
                rec["gated_file"] = _write_gz(GATED / f"{geoid}_year_built.csv.gz", ["key", "year_built", "year_built_estimate"], grow)
                rec["gated_key"] = "parcel_number"
        else:
            meta = _arcgis_meta(a)
            oid = meta.get("objectIdField") or next(f["name"] for f in meta["fields"] if f["type"] == "esriFieldTypeOID")
            have = {f["name"] for f in meta.get("fields", [])}
            missing = [f for f in keep if f not in have]
            keep = [f for f in keep if f in have]  # a listed field the layer no longer has is recorded, not guessed
            rec["fields_missing"] = missing
            rec["fields_kept"] = keep
            rec["object_id_field"] = oid
            page = int(meta.get("maxRecordCount") or 1000)
            rec["max_record_count"] = page
            total = a["parcels_total_audit"]

            def rows():
                for feats in _arcgis_pages(a, oid, keep, geometry=True, archive=True, page=page, total=total, pages=rec["pages"]):
                    for ft in feats:
                        at = ft.get("attributes") or {}
                        lon, lat, area = ring_area_centroid((ft.get("geometry") or {}).get("rings") or [])
                        yield [at.get(oid), *keep_fields(at, keep).values(),
                               None if lon is None else round(lon, 6), None if lat is None else round(lat, 6), round(area, 1)]
            rec["file"] = _write_gz(DATA / geoid / "parcels.csv.gz", [oid, *keep, "lon", "lat", "area_sqft"], rows())
            if a["fields_gated"]:
                gf = [f for f in a["fields_gated"] if f in have]

                def grows():
                    for feats in _arcgis_pages(a, oid, gf, geometry=False, archive=False, page=page, total=total, pages=rec["gated_pages"]):
                        for ft in feats:
                            at = ft.get("attributes") or {}
                            if set(gf) == {"CENTURY_BU", "YEAR_BUILT"}:  # Bedford: two-digit year with a century field
                                c, y = str(at.get("CENTURY_BU") or "").strip(), str(at.get("YEAR_BUILT") or "").strip()
                                yb = int(c) * 100 + int(y) if c.isdigit() and y.isdigit() and int(c) > 0 else None
                            else:
                                yb = at.get(gf[0])
                            yield [at.get(oid), yb]
                rec["gated_file"] = _write_gz(GATED / f"{geoid}_year_built.csv.gz", ["key", "year_built"], grows())
                rec["gated_key"] = oid
        rec["status"] = "acquired"
    except Stop as e:
        rec["status"] = "stopped"
        rec["stop"] = str(e)
    rec["finished_at"] = _now()
    rec["requests"] = sum("sha256" in p for p in rec["pages"] + rec["gated_pages"])
    rec["bytes_fetched"] = sum(p.get("bytes", 0) for p in rec["pages"] + rec["gated_pages"])
    return rec


# --------------------------------------------------------------------------- the added states (D-306, E-187 draft)


def ms_plan() -> dict[str, dict]:
    """State -> its acquisition entry in the E-187 draft registration (fixed and pushed before any record), with the
    counties amendment 1 admits once its count-query sanity check passed (same field lists, gate and stops)."""
    plan = {a["state"]: a for a in json.loads(MS_DRAFT.read_text())["acquisition_multistate"]}
    if MS_AMEND3.exists():  # states added by amendment 3, pushed before any of their records (D-310)
        for st, v in json.loads(MS_AMEND3.read_text())["states_added"].items():
            plan[st] = v["acquisition"]
    if MS_AMEND.exists() and MS_AMEND_CHECK.exists():
        passed = {g for g, v in json.loads(MS_AMEND_CHECK.read_text())["counties"].items() if v["status"] == "pass"}
        for st, extra in json.loads(MS_AMEND.read_text()).get("acquisition_added_counties", {}).items():
            add = [c for c in extra if c["geoid"] in passed and c["geoid"] not in {x["geoid"] for x in plan[st]["counties"]}]
            plan[st] = {**plan[st], "counties": [*plan[st]["counties"], *add],
                        "parcels_survey": plan[st]["parcels_survey"] + sum(c["parcels_survey"] for c in add)}
    return plan


def ms_rule(state: str, geoid: str | None = None) -> dict:
    """The D-042 residential rule for a county: amendment 1's where it sets one, else the registration's."""
    rule = ms_plan()[state]["residential"]
    if MS_AMEND.exists():
        a = json.loads(MS_AMEND.read_text())["rules"].get(state)
        if a:
            rule = dict(a)
            if "where_nyc" in a and geoid in a.get("nyc_counties", []):
                rule["where"] = a["where_nyc"]
    return rule


def _terms_unchanged(service: str, meta: dict) -> str | None:
    """None when the layer's description and copyright text read now equal those read in the survey; else why not."""
    path = MS_SURVEY_CACHE / _sha((service + "?f=json").encode())
    if not path.exists():
        return None  # the survey read the terms elsewhere (an item page); the layer text was not part of them
    old = json.loads(path.read_bytes())
    diff = [k for k in ("description", "copyrightText") if (old.get(k) or "") != (meta.get(k) or "")]
    return f"the layer's {' and '.join(diff)} differ from the survey's reading" if diff else None


def _keyset_pages(service: str, oid: str, where: str, fields: list[str], *, geometry: bool, archive: bool, page: int,
                  pages: list, source: str):
    """Pages of features ordered by object id, each request asking for ids above the last one seen (no deep offsets)."""
    last = -1
    while True:
        q = {"where": f"({where}) AND {oid} > {last}", "outFields": ",".join([oid, *fields]),
             "returnGeometry": "true" if geometry else "false", "orderByFields": oid, "resultRecordCount": page, "f": "json"}
        if geometry:
            q |= {"outSR": "4326", "geometryPrecision": "6"}
        b = _get_checked(service + "/query?" + urllib.parse.urlencode(q), archive=archive, source=source)
        try:
            d = json.loads(b)
        except json.JSONDecodeError as e:
            raise Stop("the service answered with something other than JSON") from e
        if "error" in d:  # a token or login requirement comes back here (code 498 or 499)
            raise Stop(f"query error: {str(d['error'])[:300]}")
        feats = d.get("features") or []
        pages.append({"after": last, "sha256": _sha(b), "bytes": len(b), "rows": len(feats)})
        yield feats
        if not feats:
            return
        last = max(int(ft["attributes"][oid]) for ft in feats)
        if len(feats) < page and not d.get("exceededTransferLimit"):
            return


def _year(v) -> int | None:
    v = str(v if v is not None else "").strip()
    return int(v) if v.isdigit() and int(v) > 0 else None


def acquire_state(state: str, fetched_before: int = 0, prev: dict | None = None) -> dict:
    """Acquire one added state's usable counties. Returns its manifest entry; a stop is recorded in it, not raised.
    After a stop that was a transient failure (not a refusal, an acceptance step, a terms change or the size stop), a
    rerun keeps the counties already complete (file present with the recorded SHA-256 and the survey's row count) and
    records the earlier stop under `earlier_stops`."""
    from pipeline import source_access
    e192_closed.refuse_state(state, "acquire_state")  # D-394: no re-acquisition either
    a = ms_plan()[state]
    src = f"{SOURCE}_{state.lower()}"
    rec: dict = {"state": state, "service": a["service"], "started_at": _now(), "source_label": src, "counties": {},
                 "fields_kept": list(a["fields_kept"]), "fields_gated": list(a["fields_gated"]), "pages": 0}
    fetched = 0
    done = {}
    if prev:
        if prev.get("status") == "stopped":
            rec["earlier_stops"] = [*prev.get("earlier_stops", []), {"stop": prev.get("stop"), "finished_at": prev.get("finished_at")}]
        elif prev.get("earlier_stops"):
            rec["earlier_stops"] = prev["earlier_stops"]
        for g, c in prev.get("counties", {}).items():
            f = c.get("file") or {}
            if c.get("rows_match_survey") and (ROOT / f.get("path", "-")).exists() and \
                    _sha((ROOT / f["path"]).read_bytes()) == f.get("sha256") and \
                    (not c.get("gated_pages") or (ROOT / (c.get("gated_file") or {}).get("path", "-")).exists()):
                done[g] = c
    try:
        check_field_lists({"county": state, "fields_kept": a["fields_kept"], "fields_gated": a["fields_gated"]})
        source_access.register_gated([urllib.parse.urlparse(a["service"]).hostname], MS_BASIS)
        mb = _get_checked(a["service"] + "?f=json", archive=True, source=src)
        meta = json.loads(mb)
        if "error" in meta:
            raise Stop(f"layer metadata error: {meta['error']}")
        if why := _terms_unchanged(a["service"], meta):
            raise Stop(f"terms different from the survey: {why}")
        oid = meta.get("objectIdField") or next(f["name"] for f in meta["fields"] if f["type"] == "esriFieldTypeOID")
        have = {f["name"] for f in meta.get("fields", [])}
        keep = [f for f in a["fields_kept"] if f in have]
        gated = [f for f in a["fields_gated"] if f in have]
        rec.update(object_id_field=oid, fields_kept=keep, fields_missing=[f for f in a["fields_kept"] if f not in have],
                   fields_gated=gated, max_record_count=int(meta.get("maxRecordCount") or 1000))
        point = a["geometry"].startswith("points")
        page = rec["max_record_count"]
        for c in a["counties"]:
            g = c["geoid"]
            if g in done:  # complete before the earlier stop: kept, not fetched again
                rec["counties"][g] = done[g]
                fetched += sum(p["bytes"] for p in done[g]["pages"] + done[g]["gated_pages"])
                continue
            cr: dict = {"county": c["county"], "where": c["where"], "parcels_survey": c["parcels_survey"], "pages": [], "gated_pages": []}
            rec["counties"][g] = cr

            def rows():
                for feats in _keyset_pages(a["service"], oid, c["where"], keep, geometry=point, archive=True, page=page,
                                           pages=cr["pages"], source=src):
                    if len(cr["pages"]) == 1 and fetched == 0 and not done and feats:  # the state's first page: the size stop, before going on
                        est = cr["pages"][0]["bytes"] / len(feats) * a["parcels_survey"] * (1.5 if gated else 1.0)
                        rec["fetch_estimate_bytes"] = int(est)
                        if est > MAX_STATE_FETCH or fetched_before + est > MAX_TOTAL_FETCH:
                            raise Stop(f"estimated fetch {est / 2**30:.2f} GB for the state (before: {fetched_before / 2**30:.2f} GB); "
                                       "reported before continuing (2 GB per state, 10 GB in all)")
                    for ft in feats:
                        at = ft.get("attributes") or {}
                        row = [at.get(oid), *keep_fields(at, keep).values()]
                        if point:
                            geo = ft.get("geometry") or {}
                            row += [geo.get("x"), geo.get("y")]
                        yield row
            header = [oid, *keep, *(["lon", "lat"] if point else [])]
            cr["file"] = _write_gz(DATA / g / "parcels.csv.gz", header, rows())
            fetched += sum(p["bytes"] for p in cr["pages"])
            if gated:
                def grows():
                    for feats in _keyset_pages(a["service"], oid, c["where"], gated, geometry=False, archive=False, page=page,
                                               pages=cr["gated_pages"], source=src):
                        for ft in feats:
                            at = ft.get("attributes") or {}
                            yield [at.get(oid), _year(at.get(gated[0]))]
                cr["gated_file"] = _write_gz(GATED / f"{g}_year_built.csv.gz", ["key", "year_built"], grows())
                cr["gated_key"] = oid
                fetched += sum(p["bytes"] for p in cr["gated_pages"])
            cr["rows_match_survey"] = cr["file"]["rows"] == c["parcels_survey"]
            print(state, g, c["county"], cr["file"]["rows"], c["parcels_survey"], flush=True)
            if fetched_before + fetched > MAX_TOTAL_FETCH or fetched > MAX_STATE_FETCH:
                raise Stop(f"fetched {fetched / 2**30:.2f} GB for the state; reported before continuing")
        rec["status"] = "acquired"
    except Stop as e:
        rec["status"] = "stopped"
        rec["stop"] = str(e)
    rec["finished_at"] = _now()
    rec["bytes_fetched"] = sum(p.get("bytes", 0) for c in rec["counties"].values() for p in c["pages"] + c["gated_pages"])
    rec["pages"] = sum(len(c["pages"]) + len(c["gated_pages"]) for c in rec["counties"].values())
    rec["rows"] = sum((c.get("file") or {}).get("rows", 0) for c in rec["counties"].values())
    rec["bytes_stored"] = sum((c.get("file") or {}).get("bytes", 0) + (c.get("gated_file") or {}).get("bytes", 0)
                              for c in rec["counties"].values())
    return rec


def _record_rule(rule: dict):
    """The residential test for a record: the D-042 clause where the state has one, else the fixed use-text rule."""
    if "where" in rule:
        return clause_fn(rule["where"])
    inc, exc = re.compile(rule["include"]), re.compile(rule["exclude"])
    fields, imp = rule.get("text_fields") or [rule["field"]], rule.get("improved_field")

    def ok(r: dict) -> bool:
        t = " | ".join(r.get(f) or "" for f in fields)
        if not inc.search(t) or exc.search(t):
            return False
        if imp:
            v = r.get(imp) or ""
            return bool(re.fullmatch(r"-?\d+(\.\d+)?", v)) and float(v) > 0
        return True
    return ok


def _publishes(geoid: str, field: str, share: float = 0.01) -> bool:
    """E-187 amendment 2: the county's layer publishes building values when at least 1% of its records carry one above 0."""
    e192_closed.refuse_geoid(geoid, "_publishes")  # D-394
    n = k = 0
    with gzip.open(DATA / geoid / "parcels.csv.gz", "rt", newline="") as f:
        for row in csv.DictReader(f):
            n += 1
            v = row.get(field) or ""
            k += bool(re.fullmatch(r"-?\d+(\.\d+)?", v)) and float(v) > 0
    return n > 0 and k / n >= share


def sanity_state(state: str) -> dict:
    """D-042 by county on the records: residential parcels against ACS 1-unit homes x k, within 25%."""
    import polars as pl
    e192_closed.refuse_state(state, "sanity_state")  # D-394: refused before any record is opened
    m = json.loads(MS_MANIFEST.read_text())["states"][state]
    acs = pl.read_parquet(ROOT / "data/processed/acs5_housing.parquet")
    acs = {g: (d, t) for g, d, t in zip(acs["geoid"], acs["units_1_detached"], acs["units_1_attached"])}
    out = {}
    for g, c in m["counties"].items():
        if not c.get("file"):
            continue
        rule = ms_rule(state, g)
        if MS_AMEND2.exists() and state in json.loads(MS_AMEND2.read_text())["rule"]["states"] and rule.get("improved_field"):
            rule = {**rule, "building_values_published": _publishes(g, rule["improved_field"])}
            if not rule["building_values_published"]:
                rule.pop("improved_field")
        ok = _record_rule(rule)
        single = rule["definition"] != "single_family_detached"
        n = total = 0
        with gzip.open(DATA / g / "parcels.csv.gz", "rt", newline="") as f:
            for row in csv.DictReader(f):
                total += 1
                n += ok(row)
        d, t = acs[g]
        homes, k = (d + t, 0.98) if single else (d, 0.930)
        ratio = n / (homes * k)
        out[g] = {"residential_parcels": n, "records": total, "acs_homes": homes, "k": k, "ratio": round(ratio, 4),
                  "status": "pass" if abs(ratio - 1) <= 0.25 else "flagged",
                  **({"building_values_published": rule["building_values_published"]} if "building_values_published" in rule else {}),
                  "rule": ("E-187 amendments 1 and 2" if "building_values_published" in rule else "E-187 amendment 1") if MS_AMEND.exists() and state in json.loads(MS_AMEND.read_text())["rules"] else "registration",
                  **({"approximate": rule["basis"]} if "include" in rule else {})}
    return out


# --------------------------------------------------------------------------- the D-042 sanity check on the records


def sanity(geoid: str) -> dict:
    """Residential parcels by the audit's clause against ACS homes x k (D-042), within 25% (plan section 10)."""
    e192_closed.refuse_geoid(geoid, "sanity")  # D-394
    audit = {r["geoid"]: r for r in json.loads(AUDIT.read_text())["counties"]}[geoid]
    c = audit["candidates"][audit["chosen"]]
    ok = clause_fn(c["residential_clause"]["where"])
    n = total = 0
    with gzip.open(DATA / geoid / "parcels.csv.gz", "rt", newline="") as f:
        for row in csv.DictReader(f):
            total += 1
            n += ok(row)
    s = c["sanity"]
    ratio = n / (s["acs_homes"] * s["k"])
    out = {"residential_parcels": n, "records": total, "audit_residential": c["counts"]["residential"], "audit_total": c["counts"]["total"],
           "acs_homes": s["acs_homes"], "acs_measure": s["acs_measure"], "acs_vintage": s["acs_vintage"], "k": s["k"],
           "ratio": round(ratio, 4), "status": "pass" if abs(ratio - 1) <= 0.25 else "flagged"}
    if out["status"] == "flagged" and s.get("explained"):
        out["explained"] = s["explained"]
    return out


def _load_manifest() -> dict:
    if MANIFEST.exists():
        return json.loads(MANIFEST.read_text())
    return {"description": "Part C record-level parcel acquisition (D-304; docs/ACCURACY-PARTC-PLAN.md section 10). Records are local under "
                           "data/partc_parcels/ (git-ignored) and never committed; this file lists rows, field names, bytes and SHA-256 only. "
                           "Year-built pages are kept out of the release archive and read only through pipeline.partc_parcels.read_year_built().",
            "decision": "D-304", "draft_registration": "validation/accuracy/partC_registration_DRAFT.json", "window_start": WINDOW_START,
            "counties": {}}


def main(argv: list[str]) -> int:
    cmd = argv[0] if argv else ""
    m = _load_manifest()
    if cmd == "acquire":
        for g in argv[1:] or list(plan()):
            rec = acquire(g)
            m["counties"][g] = rec
            MANIFEST.write_text(json.dumps(m, indent=1) + "\n")
            print(rec["county"], rec["status"], rec.get("stop", ""), (rec.get("file") or {}).get("rows"), rec["requests"], rec["bytes_fetched"], flush=True)
        return 0
    if cmd == "sanity":
        for g, rec in m["counties"].items():
            if rec.get("status") == "acquired":
                rec["sanity"] = sanity(g)
                print(rec["county"], rec["sanity"]["ratio"], rec["sanity"]["status"], rec["sanity"]["residential_parcels"], rec["sanity"]["audit_residential"])
        MANIFEST.write_text(json.dumps(m, indent=1) + "\n")
        return 0
    if cmd == "acquire-states":  # D-306: the added states, after the E-187 draft registration was pushed
        ms = json.loads(MS_MANIFEST.read_text()) if MS_MANIFEST.exists() else {
            "description": "Part C record-level acquisition for the states added by the D-306 survey (docs/ACCURACY-PARTC-MULTISTATE-PLAN.md "
                           "section 4). Records are local under data/partc_parcels/ (git-ignored) and never committed; this file lists "
                           "rows, field names, bytes and SHA-256 only. Year-built pages are kept out of the release archive and read only "
                           "through pipeline.partc_parcels.read_year_built().",
            "decision": "D-306", "draft_registration": "validation/accuracy/partC_multistate_registration_DRAFT.json",
            "window_start": WINDOW_START, "states": {}}
        import fcntl
        for st in argv[1:] or list(ms_plan()):
            if MS_MANIFEST.exists():
                ms = json.loads(MS_MANIFEST.read_text())
            before = sum(r.get("bytes_fetched", 0) for k, r in ms["states"].items() if k != st)
            rec = acquire_state(st, before, ms["states"].get(st))
            with open(DATA / ".multistate_manifest.lock", "w") as lk:  # states may run in parallel (one host each)
                fcntl.flock(lk, fcntl.LOCK_EX)
                if MS_MANIFEST.exists():
                    ms = json.loads(MS_MANIFEST.read_text())
                ms["states"][st] = rec
                MS_MANIFEST.write_text(json.dumps(ms, indent=1) + "\n")
            print(st, rec["status"], rec.get("stop", ""), rec["rows"], rec["pages"], rec["bytes_fetched"], flush=True)
        return 0
    if cmd == "sanity-states":
        ms = json.loads(MS_MANIFEST.read_text())
        for st, rec in ms["states"].items():
            if rec.get("counties"):
                san = sanity_state(st)
                for g, v in san.items():
                    rec["counties"][g]["sanity"] = v
                print(st, sum(v["status"] == "pass" for v in san.values()), "pass of", len(san))
        MS_MANIFEST.write_text(json.dumps(ms, indent=1) + "\n")
        return 0
    raise SystemExit("usage: python -m pipeline.partc_parcels acquire [geoid ...] | sanity | acquire-states [ST ...] | sanity-states")


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
