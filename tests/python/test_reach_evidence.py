"""Offline release checks for the matched Pennsylvania reach exhibit.

Use the published summaries, then alter individual inputs in memory to
exercise wrong signs, mismatched settings and attempts to fill failed runs.
"""
import hashlib
import json
from pathlib import Path

import pytest

from tools import reach_evidence as reach


def test_only_the_paired_distribution_measures_the_change():
    report = reach.build_reach()
    assert report == reach.build_reach()
    assert report["draws"] == 5000 and report["years"] == list(range(2027, 2032))
    totals = report["all_types"]
    assert totals == {"excluded": [3772, 7269, 13086], "included": [3872, 7501, 13477], "paired": [64, 185, 468]}
    assert totals["paired"][1] != totals["included"][1] - totals["excluded"][1]
    assert totals["paired"][1] != sum(c["paired"][1] for c in report["cities"])
    assert {c["geoid"]: c["paired"] for c in report["cities"]} == {"42101": [13, 64, 206], "42003": [29, 99, 315]}
    assert (report["counties"], report["unchanged"]) == (67, 65)
    assert report["detached"] == {"excluded": [1402, 3208, 6489], "included": [1431, 3298, 6669], "paired": None}
    assert report["clock"] == {"days": 14, "excluded": [23, 100, 286], "included": None, "headline_change": [0, 0, 0]}
    assert report["spread"] == {"planned": 42, "done": 25, "failed": 17, "included_failed": 17, "included_done": 0}
    assert len(report["sources"]) == 7
    for path, digest in report["sources"].items():
        assert hashlib.sha256((reach.ROOT / path).read_bytes()).hexdigest() == digest
    assert "failed" not in json.dumps(report["runs"])


@pytest.mark.parametrize("file,keys,value,reason", [
    ("amend.json", ["runs", reach.BOTH, "command"], "node cli/run.ts --state 42 --set seed=1", reach.BOTH),
    ("levers.json", ["runs", reach.OUT, "settings", "adu_clock"], "on", "run settings"),
    ("amend.json", ["model_code_sha256"], "different", "model code"),
    (reach.PAIR_FILE, ["pairs", reach.OUT + "|" + reach.BOTH, "state"], [100, 232, 391], "reversed pair"),
    (reach.PAIR_FILE, ["pairs", reach.OUT + "|" + reach.SB, "state"], [23, 100, 286], "clock"),
    (reach.PAIR_FILE, ["pairs", reach.OUT + "|" + reach.BOTH, "counties", "42001"], [0, 1, 1], "county scope"),
    ("result.json", ["headlines", "sb1346", "rows", 1, "figures"], {"sb1346": {"p50": 7501}}, "spread outcome"),
    ("result.json", ["headlines", "sb1346", "runs", "failed"], 0, "spread counts"),
])
def test_rejects_inconsistent_inputs(monkeypatch, file, keys, value, reason):
    original = Path.read_bytes

    def changed(path):
        raw = original(path)
        if not path.as_posix().endswith("/" + file):
            return raw
        document = node = json.loads(raw)
        for key in keys[:-1]:
            node = node[key]
        node[keys[-1]] = value
        return json.dumps(document).encode()

    monkeypatch.setattr(Path, "read_bytes", changed)
    with pytest.raises(ValueError, match=reason):
        reach.build_reach()
