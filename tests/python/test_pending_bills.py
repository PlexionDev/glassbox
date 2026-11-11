"""Pending-bill lists for Indiana and Kansas (bills/pending/; D-372, win plan W7 / N2).

- Each list validates against bills/schema/pending_list.schema.json and matches what bills/pending_records.py
  builds now from the hand-written readings, the status extracts and the hashed texts (no network).
- Every bill carries its official status record URL, its printed-text URL, a status, chamber, last action and date;
  a bill is marked pending only if the record does not mark it dead or enacted.
- Every lever citation is a quote under 15 words that occurs once in the hashed text, at the cited lines; every
  lever id names an entry of levers/*.yaml or app/lib/levers.ts, and a "coming later" lever is one the app lists so.
- Indiana's list records the robots refusal and lists no bill; no list invents a pending bill.
"""

import json
import re
from pathlib import Path

import pytest
import yaml

from bills import pending_records as pr
from bills.reader import MAX_QUOTE_WORDS, BillText, sha256_text

SCHEMA = json.loads(Path("bills/schema/pending_list.schema.json").read_text())
STATES = ["in", "ks"]
TYPES = {"object": dict, "array": list, "string": str, "boolean": bool, "null": type(None)}
APP_LEVERS = dict(re.findall(r'\{ id: "([a-z_]+)", group: "[^"]+", label: "[^"]+", plain: "[^"]*", status: "([a-z ]+)"',
                             Path("app/lib/levers.ts").read_text()))
LIBRARY = {p.stem for p in Path("levers").glob("*.yaml")}
_RULES = yaml.safe_load(Path("tools/rules/config.yaml").read_text())
BANNED = re.compile("|".join(_RULES["banned_copy_patterns"] + _RULES["strategy_patterns"]), re.I)  # R19 and R13 lists


def type_ok(value, t) -> bool:
    if isinstance(t, list):
        return any(type_ok(value, x) for x in t)
    if t == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    if t == "number":
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    return isinstance(value, TYPES[t])


def validate(value, schema: dict, path: str = "$") -> list[str]:
    if "$ref" in schema:
        schema = SCHEMA["$defs"][schema["$ref"].split("/")[-1]]
    if "type" in schema and not type_ok(value, schema["type"]):
        return [f"{path}: expected {schema['type']}"]
    errors = []
    if "enum" in schema and value not in schema["enum"]:
        errors.append(f"{path}: {value!r} not in {schema['enum']}")
    if isinstance(value, str):
        if len(value) < schema.get("minLength", 0):
            errors.append(f"{path}: empty")
        if "pattern" in schema and not re.search(schema["pattern"], value):
            errors.append(f"{path}: {value!r} does not match {schema['pattern']}")
    if isinstance(value, (int, float)) and not isinstance(value, bool) and value < schema.get("minimum", float("-inf")):
        errors.append(f"{path}: below minimum")
    if isinstance(value, list):
        if len(value) < schema.get("minItems", 0):
            errors.append(f"{path}: too few items")
        for i, item in enumerate(value):
            errors += validate(item, schema.get("items", {}), f"{path}[{i}]")
    if isinstance(value, dict):
        errors += [f"{path}: missing '{k}'" for k in schema.get("required", []) if k not in value]
        props, extra = schema.get("properties", {}), schema.get("additionalProperties", True)
        for k, v in value.items():
            if k in props:
                errors += validate(v, props[k], f"{path}.{k}")
            elif extra is False:
                errors.append(f"{path}: unexpected '{k}'")
            elif isinstance(extra, dict):
                errors += validate(v, extra, f"{path}.{k}")
    return errors


def load(abbr: str) -> dict:
    return json.loads(Path(f"bills/pending/{abbr}.json").read_text())


def test_app_levers_parsed():
    # D-387: the coming-later levers are now a subset of opt_out (group I), min_lot_size and single_stair (no workspace
    # view yet) and fee_amount (live once its K1 comparison has run); every other lever is live.
    later = {k for k, s in APP_LEVERS.items() if s == "coming later"}
    assert len(APP_LEVERS) >= 20 and later <= {"opt_out", "min_lot_size", "single_stair", "fee_amount"} and "opt_out" in later


@pytest.mark.parametrize("abbr", STATES)
def test_list_matches_schema(abbr):
    assert validate(load(abbr), SCHEMA) == []


def test_schema_rejects_a_bill_without_status():
    d = load("ks")
    d["bills"][0] = {k: v for k, v in d["bills"][0].items() if k != "status"}
    assert any("missing 'status'" in e for e in validate(d, SCHEMA))


def test_lists_match_rebuild():
    assert pr.main(["check"]) == 0


@pytest.mark.parametrize("abbr", STATES)
def test_bills_carry_sources_and_status(abbr):
    d = load(abbr)
    for b in d["bills"]:
        st, tx = b["status"], b["text"]
        assert st["source_url"].startswith("https://www.kslegislature.gov/api/v1/bill_status/"), b["bill"]
        assert st["source_url"].rstrip("/").endswith(b["bill"].replace(" ", "")), b["bill"]
        assert tx["pdf_url"].startswith("https://www.kslegislature.gov/") and len(tx["pdf_sha256"]) == 64
        assert st["label"] and st["last_action"] and st["last_action_date"] and st["last_action_chamber"] in ("House", "Senate")
        assert b["chamber"] in ("House", "Senate") and b["prime_sponsor"]
        # pending only when the record does not mark the bill dead or enacted
        assert st["pending"] == (st["measure_state"] not in ("dead", "enacted")), b["bill"]
        if tx["text_path"]:
            assert sha256_text(Path(tx["text_path"]).read_text()) == tx["text_sha256"]
        else:  # read and hashed, not committed: the reason is stated
            assert tx["not_committed"] and len(tx["text_sha256"]) == 64


@pytest.mark.parametrize("abbr", STATES)
def test_citations_and_lever_ids(abbr):
    status = json.loads(Path(f"bills/pending/status/{abbr}.json").read_text())["bills"] if abbr == "ks" else {}
    for b in load(abbr)["bills"]:
        text = BillText(Path(b["text"]["text_path"]).read_text()) if b["text"]["text_path"] else None
        for lv in b["levers"]:
            c = lv["citation"]
            assert len(c["quote"].split()) <= MAX_QUOTE_WORDS
            if text is None:  # cited from the official long title in the status record
                assert c["source"] == "bill status record, long title"
                assert status[b["bill"]]["long_title"].count(c["quote"]) == 1
                continue
            assert text.cite(c["quote"]) == c
            assert c["quote"] in text.span(c)
            if "library_lever" in lv:
                assert lv["library_lever"] in LIBRARY, lv["library_lever"]
            if "app_lever" in lv:
                assert lv["app_lever"] in APP_LEVERS, lv["app_lever"]
                if lv["model_status"] == "coming later":
                    assert APP_LEVERS[lv["app_lever"]] == "coming later"
            if lv["model_status"] == "none":
                assert "library_lever" not in lv and "app_lever" not in lv
            if lv["model_status"] == "not modelled":  # names the library lever it would need
                assert "library_lever" in lv


@pytest.mark.parametrize("abbr", STATES)
def test_definitions_written_exist(abbr):
    for b in load(abbr)["bills"]:
        d = b["definition"]
        assert d["reason"]
        if d["written"]:
            assert d["path"] and Path(d["path"]).exists()
        else:
            assert d["path"] is None


def test_indiana_refusal_recorded_and_nothing_listed():
    d = load("in")
    assert d["access"]["robots"]["verdict"] == "refused"
    assert "robots unreadable" in d["access"]["robots"]["reason"]
    assert d["bills"] == [] and d["access"]["terms_checked"] == []
    assert {r["host"] for r in d["api_access"]["robots"]} == {"api.iga.in.gov", "docs.api.iga.in.gov"}
    assert all(r["verdict"] == "refused" for r in d["api_access"]["robots"])  # no API page read, no key requested


def test_kansas_nothing_pending_and_scan_complete():
    d = load("ks")
    scan = d["access"]["biennium_scan"]
    assert scan["measures"] == sum(scan["by_measure_state"].values())
    assert not any(b["status"]["pending"] for b in d["bills"])
    assert "Nothing is pending" in d["pending_summary"]
    listed = {b["bill"].replace(" ", "") for b in d["bills"]}
    assert listed <= set(scan["title_screen"]["matches"])
    assert set(scan["not_dead_or_enacted"]) == {"HB2758", "HCR5037"}  # read in scan_reading: neither is pending


def test_fetch_gate_and_refetch_recorded():
    """D-372 review: no data read without a recorded terms basis; the re-fetch matched every data read."""
    man = json.loads(pr.MANIFEST.read_text())
    ks = man["states"]["ks"]
    assert ks["terms_basis"] == pr.STATES["ks"]["terms_basis"] and "23:09Z" in ks["terms_basis"]
    rc = ks["refetch_check"]
    terms = set(pr.STATES["ks"]["terms_pages"])
    assert rc["rows"] and all(r["same"] for r in rc["rows"] if r["url"] not in terms)
    assert {r["url"] for r in rc["rows"] if not r["same"]} <= terms
    # fetch writes the terms note itself: one entry per terms page
    assert all(u in rc["terms_pages_note"] for u in terms)
    assert any("22:28:54Z" in r["utc"] for r in man["read_log"]["rows"]) and any("23:09Z" == r["utc"] for r in man["read_log"]["rows"])
    # the gate refuses before any data read when no terms basis is recorded
    import pytest as _pt
    saved = dict(pr.STATES["ks"])
    try:
        pr.STATES["ks"].pop("terms_basis")
        reads = []
        pr._read = lambda u: reads.append(u) or {"url": u, "accessed_utc": "", "verdict": "read", "bytes": 1, "sha256": "0" * 64}
        pr.robots_verdict = lambda h: {"host": h, "robots_url": "", "checked_utc": "", "verdict": "robots read"}
        pr.MANIFEST, real = Path("/nonexistent/manifest.json"), pr.MANIFEST
        with _pt.raises(SystemExit, match="no recorded terms basis"):
            pr.fetch(["ks"])
        assert set(reads) <= terms  # only terms pages were read
    finally:
        pr.STATES["ks"].clear(); pr.STATES["ks"].update(saved)
        pr.MANIFEST = real
        import importlib; importlib.reload(pr)


def test_manifest_terms_pages_recorded():
    man = json.loads(pr.MANIFEST.read_text())["states"]
    urls = {r["url"] for r in man["ks"]["terms_reads"]}
    assert "https://portal.kansas.gov/portal-policies/terms-of-use-agreement/" in urls
    assert "https://www.kslegislature.gov/b2025_26/api/docs/" in urls
    assert all(r["verdict"] == "read" and len(r["sha256"]) == 64 for r in man["ks"]["terms_reads"])


@pytest.mark.parametrize("path", ["bills/pending/ks.json", "bills/pending/in.json", "bills/pending/rules/ks.yaml",
                                  "bills/pending/rules/in.yaml", "bills/schema/pending_list.schema.json"])
def test_authored_text_plain(path):
    d = yaml.safe_load(Path(path).read_text()) if path.endswith(".yaml") else json.loads(Path(path).read_text())
    authored = []

    def walk(x, key=""):
        if isinstance(x, dict):
            for k, v in x.items():
                if k not in ("title", "quote", "last_action", "label", "prime_sponsor", "pattern"):  # official record text
                    walk(v, k)
        elif isinstance(x, list):
            for v in x:
                walk(v, key)
        elif isinstance(x, str):
            authored.append(x)

    walk(d)
    for s in authored:
        assert not BANNED.search(s), s
        assert "\u2014" not in s and "\u2013" not in s, s
