"""D-270: every app bundle run gives the same run JSON (same SHA-256) when regenerated, whether its sensitivity panel is
computed in the run or read from the cache an earlier run wrote (the NH SB 282 bundle's run hash differed between two
regenerations because the run JSON carried the cache fields only on the cached path). Offline fixture data, small draws."""

from __future__ import annotations

import hashlib
import json
import subprocess
from pathlib import Path

import pytest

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


@pytest.mark.parametrize("fips,key,flags", _runs(), ids=lambda x: x if isinstance(x, str) else None)
def test_bundle_run_hash_is_the_same_computed_or_cached(data_dir, fips, key, flags):
    out = ROOT / f"outputs/tests/bundle_repro/{fips}-{key}"
    cmd = ["node", "cli/run.ts", "--state", fips, *flags, *SMALL, "--data-dir", str(data_dir), "--out-dir", str(out.relative_to(ROOT))]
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
