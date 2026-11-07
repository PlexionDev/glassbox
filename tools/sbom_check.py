"""SBOM completeness check (D-331): every installed dependency named in a lockfile is in its CycloneDX SBOM.

What:   `make sbom` writes three CycloneDX JSON files into outputs/sbom/ (Python environment, root npm, app npm).
        This check reads each SBOM and its lockfile and fails when a package that is installed on this machine
        is missing from the SBOM, or when an SBOM component carries no license. Lockfile entries for other
        platforms (for example Windows-only or Linux-only binaries) are not installed here, so they are listed
        as "not installed on this platform" rather than counted as missing.
Why:    The challenge asks for an exported SBOM; a partial one would not describe what was shipped.
Usage:  uv run --frozen python tools/sbom_check.py [--dir outputs/sbom]
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import tomllib
from importlib import metadata
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def norm(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def components(path: Path) -> dict[str, dict]:
    data = json.loads(path.read_text())
    return {c["name"] if not c.get("group") else f"{c['group']}/{c['name']}": c for c in data.get("components", [])}


def has_license(c: dict) -> bool:
    for entry in c.get("licenses", []):
        if entry.get("expression") or (entry.get("license") or {}).get("id") or (entry.get("license") or {}).get("name"):
            return True
    return False


def check_npm(sbom: Path, lockfile: Path, problems: list[str]) -> str:
    comps = components(sbom)
    lock = json.loads(lockfile.read_text())
    want, absent = 0, 0
    for key, info in lock["packages"].items():
        if not key or info.get("link"):
            continue
        name = key.rsplit("node_modules/", 1)[-1]
        if not (lockfile.parent / key / "package.json").is_file():
            absent += 1  # optional or platform package not installed on this machine
            continue
        want += 1
        c = comps.get(name)
        if c is None:
            problems.append(f"{sbom.name}: {name}@{info.get('version')} is installed but missing from the SBOM")
        elif not has_license(c):
            problems.append(f"{sbom.name}: {name} has no license in the SBOM")
    return f"{sbom.name}: {want} installed lockfile packages, all checked; {absent} lockfile entries not installed on this platform"


def check_python(sbom: Path, problems: list[str]) -> str:
    comps = {norm(k): v for k, v in components(sbom).items()}
    lock = tomllib.loads((ROOT / "uv.lock").read_text())
    want, absent = 0, 0
    for p in lock.get("package", []):
        if "virtual" in p.get("source", {}) or "editable" in p.get("source", {}):
            continue
        try:
            metadata.version(p["name"])
        except metadata.PackageNotFoundError:
            absent += 1
            continue
        want += 1
        c = comps.get(norm(p["name"]))
        if c is None:
            problems.append(f"{sbom.name}: {p['name']}@{p.get('version')} is installed but missing from the SBOM")
        elif not has_license(c):
            problems.append(f"{sbom.name}: {p['name']} has no license in the SBOM")
    return f"{sbom.name}: {want} installed uv.lock packages, all checked; {absent} not installed on this platform"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--dir", default="outputs/sbom")
    out = ROOT / ap.parse_args().dir
    problems: list[str] = []
    notes = []
    files = {"python.cdx.json": None, "npm.cdx.json": ROOT / "package-lock.json", "app-npm.cdx.json": ROOT / "app/package-lock.json"}
    for name, lock in files.items():
        path = out / name
        if not path.is_file():
            problems.append(f"{path.relative_to(ROOT)} missing (run make sbom)")
            continue
        notes.append(check_python(path, problems) if lock is None else check_npm(path, lock, problems))
    for n in notes:
        print(n)
    for p in problems:
        print("FAIL", p)
    print("SBOM check:", "FAIL" if problems else "PASS")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
