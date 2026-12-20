"""Offline checks for the separate five-year PA SB 1346 state and county comparison."""

from copy import deepcopy
import json
import os
import subprocess
import sys

import polars as pl
from polars.testing import assert_frame_equal
import pytest

from tools import sb1346_audit as audit


def fixture(src):
    src.mkdir()
    frame = pl.DataFrame({"sumlev": ["040", "050", "610", "612", "620", "622", None],
                          "estimate": [1.05, 3.25, 7.7, 5.1, 6., 7., None]})
    sources = []
    for name in ("acs5_households_age", "acs5_place_housing"):
        path = src / f"{name}.parquet"
        frame.write_parquet(path)
        sources.append({"table": name, "rows": frame.height, "output_sha256": audit.digest(path)})
    (src / "provenance.json").write_text(json.dumps({"mode": "fixtures", "sources": sources}))
    return frame


def test_only_district_parts_are_removed_from_private_copy(tmp_path):
    src, dest = tmp_path / "source", tmp_path / "copy"
    frame = fixture(src)
    originals = {p: audit.digest(p) for p in src.iterdir()}
    info = audit.prepare(src, dest)
    assert all(audit.digest(p) == sha for p, sha in originals.items())
    assert audit.digest(dest / "acs5_place_housing.parquet") == originals[src / "acs5_place_housing.parquet"]
    table = dest / "acs5_households_age.parquet"
    assert_frame_equal(pl.read_parquet(table), frame[[0, 1, 2, 4, 6]], check_exact=True)
    age = json.loads((dest / "provenance.json").read_text())["sources"][0]
    assert age["rows"] == info["retained_rows"] == 5
    assert age["output_sha256"] == info["subset_sha256"] == audit.digest(table)
    assert info["original_sha256"] == originals[src / table.name]


def test_changed_input_refused(tmp_path):
    fixture(tmp_path / "inputs")
    (tmp_path / "inputs/acs5_place_housing.parquet").write_bytes(b"changed")
    with pytest.raises(ValueError, match="checksum mismatch"):
        audit.prepare(tmp_path / "inputs", tmp_path / "copy")


@pytest.mark.parametrize("label", audit.CASES)
def test_published_options_and_complete_comparison(label):
    reference = audit.Q.load(label)
    assert reference["run"]["offline_command"] == audit.Q.OFFLINE_PREFIX + " ".join(audit.argv(label))
    groups = deepcopy({k: v for k, v in reference["figures"].items() if not k.startswith("/district_increments/")})
    groups[audit.HEADLINES["all_adu_types"]]["values"][9] += 1
    result = audit.compare(groups, reference["figures"])
    assert len(result["differences"]) == 1 and result["differences"][0]["delta"] == 1
    assert result["counts"]["county"]["identical"] == 67 * 9 * 3
    with pytest.raises(ValueError, match="missing"):
        audit.compare({}, reference["figures"])
    with pytest.raises(ValueError, match="Unexpected"):
        audit.compare(reference["figures"], reference["figures"])
    groups["/baseline/counties/*/five_year_total"]["name"].reverse()
    with pytest.raises(ValueError, match="identifiers"):
        audit.compare(groups, reference["figures"])


def test_cli_keeps_both_city_exclusions_mandatory(tmp_path):
    args = audit.argv("pa_sb1346")
    args[args.index("--exclude-places") + 1] = "4260000:42101"
    p = subprocess.run(["node", "--import", "./tests/model/no-network.ts", *args[1:], "--out-dir", str(tmp_path)],
                       cwd=audit.ROOT, capture_output=True, text=True)
    assert p.returncode != 0 and "add --exclude-places 4260000:42101,4261000:42003" in p.stderr
    assert not list(tmp_path.iterdir())


def test_original_cli_stops_on_missing_blocks_and_runs_with_scoped_data(tmp_path):
    """Exercise both paths with few draws. The audit itself always uses production draws."""
    env = {**os.environ, "GLASSBOX_OFFLINE": "1"}
    src, subset = tmp_path / "raw/processed", tmp_path / "subset"
    subprocess.run([sys.executable, "-m", "pipeline.run", "--fixtures", "--data-dir", str(src.parent)],
                   cwd=audit.ROOT, env=env, check=True, stdout=subprocess.DEVNULL)
    audit.prepare(src, subset)
    cmd = ["node", "--import", "./tests/model/no-network.ts", *audit.argv("pa_sb1346")[1:],
           "--draws", "40", *audit.REPORT_FLAGS, "--out-dir", str(tmp_path / "runs"), "--data-dir"]
    path = tmp_path / "runs/run_42.json"
    p = subprocess.run([*cmd, str(src)], cwd=audit.ROOT, env=env, capture_output=True, text=True)
    assert p.returncode == 1 and "sld_block_assignment.parquet" in p.stderr
    assert not path.exists()
    subprocess.run([*cmd, str(subset)], cwd=audit.ROOT, env=env, check=True, stdout=subprocess.DEVNULL)
    run = json.loads(path.read_text())
    assert "district_increments" not in run and "counts" not in run["long_range_context"]
    assert "cache" not in run["sensitivity"]
    assert run["excluded_places"]["places"] == audit.EXCLUSIONS
    assert run["excluded_places"]["counties"]["42101"]["lots_reached"] == 0
    assert 0 < run["excluded_places"]["counties"]["42003"]["lots_reached"] < 1
    assert len(run["baseline"]["counties"]) == 67
