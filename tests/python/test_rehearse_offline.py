"""The rehearsal must fail on drift, omitted figures and untrusted commands."""

import json
from pathlib import Path

import pytest

from tools import rehearse_offline as replay


def test_default_and_full_scope():
    assert set(replay.references(False)) == {"pa", "nh", "ri"}
    full = replay.references(True)
    assert set(full) == set(replay.COMMANDS)
    assert len(full) == 11
    assert all("sb1346" not in label for label in full)
    assert full["ri"][1] is None


def test_changed_command_refused(monkeypatch):
    load = replay.quant.load

    def unexpected(label):
        ref = load(label)
        ref["run"]["offline_command"] += " --out-dir unexpected"
        return ref

    monkeypatch.setattr(replay.quant, "load", unexpected)
    with pytest.raises(ValueError, match="command"):
        replay.references(False)


@pytest.mark.parametrize("change", ["duplicate", "missing"])
def test_bad_inventory_refused(monkeypatch, tmp_path, change):
    source = json.loads(replay.offline.RECORD.read_text())
    rows = source["runs"]
    if change == "missing":
        rows.pop()
    else:
        rows.append(rows[0])
    path = tmp_path / "record.json"
    path.write_text(json.dumps(source))
    monkeypatch.setattr(replay.offline, "RECORD", path)
    with pytest.raises(ValueError, match="labels"):
        replay.references(True)


def fixture(tmp_path: Path):
    """Small synthetic output with a complete statewide range."""
    baseline = {q: i + 100 for i, q in enumerate(sorted(replay.QUANTILES))}
    doc = {
        "run_id": "test", "state_fips": "42",
        "reproduce": {"data_mode": "fixtures", "model_code_sha256": "model"},
        "baseline": {"five_year_total": baseline},
        "scenarios": [{"increment_vs_baseline": {"five_year_total": {"p50": i + 1}}} for i in range(5)],
    }
    ref = {"run": {"model_code_sha256": "model", "run_id": "ref"}, "figures": replay.quant.grouped(doc)}
    record = {"offline_figures_sha256": replay.quant.figures_sha256(doc)}
    path = tmp_path / "run_42.json"
    path.write_text(json.dumps(doc))
    return path, doc, ref, record


def test_comparator_and_fingerprint_both_required(monkeypatch, tmp_path):
    path, doc, ref, record = fixture(tmp_path)
    monkeypatch.setattr(replay.quant, "check", lambda *args, **kwargs: 1)
    with pytest.raises(ValueError, match="repository comparison"):
        replay.compare("pa", path, ref, record)
    monkeypatch.setattr(replay.quant, "check", lambda *args, **kwargs: 0)
    assert replay.compare("pa", path, ref, record)["baseline_quantiles_equal"] == 19
    doc["scenarios"][1]["increment_vs_baseline"]["five_year_total"]["p50"] += 1
    path.write_text(json.dumps(doc))
    with pytest.raises(ValueError, match="measured offline"):
        replay.compare("pa", path, ref, record)


@pytest.mark.parametrize("change", ["state", "source", "model", "lower_tail", "absent"])
def test_incomplete_or_wrong_run_refused(tmp_path, change):
    path, doc, ref, record = fixture(tmp_path)
    if change == "state":
        doc["state_fips"] = "33"
    elif change == "source":
        doc["reproduce"]["data_mode"] = "live"
    elif change == "model":
        doc["reproduce"]["model_code_sha256"] = "other"
    elif change == "lower_tail":
        doc["baseline"]["five_year_total"]["p05"] -= 1
    else:
        doc["scenarios"].pop()
    path.write_text(json.dumps(doc))
    with pytest.raises((ValueError, KeyError)):
        replay.compare("pa", path, ref, record)


def test_rhode_island_never_counts_as_full_replication(tmp_path, monkeypatch):
    path, doc, ref, _ = fixture(tmp_path)
    doc["state_fips"] = "44"
    path.write_text(json.dumps(doc))
    with pytest.raises(ValueError, match="published figures changed"):
        replay.compare("ri", path, ref, None)
    published = replay.quant.ungroup(ref["figures"])

    def reference_hash():
        data = json.dumps(published, sort_keys=True, separators=(",", ":")).encode()
        monkeypatch.setattr(replay, "RI_PUBLISHED", replay.hashlib.sha256(data).hexdigest())

    reference_hash()
    with pytest.raises(ValueError, match="coverage"):
        replay.compare("ri", path, ref, None)
    ptr = "/district_increments/lower/summary/five_year_total"
    ref["figures"][ptr] = {"quantiles": ["p50"], "values": [2]}
    published[ptr] = {"p50": 2}
    reference_hash()
    with pytest.raises(ValueError, match="sample changed"):
        replay.compare("ri", path, ref, None)
    monkeypatch.setattr(replay, "RI_SAMPLE", replay.quant.figures_sha256(doc))
    row = replay.compare("ri", path, ref, None)
    assert "partial" in row["status"] and row["missing_figures"] == 1
