"""P2.2 and P2.3 (docs/MODEL-V2-SPEC.md P2; docs/P2-CONTRACTS.md): every uptake or participation parameter has a complete
contract, and every scored retrocast and reform estimate is reconciled on all six dimensions. Reads assumption YAML and
the committed records only (no sealed case file is opened)."""

from __future__ import annotations

import json
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
CONTRACTS = json.loads((ROOT / "validation/p2/uptake_contracts.json").read_text())
RECON = json.loads((ROOT / "validation/p2/target_reconciliation.json").read_text())
TUNING = ["ca_adu_2017", "mpls_2040_2019", "nh_adu_2017", "portland_rip_2020", "houston_lot_size_2013", "austin_home_2023"]
TAGS = {"P2 model change (registered experiment)", "P6 model change (registered experiment)", "disclosure only (no number changes)",
        "bug fix candidate (code differs from its own documentation; not applied, Paul to decide)"}


def yaml_ids() -> set[str]:
    files = [*ROOT.glob("assumptions/**/*.yaml"), *ROOT.glob("turbo/assumptions/*.yaml"),
             *(ROOT / f"validation/retrocasts/{c}/overlay.yaml" for c in TUNING)]
    ids: set[str] = set()
    for f in files:
        d = yaml.safe_load(f.read_text())
        if isinstance(d, dict):
            ids |= {p["id"] for p in d.get("parameters") or []}
    return ids


def test_every_uptake_parameter_has_a_contract():
    pats = CONTRACTS["selection"]["id_patterns"]
    have = {c["id"] for c in CONTRACTS["contracts"]}
    missing = sorted(i for i in yaml_ids() if any(p in i for p in pats) and i not in have)
    assert not missing, f"uptake or participation parameters without a contract: {missing}"


def test_contracts_name_real_parameters_and_are_complete():
    ids = yaml_ids()
    for c in CONTRACTS["contracts"]:
        if c["id"].endswith("(computed)"):
            assert (ROOT / c["where"].split(" ")[0].split(";")[0]).exists(), f"{c['id']}: computed rate without a source file"
        else:
            assert c["id"] in ids, f"{c['id']}: no such parameter"
        for f in CONTRACTS["fields"]:
            assert str(c.get(f, "")).strip(), f"{c['id']}: empty {f}"
        assert c["activity"].split(" ")[0] in {"gross", "caused-additional", "share"}, c["id"]
        for m in c["mismatches"]:
            assert m["text"].strip() and m["tag"] in TAGS, c["id"]


def test_every_retrocast_and_reform_estimate_is_reconciled():
    cases = {c["id"]: c for c in RECON["cases"]}
    assert set(TUNING) <= set(cases), sorted(set(TUNING) - set(cases))
    assert "maryland_mm_sweep" in cases
    assert not set(RECON["sealed_not_opened"]) & set(cases)
    for cid, c in cases.items():
        for dim in RECON["dimensions"]:
            r = c[dim]
            assert r["model"].strip() and r["target"].strip() and isinstance(r["match"], bool), (cid, dim)
            if not r["match"]:
                assert r.get("note") and r.get("tag") in TAGS, (cid, dim)


def test_records_match_their_builder(tmp_path, monkeypatch):
    import importlib.util
    spec = importlib.util.spec_from_file_location("p2b", ROOT / "tools/p2_contracts_build.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    monkeypatch.setattr(mod, "OUT", tmp_path)
    mod.main()
    for f in ("uptake_contracts.json", "target_reconciliation.json"):
        assert (tmp_path / f).read_text() == (ROOT / "validation/p2" / f).read_text(), f"{f}: rerun tools/p2_contracts_build.py"
