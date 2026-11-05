"""Bill definitions (bills/): schema, receipts, hashed sources, and the House-vs-Senate ADU comparison.

- Every definition validates against bills/schema/bill_definition.schema.json (a small standard-library
  validator covering the keywords the schema uses).
- Every clause has a citation; every cited span is under 15 words and lies in the cited lines of the bill
  text whose SHA-256 the manifest records; every number a clause sets is read from a quoted span.
- Every `set` / `default` mapping names a parameter that exists in assumptions/*.yaml; every structural
  mapping's code element still exists; the committed definitions match what the reader builds now.
No network: the reader works from the committed text files.
"""

import json
import re
from pathlib import Path

import pytest
import yaml

from bills import reader

DEFS = Path("bills/definitions")
SCHEMA = json.loads(Path("bills/schema/bill_definition.schema.json").read_text())
BILLS = ["hb2186", "sb1346", "hb2185", "hb2155"]
MANIFEST = {e["id"]: e for e in json.loads(Path("bills/sources/manifest.json").read_text())["sources"]}
TYPES = {"object": dict, "array": list, "string": str, "boolean": bool, "null": type(None)}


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
    errors = []
    if "type" in schema and not type_ok(value, schema["type"]):
        return [f"{path}: expected {schema['type']}"]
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
        props = schema.get("properties", {})
        extra = schema.get("additionalProperties", True)
        for k, v in value.items():
            if k in props:
                errors += validate(v, props[k], f"{path}.{k}")
            elif extra is False:
                errors.append(f"{path}: unexpected '{k}'")
            elif isinstance(extra, dict):
                errors += validate(v, extra, f"{path}.{k}")
    return errors


def load(name: str) -> dict:
    return json.loads((DEFS / f"{name}.json").read_text())


@pytest.mark.parametrize("name", BILLS)
def test_definition_matches_schema(name):
    assert validate(load(name), SCHEMA) == []


def test_validator_catches_problems():
    bad = load("hb2186")
    bad["clauses"][0]["model"]["kind"] = "guess"
    del bad["clauses"][1]["citation"]
    bad["overlay"]["set"] = {"x": "four"}
    errors = validate(bad, SCHEMA)
    assert any("guess" in e for e in errors) and any("citation" in e for e in errors) and any("set.x" in e for e in errors)


@pytest.mark.parametrize("name", BILLS)
def test_source_text_matches_its_hash(name):
    d = load(name)
    text = Path(d["source"]["text_path"]).read_text()
    assert reader.sha256_text(text) == d["source"]["text_sha256"]
    entry = next(e for e in MANIFEST.values() if e["text_path"] == d["source"]["text_path"])
    assert entry["pdf_sha256"] == d["source"]["pdf_sha256"] and entry["printers_number"] == d["printers_number"]
    assert f"PN{d['printers_number']}" in d["source"]["pdf_url"]


@pytest.mark.parametrize("name", BILLS)
def test_every_cited_span_is_in_the_hashed_text(name):
    d = load(name)
    bt = reader.BillText(Path(d["source"]["text_path"]).read_text())
    cites = [c["citation"] for c in d["clauses"]] + [v for c in d["clauses"] for v in c.get("value_citations", {}).values()]
    for c in d["clauses"]:
        for sc in c.get("supporting_citations", []):  # quotes from a statute the bill amends, checked in its own hashed excerpt
            other = reader.load_text(MANIFEST[sc["source"]])
            assert len(sc["quote"].split()) < 15 and sc["quote"] in other.span(sc) and len(other.find_all(sc["quote"])) == 1
    assert len(cites) >= len(d["clauses"])
    for c in cites:
        assert len(c["quote"].split()) < 15, c["quote"]
        assert c["quote"] in bt.span(c), c  # inside the cited page/line range
        assert len(bt.find_all(c["quote"])) == 1, c["quote"]


@pytest.mark.parametrize("name", BILLS)
def test_every_parameter_has_a_citation_and_exists(name):
    d = load(name)
    params = reader.load_assumptions()
    for c in d["clauses"]:
        m = c["model"]
        assert c["citation"]["quote"], c["id"]
        if m["kind"] in ("set", "default"):
            for pid in ([m["parameter"]] if "parameter" in m else m["parameters"]):
                assert pid in params, f"{c['id']}: {pid} is not an existing parameter"
            for pid, r in m.get("parameter_ranges", {}).items():  # recorded ranges are today's assumption bounds
                assert r["range"] == list(reader.param_range(params[pid], pid)) and r["file"] == params[pid]["file"]
        if m["kind"] == "structural":
            assert m["model_element"]["contains"] in Path(m["model_element"]["file"]).read_text()
        if m["kind"] == "not_modeled":
            assert m["reason"]
    for k, v in d["overlay"]["flags"].items():
        owner = [c for c in d["clauses"] if c["model"]["kind"] == "flag" and c["model"]["flag"] == k]
        assert owner and owner[0]["model"]["value"] == v and f"--{k} {v}" in d["overlay"]["command"]
        assert f'"{k}": {{' in Path("cli/run.ts").read_text()
    for k, v in d["overlay"]["set"].items():
        owner = [c for c in d["clauses"] if c["model"]["kind"] == "set" and c["model"]["parameter"] == k]
        assert owner and owner[0]["model"]["value"] == v
        assert f"--set {k}={v}" in d["overlay"]["command"]


@pytest.mark.parametrize("name", BILLS)
def test_numbers_come_from_quotes(name):
    """Each numeric value appears (as digits or a number word) in the quote it was read from."""
    d = load(name)
    words = {v: k for k, v in reader.WORD_NUMBERS.items()}
    for c in d["clauses"]:
        for k, v in c["values"].items():
            if isinstance(v, bool) or not isinstance(v, (int, float)):
                continue
            q = c.get("value_citations", {}).get(k, c["citation"])["quote"].lower()
            forms = {f"{v:g}", f"{v:,.0f}", f"{v * 100:g}%", words.get(v, "\0")}
            assert any(f in q for f in forms), (c["id"], k, v, q)


def test_committed_definitions_are_current():
    assert reader.cmd_check() == 0


def test_rules_never_type_numbers():
    with pytest.raises(ValueError, match="numeric literal"):
        reader.extract_value(850, "x", "test")
    assert reader.extract_value({"extract": r"or ([\d,]+) square", "type": "int"}, "unit or 1,250 square", "t") == 1250


def test_unknown_parameter_is_refused():
    rules = yaml.safe_load(Path("bills/rules/hb2185.yaml").read_text())
    rules["clauses"] = [dict(rules["clauses"][2], model={"kind": "set", "parameter": "middle_max_homes_invented", "value_from": "max_units_per_building"})]
    with pytest.raises(ValueError, match="never invented"):
        reader.read_bill(rules, MANIFEST, reader.load_assumptions())


def test_quote_must_be_unique():
    bt = reader.BillText("p1 l1: shall take effect\np1 l2: shall take effect\n")
    with pytest.raises(ValueError, match="exactly once"):
        bt.cite("shall take effect")


def test_sb1346_home_rule_caveat_sits_in_its_own_definition():
    sb = load("sb1346")
    j = next(c for c in sb["clauses"] if c["id"] == "jurisdiction")
    cav = [x for x in j["supporting_citations"] if x.get("caveat")]
    # D-204 (Paul, 2026-10-19): the caveat states the reading the tool uses and the question for counsel; never "confirmed".
    assert len(cav) == 1 and "home rule municipality" in cav[0]["quote"] and "is a question for counsel" in cav[0]["reading"]
    assert "confirmed" not in json.dumps(sb).lower()
    for name in ["hb2186", "hb2185", "hb2155"]:
        assert "caveat" not in json.dumps(load(name)).lower()


def test_mpc_excerpt_is_hashed():
    e = MANIFEST["MPC_ACT247_P6"]
    assert reader.sha256_text(Path(e["text_path"]).read_text()) == e["text_sha256"] and e["excerpt_pages"] == [6]


def test_owner_occupancy_mapping_still_holds():
    """The ADU bills' owner-occupancy clauses map to 'Pennsylvania has no current-law ADU entry'. If one is
    added to cli/run.ts, these mappings must be revisited."""
    src = Path("cli/run.ts").read_text()
    block = src[src.index("const ADU_CURRENT_LAW"):]
    block = block[: block.index("};")]
    assert '"42"' not in block


def test_house_vs_senate_adu_comparison():
    d = json.loads((DEFS / "adu_hb2186_vs_sb1346.json").read_text())
    assert d["printers_numbers"] == {"HB 2186": 3373, "SB 1346": 1747}
    excl = {m["name"]: m for m in d["excluded_only_by"]["SB 1346"]}
    assert set(excl) == {"Philadelphia city", "Pittsburgh city"} and d["excluded_only_by"]["HB 2186"] == []
    assert excl["Philadelphia city"]["place_fips"] == "4260000" and excl["Philadelphia city"]["mcd_fips"] == "4210160000"
    assert excl["Pittsburgh city"]["place_fips"] == "4261000" and excl["Pittsburgh city"]["mcd_fips"] == "4200361000"
    topics = {r["topic"]: r for r in d["topics"]}
    assert topics["max_size_cap_floor"]["HB 2186"]["values"]["cap_floor_sqft"] == 850
    assert topics["max_size_cap_floor"]["SB 1346"]["values"]["cap_floor_sqft"] == 1250
    assert topics["min_size_cap"]["SB 1346"]["values"]["min_floor_area_limit_sqft"] == 150
    assert topics["jurisdiction"]["differs"] and topics["jurisdiction"]["SB 1346"]["model"] == ["flag"]
    assert d["overlay_flags_diff"] == {"approval-clock": {"HB 2186": None, "SB 1346": "pa_sb1346"},
                                       "exclude-places": {"HB 2186": None, "SB 1346": "4260000:42101,4261000:42003"}}
    # SB 1346's 14-day ADU deemed approval runs as a proposal input (E-080); HB 2186 has no deadline.
    assert topics["approval_deadline"]["SB 1346"]["model"] == ["flag"] and topics["approval_deadline"]["SB 1346"]["values"]["deadline_days"] == 14
    assert topics["approval_deadline"]["HB 2186"]["clauses"] == []
    # Both reach quotes; SB 1346's reach is stated with the counsel caveat (D-204, superseding the rule that kept the
    # caveat in SB 1346's own definition only).
    quotes = {r["quote"] for rows in d["reach"].values() for r in rows}
    assert '"Municipality." A city, borough, incorporated town,' in quotes
    assert '"Municipality," any city of the second class A or third' in quotes
    assert "is a question for counsel" in d["note"] and "confirmed" not in json.dumps(d).lower()
    for m in excl.values():
        sb = load("sb1346")
        assert m["basis_clause"] in {c["id"] for c in sb["clauses"]}


# --------------------------------------------------------------------------- HB 2186's own bill run (D-175)


def test_hb2186_size_limits_bound_every_priced_unit():
    """§ 6305(1)-(2): every ADU size the run prices (detached benchmark and the three other types), in every draw,
    lies between the largest minimum a town may set (200 sq ft) and the smallest cap it may set (850 sq ft)."""
    hb = {c["id"]: c for c in load("hb2186")["clauses"]}
    sizes = ["adu_min_size_sqft", "adu_types_sqft_garage", "adu_types_sqft_interior", "adu_types_sqft_attached"]
    lo, hi = hb["min_size_cap"]["model"], hb["max_size_cap_floor"]["model"]
    assert lo["parameters"] == sizes == hi["parameters"]
    assert lo["bound"] == {"side": "at_least", "value_from": "min_floor_area_limit_sqft", "value": 200}
    assert hi["bound"] == {"side": "at_most", "value_from": "cap_floor_sqft", "value": 850}
    for pid in sizes:
        a, b = lo["parameter_ranges"][pid]["range"]
        assert 200 <= a <= b <= 850, pid


def test_bound_outside_the_bill_is_refused():
    rules = yaml.safe_load(Path("bills/rules/hb2186.yaml").read_text())
    cap = next(c for c in rules["clauses"] if c["id"] == "max_size_cap_floor")
    params = reader.load_assumptions()
    params["adu_types_sqft_attached"] = {**params["adu_types_sqft_attached"], "distribution": {"type": "triangular", "min": 450, "mode": 600, "max": 900}}
    with pytest.raises(ValueError, match="not at most"):
        reader.read_bill({**rules, "clauses": [cap]}, MANIFEST, params)
    params["adu_types_sqft_attached"] = {**params["adu_types_sqft_attached"], "distribution": {"type": "lognormal", "mu": 6, "sigma": 0.2}}
    with pytest.raises(ValueError, match="no bounds"):
        reader.read_bill({**rules, "clauses": [cap]}, MANIFEST, params)


def test_hb2186_result_is_every_adu_type_it_allows():
    d = load("hb2186")
    res = d["overlay"]["result"]
    assert res["total"] == "adu_all_types_scenario.increment_vs_baseline.five_year_total"
    assert d["overlay"]["flags"] == {"adu-headline": "all_types"} and load("sb1346")["overlay"]["flags"]["adu-headline"] == "all_types"
    assert load("sb1346")["overlay"]["result"]["total"] == res["total"]  # both ADU bills headline all types (Paul, 2026-10-18)
    assert set(res["parts"]) == {"detached", "garage_conversion", "interior_conversion_or_junior_adu", "attached_addition"}
    run_ts = Path("cli/run.ts").read_text()
    for k, path in res["parts"].items():
        assert path.endswith(".five_year_total") and (k == "detached" or f'"{k}"' in run_ts)
    # The type clauses point at the run's own type names.
    topics = {c["id"]: c for c in d["clauses"]}
    assert topics["garage_and_accessory_structures"]["model"]["kind"] == "structural"
    assert {k: topics["attached_or_detached"]["model"][k] for k in ("kind", "flag", "value")} == {"kind": "flag", "flag": "adu-headline", "value": "all_types"}
    # A synthetic run resolves every path, scenarios picked by id.
    q = lambda n: {"p10": n - 1, "p50": n, "p90": n + 1}
    run = {"scenarios": [{"scenario": "missing_middle_benchmark"}, {"scenario": "adu_benchmark", "increment_vs_baseline": {"five_year_total": q(10)}}],
           # D-292: the parts are each type's homes on the shared lot inventory (D-288 runs)
           "adu_all_types_scenario": {"increment_vs_baseline": {"five_year_total": q(40)},
                                      "parts_on_shared_lots": {k: {"five_year_total": q(10)} for k in res["parts"]}},
           "adu_types_variant": {"all_types_five_year_total": q(40),
                                 "components": {k: {"five_year_total": q(10)} for k in res["parts"] if k != "detached"}}}
    assert reader.resolve(run, res["parts"]["detached"]) == q(10) and reader.resolve(run, res["total"]) == q(40)
    with pytest.raises(ValueError, match="not an ADU type"):
        reader.check_result({**res, "parts": {**res["parts"], "x": "adu_types_variant.components.tiny_house.five_year_total"}}, "t")


def test_hb2186_coverage_is_decided_with_the_narrower_reading_noted():
    d = load("hb2186")
    cov = d["coverage"]
    assert "exclude-places" not in d["overlay"]["flags"] and d["municipal_exclusions"] == []
    assert "Decided by Paul, 2026-10-18" in cov["status"] and "Title 53 reading" in cov["status"]
    assert "not taken" in cov["narrower_reading"]["note"]
    sb = load("sb1346")
    assert cov["narrower_reading"]["exclude_places"] == sb["overlay"]["flags"]["exclude-places"]
    j = next(c for c in d["clauses"] if c["id"] == "jurisdiction")
    assert j["values"]["cities_of_all_classes"] is True and j["values"]["municipalities_excluded"] == "none"
    assert "Pittsburgh" in cov["status"] and "home rule municipality" in cov["status"]
    assert {x["source"] for x in j["supporting_citations"]} == {"T53_2962_P1_2", "FCCHRA_ACT155_P8_9"}
    for sid in ("T53_2962_P1_2", "FCCHRA_ACT155_P8_9"):
        e = MANIFEST[sid]
        assert reader.sha256_text(Path(e["text_path"]).read_text()) == e["text_sha256"] and e["kind"] == "statute_excerpt"
    with pytest.raises(ValueError, match="do not exist"):
        reader.check_coverage({**cov, "basis_clauses": ["nope"]}, {"jurisdiction"}, "t")


def test_hb2186_has_no_fee_clause():
    fees = next(a for a in load("hb2186")["absence_checks"] if a["topic"] == "fees")
    assert fees["matches"] == [] and "fee " in fees["patterns"]


def test_committed_results_come_from_the_bills_overlay_commands():
    res = json.loads(reader.RESULTS.read_text())
    defs = {f"{b}.json": load(b) for b in ("hb2186", "sb1346")}
    assert reader.check_results(res, defs) is res
    for bill, r in res["runs"].items():
        assert r["total"]["p10"] <= r["total"]["p50"] <= r["total"]["p90"]
        assert set(r["parts"]) == set(defs["hb2186.json"]["overlay"]["result"]["parts"])
        assert re.fullmatch(r"[0-9a-f]{64}", r["run_sha256"]) and bill in ("HB 2186", "SB 1346")
    assert res["runs"]["SB 1346"]["detached_by_county"]["Philadelphia County"]["p90"] == 0  # excluded: drops out
    assert res["runs"]["HB 2186"]["detached_by_county"]["Philadelphia County"]["p50"] > 0
    bad = json.loads(json.dumps(res))
    bad["runs"]["HB 2186"]["command"] = "make setup && make data && node cli/run.ts --state 42 --exclude-places 4260000:42101"
    with pytest.raises(ValueError, match="re-run"):
        reader.check_results(bad, defs)
    comp = json.loads((DEFS / "adu_hb2186_vs_sb1346.json").read_text())
    assert comp["results"] == res and set(comp["coverage"]) == {"HB 2186"}


def test_result_and_bound_misuse_is_refused():
    res = load("hb2186")["overlay"]["result"]
    with pytest.raises(ValueError, match="points at component"):
        reader.check_result({**res, "parts": {**res["parts"], "garage_conversion": "adu_types_variant.components.attached_addition.five_year_total"}}, "t")
    with pytest.raises(ValueError, match="not in the run"):
        reader.resolve({"scenarios": []}, "scenarios[adu_benchmark].increment_vs_baseline")
    rules = yaml.safe_load(Path("bills/rules/hb2186.yaml").read_text())
    cap = next(c for c in rules["clauses"] if c["id"] == "max_size_cap_floor")
    for bad in ({"at_most": "cap_floor_sqft", "at_least": "cap_floor_sqft"}, {"below": "cap_floor_sqft"}, {"at_most": "no_such_value"}):
        with pytest.raises(ValueError, match="bound"):
            reader.read_bill({**rules, "clauses": [dict(cap, model={**cap["model"], "bound": bad})]}, MANIFEST, reader.load_assumptions())


def test_results_check_is_exact_on_command_and_parts():
    res = json.loads(reader.RESULTS.read_text())
    defs = {f"{b}.json": load(b) for b in ("hb2186", "sb1346")}
    reordered = json.loads(json.dumps(res))
    reordered["runs"]["HB 2186"]["command"] = "make setup && make data && node cli/run.ts --exclude-places 4260000:42101 --state 42"
    with pytest.raises(ValueError, match="re-run"):
        reader.check_results(reordered, defs)
    stale = json.loads(json.dumps(res))
    stale["runs"]["SB 1346"]["parts"].pop("attached_addition")
    with pytest.raises(ValueError, match="parts differ"):
        reader.check_results(stale, defs)


def test_external_benchmark_label_is_the_generators():
    """D-204: the hand-patched external-benchmark outputs carry the generator's SB 1346 label exactly."""
    from pipeline import external_benchmarks as eb
    assert "is a question for counsel" in eb.SB1346_LABEL and "confirmed" not in eb.SB1346_LABEL
    def strings(x):
        return [x] if isinstance(x, str) else [s for v in (x.values() if isinstance(x, dict) else x if isinstance(x, list) else []) for s in strings(v)]
    assert any(eb.SB1346_LABEL in t for t in strings(json.loads(Path("validation/external_benchmarks.json").read_text())))
    assert eb.SB1346_LABEL in Path("docs/EXTERNAL-BENCHMARKS.md").read_text()
