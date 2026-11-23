"""The committed SBOM (D-435): docs/sbom/glassbox.cdx.json is regenerated from the lock files and must match byte for
byte, cover every locked package with a license, and keep a closed dependency graph. Offline."""

from __future__ import annotations

import json
import shutil
import tomllib

import pytest

from tools import sbom_lock as S


def test_committed_sbom_matches_the_lock_files():
    committed = (S.ROOT / S.OUT).read_text()
    assert committed == S.render(S.build()), (
        f"{S.OUT} is stale; run: uv run --frozen python tools/sbom_lock.py and commit the result")


def test_every_locked_package_is_listed_with_a_license_and_the_graph_is_closed():
    bom = S.build()
    comps = bom["components"]
    uv = [p for p in tomllib.loads((S.ROOT / S.UV_LOCK).read_text())["package"] if "virtual" not in p["source"]]
    npm = {t: [k for k in json.loads((S.ROOT / f).read_text())["packages"] if k] for t, f in S.NPM_LOCKS.items()}
    assert sum(c["bom-ref"].startswith("pypi:") for c in comps) == len(uv)
    for tree, keys in npm.items():
        assert sorted(c["bom-ref"] for c in comps if c["bom-ref"].startswith(f"npm:{tree}:") and c["type"] == "library") \
            == sorted(f"npm:{tree}:{k}" for k in keys)
    assert all(c.get("licenses") for c in comps), "every component carries a license"
    refs = {c["bom-ref"] for c in comps} | {bom["metadata"]["component"]["bom-ref"]}
    assert len(refs) == len(comps) + 1, "bom-refs are unique"
    assert {d["ref"] for d in bom["dependencies"]} == refs
    assert all(r in refs for d in bom["dependencies"] for r in d["dependsOn"])
    assert bom["bomFormat"] == "CycloneDX" and bom["specVersion"] == "1.6"


def test_a_python_version_bump_without_a_license_row_stops_the_build(tmp_path):
    for p in [S.UV_LOCK, *S.NPM_LOCKS.values(), "pyproject.toml"]:
        (tmp_path / p).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(S.ROOT / p, tmp_path / p)
    lock = tmp_path / S.UV_LOCK
    lock.write_text(lock.read_text().replace('name = "pyyaml"\nversion = "6.0.3"', 'name = "pyyaml"\nversion = "9.9.9"'))
    with pytest.raises(S.SbomError, match="pyyaml 9.9.9"):
        S.build(tmp_path)
