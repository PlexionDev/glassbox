"""Fiscal inputs for every covered state (D-460 (fiscal states lane); Paul: "i need these 46 working so spin up the
agents you need to get it working").

The state table leaves sealed Montana out and every fiscal module refuses it; the bundle builder's list matches the
table; every covered state has a rates entry (rates read, or each line's reason); and every committed public inputs
file (validation/fiscal/public_inputs_<fips>.json) has the required fields, names each file's source with its SHA-256,
the source's registry access date and the file's date, and a reproduce block. No test reaches the network."""

import json
import re
from pathlib import Path

import pytest
import yaml

from pipeline import fiscal_states as FS

ROOT = Path(__file__).resolve().parents[2]
FISCAL = ROOT / "validation/fiscal"
PUBLIC = sorted(FISCAL.glob("public_inputs_*.json"))
FRAGS = ROOT / "pipeline/fiscal_rates.d"
FRAG_FILES = sorted(FRAGS.glob("*.yaml"))
SCREEN_KEYS = ("why", "note", "screen_note", "why_estimated")
# the project's banned copy words (tools/rules/config.yaml R19), matched even inside other words, plus dashes and codes
_WORDS = yaml.safe_load((ROOT / "tools/rules/config.yaml").read_text())["banned_copy_patterns"]
BANNED = re.compile("|".join([w.replace("\\b", "") for w in _WORDS] + ["[\u2013\u2014]", r"\b[DER]-\d"]), re.I)
REQUIRED = ("what", "decision", "state_fips", "state_name", "built_by", "bps_years", "counties", "state", "rates", "adu_cost",
            "files", "sources", "reproduce", "cautions")


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    """Every outbound request goes through pipeline/http.py; refuse it there."""
    from pipeline import http

    def refuse(*a, **k):
        raise AssertionError("a fiscal test tried to reach the network")
    for name in ("open_url", "fetch_bytes", "download"):
        if hasattr(http, name):
            monkeypatch.setattr(http, name, refuse)


def test_state_table_covers_every_state_but_sealed_montana():
    assert len(FS.STATES) == 51 and "30" in FS.SEALED
    assert "30" not in FS.COVERED and "30" not in FS.USPS and "30" not in FS.NAMES
    assert len(FS.COVERED) == 50 and len(FS.NEW) == 45 and "11" in FS.NEW
    assert set(FS.FIRST_FIVE) <= set(FS.COVERED) and not set(FS.FIRST_FIVE) & set(FS.NEW)


def test_every_fiscal_module_refuses_montana():
    with pytest.raises(SystemExit, match="sealed"):
        FS.check_not_sealed("30")
    from pipeline import fiscal, fiscal_inputs
    assert "30" not in fiscal.USPS and "30" not in fiscal_inputs.USPS and "30" not in fiscal_inputs.STATE_NAMES
    with pytest.raises(SystemExit, match="sealed"):
        fiscal_inputs.public_inputs("30")


def test_bundle_builder_lists_the_same_new_states():
    ts = (ROOT / "app/scripts/build-fiscal.ts").read_text()
    body = re.search(r'NEW_STATES[^=]*= \(\s*((?:"[^"]*"\s*\+?\s*)+)\)', ts).group(1)
    pairs = re.findall(r"(\d\d)([a-z]{2})", "".join(re.findall(r'"([^"]*)"', body)))
    assert [f for f, _ in pairs] == list(FS.NEW)
    assert all(FS.USPS[f] == a for f, a in pairs)
    assert "30mt" not in ts


def test_every_covered_state_has_a_rates_entry_with_rates_or_reasons():
    from pipeline.fiscal_inputs import rate_spec
    states = yaml.safe_load((ROOT / "pipeline/fiscal_rates.yaml").read_text())["states"]
    assert "30" not in states and not (FRAGS / "30.yaml").exists()
    for f in FS.COVERED:
        e = rate_spec(f)
        assert e, f"{f}: no entry in pipeline/fiscal_rates.yaml"
        assert e["name"] == FS.NAMES[f]
        assert e.get("rates") or e.get("not_read") or e.get("levies_none"), f"{f}: neither a rate nor a reason"
        for k, why in (e.get("not_read") or {}).items():
            assert isinstance(why, str) and len(why) > 40, f"{f} {k}: the reason is missing"


def test_public_inputs_cover_only_covered_states():
    got = {p.stem.split("_")[-1] for p in PUBLIC}
    assert "30" not in got
    assert got <= set(FS.COVERED)


@pytest.mark.parametrize("path", PUBLIC, ids=[p.stem for p in PUBLIC])
def test_public_inputs_fields_sources_and_dates(path):
    d = json.loads(path.read_text())
    for k in REQUIRED:
        assert k in d, f"{path.name}: {k} missing"
    f = d["state_fips"]
    assert path.name == f"public_inputs_{f}.json" and d["state_name"] == FS.NAMES[f]
    assert d["counties"] and all(g.startswith(f) and len(g) == 5 for g in d["counties"])
    assert d["reproduce"]["build"].endswith(f"--state {f} --public-only") and f"--state {f}" in d["reproduce"]["fetch"]
    assert d["files"], "no source files"
    for rec in d["files"]:
        assert re.fullmatch(r"[0-9a-f]{64}", rec["sha256"]) and rec["bytes"] > 0
        src = d["sources"][rec["source"]]
        assert re.fullmatch(r"\d{4}-\d{2}-\d{2}", src["access_date"]), f"{rec['source']}: no access date"
        assert re.fullmatch(r"\d{4}-\d{2}-\d{2}", src["files"][rec["file"]]), f"{rec['file']}: no file date"
        assert src.get("url", "").startswith("https://") and src.get("publisher")
    # national Census sources only for the inputs that do not depend on the run; a PUMS pair or the reason it is missing
    st = d["state"]
    assert st["pums"] or st["pums_not_available"]
    assert st["cog"]["population"] > 0
    # the tax rates: read, or each line's reason (never a guessed figure)
    r = d["rates"]
    assert r is not None and (r["rates"] or r.get("not_read") or r.get("levies_none"))


def test_public_inputs_hold_no_model_run_field():
    """Run-dependent values (homes, the run's value and rate, fees) are added only when the version 6 run exists."""
    for p in PUBLIC:
        d = json.loads(p.read_text())
        assert "run" not in d and "run_scenarios" not in d
        for c in d["counties"].values():
            assert not {"market_value_new_home", "property_tax_rate", "fee_per_home", "current_law_homes_five_year"} & set(c)


def _screen_texts(entry: dict):
    for r in (entry.get("rates") or {}).values():
        yield from (r[k] for k in SCREEN_KEYS if isinstance(r.get(k), str))
    for r in (entry.get("levies_none") or {}).values():
        yield r["why"]
    yield from (v for v in (entry.get("not_read") or {}).values() if isinstance(v, str))


@pytest.mark.parametrize("path", FRAG_FILES, ids=[p.stem for p in FRAG_FILES])
def test_rate_fragment_is_registered_evidenced_and_plain(path):
    """D-460 follow-up: each state read through the guard has its terms evidence, its sources.yaml entry, an
    access_extra.yaml entry for every host it fetches, every rate tied to page text, and plain screen text; a refused
    or unclear state has no registry entry and a reason for every line."""
    d = yaml.safe_load(path.read_text())
    f = d["fips"]
    assert path.stem == f and f in FS.NEW and d["usps"] == FS.USPS[f]
    assert d["status"] in ("complete", "partial", "refused", "unclear_terms") and d["status_reason"]
    assert (ROOT / d["evidence"]).is_file() and d["evidence"] == f"validation/fiscal/{d['usps']}_rates_terms_evidence.json"
    e = d["rates_entry"]
    assert e["name"] == FS.NAMES[f]
    for t in _screen_texts(e):
        assert not BANNED.search(t), f"{f}: screen text {t[:60]!r}"
    sid = f"fiscal_{d['usps']}_tax_rates"
    reg = {s["id"]: s for s in yaml.safe_load((ROOT / "pipeline/sources.yaml").read_text())["sources"]}
    if d["status"] in ("refused", "unclear_terms"):
        assert not e.get("rates") and e["not_read"].get("_all")
        assert "source" not in d and sid not in reg
        return
    assert d["source"]["id"] == sid and reg[sid]["license_status"] in ("ok", "conditional-documented")
    hosts = {h["host"] for h in yaml.safe_load((ROOT / "pipeline/access_extra.yaml").read_text())["hosts"]}
    from urllib.parse import urlparse
    files = set()
    for pg in d["pages"]:
        assert urlparse(pg["url"]).scheme == "https"
        assert urlparse(pg["url"]).hostname in hosts or any(urlparse(pg["url"]).hostname in s.get("url", "") for s in reg.values())
        files.add(pg["file"])
    for k, r in (e.get("rates") or {}).items():
        assert r["page"] in files and r["must_contain"], f"{f} {k}"
        assert r["label"] in ("measured", "estimated", "assumed")
        assert r.get("value") is not None or "brackets" in r
    for k, r in (e.get("levies_none") or {}).items():
        assert r["page"] in files and r["must_contain"], f"{f} {k}"
