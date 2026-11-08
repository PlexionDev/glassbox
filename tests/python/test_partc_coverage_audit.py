"""Part C coverage audit outputs (D-301): all 67 counties, plan §3 tiers, counts and terms only, no personal data."""

from __future__ import annotations

import json
import re
import urllib.parse
from pathlib import Path

import yaml

from pipeline import partc_coverage_audit as A

ROOT = Path(__file__).resolve().parents[2]
AUDIT = json.loads((ROOT / "validation/accuracy/partC_coverage_audit.json").read_text())
EVIDENCE = json.loads((ROOT / "validation/accuracy/partC_evidence.json").read_text())["fetches"]
EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
PHONE = re.compile(r"(?<![\d.])\(?\b[2-9]\d{2}\)?[-. ][2-9]\d{2}[-. ]\d{4}\b(?![\d.])")


def test_all_67_counties_once():
    geoids = [r["geoid"] for r in AUDIT["counties"]]
    assert len(geoids) == 67 == len(set(geoids))
    assert all(g.startswith("42") for g in geoids)
    assert sum(AUDIT["totals"].values()) == 67


def test_tiers_follow_plan_rules():
    for r in AUDIT["counties"]:
        c = r["candidates"][r["chosen"]]
        if r["tier"] in ("P1", "P2"):
            assert c["terms_class"] in ("open", "disclaimer-only") and not c.get("not_checked"), r["county"]
            assert c["fields"]["use"]["nonnull_share"] >= 0.95 and c["fields"]["lot_size"]["nonnull_share"] >= 0.90, r["county"]
            assert c["vintage"] >= A.P2_SINCE[:7], r["county"]
        if r["tier"] == "P1":
            assert all(c["fields"][t]["nonnull_share"] >= 0.90 for t in ("land_value", "building_value", "year_built")), r["county"]
            assert c["vintage"] >= A.P1_SINCE[:7], r["county"]


def test_york_and_wprdc_follow_d297():
    by = {r["county"]: r for r in AUDIT["counties"]}
    assert by["York"]["tier"] == "not usable" and "D-297, D-299" in by["York"]["reason"]
    wprdc = [c for c in by["Allegheny"]["candidates"] if "wprdc" in (c["dataset_url"] or "")]
    assert wprdc and wprdc[0]["tier"] == "not usable"


def test_quotes_short_and_no_personal_data():
    cand = yaml.safe_load((ROOT / "validation/accuracy/partC_candidates.yaml").read_text())
    rows = yaml.safe_load((ROOT / "pipeline/access_extra.yaml").read_text())["datasets"]
    for q in [c.get("terms_quote") or "" for co in cand["counties"] for c in co["candidates"]] + [r["terms_quote"] for r in rows]:
        assert len(q.split()) <= 15, q
    for f in ("partC_coverage_audit.json", "partC_evidence.json", "partC_counts.json", "partC_candidates.yaml"):
        text = (ROOT / "validation/accuracy" / f).read_text()
        assert not EMAIL.search(text) and not PHONE.search(text), f


def test_only_count_or_statistics_queries():
    """No request in the evidence can return a parcel record: ArcGIS queries are returnCountOnly or outStatistics,
    and Carto SQL is aggregate-only or LIMIT 0 (field names)."""
    for url in EVIDENCE:
        p = urllib.parse.urlparse(url)
        q = urllib.parse.parse_qs(p.query)
        if p.path.endswith("/query"):
            assert q.get("returnCountOnly") == ["true"] or "outStatistics" in q, url
        if p.hostname == "phl.carto.com":
            sql = q["q"][0]
            assert sql.endswith("LIMIT 0") or re.fullmatch(r"SELECT (count|max)\(.*", sql, re.S), url
            assert "owner" not in sql and "mailing" not in sql, url


def test_access_extra_datasets_never_clear_hosts():
    hosts = {e["host"] for e in yaml.safe_load((ROOT / "pipeline/access_extra.yaml").read_text())["hosts"]}
    assert "mapservices.pasda.psu.edu" not in hosts and "www.pasda.psu.edu" not in hosts


def test_present_conditions():
    assert A.present("year_built", {"field": "YEAR_BUILT", "type": "Integer"}) == "YEAR_BUILT > 1800"
    assert A.present("use", {"field": "LUC", "type": "Integer"}) == "LUC IS NOT NULL"
    assert A.present("lot_size", {"field": "ACRES", "type": "String"}) == "ACRES IS NOT NULL AND ACRES <> '' AND ACRES <> '0'"
    assert A.present("land_value", {"field": "a + b", "type": "numeric"}, carto=True) == "(coalesce(a, 0) + coalesce(b, 0)) > 0"


def test_d302_not_allowed_counties():
    """D-302: Allegheny, Centre, Crawford, Dauphin and Washington are not allowed for Part C; none was usable, so the
    usable list stayed at 11 counties (10 since Philadelphia was withdrawn, D-342)."""
    by = {r["county"]: r for r in AUDIT["counties"]}
    five = {"Allegheny", "Centre", "Crawford", "Dauphin", "Washington"}
    assert {c for c, r in by.items() if r["tier"] == A.NOT_ALLOWED} == five == set(AUDIT["not_allowed_d302"]["counties"])
    assert AUDIT["totals"][A.NOT_ALLOWED] == 5 and AUDIT["totals"]["P1"] + AUDIT["totals"]["P2"] == 10 == len(AUDIT["usable"])
    assert all("before the ruling: not usable" in by[c]["reason"] for c in five)
    cat = {r["id"]: r for r in json.loads((ROOT / "data-catalog/catalog.json").read_text())}
    for c in five:
        assert "D-302" in cat[f"PA-parcels-{c.lower()}"]["notes"], c


def test_d304_franklin_not_allowed():
    """D-304: Franklin is not allowed for Part C (sold under signed terms); it was not usable, so 11 counties stayed usable
    (10 since D-342)."""
    by = {r["county"]: r for r in AUDIT["counties"]}
    assert {c for c, r in by.items() if r["tier"] == A.NOT_ALLOWED_304} == {"Franklin"} == set(AUDIT["not_allowed_d304"]["counties"])
    assert "before the ruling: not usable" in by["Franklin"]["reason"] and "signed terms" in by["Franklin"]["reason"]
    assert AUDIT["totals"][A.NOT_ALLOWED_304] == 1 and len(AUDIT["usable"]) == 10
    assert sum(AUDIT["totals"].values()) == 67
    cat = {r["id"]: r for r in json.loads((ROOT / "data-catalog/catalog.json").read_text())}
    row = cat["PA-parcels-franklin"]
    assert "D-304" in row["notes"] and row["status"] == "restricted_not_used" and row["license_ok"] == "no"


def test_d342_philadelphia_not_allowed():
    """D-342: Philadelphia's OpenDataPhilly layer is out of Part C (the City's Terms of Use prohibit commercial use without
    prior written permission); its counts are removed and its dataset row is not allowed; 10 counties stay usable."""
    by = {r["county"]: r for r in AUDIT["counties"]}
    assert {c for c, r in by.items() if r["tier"] == A.NOT_ALLOWED_342} == {"Philadelphia"} == set(AUDIT["not_allowed_d342"]["counties"])
    assert "Philadelphia" not in AUDIT["usable"] and "P1 under the D-301 audit" in by["Philadelphia"]["reason"]
    assert all(c["counts"] is None for c in by["Philadelphia"]["candidates"])
    counts = json.loads((ROOT / "validation/accuracy/partC_counts.json").read_text())
    assert not any(k.startswith("42101:") for k in counts)
    rows = {r["dataset"]: r for r in yaml.safe_load((ROOT / "pipeline/access_extra.yaml").read_text())["datasets"]}
    assert rows["PA-parcels-philadelphia-opendataphilly"]["allowed"] is False and "D-342" in rows["PA-parcels-philadelphia-opendataphilly"]["ruling"]
    hosts = {e["host"] for e in yaml.safe_load((ROOT / "pipeline/access_extra.yaml").read_text())["hosts"]}
    assert "phl.carto.com" not in hosts
    cat = {r["id"]: r for r in json.loads((ROOT / "data-catalog/catalog.json").read_text())}
    for cid in ("PA-assessment-philadelphia-opa", "PA-zoning-philadelphia-base"):
        assert "D-342" in cat[cid]["notes"] and cat[cid]["license_ok"] == "no", cid
