"""D-270: every app bundle run gives the same run JSON (same SHA-256) when regenerated, whether its sensitivity panel is
computed in the run or read from the cache an earlier run wrote (the NH SB 282 bundle's run hash differed between two
regenerations because the run JSON carried the cache fields only on the cached path). Offline fixture data, small draws."""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
from pathlib import Path

import polars as pl
import pytest
import yaml

from pipeline.run import built_from_fixtures

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "outputs/tests/bundle_repro/fixture-data"
SMALL = ["--draws", "40", "--sensitivity-draws", "8"]


def _runs():
    cfg = json.loads((ROOT / "app/bundles.config.json").read_text())
    return [(s["fips"], key, [*cfg.get("run_flags", []), *flags]) for s in cfg["states"] for key, flags in (s.get("runs") or {"current": []}).items()]


@pytest.fixture(scope="module")
def data_dir():
    """The acquired data when present (every bundle run can read it), else the offline fixtures (CI)."""
    if (ROOT / "data/processed/districts/sld_block_assignment.parquet").exists():
        return Path("data/processed")
    if not (DATA / "processed").exists():
        subprocess.run(["uv", "run", "--frozen", "python", "-m", "pipeline.run", "--fixtures", "--data-dir", str(DATA)], cwd=ROOT, check=True,
                       capture_output=True)
    return (DATA / "processed").relative_to(ROOT)


def _short_history_error(data_dir, fips, key):
    # The offline extracts include five recent years for these states as inputs
    # to other estimates. Only their fixture current-law runs lack a full trend.
    if ROOT / data_dir != DATA / "processed" or key != "current" or fips not in {"06", "12", "24", "41"}:
        return None
    assert built_from_fixtures("permits_county_annual", DATA)
    rows = pl.read_parquet(DATA / "processed/permits_county_annual.parquet", columns=["state_fips", "year"])
    years = rows.filter(pl.col("state_fips") == fips)["year"].unique().sort().to_list()
    params = yaml.safe_load((ROOT / "assumptions/baseline.yaml").read_text())["parameters"]
    window = next(p["value"] for p in params if p["id"] == "fit_window_years")
    if len(years) >= window:
        return None
    assert years == list(range(2021, 2026)), f"{fips}: unexpected fixture history {years}"
    return f"fitWindowYears {window} needs 3..{len(years)} years of history"


@pytest.mark.parametrize("fips,key,flags", _runs(), ids=lambda x: x if isinstance(x, str) else None)
def test_bundle_run_hash_is_the_same_computed_or_cached(data_dir, fips, key, flags, tmp_path):
    cmd = ["node", "cli/run.ts", "--state", fips, *flags, *SMALL, "--data-dir", str(data_dir)]
    expected = _short_history_error(data_dir, fips, key)
    if expected is not None:
        # A fresh output folder cannot contain a prior full-data run.
        p = subprocess.run([*cmd, "--out-dir", str(tmp_path)], cwd=ROOT, capture_output=True, text=True,
                           env={**os.environ, "GLASSBOX_STACK": ""})
        assert p.returncode == 1 and p.stderr.strip() == expected, p.stderr[-800:]
        assert not list(tmp_path.rglob("run_*.json"))
        return
    out = ROOT / f"outputs/tests/bundle_repro/{fips}-{key}"
    cmd.extend(["--out-dir", str(out.relative_to(ROOT))])
    hashes = []
    for attempt in ("computed", "cached"):
        p = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
        missing = "ENOENT" in p.stderr or "no permit data for state FIPS" in p.stderr  # D-353 states have no offline fixtures
        if p.returncode not in (0, 2) and missing and "fixture-data" in str(data_dir):
            pytest.skip(f"{fips} {key}: an input this run needs is not in the offline fixtures")
        assert p.returncode in (0, 2), p.stderr[-800:]
        run = out / f"run_{fips}.json"
        doc = json.loads(run.read_text())
        if attempt == "computed":  # the first run must have computed the panel: remove its cache, then rerun from scratch
            cache = ROOT / doc["sensitivity"]["cache"]
            cache.unlink()
            p = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
            assert p.returncode in (0, 2), p.stderr[-800:]
            assert cache.exists()
        hashes.append(hashlib.sha256(run.read_bytes()).hexdigest())
    assert hashes[0] == hashes[1], f"{fips} {key}: run JSON differs between a computed and a cached sensitivity panel"
