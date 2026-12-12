"""`make data` — acquire every source, clean it, write Parquet + provenance.

What:   For each entry in pipeline/sources.yaml: get the raw files, run the
        source's adapter `clean()`, drop any personal-data columns, write
        data/processed/<table>.parquet, and record where every byte came from.
Why:    Reproducible, automated acquisition (Rules Gate R7) with a provenance
        record a third party can check (R6, Data Provenance deliverable).
Modes:  live (default) downloads from the authoritative URL into data/raw/;
        --fixtures copies the small extracts committed in data/sample/<id>/
        instead, so CI and tests run offline through the same cleaning code.
        A --fixtures run turns on pipeline.http's offline mode: no request is
        made at all, and no tracked file is written (tests/python/test_make_data_offline.py).
Output: data/processed/*.parquet and data/processed/provenance.json.
"""

from __future__ import annotations

import argparse
import importlib
import inspect
import json
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path

import yaml

from pipeline import bandwidth, http
from pipeline.http import download, sha256_of
from pipeline.pii import drop_pii_columns

ROOT = Path(__file__).resolve().parent.parent
SOURCES = ROOT / "pipeline/sources.yaml"
SAMPLE_DIR = ROOT / "data/sample"


def load_sources(path: Path = SOURCES, retrocast: bool = False) -> list[dict]:
    """Sources `make data` builds; retrocast-only ones (D-072) are fetched by pipeline.retrocast into as-of folders,
    districts-only ones (D-081) by districts.build, city-permit ones (D-107) by pipeline.city_permits, knowledge-base
    ones (D-291) by pipeline.kb_place_data, builder economics ones (R1 section 3.3) by pipeline.builder_econ_fetch, fiscal ones (W8a, D-354) by pipeline.fiscal_fetch, market-signal ones (D-359) by pipeline.market_signals; F4 design-only ones (D-373) by no pipeline yet."""
    return [x for x in yaml.safe_load(path.read_text())["sources"]
            if not x.get("districts_only") and not x.get("city_permits_only") and not x.get("kb_only") and not x.get("builder_econ_only") and not x.get("fiscal_only") and not x.get("market_only") and not x.get("parta_only") and not x.get("f4_only") and (retrocast or not x.get("retrocast_only"))]


from pipeline.source_access import AccessRefused  # noqa: E402


def acquire(source: dict, adapter, raw_dir: Path, fixtures: bool) -> list[dict]:
    """Put the source's raw files in raw_dir; return one record per file."""
    raw_dir.mkdir(parents=True, exist_ok=True)
    records = []
    requests = getattr(adapter, "requests", None)
    # An adapter whose file list depends on a fetched index (D-239: the GTFS catalogue) takes raw_dir as well.
    takes_dir = requests is not None and "raw_dir" in inspect.signature(requests).parameters
    # Such an adapter fetches while planning, so in fixtures mode it is not called (no network): its samples stand in.
    planned = ([] if fixtures else requests(source, raw_dir)) if takes_dir else \
        requests(source) if requests else [(url, name, None) for url, name in adapter.files(source)]
    if fixtures:
        # Extracts that stand in for a large raw download (e.g. a column subset); named by the adapter.
        planned += [(f"fixture:{name}", name, None) for name in getattr(adapter, "FIXTURE_FILES", [])]
    for url, name, body in planned:
        dest = raw_dir / name
        if fixtures:
            sample = SAMPLE_DIR / source["id"] / name
            if not sample.exists():
                continue  # fixtures cover a subset of files (e.g. fewer years)
            shutil.copyfile(sample, dest)
            records.append({"url": url, "fixture": str(sample.relative_to(ROOT)),
                            "bytes": dest.stat().st_size, "sha256": sha256_of(dest)})
        else:
            print(f"  fetching {url}", flush=True)
            fetch = source.get("fetch", {})
            timeout = int(fetch.get("timeout_s", 120))  # slow server-side statistics (FEMA NFHL)
            retries = int(fetch.get("retries", 4))  # busy federal APIs (OpenFEMA 503s)
            records.append(download(url, dest, post_json=body, timeout_s=timeout, retries=retries) | ({"request": body} if body else {}))
    if not records:
        raise FileNotFoundError(f"{source['id']}: no raw files acquired")
    return records


FROZEN_MANIFEST = ROOT / "data/frozen/manifest.json"


def use_frozen(source: dict, out_dir: Path) -> dict:
    """Copy a frozen table (D-218) into data/processed after checking its SHA-256 against data/frozen/manifest.json."""
    entry = next((e for e in json.loads(FROZEN_MANIFEST.read_text())["files"] if e["source_id"] == source["id"]), None)
    if entry is None or entry["file"] != source["frozen"]:
        raise SystemExit(f"{source['id']}: {source['frozen']} is not listed in {FROZEN_MANIFEST.relative_to(ROOT)}")
    src = ROOT / entry["file"]
    if sha256_of(src) != entry["sha256"]:
        raise SystemExit(f"{source['id']}: {entry['file']} does not match its SHA-256 in the frozen manifest (D-218)")
    out = out_dir / f"{entry['table']}.parquet"
    shutil.copyfile(src, out)
    if sha256_of(out) != entry["sha256"]:
        raise SystemExit(f"{source['id']}: copy of {entry['file']} is not byte-identical")
    print(f"  frozen (D-218): {entry['file']} -> {out.name} (SHA-256 {entry['sha256'][:12]})", flush=True)
    return {"id": source["id"], "name": source["name"], "publisher": source["publisher"], "license": source["license"], "version": entry["version"],
            "status": "frozen (D-218)", "frozen_file": entry["file"], "fetched_at": entry["fetched_at"], "fetched_from": entry["fetched_from"],
            "files": entry["raw_files"], "table": entry["table"], "output_sha256": entry["sha256"]}


def _previous_record(out_dir: Path, source_id: str) -> dict | None:
    p = out_dir / "provenance.json"
    if not p.exists():
        return None
    return next((x for x in json.loads(p.read_text()).get("sources", []) if x.get("id") == source_id), None)


def built_from_fixtures(table: str, data_dir: Path = ROOT / "data") -> bool:
    """True when data_dir/processed/<table>.parquet is the table a --fixtures run wrote from data/sample/ (its provenance
    record names fixture files and its SHA-256 is the file on disk). Such a table stands in for the published one, so a
    figure or SHA-256 derived from the published table cannot be compared with it (D-322)."""
    out, prov = data_dir / "processed" / f"{table}.parquet", data_dir / "processed/provenance.json"
    if not out.exists() or not prov.exists():
        return False
    sha = sha256_of(out)
    return any(x.get("table") == table and x.get("output_sha256") == sha and any("fixture" in f for f in x.get("files", []))
               for x in json.loads(prov.read_text()).get("sources", []))


def run(data_dir: Path, fixtures: bool, only: set[str] | None = None) -> dict:
    raw_root, out_dir = data_dir / "raw", data_dir / "processed"
    out_dir.mkdir(parents=True, exist_ok=True)
    provenance = {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "mode": "fixtures" if fixtures else "live",
        "sources": [],
    }
    for source in load_sources():
        if only and source["id"] not in only:
            continue
        print(f"[{source['id']}] {source['name']}", flush=True)
        adapter = importlib.import_module(source["adapter"])
        raw_dir = raw_root / source["id"]
        if source.get("frozen") and not fixtures:  # D-218: a frozen input is copied, checksum-verified, never downloaded
            provenance["sources"].append(use_frozen(source, out_dir))
            continue
        try:
            with bandwidth.source(source["id"]):  # the run's bandwidth report counts bytes per source id (D-190)
                files = acquire(source, adapter, raw_dir, fixtures)
        except AccessRefused as exc:  # D-217: a definitive refusal; the source is limited and its committed table kept
            print(f"  limited (D-217): {exc}; the committed table is kept", flush=True)
            prev = _previous_record(out_dir, source["id"])  # the kept table keeps its provenance record
            provenance["sources"].append({**(prev or {"id": source["id"], "name": source["name"]}), "status": "limited (D-217)", "reason": str(exc),
                                          "limited_at": datetime.now(timezone.utc).isoformat(timespec="seconds")})
            continue
        table = drop_pii_columns(adapter.clean(raw_dir, source))
        table_name = source.get("table", adapter.TABLE)  # one adapter can serve several vintages
        out = out_dir / f"{table_name}.parquet"
        # Snappy keeps the files readable by every Parquet reader we ship (hyparquet, DuckDB-WASM).
        table.write_parquet(out, compression="snappy")
        print(f"  -> {out.relative_to(data_dir.parent) if data_dir.parent in out.parents else out}"
              f" ({table.height:,} rows)", flush=True)
        # An adapter may write companion tables from the same files (the rail station coverage beside rail_stops).
        extra = {}
        for name, t in (adapter.extra_tables(raw_dir, source) if hasattr(adapter, "extra_tables") else {}).items():
            t = drop_pii_columns(t)
            t.write_parquet(out_dir / f"{name}.parquet", compression="snappy")
            extra[name] = {"rows": t.height, "columns": t.columns, "output_sha256": sha256_of(out_dir / f"{name}.parquet")}
        provenance["sources"].append({
            "id": source["id"],
            "name": source["name"],
            "publisher": source["publisher"],
            "license": source["license"],
            "version": source["version"],
            "fetched_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "files": files,
            "table": table_name,
            "rows": table.height,
            "columns": table.columns,
            "output_sha256": sha256_of(out),
            **({"extra_tables": extra} if extra else {}),
            **(adapter.provenance_extra(raw_dir) if hasattr(adapter, "provenance_extra") and not fixtures else {}),  # D-241: per-feed basis
        })
    prov_path = out_dir / "provenance.json"
    if only and prov_path.exists():
        # A partial run (--only) updates its own sources and keeps the others'
        # records, so provenance always describes every table on disk.
        previous = json.loads(prov_path.read_text())
        kept = [x for x in previous.get("sources", []) if x["id"] not in only]
        provenance["sources"] = sorted(kept + provenance["sources"], key=lambda x: x["id"])
        if previous.get("mode") != provenance["mode"]:
            provenance["mode"] = "mixed"
    prov_path.write_text(json.dumps(provenance, indent=2) + "\n")
    return provenance


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--fixtures", action="store_true", help="use data/sample/ extracts instead of downloading")
    ap.add_argument("--data-dir", type=Path, default=ROOT / "data", help="where raw/ and processed/ go")
    ap.add_argument("--only", nargs="*", help="source ids to run (default: all)")
    ap.add_argument("--bandwidth-override", metavar="REASON",
                    help="fetch outside the schedule window or past the monthly data budget (pipeline/bandwidth.yaml); recorded in the run's bandwidth report")
    ap.add_argument("--bandwidth-status", action="store_true", help="print bandwidth settings, this month's use and the latest run report, then exit")
    args = ap.parse_args()
    if args.bandwidth_status:
        return bandwidth.status()
    bandwidth.set_override(args.bandwidth_override)
    if args.fixtures:  # `make data` is offline: any request in this process is refused before it is made (pipeline/http.py)
        http.set_offline("make data builds from the committed extracts in data/sample/")
    try:
        run(args.data_dir, args.fixtures, set(args.only) if args.only else None)
    except bandwidth.BandwidthStop as exc:
        print(f"bandwidth protection stopped acquisition: {exc}", file=sys.stderr)
        return 3
    return 0


if __name__ == "__main__":
    sys.exit(main())
