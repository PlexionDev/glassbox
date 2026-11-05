"""P4 vintage audit (D-245): every input a scored test uses has publication evidence for each origin it is used at,
or that origin is labelled 'revised-history diagnostic' (validation/vintage_register.json, tools/vintage_register.py)."""

import json
import subprocess
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from tools import vintage_register as V  # noqa: E402

REG = json.loads((ROOT / "validation/vintage_register.json").read_text())


def _rows():
    for t, d in REG["tests"].items():
        for o in [*d.get("origins", []), *d.get("retrocast_arms", [])]:
            yield t, o, d["uses"]
        for c in d.get("cases", []):
            yield t, c, c["uses"]


def test_register_is_current():
    r = subprocess.run([sys.executable, "tools/vintage_register.py", "--check"], cwd=ROOT, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr


def test_every_used_input_has_publication_evidence_or_its_origin_is_relabelled():
    for t, o, uses in _rows():
        for u in uses:
            e = REG["inputs"][u]
            if not V.has_evidence(e):
                assert o["label"] == V.REVISED, f"{t} {o.get('origin', o.get('case'))}: {u} has no publication evidence but the origin is labelled strict"


def test_strict_origins_use_only_inputs_published_by_their_information_date():
    for t, o, uses in _rows():
        st = {u: V.status_at(REG["inputs"][u], o["information_date"]) for u in uses}
        bad = sorted(u for u, s in st.items() if s != "strict")
        assert o["label"] == (V.STRICT if not bad else V.REVISED), (t, o.get("origin", o.get("case")))
        assert o["blocking"] == bad


def test_every_parameter_and_source_is_registered():
    ids = set(REG["inputs"])
    for f in [*(ROOT / "assumptions").rglob("*.yaml"), *(ROOT / "turbo/assumptions").glob("*.yaml")]:
        for p in (yaml.safe_load(f.read_text()) or {}).get("parameters") or []:
            assert f"param:{p['id']}" in ids, f"{f}: {p['id']} not in the vintage register"
    src = yaml.safe_load((ROOT / "pipeline/sources.yaml").read_text())
    for s in src["sources"] if isinstance(src, dict) else src:
        if s.get("parta_only") and s.get("disabled"):
            assert f"source:{s['id']}" not in ids  # D-319: taken out of use, no vintage entry
            continue
        assert f"source:{s['id']}" in ids, f"pipeline/sources.yaml {s['id']} not in the vintage register"
        assert s["id"] in V.SOURCE_CLASS, f"{s['id']}: no vintage class in tools/vintage_register.py"


def test_status_rules():
    late = {"kind": "time_series", "release_date": "2024-06-20", "archive": "a"}
    assert V.status_at(late, "2019-06-30") == "late" and V.status_at(late, "2024-06-20") == "strict"
    assert V.status_at({"class": "truncated_current"}, "2030-01-01") == "revised_current"
    assert V.status_at({"class": "real_time", "release_rule": "r"}, "2000-06-30") == "strict"
    assert V.status_at({"kind": "parameter", "archive": "a"}, "2020-06-30") == "undated"
    assert not V.has_evidence({"kind": "parameter", "archive": "a"})
    fit = {"kind": "fitted", "data_window_rule": True, "release_earliest": "2020-01-01", "release_latest": "2026-10-21", "archive": "a"}
    assert V.status_at(fit, "2020-06-30") == "strict" and V.status_at(fit, "2019-06-30") == "late"


def test_every_retrocast_table_has_a_source_mapping():
    for c in ["ca_adu_2017", "mpls_2040_2019", "nh_adu_2017", "portland_rip_2020", "houston_lot_size_2013", "austin_home_2023"]:
        pre = json.loads((ROOT / f"validation/retrocasts/{c}/prereg.json").read_text())
        for t in pre.get("input_tables_sha256") or {}:
            assert t in V.TABLE_SOURCE, f"{c}: as-of table {t} has no source mapping"


def test_an_input_without_evidence_relabels_its_origins(monkeypatch):
    real = V.param_inputs

    def stripped():
        out = real()
        e = out["param:trend_damping"]
        for k in ("release_date", "release_earliest", "release_latest", "release_rule"):
            e.pop(k, None)
        return out

    monkeypatch.setattr(V, "param_inputs", stripped)
    reg = V.build()
    assert not V.has_evidence(reg["inputs"]["param:trend_damping"])
    for o in reg["tests"]["backtest_rolling"]["origins"]:
        assert o["label"] == V.REVISED and "param:trend_damping" in o["blocking"]
        assert o["counts"]["undated"] >= 1


def test_external_dates_need_a_url():
    e = {"kind": "parameter", "archive": "a", "release_earliest": "2010-01-01", "release_latest": "2010-12-31", "release_basis": "latest year cited in source/citation (2010)"}
    assert not V.has_evidence(e)
    assert V.has_evidence({**e, "url": "https://example.gov/x"})
    assert V.has_evidence({"kind": "parameter", "archive": "a", "release_date": "2026-10-14", "release_basis": "value set in this repository (last_reviewed)"})
