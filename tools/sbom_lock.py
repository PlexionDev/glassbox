"""Committed software bill of materials read straight from the lock files (D-435).

What:   One CycloneDX 1.6 JSON file, docs/sbom/glassbox.cdx.json, listing every package pinned in uv.lock (Python),
        package-lock.json (root npm tree) and app/package-lock.json (app npm tree): name, version, package URL,
        license, the lock file's own hash of the published archive, whether it is a runtime, development or
        optional package, and the dependency graph. Nothing is fetched and nothing installed is read, so the file
        is the same on every machine and in every checkout for the same lock files.
Why:    The challenge asks for an SBOM; `make sbom` (D-331) writes tool-made SBOMs into outputs/ (not committed,
        and they need the network to fetch the generators). This one is committed and checked: make test fails
        when it no longer matches the lock files (tests/python/test_sbom_lock.py).
Usage:  uv run --frozen python tools/sbom_lock.py           write docs/sbom/glassbox.cdx.json
        uv run --frozen python tools/sbom_lock.py --check   exit 1 when the committed file is stale
Python licenses: uv.lock carries no license field, so PYTHON_LICENSES below records each locked version's license
(from the package's own metadata, as pip-licenses reads it for the R2 check). A version change in uv.lock without a
matching row here stops the script, so a bump cannot ship with an unreviewed license.
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import re
import sys
import tomllib
import uuid
from pathlib import Path
from urllib.parse import quote

ROOT = Path(__file__).resolve().parent.parent
OUT = Path("docs/sbom/glassbox.cdx.json")
UV_LOCK = Path("uv.lock")
NPM_LOCKS = {"root": Path("package-lock.json"), "app": Path("app/package-lock.json")}

# name -> (locked version, SPDX license expression). Keep in step with uv.lock.
PYTHON_LICENSES = {
    "colorama": ("0.4.6", "BSD-3-Clause"),
    "et-xmlfile": ("2.0.0", "MIT"),
    "iniconfig": ("2.3.1", "MIT"),
    "openpyxl": ("3.1.5", "MIT"),
    "packaging": ("26.3", "Apache-2.0 OR BSD-2-Clause"),
    "pip-licenses": ("5.5.5", "MIT"),
    "pluggy": ("1.6.0", "MIT"),
    "polars": ("2.1.0", "MIT"),
    "polars-runtime-32": ("2.1.0", "MIT"),
    "prettytable": ("3.18.0", "BSD-3-Clause"),
    "pygments": ("2.21.0", "BSD-2-Clause"),
    "pypdf": ("6.21.4", "BSD-3-Clause"),
    "pyshp": ("3.1.6", "MIT"),
    "pytest": ("9.2.0", "MIT"),
    "pytest-socket": ("0.8.1", "MIT"),
    "pyyaml": ("6.0.3", "MIT"),
    "wcwidth": ("0.9.2", "MIT"),
}

HASH_ALGS = {"sha1": "SHA-1", "sha256": "SHA-256", "sha384": "SHA-384", "sha512": "SHA-512"}


class SbomError(Exception):
    pass


def license_entry(expr: str) -> list[dict]:
    expr = expr.strip()
    if not expr:
        return []
    if re.search(r"\s(OR|AND|WITH)\s|[()]", expr):
        return [{"expression": expr}]
    return [{"license": {"id": expr}}]


def prop(name: str, value: str) -> dict:
    return {"name": f"glassbox:{name}", "value": value}


def reachable(graph: dict[str, list[str]], roots: list[str]) -> set[str]:
    seen: set[str] = set()
    stack = list(roots)
    while stack:
        n = stack.pop()
        if n in seen:
            continue
        seen.add(n)
        stack.extend(graph.get(n, []))
    return seen


def python_part(root: Path) -> tuple[list[dict], list[dict], list[str]]:
    lock = tomllib.loads((root / UV_LOCK).read_text())
    packages = lock.get("package", [])
    project = next(p for p in packages if "virtual" in p.get("source", {}) or "editable" in p.get("source", {}))
    graph = {p["name"]: sorted({d["name"] for d in p.get("dependencies", [])}) for p in packages}
    runtime_roots = sorted({d["name"] for d in project.get("dependencies", [])})
    dev_roots = sorted({d["name"] for group in (project.get("dev-dependencies") or {}).values() for d in group})
    runtime = reachable(graph, runtime_roots)
    dev = reachable(graph, dev_roots) - runtime

    ref = {p["name"]: f"pypi:{p['name']}@{p['version']}" for p in packages if p is not project}
    components, deps = [], []
    for p in sorted(packages, key=lambda p: p["name"]):
        if p is project:
            continue
        name, version = p["name"], p["version"]
        row = PYTHON_LICENSES.get(name)
        if row is None or row[0] != version:
            raise SbomError(f"uv.lock pins {name} {version}; add or update its row in PYTHON_LICENSES (tools/sbom_lock.py)")
        c: dict = {"type": "library", "bom-ref": ref[name], "name": name, "version": version,
                   "scope": "required" if name in runtime else "excluded",
                   "licenses": license_entry(row[1]), "purl": f"pkg:pypi/{name}@{version}"}
        sdist = p.get("sdist") or {}
        wheels = p.get("wheels") or []
        dist = sdist or (wheels[0] if len(wheels) == 1 else {})
        if dist.get("hash"):
            alg, _, digest = dist["hash"].partition(":")
            c["hashes"] = [{"alg": HASH_ALGS[alg], "content": digest}]
        if dist.get("url"):
            c["externalReferences"] = [{"type": "distribution", "url": dist["url"]}]
        c["properties"] = [prop("lockfile", str(UV_LOCK)), prop("dependency-kind", "development" if name in dev else "runtime")]
        components.append(c)
        deps.append({"ref": ref[name], "dependsOn": [ref[d] for d in graph[name] if d in ref]})
    unused = sorted(set(PYTHON_LICENSES) - set(ref))
    if unused:
        raise SbomError(f"PYTHON_LICENSES has rows for packages no longer in uv.lock: {', '.join(unused)}")
    return components, deps, [ref[n] for n in runtime_roots + dev_roots if n in ref]


def npm_name(key: str) -> str:
    return key.rsplit("node_modules/", 1)[-1]


def npm_purl(name: str, version: str) -> str:
    if name.startswith("@"):
        scope, _, base = name.partition("/")
        return f"pkg:npm/{quote(scope)}/{base}@{version}"
    return f"pkg:npm/{name}@{version}"


def npm_resolve(packages: dict, from_key: str, dep: str) -> str | None:
    """Node's lookup: the nearest node_modules/<dep> walking up from the requiring package's folder."""
    base = from_key
    while True:
        cand = f"{base}/node_modules/{dep}" if base else f"node_modules/{dep}"
        if cand in packages:
            return cand
        if not base:
            return None
        cut = base.rfind("/node_modules/")
        base = base[:cut] if cut >= 0 else ""


def npm_part(root: Path, tree: str, lockfile: Path) -> tuple[list[dict], list[dict], dict, list[str]]:
    lock = json.loads((root / lockfile).read_text())
    if lock.get("lockfileVersion") not in (2, 3):
        raise SbomError(f"{lockfile}: lockfileVersion 2 or 3 is required")
    packages = lock["packages"]
    ref = {k: f"npm:{tree}:{k}" for k in packages if k}
    components, deps = [], []
    edges: dict[str, list[str]] = {}
    for key in sorted(packages):
        info = packages[key]
        want = {**info.get("dependencies", {}), **info.get("optionalDependencies", {}), **info.get("peerDependencies", {})}
        if key == "":
            want = {**want, **info.get("devDependencies", {})}
        edges[key] = sorted({r for r in (npm_resolve(packages, key, d) for d in want) if r})
    for key in sorted(k for k in packages if k):
        info = packages[key]
        if info.get("link"):
            raise SbomError(f"{lockfile}: linked package {key} is not supported")
        name, version = info.get("name") or npm_name(key), info.get("version", "")
        lic = info.get("license", "")
        if not isinstance(lic, str):
            raise SbomError(f"{lockfile}: {key} has a non-string license field")
        dev, opt = bool(info.get("dev") or info.get("devOptional")), bool(info.get("optional") or info.get("devOptional"))
        kind = "development" if dev else "runtime"
        c: dict = {"type": "library", "bom-ref": ref[key], "name": name, "version": version,
                   "scope": "optional" if opt and not dev else ("excluded" if dev else "required"),
                   "licenses": license_entry(lic), "purl": npm_purl(name, version)}
        if name.startswith("@"):
            c["group"], c["name"] = name.split("/", 1)
        integ = info.get("integrity", "")
        if "-" in integ:
            alg, _, b64 = integ.split()[0].partition("-")
            if alg in HASH_ALGS:
                c["hashes"] = [{"alg": HASH_ALGS[alg], "content": base64.b64decode(b64).hex()}]
        if info.get("resolved"):
            c["externalReferences"] = [{"type": "distribution", "url": info["resolved"]}]
        props = [prop("lockfile", str(lockfile)), prop("lockfile-path", key), prop("dependency-kind", kind)]
        if opt:
            props.append(prop("optional", "true"))
        for field in ("os", "cpu"):
            if info.get(field):
                props.append(prop(field, ",".join(info[field])))
        c["properties"] = props
        components.append(c)
        deps.append({"ref": ref[key], "dependsOn": [ref[k] for k in edges[key]]})
    top = packages[""]
    head = {"name": top.get("name", tree), "version": top.get("version", ""), "license": top.get("license", "")}
    return components, deps, head, [ref[k] for k in edges[""]]


def lock_digest(root: Path) -> str:
    h = hashlib.sha256()
    for p in [UV_LOCK, *NPM_LOCKS.values()]:
        h.update(str(p).encode() + b"\0" + hashlib.sha256((root / p).read_bytes()).hexdigest().encode() + b"\n")
    h.update(json.dumps(PYTHON_LICENSES, sort_keys=True).encode())
    return h.hexdigest()


def build(root: Path = ROOT) -> dict:
    project = tomllib.loads((root / "pyproject.toml").read_text())["project"]
    py_comps, py_deps, py_top = python_part(root)
    np_comps, np_deps, _, np_top = npm_part(root, "root", NPM_LOCKS["root"])
    app_comps, app_deps, app_head, app_top = npm_part(root, "app", NPM_LOCKS["app"])
    app_ref = "npm:app:"
    app_component = {"type": "application", "bom-ref": app_ref, "name": app_head["name"], "version": app_head["version"],
                     "licenses": license_entry(app_head["license"]),
                     "properties": [prop("lockfile", str(NPM_LOCKS["app"])), prop("dependency-kind", "runtime")]}
    lock_hashes = [prop(f"lockfile-sha256:{p}", hashlib.sha256((root / p).read_bytes()).hexdigest())
                   for p in [UV_LOCK, *NPM_LOCKS.values()]]
    return {
        "$schema": "http://cyclonedx.org/schema/bom-1.6.schema.json",
        "bomFormat": "CycloneDX",
        "specVersion": "1.6",
        "serialNumber": f"urn:uuid:{uuid.uuid5(uuid.NAMESPACE_URL, 'glassbox-sbom:' + lock_digest(root))}",
        "version": 1,
        "metadata": {
            "tools": {"components": [{"type": "application", "name": "tools/sbom_lock.py",
                                      "description": "reads uv.lock, package-lock.json and app/package-lock.json; no network"}]},
            "component": {"type": "application", "bom-ref": "glassbox", "name": project["name"],
                          "version": project["version"], "licenses": license_entry(project.get("license", ""))},
            "properties": lock_hashes,
        },
        "components": [*py_comps, *np_comps, app_component, *app_comps],
        "dependencies": [
            {"ref": "glassbox", "dependsOn": [*py_top, *np_top, app_ref]},
            *py_deps, *np_deps,
            {"ref": app_ref, "dependsOn": app_top},
            *app_deps,
        ],
    }


def render(bom: dict) -> str:
    return json.dumps(bom, indent=1, ensure_ascii=False) + "\n"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--check", action="store_true", help="exit 1 when the committed SBOM does not match the lock files")
    args = ap.parse_args()
    try:
        text = render(build())
    except SbomError as exc:
        print("SBOM: FAIL", exc)
        return 1
    out = ROOT / OUT
    if args.check:
        if not out.is_file() or out.read_text() != text:
            print(f"SBOM: STALE {OUT} does not match the lock files; run: uv run --frozen python tools/sbom_lock.py")
            return 1
        print(f"SBOM: current ({OUT})")
        return 0
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text)
    n = len(json.loads(text)["components"])
    print(f"SBOM: wrote {OUT} ({n} components)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
