"""E-192 (F2) count tool: measured room shares in the evidence counties by count queries only (D-391; registration
validation/registrations/e192_registration.json, reader).

What:   Three commands.
        codemap   (offline) fixes each state's residential clause, lot-area field and county field from the layer
                  metadata (fields and types, as read through the guard in D-389) and the use field's value list,
                  by the rules below, written now; writes validation/accuracy/e192/code_maps.json. No count.
        score     the scoring run. It calls pipeline.scoring_unlock.require_scoring_unlock first and refuses without
                  it; refuses if a start marker or result exists anywhere in history; turns the release archive off;
                  writes and pushes the start marker; then for each first-set county and threshold runs two count
                  queries (returnCountOnly=true, f=json, a where clause and nothing else: no record, geometry, owner or
                  address field), through pipeline.http.open_url (terms, robots and bandwidth guard); records each
                  query's URL, UTC time and response; scores with tools/f2_score.py; writes, commits and pushes the
                  result. With --stub FILE (the dry run only) the same path answers from a synthetic county file and
                  no request leaves the process.
        dry-run   guard G-F: the whole scoring path in a throwaway clone of HEAD with its own bare remote (branch
                  tracking phase3/cross-validation, hooks with gitleaks, a review record and an unlock that exist only
                  there), on the synthetic county file (seed 192); writes validation/accuracy/e192/dry_run.json.
        Queries per county c and threshold T (acres): usable = <county c> AND <residential clause> AND <area> > 0;
        at_least = the same AND <area> >= T. Thresholds come from validation/accuracy/e192/model_ranges.json
        (the model's smallestLotForAdu at the bills' setbacks, and 0.115 acre).
Rules (fixed before any count, D-391): the residential clause is the use field's values that name residential use
        for one dwelling (single family, one unit, a detached house) and none that name two or more units, apartments,
        condominiums, townhouses or townhomes, attached homes, mobile or manufactured homes or trailers, seasonal or
        recreational use, vacant land (V Land) or unimproved land, farms, or commercial, industrial, exempt or public use;
        a bare "Residential" or "Homestead" value counts only where the layer has no value naming a unit count; a value naming exactly one dwelling
        unit in other words ("single unit", "single res unit", "1 unit", "Res 1") is taken with its land-cover
        combinations, and a value naming no unit count ("Res X-Tra Full Homestead") is not (D-393). MN: area acres_poly, use useclass1, county co_code
        (MN county code k is FIPS 27 + (2k - 1), the state's alphabetical numbering, or the 5-digit FIPS where the
        field's value list holds that form; the distinct-values read of 2026-11-11 holds the 5-digit FIPS); NC: area gisacres, use parusedesc,
        county stcntyfips. The use field's value list is the one input still to read (one distinct-values query per
        layer, through the guard, no counts, recorded before the dry run that precedes scoring).
Usage:  uv run --frozen python tools/f2_room_counts.py codemap --state MN --metadata META.json --values VALUES.json
        uv run --frozen python tools/f2_room_counts.py values --state MN --field useclass1   (metadata stage, no count)
        uv run --frozen python tools/f2_room_counts.py score [--stub SYNTHETIC.json]   (--stub: the dry run's clone only)
        uv run --frozen python tools/f2_room_counts.py dry-run --registration DRAFT.json [--keep]
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlsplit

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

EXPERIMENT = "E-192"
REGISTRATION = "validation/registrations/e192_registration.json"
UNLOCK = "validation/accuracy/e192_scoring_unlock.json"
STARTED = "validation/accuracy/e192_scoring_started.json"
RESULT = "validation/accuracy/e192/result.json"
CODE_MAPS = "validation/accuracy/e192/code_maps.json"
MODEL = "validation/accuracy/e192/model_ranges.json"
DRY_RUN = "validation/accuracy/e192/dry_run.json"
SYNTHETIC = "validation/accuracy/e192/dry_run/synthetic_counts.json"
INTEGRATION = "phase3/cross-validation"
LAYERS = {
    "MN": {"fips": "27", "url": "https://enterprise.gisdata.mn.gov/aghost/rest/services/us_mn_state_mngeo/plan_parcels_open/FeatureServer/1",
           "area": "acres_poly", "use": "useclass1", "county": "co_code", "county_form": "mn_code"},
    "NC": {"fips": "37", "url": "https://services.nconemap.gov/secure/rest/services/NC1Map_Parcels/MapServer/1",
           "area": "gisacres", "use": "parusedesc", "county": "stcntyfips", "county_form": "fips5"},
}
SINGLE = re.compile(r"\b(single[ -]?family|one[ -]family|1[ -]?(unit|family|fam)|single[ -]?(res(id(ential)?)?[ -]?)?unit|sfr|sfd|detached|res(idential)?\s*1\b)", re.I)
# D-393 (coordinator, 2026-11-11): a value naming exactly one dwelling unit in other words ("single unit", "single res unit")
# is taken with its land-cover combinations; a value that names no unit count ("Res X-Tra Full Homestead") is not.
UNIT_COUNT = re.compile(r"\b\d+\s*(-\s*\d+\s*)?(unit|family|fam)s?\b|\bsingle[ -]?family\b|\bone[ -]family\b|\bmulti\w*|\bduplex|\btriplex", re.I)
BARE = re.compile(r"^\s*(res(idential)?|homestead)\s*$", re.I)
NOT_SINGLE = re.compile(r"\b(2|3|4|two|three|four|multi|duplex|triplex|quad|apart|apt|condo|town ?house|town ?home|row ?house|attached|"
                        r"mobile|manufactured|trailer|seasonal|recreation|cabin|vacant|v land|unimproved|land only|farm|agric|"
                        r"commercial|industrial|exempt|public|church|school|utility|mixed)\w*", re.I)
CODE_ONLY_PARAMS = {"where", "returnCountOnly", "f"}
QUERY_LOG = "validation/accuracy/e192/query_log.json"
MAX_GET = 1800  # a longer count query goes as a POST form to the same endpoint (ArcGIS query endpoints accept POST)
TRIES = 3       # identical request retried on a 5xx or a timeout, each try logged


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def _git(root: Path, *a: str, check: bool = False) -> subprocess.CompletedProcess:
    p = subprocess.run(["git", "-C", str(root), *a], capture_output=True, text=True)
    if check and p.returncode:
        raise SystemExit(f"git {' '.join(a)} failed:\n{p.stderr[-2000:]}")
    return p


# --------------------------------------------------------------------------------------------- code maps


def residential_values(values: list[str]) -> tuple[list[str], list[str]]:
    """The use-field values the residential clause takes (rules above), and the rest."""
    has_units = any(UNIT_COUNT.search(v or "") for v in values)
    take = [v for v in values if v and not NOT_SINGLE.search(v) and (SINGLE.search(v) or (not has_units and BARE.match(v)))]
    return sorted(set(take)), sorted(set(values) - set(take))


def county_value(state: str, geoid: str, county_values: list[str] | None = None) -> str:
    """The county field's value for a county FIPS (MN: co_code k with 27 + (2k - 1), or the 5-digit FIPS where the
    field's value list holds that form, as the 2026-11-11 read showed; NC: the 5-digit FIPS)."""
    form = LAYERS[state]["county_form"]
    if form == "fips5":
        return geoid
    k = (int(geoid[2:]) + 1) // 2
    cands = list(dict.fromkeys([f"{k}", f"{k:02d}", f"{k:03d}", geoid]))
    if county_values is not None:
        hit = [c for c in cands if c in county_values]
        if len(hit) != 1:
            raise SystemExit(f"f2 codemap: county {geoid}: code {k} not found exactly once in the county field's values")
        return hit[0]
    return f"{k:02d}"  # without the value list (the dry run's synthetic map): two digits


def codemap(state: str, metadata: dict, use_values: list[str], county_values: list[str] | None, counties: list[str]) -> dict:
    lay = LAYERS[state]
    fields = {f["name"]: f["type"] for f in metadata.get("fields", [])}
    for key, want in (("area", "esriFieldTypeDouble"), ("use", "esriFieldTypeString"), ("county", "esriFieldTypeString")):
        if fields.get(lay[key]) != want:
            raise SystemExit(f"f2 codemap: {state} layer field {lay[key]} is {fields.get(lay[key])}, not {want}")
    take, rest = residential_values(use_values)
    if not take:
        raise SystemExit(f"f2 codemap: {state}: no use value names single-family residential use")
    q = lambda v: "'" + v.replace("'", "''") + "'"
    return {"state": state, "layer": lay["url"], "area_field": lay["area"], "use_field": lay["use"], "county_field": lay["county"],
            "residential_clause": f"{lay['use']} IN ({', '.join(q(v) for v in take)})", "residential_values": take, "other_values": rest,
            "county_values": {c: county_value(state, c, county_values) for c in counties}}


# --------------------------------------------------------------------------------------------- queries


def count_request(layer: str, where: str) -> tuple[str, bytes | None]:
    """(url, body): a GET when short, else a POST form of the same three parameters to the layer's query endpoint."""
    params = urlencode({"where": where, "returnCountOnly": "true", "f": "json"})
    get = f"{layer}/query?{params}"
    req = (get, None) if len(get) <= MAX_GET else (f"{layer}/query", params.encode())
    assert_count_only(*req)
    return req


def count_url(layer: str, where: str) -> str:
    return count_request(layer, where)[0]


def assert_count_only(url: str, body: bytes | None = None) -> None:
    sp = urlsplit(url)
    if body is not None and (sp.query or not sp.path.endswith("/query")):
        raise SystemExit(f"f2 counts: refused: a POST count query goes to the query endpoint with no URL parameters: {url}")
    qs = parse_qs(body.decode() if body is not None else sp.query)
    if set(qs) != CODE_ONLY_PARAMS or qs["returnCountOnly"] != ["true"] or qs["f"] != ["json"]:
        raise SystemExit(f"f2 counts: refused: not a count-only query: {url}")


VALUES_PARAMS = {"where", "outFields", "returnDistinctValues", "returnGeometry", "f"}


def values_url(state: str, field: str) -> str:
    """One distinct-values query for a code field (no count, no record, no geometry): the use field or the county field."""
    lay = LAYERS[state]
    if field not in (lay["use"], lay["county"]):
        raise SystemExit(f"f2 values: refused: {field} is not {state}'s use or county field")
    url = f"{lay['url']}/query?" + urlencode({"where": "1=1", "outFields": field, "returnDistinctValues": "true", "returnGeometry": "false", "f": "json"})
    assert_values_only(url, state)
    return url


def assert_values_only(url: str, state: str) -> None:
    lay = LAYERS[state]
    qs = parse_qs(urlsplit(url).query)
    if (set(qs) != VALUES_PARAMS or qs["returnDistinctValues"] != ["true"] or qs["returnGeometry"] != ["false"] or qs["f"] != ["json"]
            or qs["where"] != ["1=1"] or qs["outFields"][0] not in (lay["use"], lay["county"]) or not url.startswith(lay["url"] + "/query?")):
        raise SystemExit(f"f2 values: refused: not a single code field's distinct values: {url}")


def fetch_values(state: str, field: str, out_dir: Path) -> Path:
    """Reads one code field's distinct values through the guard and records the query (metadata stage; no count)."""
    from pipeline import http, source_access
    url = values_url(state, field)
    source_access.check(url)
    utc = dt.datetime.now(dt.UTC).isoformat(timespec="seconds")
    with http.open_url(url, timeout=300) as r:
        body = r.read()
    vals = sorted({str(f["attributes"][field]) for f in json.loads(body).get("features", []) if f.get("attributes", {}).get(field) is not None})
    out = out_dir / f"values_{state}_{field}.json"
    out.write_text(json.dumps({"state": state, "field": field, "url": url, "utc": utc, "sha256": hashlib.sha256(body).hexdigest(), "values": vals}, indent=1) + "\n")
    return out


def queries(cm: dict, county: str, acres: float) -> tuple[tuple[str, bytes | None], tuple[str, bytes | None]]:
    base = f"{cm['county_field']} = '{cm['county_values'][county]}' AND {cm['residential_clause']} AND {cm['area_field']} > 0"
    return count_request(cm["layer"], base), count_request(cm["layer"], f"{base} AND {cm['area_field']} >= {acres:.5f}")


def real_fetcher(root: Path):
    """The scoring run's fetch: the scoring unlock is checked again before every request (allowed after the reviewed
    commit: the start marker only), then pipeline.http.open_url (guard, robots, bandwidth)."""
    from pipeline import http, scoring_unlock

    def fetch(req: tuple[str, bytes | None]) -> bytes:
        url, body = req
        assert_count_only(url, body)
        scoring_unlock.require_scoring_unlock(UNLOCK, experiment=EXPERIMENT, allowed_after=(STARTED,), root=root)
        hdr = {"Content-Type": "application/x-www-form-urlencoded"} if body is not None else None
        with http.open_url(url, timeout=300, data=body, extra_headers=hdr) as r:
            return r.read()
    return fetch


RETRY_AFTER_CAP = 120.0  # seconds: the longest Retry-After the scorer honours before its next identical try


class RateLimited(RuntimeError):
    """HTTP 429 still answered after the last try: the run stops (a hard stop), never a dropped county."""


class RetryableBody(RuntimeError):
    """A 200 answer that is not a count: a non-JSON body or an in-body error with code 500 or more."""


class FailedBody(RuntimeError):
    """A 200 answer with an in-body error below 500: not retried; the county is dropped for that threshold."""


def parse_count(body: bytes) -> int | None:
    try:
        doc = json.loads(body)
    except ValueError as e:
        raise RetryableBody(f"not JSON: {body[:120]!r}") from e
    if isinstance(doc, dict) and isinstance(doc.get("error"), dict):
        code = doc["error"].get("code")
        if isinstance(code, int) and code >= 500:
            raise RetryableBody(f"in-body error {code}")
        raise FailedBody(f"in-body error {code}")
    n = doc.get("count") if isinstance(doc, dict) else None
    return n if isinstance(n, int) else None


def _retryable(e: BaseException) -> bool:
    import urllib.error
    if isinstance(e, RetryableBody):
        return True
    if isinstance(e, urllib.error.HTTPError):
        return e.code >= 500 or e.code == 429
    if isinstance(e, (TimeoutError, ConnectionError)):  # socket.timeout is TimeoutError; resets are ConnectionError
        return True
    if any(c.__name__ in ("IncompleteRead", "RemoteDisconnected") for c in type(e).__mro__):  # http.client, by name
        return True
    return isinstance(e, urllib.error.URLError) and isinstance(e.reason, (TimeoutError, ConnectionError))


def stub_fetch(synthetic: dict):
    """The dry run's count service: ArcGIS REST {"count": n} answers from the synthetic county file (GET or POST)."""
    def fetch(req: tuple[str, bytes | None]) -> bytes:
        url, body = req
        assert_count_only(url, body)
        where = parse_qs(body.decode() if body is not None else urlsplit(url).query)["where"][0]
        c = re.search(r"= '([^']+)'", where).group(1)
        geoid = synthetic["by_county_value"][c]
        at = re.search(r">= ([0-9.]+)$", where)
        row = synthetic["counties"][geoid]
        n = row["usable"] if not at else row["at_least"][f"{float(at.group(1)):.5f}"]
        return json.dumps({"count": n}).encode()
    return fetch


def _hard_stops() -> tuple[type, ...]:
    from pipeline.bandwidth import BandwidthStop
    from pipeline.scoring_unlock import ScoringRefused
    from pipeline.source_access import AccessRefused, RobotsUnavailable
    return (AccessRefused, RobotsUnavailable, BandwidthStop, ScoringRefused, RateLimited)


HARD_STOPS = _hard_stops()


def stub_origin_problem(root: Path) -> str | None:
    """None when origin is the dry run's local bare repository (a folder named remote.git inside a temporary folder
    named e192-dry-run-*); else why --stub is refused here."""
    o = _git(root, "remote", "get-url", "origin").stdout.strip()
    p = Path(o)
    tmp = Path(tempfile.gettempdir()).resolve()
    if not o or "://" in o or ":" in o.split("/")[0] or not p.is_dir():
        return f"origin {o!r} is not a local folder"
    p = p.resolve()
    if p.name != "remote.git" or not p.parent.name.startswith("e192-dry-run-") or tmp not in p.parents:
        return f"origin {p} is not the dry run's bare repository under {tmp}/e192-dry-run-*"
    if _git(p, "rev-parse", "--is-bare-repository").stdout.strip() != "true":
        return f"origin {p} is not a bare repository"
    return None


def access_precheck(code_maps: dict, model: dict) -> list[str]:
    """Before the start marker: every first-set county's count URLs (both thresholds) through source_access.check (terms
    basis, robots, the AI-agent rule). Any refusal stops the run before anything is written."""
    from pipeline import bandwidth, source_access
    thr = (model["thresholds"]["adu"]["acres"], model["thresholds"]["mm"]["acres"])
    out, seen = [], set()
    for county in sorted(model["sets"]["first_set"]):
        cm = next(m for m in code_maps["states"].values() if county in m["county_values"])
        for acres in thr:
            for url, body in queries(cm, county, acres):
                key = f"{url} {(body or b'').decode()}"
                if key not in seen:  # the usable-parcel query is shared by both thresholds
                    seen.add(key)
                    basis = source_access.check(url)
                    bandwidth.meter().gate(url, bandwidth.current_source())  # schedule, budget and caps, before anything is written
                    out.append(f"{key}: {basis}")
    return out


def _retry_after(e: BaseException) -> float:
    try:
        return max(0.0, min(RETRY_AFTER_CAP, float((getattr(e, "headers", None) or {}).get("Retry-After", 1))))
    except (TypeError, ValueError):
        return 1.0


def _is_429(e: BaseException) -> bool:
    import urllib.error
    return isinstance(e, urllib.error.HTTPError) and e.code == 429


def run_counts(fetch, code_maps: dict, model: dict, log_path: Path | None = None, sleep=None) -> dict:
    """Two count requests per county and threshold; a 5xx or a timeout is retried with the identical request up to
    TRIES times, each try logged; a guard refusal or bandwidth stop ends the run (never a dropped county); any other
    failure drops the county for that threshold. The full query log is written to log_path in a finally block, so a
    stop leaves it behind."""
    import time
    sleep = sleep or time.sleep
    thr = {"adu": model["thresholds"]["adu"]["acres"], "mm": model["thresholds"]["mm"]["acres"]}
    counts, log, stopped = {}, [], None
    try:
        for county in sorted(model["sets"]["first_set"]):
            cm = next(m for m in code_maps["states"].values() if county in m["county_values"])
            counts[county] = {}
            for t, acres in thr.items():
                got = {}
                for name, req in zip(("usable", "at_least"), queries(cm, county, acres)):
                    got[name] = None
                    for attempt in range(1, TRIES + 1):
                        entry = {"url": req[0], "method": "POST" if req[1] is not None else "GET", **({"body": req[1].decode()} if req[1] is not None else {}),
                                 "utc": dt.datetime.now(dt.UTC).isoformat(timespec="seconds"), "try": attempt}
                        body = b""
                        try:
                            body = fetch(req)
                            n = parse_count(body)
                        except HARD_STOPS as e:
                            log.append(entry | {"error": f"hard stop: {e}"[:300]})
                            raise
                        except Exception as e:
                            wait = _retry_after(e) if _is_429(e) and attempt < TRIES else 0.0
                            log.append(entry | {"error": f"{type(e).__name__}: {e}"[:300], "retry": _retryable(e) and attempt < TRIES,
                                                **({"retry_after_s": wait} if _is_429(e) else {}),
                                                **({"response": body.decode("utf-8", "replace")[:300]} if body else {})})
                            if _retryable(e) and attempt < TRIES:
                                if wait:
                                    sleep(wait)  # the host's Retry-After, capped
                                continue
                            if _is_429(e):
                                raise RateLimited(f"HTTP 429 after {TRIES} tries: {req[0][:200]}") from e
                            break
                        got[name] = n
                        log.append(entry | {"response": body.decode("utf-8", "replace")[:500], "sha256": hashlib.sha256(body).hexdigest()})
                        break
                counts[county][t] = got
    except BaseException as e:
        stopped = f"{type(e).__name__}: {e}"[:500]
        raise
    finally:
        if log_path is not None:
            log_path.parent.mkdir(parents=True, exist_ok=True)
            log_path.write_text(json.dumps({"experiment": EXPERIMENT, "stopped": stopped, "queries": log}, indent=1) + "\n")
    return {"counts": counts, "queries": log, "thresholds_acres": thr}


# --------------------------------------------------------------------------------------------- score


def refresh_history(root: Path) -> None:
    """git fetch origin first, so a marker or result pushed from another checkout is seen; a failed fetch refuses."""
    f = _git(root, "fetch", "-q", "origin")
    if f.returncode:
        raise SystemExit(f"f2 score: refused: git fetch origin failed, so the scored-once check cannot be trusted\n{f.stderr[-500:]}")


def marker_in_history(root: Path) -> bool:
    for p in (STARTED, RESULT):
        r = _git(root, "log", "--all", "--format=%H", "--", p)
        if r.returncode == 0 and r.stdout.strip():
            return True
    return False


def commit_push(root: Path, files: list[str], msg: str) -> str:
    branch = _git(root, "symbolic-ref", "--short", "HEAD", check=True).stdout.strip()
    _git(root, "add", "--", *files, check=True)
    c = subprocess.run(["git", "-C", str(root), "commit", "-q", "-m", msg], capture_output=True, text=True)
    if c.returncode:
        raise SystemExit(f"f2 score: commit failed; nothing further done\n{(c.stdout + c.stderr)[-2000:]}")
    head = _git(root, "rev-parse", "HEAD", check=True).stdout.strip()
    p = _git(root, "push", "-q", "origin", f"HEAD:refs/heads/{branch}")
    if p.returncode:
        raise SystemExit(f"f2 score: push of {head} failed; nothing further done\n{p.stderr[-2000:]}")
    return head


def score_cmd(root: Path, stub: str | None) -> dict:
    from pipeline import scoring_unlock
    if stub and (why := stub_origin_problem(root)):
        raise SystemExit(f"f2 score: refused: --stub runs only inside the dry run's throwaway clone ({why})")
    info = scoring_unlock.require_scoring_unlock(UNLOCK, experiment=EXPERIMENT, allowed_after=(STARTED,), root=root)  # refuses without it
    refresh_history(root)
    if marker_in_history(root):
        raise SystemExit("f2 score: refused: E-192 has a start marker or result in history (scored once)")
    os.environ["GLASSBOX_ARCHIVE"] = "0"  # the scoring run never writes the release archive
    from pipeline import release_archive
    if release_archive.enabled():
        raise SystemExit("f2 score: refused: the release archive is not off")
    code_maps = json.loads((root / CODE_MAPS).read_text())
    model = json.loads((root / MODEL).read_text())
    if stub:
        access = ["stub: no request leaves the process (dry run)"]
    else:
        try:
            access = access_precheck(code_maps, model)
        except HARD_STOPS as e:
            raise SystemExit(f"f2 score: refused before the start marker: {e}") from e
    (root / STARTED).write_text(json.dumps({"experiment": EXPERIMENT, "unlock": info, "started_utc": dt.datetime.now(dt.UTC).isoformat(timespec="seconds"),
                                            "code_maps_sha256": sha(root / CODE_MAPS), "model_ranges_sha256": sha(root / MODEL), "stub": bool(stub), "access_check": access}, indent=1) + "\n")
    marker = commit_push(root, [STARTED], "E-192 start marker: the one scoring run has started (scored once; tools/f2_room_counts.py)")  # the operator's commit
    try:
        fetch = stub_fetch(json.loads(Path(stub).read_text())) if stub else real_fetcher(root)
        got = run_counts(fetch, code_maps, model, root / QUERY_LOG)
        import importlib.util
        spec = importlib.util.spec_from_file_location("f2_score", root / "tools/f2_score.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        readings = mod.score(got["counts"], model)
        res = {"experiment": EXPERIMENT, "stub": bool(stub), "start_marker": {"commit": marker}, "unlock": info,
               "release_archive": "off (GLASSBOX_ARCHIVE=0, set and checked by the scorer)", **got, "readings": readings}
        (root / RESULT).parent.mkdir(parents=True, exist_ok=True)
        (root / RESULT).write_text(json.dumps(res, indent=1) + "\n")
    except BaseException as e:
        # stopped after the marker (a guard stop, a scorer error, anything): the query log as far as it got and a
        # "stopped" result are committed and pushed, and the marker keeps any rerun refused (scored once)
        (root / RESULT).parent.mkdir(parents=True, exist_ok=True)
        if not (root / QUERY_LOG).exists():
            (root / QUERY_LOG).write_text(json.dumps({"experiment": EXPERIMENT, "stopped": f"{type(e).__name__}: {e}"[:500], "queries": []}, indent=1) + "\n")
        (root / RESULT).write_text(json.dumps({"experiment": EXPERIMENT, "stub": bool(stub), "start_marker": {"commit": marker}, "unlock": info,
                                               "stopped": f"{type(e).__name__}: {e}"[:500], "readings": None}, indent=1) + "\n")
        commit_push(root, [RESULT, QUERY_LOG], f"E-192 stopped after the start marker ({type(e).__name__}); scored once, not rerun")
        raise
    commit_push(root, [RESULT, QUERY_LOG], f"E-192 scored once{' (stub)' if stub else ''}: {readings['result']}")
    return res


# --------------------------------------------------------------------------------------------- synthetic file and dry run


def synthetic(model: dict, seed: int = 192) -> dict:
    """Synthetic counts for the first-set counties (seed 192): usable parcels and parcels at or above each threshold.
    Not a measurement; never read as one."""
    r = random.Random(seed)
    out, by = {}, {}
    thr = [model["thresholds"]["adu"]["acres"], model["thresholds"]["mm"]["acres"]]
    for c in sorted(model["sets"]["first_set"]):
        usable = r.randint(200, 60_000)
        s_mm = r.uniform(0.7, 1.0)
        s_adu = s_mm * r.uniform(0.85, 1.0)
        out[c] = {"usable": usable, "at_least": {f"{thr[0]:.5f}": round(usable * s_adu), f"{thr[1]:.5f}": round(usable * s_mm)}}
        by[county_value("MN", c, sorted(model["sets"]["first_set"]))] = c  # the layer's real 5-digit county codes
    nc = sorted(model["sets"]["second_set"])[0]  # one North Carolina county: the long clause's POST path (fail-path layer)
    out[nc] = {"usable": 1000, "at_least": {f"{thr[0]:.5f}": 800, f"{thr[1]:.5f}": 900}}
    by[nc] = nc
    return {"what": "SYNTHETIC counts for the E-192 dry run (seed 192); not a measurement", "seed": seed, "counties": out, "by_county_value": by}


NC_SYNTHETIC_VALUES = [f"SINGLE FAMILY RESIDENTIAL {k}" for k in ("CLASS A", "CLASS B", "CLASS C", "LAKEFRONT", "WATERFRONT", "SUBDIVISION", "ACREAGE",
                       "RURAL", "URBAN", "GOLF COURSE", "MOUNTAIN", "COASTAL", "HISTORIC", "NEW CONSTRUCTION", "IMPROVED")] * 1
NC_SYNTHETIC_VALUES += [f"{v} {n}" for v in ("SFR", "SINGLE FAMILY") for n in range(1, 40)] + ["DUPLEX", "MOBILE HOME", "COMMERCIAL"]
NC_SYNTHETIC_VALUES += [f"SINGLE FAMILY TRACT {a}{b}" for a in "ABCDEFGH" for b in "KLMNPQRS"]


def synthetic_nc_code_map(model: dict) -> dict:
    """A synthetic NC code map with a long residential clause (many use values, as county-standardised layers carry),
    so the dry run exercises the POST path; the NC rules applied to synthetic metadata."""
    meta = {"fields": [{"name": "gisacres", "type": "esriFieldTypeDouble"}, {"name": "parusedesc", "type": "esriFieldTypeString"}, {"name": "stcntyfips", "type": "esriFieldTypeString"}]}
    return codemap("NC", meta, NC_SYNTHETIC_VALUES, None, [sorted(model["sets"]["second_set"])[0]])


def synthetic_code_maps(model: dict) -> dict:
    """The dry run's code map: the MN rules applied to synthetic metadata and a synthetic value list."""
    meta = {"fields": [{"name": "acres_poly", "type": "esriFieldTypeDouble"}, {"name": "useclass1", "type": "esriFieldTypeString"}, {"name": "co_code", "type": "esriFieldTypeString"}]}
    values = ["Res 1 unit", "Residential", "Res 2-3 units", "Apartment", "Commercial", "Seasonal Res Rec", "Farm", "Vacant Land"]
    cm = codemap("MN", meta, values, sorted(model["sets"]["first_set"]), sorted(model["sets"]["first_set"]))  # 5-digit co_code, as the layer reads
    return {"what": "SYNTHETIC code map for the E-192 dry run: the fixed rules on a synthetic value list", "states": {"MN": cm}}


def post_through_open_url(reqs, synthetic: dict) -> tuple[list[int | None], list[bytes]]:
    """The dry run's end-to-end POST check: a local count service on localhost (an RFC 2606 test host the guard admits)
    answers ArcGIS-style count POSTs from the synthetic file; each request goes through pipeline.http.open_url(data=...)
    exactly as the scoring run sends it, with only the scheme and host swapped for the local service."""
    import threading
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    from pipeline import http
    answer = stub_fetch(synthetic)
    posted: list[bytes] = []

    class H(BaseHTTPRequestHandler):
        def do_POST(self):  # noqa: N802 (http.server's name)
            body = self.rfile.read(int(self.headers["Content-Length"]))
            posted.append(body)
            out = answer((f"https://stub{self.path}", body))
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(out)))
            self.end_headers()
            self.wfile.write(out)

        def log_message(self, *a):
            pass
    srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    counts = []
    try:
        for url, body in reqs:
            local = f"http://localhost:{srv.server_address[1]}{urlsplit(url).path}"
            with http.open_url(local, timeout=30, data=body, extra_headers={"Content-Type": "application/x-www-form-urlencoded"}) as r:
                counts.append(parse_count(r.read()))
    finally:
        srv.shutdown()
        srv.server_close()
    return counts, posted


def dry_run(root: Path, registration: Path, keep: bool = False) -> dict:
    if _git(root, "status", "--porcelain", "--untracked-files=no").stdout.strip():
        raise SystemExit("f2 dry-run: commit first (the dry run clones HEAD)")
    head = _git(root, "rev-parse", "HEAD", check=True).stdout.strip()
    branch = "e192-dry-run"
    tmp = Path(tempfile.mkdtemp(prefix="e192-dry-run-"))
    steps: list[dict] = []

    def step(name: str, ok: bool, detail: str = "") -> None:
        steps.append({"step": name, "ok": ok, **({"detail": detail[-500:]} if detail else {})})
        if not ok:
            raise SystemExit(f"f2 dry-run: step {name} failed\n{detail[-3000:]}")
    try:
        bare, clone = tmp / "remote.git", tmp / "clone"
        subprocess.run(["git", "init", "-q", "--bare", str(bare)], check=True)
        subprocess.run(["git", "clone", "-q", "--no-hardlinks", str(root), str(clone)], check=True, capture_output=True)
        for link in ("node_modules", "app/node_modules"):
            if (root / link).exists():
                os.symlink((root / link).resolve(), clone / link)
        _git(clone, "checkout", "-q", "-B", branch, head, check=True)
        _git(clone, "remote", "set-url", "origin", str(bare), check=True)
        _git(clone, "config", "core.hooksPath", ".githooks", check=True)
        _git(clone, "push", "-q", "origin", f"{head}:refs/heads/{INTEGRATION}", check=True)
        _git(clone, "fetch", "-q", "origin", check=True)
        _git(clone, "branch", "-q", f"--set-upstream-to=origin/{INTEGRATION}", branch, check=True)
        step("clone, bare remote, branch tracks origin/phase3/cross-validation", True)
        model = json.loads((clone / MODEL).read_text())
        reg = json.loads(registration.read_text())
        for row in reg["guards"]["G-E"]["component_audit"]:
            row["readings"] = {k: 0.0 for k in row["readings"]}
            row["by_class"] = {"rural": 0.0, "suburban": 0.0, "urban": 0.0}
        reg["guards"]["G-F"]["dry_run_commit"] = head
        reg["status"] = "REGISTERED (dry-run clone copy with dummy G-E readings; never in the repository)"
        (clone / REGISTRATION).parent.mkdir(parents=True, exist_ok=True)
        (clone / REGISTRATION).write_text(json.dumps(reg, indent=1, ensure_ascii=False) + "\n")
        (clone / CODE_MAPS).write_text(json.dumps(synthetic_code_maps(model), indent=1) + "\n")
        coauthor = "Co-Authored-By: Claude Opus 5.5 <" + "noreply" + "@" + "anthropic.com>"
        log = clone / "docs/AI-USE-LOG.md"
        log.write_text(log.read_text() + f"| {dt.date.today().isoformat()} | Claude Code / Claude Opus 5.5 | E-192 dry run: registration copy and synthetic code map (throwaway clone) | never in the repository |\n")
        _git(clone, "add", "--", REGISTRATION, CODE_MAPS, "docs/AI-USE-LOG.md", check=True)
        c = subprocess.run(["git", "-C", str(clone), "commit", "-q", "-m", f"E-192 dry run: registration copy and code map\n\n{coauthor}\n"], capture_output=True, text=True)
        step("commit through the hooks (Rules Gate with gitleaks and the R20 lint)", c.returncode == 0, c.stdout + c.stderr)
        rc = _git(clone, "rev-parse", "HEAD", check=True).stdout.strip()
        p = _git(clone, "push", "-q", "origin", f"HEAD:refs/heads/{branch}")
        step("push to the bare remote", p.returncode == 0, p.stderr)
        from pipeline.scoring_unlock import unlock_problems
        before = unlock_problems(UNLOCK, experiment=EXPERIMENT, allowed_after=(STARTED,), root=clone)
        step("unlock refused before the review record and unlock exist", bool(before), "; ".join(before)[:400])
        refused = subprocess.run(["uv", "run", "--frozen", "python", "tools/f2_room_counts.py", "score", "--stub", str(clone / SYNTHETIC)], cwd=clone, capture_output=True, text=True)
        step("the count tool refuses to run without the scoring unlock", refused.returncode != 0 and "refused" in (refused.stdout + refused.stderr), (refused.stdout + refused.stderr)[-400:])
        (clone / "validation/reviews").mkdir(parents=True, exist_ok=True)
        (clone / f"validation/reviews/{rc}.json").write_text(json.dumps({"commit": rc, "reviewer": "DRY RUN DUMMY (throwaway clone; never in the repository)",
                                                                          "date": dt.date.today().isoformat(), "findings": [], "verdict": "cleared for scoring"}, indent=1) + "\n")
        (clone / UNLOCK).write_text(json.dumps({"experiment": EXPERIMENT, "decision": "D-391", "scoring_commit": rc, "dry_run_commit": head,
                                                "registration": REGISTRATION, "registration_sha256": sha(clone / REGISTRATION)}, indent=1) + "\n")
        log.write_text(log.read_text() + f"| {dt.date.today().isoformat()} | Claude Code / Claude Opus 5.5 | E-192 dry run: G-G review record and scoring unlock (throwaway clone) | dummy review; never in the repository |\n")
        _git(clone, "add", "--", f"validation/reviews/{rc}.json", UNLOCK, "docs/AI-USE-LOG.md", check=True)
        c = subprocess.run(["git", "-C", str(clone), "commit", "-q", "-m", f"E-192 dry run: review record and scoring unlock\n\n{coauthor}\n"], capture_output=True, text=True)
        step("review and unlock commit through the hooks", c.returncode == 0, c.stdout + c.stderr)
        p = _git(clone, "push", "-q", "origin", f"HEAD:refs/heads/{branch}")
        after = unlock_problems(UNLOCK, experiment=EXPERIMENT, allowed_after=(STARTED,), root=clone)
        step("the shared unlock accepts it", p.returncode == 0 and not after, "; ".join(after)[:400])
        env = {k: v for k, v in os.environ.items() if k != "GLASSBOX_ARCHIVE"}
        arch = clone / "data/archive"
        files_before = set(arch.rglob("*")) if arch.exists() else set()
        s = subprocess.run(["uv", "run", "--frozen", "python", "tools/f2_room_counts.py", "score", "--stub", str(clone / SYNTHETIC)], cwd=clone, capture_output=True, text=True, env=env)
        step("score on the stubbed count service: marker commit and push, count-only queries, scorer, result commit and push", s.returncode == 0, s.stdout + s.stderr)
        res = json.loads((clone / RESULT).read_text())
        files_after = set(arch.rglob("*")) if arch.exists() else set()
        def _ok(q):
            try:
                assert_count_only(q["url"], q["body"].encode() if "body" in q else None)
                return True
            except SystemExit:
                return False
        count_only = all(_ok(q) for q in res["queries"])
        step("every query count-only (where, returnCountOnly, f), with URL, UTC time and response; archive untouched; tree clean",
             count_only and all(q.get("utc") and q.get("url") for q in res["queries"]) and files_after == files_before and not _git(clone, "status", "--porcelain").stdout.strip(),
             json.dumps({"queries": len(res["queries"]), "count_only": count_only})[:300])
        nc_cm = synthetic_nc_code_map(json.loads((clone / MODEL).read_text()))
        nc = next(iter(nc_cm["county_values"]))
        reqs = queries(nc_cm, nc, json.loads((clone / MODEL).read_text())["thresholds"]["mm"]["acres"])
        nc_counts, posted = post_through_open_url(reqs, json.loads((clone / SYNTHETIC).read_text()))
        step("a North Carolina count query with a long clause goes as a POST form through pipeline.http.open_url(data=...) to a local "
             "count service (localhost) and is answered", all(r[1] is not None and "?" not in r[0] for r in reqs) and nc_counts == [1000, 900] and posted == [r[1] for r in reqs],
             json.dumps({"lengths": [len(r[1]) for r in reqs], "counts": nc_counts}))
        remote = _git(bare, "log", "--format=%s", branch).stdout
        step("marker and result are on the remote branch", "E-192 start marker" in remote and "E-192 scored once" in remote, remote[:300])
        s2 = subprocess.run(["uv", "run", "--frozen", "python", "tools/f2_room_counts.py", "score", "--stub", str(clone / SYNTHETIC)], cwd=clone, capture_output=True, text=True, env=env)
        step("a second run is refused (scored once)", s2.returncode != 0 and "refused" in (s2.stdout + s2.stderr), (s2.stdout + s2.stderr)[-300:])
        return {"experiment": EXPERIMENT, "result": "pass", "commit": head, "ran_utc": dt.datetime.now(dt.UTC).isoformat(timespec="seconds"),
                "what": "tools/f2_room_counts.py dry-run: the scoring path on the synthetic county file (seed 192) in a throwaway clone with a bare remote",
                "registration_draft_sha256": sha(registration), "model_ranges_sha256": sha(root / MODEL), "synthetic_sha256": sha(root / SYNTHETIC),
                "code_sha256": {p: sha(root / p) for p in ("tools/f2_room_counts.py", "tools/f2_score.py", "tools/f2_model_ranges.ts")},
                "dummy_result": {"queries": len(res["queries"]), "result": res["readings"]["result"],
                                 "n": {t: res["readings"]["thresholds"][t]["components"]["F2_n"]["value"] for t in ("adu", "mm")}},
                "steps": steps}
    finally:
        if not keep:
            shutil.rmtree(tmp, ignore_errors=True)


def main() -> int:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("codemap")
    c.add_argument("--state", choices=sorted(LAYERS), required=True)
    c.add_argument("--metadata", required=True)
    c.add_argument("--values", required=True, help="JSON list of the use field's values (no counts)")
    c.add_argument("--county-values", default=None, help="JSON list of the county field's values (MN)")
    s = sub.add_parser("score")
    s.add_argument("--stub", default=None, help="dry run only: answer from a synthetic county file")
    vv = sub.add_parser("values", help="metadata stage: one code field's distinct values through the guard (no count)")
    vv.add_argument("--state", choices=sorted(LAYERS), required=True)
    vv.add_argument("--field", required=True)
    sy = sub.add_parser("synthetic")
    d = sub.add_parser("dry-run")
    d.add_argument("--registration", required=True)
    d.add_argument("--keep", action="store_true")
    a = ap.parse_args()
    if a.cmd == "codemap":
        model = json.loads((ROOT / MODEL).read_text())
        counties = sorted(c for c in model["sets"]["first_set"] | model["sets"]["second_set"] if c.startswith(LAYERS[a.state]["fips"]))
        cm = codemap(a.state, json.loads(Path(a.metadata).read_text()), json.loads(Path(a.values).read_text()),
                     json.loads(Path(a.county_values).read_text()) if a.county_values else None, counties)
        doc = json.loads((ROOT / CODE_MAPS).read_text()) if (ROOT / CODE_MAPS).exists() else {"what": "E-192 code maps, fixed from layer metadata before any count (D-391)", "states": {}}
        doc["states"][a.state] = cm | {"metadata_sha256": sha(Path(a.metadata)), "values_sha256": sha(Path(a.values))}
        (ROOT / CODE_MAPS).write_text(json.dumps(doc, indent=1) + "\n")
        print(CODE_MAPS, a.state, len(cm["residential_values"]), "residential values")
    elif a.cmd == "score":
        res = score_cmd(ROOT, a.stub)
        print("E-192", res["readings"]["result"], "(stub)" if res["stub"] else "")
    elif a.cmd == "values":
        (ROOT / "validation/accuracy/e192").mkdir(parents=True, exist_ok=True)
        print(fetch_values(a.state, a.field, ROOT / "validation/accuracy/e192"))
    elif a.cmd == "synthetic":
        (ROOT / SYNTHETIC).parent.mkdir(parents=True, exist_ok=True)
        (ROOT / SYNTHETIC).write_text(json.dumps(synthetic(json.loads((ROOT / MODEL).read_text())), indent=1) + "\n")
        print(SYNTHETIC)
    else:
        rec = dry_run(ROOT, Path(a.registration), a.keep)
        (ROOT / DRY_RUN).write_text(json.dumps(rec, indent=1) + "\n")
        print(DRY_RUN, rec["result"], rec["commit"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
