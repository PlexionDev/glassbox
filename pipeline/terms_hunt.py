"""Terms hunt for the five open terms questions (D-340; Paul 2026-11-07: "hunt").

What:   Reads terms, licence, disclaimer and metadata pages for the sources listed in D-334 as open terms questions
        (ADU transfer cells, PASDA, City of Philadelphia licence, New Hampshire town zoning layers, the six
        conditional registry sources) through pipeline/source_access.check() and pipeline.http (project User-Agent,
        no email header, robots, AI-agent rule, Crawl-delay). Each read records URL, UTC time, bytes, SHA-256 and the
        guard's verdict in validation/terms_hunt/evidence.json. The page bodies go to outputs/terms_hunt/raw/
        (git-ignored) so the reading in docs/TERMS-HUNT-2026-11.md can be checked against them. Hosts are registered
        with register_gated() on the D-340 basis for the read only: terms, licence, disclaimer and metadata pages;
        no data query, count or download. A refusal or an HTTP 403 is recorded and never worked around.
        D-389 (coordinator, 2026-11-10): --run d389 reads the terms and metadata pages of the E-192 parcel hosts
        (Minnesota, Nebraska, North Carolina) into validation/parcel_terms/evidence_d389.json before any host is recorded.
        D-363 phase 1 (Paul, 2026-11-08; the parcel-truth copy search, docs/PARCEL-TERMS-2026-11.md): the same reads
        under --run d363, which records them in validation/parcel_terms/evidence.json (release archive source
        parcel_terms); --check runs only the guard (source_access.check(): terms basis, robots, AI-agent rule,
        Crawl-delay; only robots.txt is fetched) on a data or download URL and records the verdict, with no data read.
Usage:  uv run python -m pipeline.terms_hunt [--run d363] [--check] <source id> <url> [<url> ...]
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import sys
from pathlib import Path
from urllib.parse import urlparse

from pipeline import bandwidth, source_access
from pipeline.http import fetch_bytes

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "validation/terms_hunt/evidence.json"
RAW = ROOT / "outputs/terms_hunt/raw"
BASIS = "D-340 terms hunt (Paul, 2026-11-07): terms, licence, disclaimer and metadata pages only"
SOURCE = "terms_hunt"
RUNS = {  # --run <name>: evidence file, raw folder, guard basis, release archive source
    "d340": (OUT, RAW, BASIS, SOURCE),
    "d363": (ROOT / "validation/parcel_terms/evidence.json", ROOT / "outputs/parcel_terms/raw",
             "D-363 phase 1 parcel copy search (Paul, 2026-11-08): terms, licence, disclaimer and metadata pages only", "parcel_terms"),
    "d389": (ROOT / "validation/parcel_terms/evidence_d389.json", ROOT / "outputs/parcel_terms_d389/raw",
             "D-389 E-192 host check (coordinator, 2026-11-10): terms, licence, disclaimer and metadata pages only", "parcel_terms"),
    # Coordinator ruling after D-396 (item 15): Kansas tax rate pages for the fiscal calculation; terms and disclaimer
    # pages read first, before any host is recorded
    # Coordinator after D-403: New Hampshire town property tax rates and per-pupil school costs, staged for the
    # regeneration; terms and policy pages read first
    "nh_fiscal": (ROOT / "validation/fiscal/nh_fiscal_terms_evidence.json", ROOT / "outputs/fiscal_terms/raw",
                  "Staging after D-403 (coordinator): New Hampshire Department of Revenue Administration and Department of Education terms and policy pages only", "terms_hunt"),
    "ks_rates": (ROOT / "validation/fiscal/ks_rates_terms_evidence.json", ROOT / "outputs/fiscal_terms/raw",
                 "Item 15 after D-396 (coordinator): Kansas Department of Revenue terms, disclaimer and policy pages only", "terms_hunt"),
    # D-416 (coordinator): Indiana, New Hampshire and Oklahoma state tax rates for the fiscal
    # calculation; terms, policy and robots pages read first, before any host is recorded
    "in_rates": (ROOT / "validation/fiscal/in_rates_terms_evidence.json", ROOT / "outputs/fiscal_terms/raw",
                 "D-416 (coordinator): Indiana Department of Revenue and Indiana General Assembly terms and policy pages only", "terms_hunt"),
    "nh_rates": (ROOT / "validation/fiscal/nh_rates_terms_evidence.json", ROOT / "outputs/fiscal_terms/raw",
                 "D-416 (coordinator): New Hampshire statute and terms pages only", "terms_hunt"),
    "ok_rates": (ROOT / "validation/fiscal/ok_rates_terms_evidence.json", ROOT / "outputs/fiscal_terms/raw",
                 "D-416 (coordinator): Oklahoma Tax Commission and Oklahoma Legislature terms and policy pages only", "terms_hunt"),
}


def state_rates_run(run: str) -> tuple:
    """D-460 follow-up (fiscal states lane; coordinator 2026-12-10): rates_<usps> for any covered state reads that
    state's revenue department terms, policy and robots pages, before any host is recorded, into
    validation/fiscal/<usps>_rates_terms_evidence.json (one file per state, as Kansas and Oklahoma)."""
    from pipeline.fiscal_states import USPS
    usps = run.removeprefix("rates_")
    if usps not in USPS.values():
        raise SystemExit(f"unknown run {run}")
    return (ROOT / f"validation/fiscal/{usps}_rates_terms_evidence.json", ROOT / "outputs/fiscal_terms/raw",
            "D-460 follow-up (coordinator, 2026-12-10): state revenue department terms, policy and robots pages only", "terms_hunt")


def _run(run: str) -> tuple:
    return RUNS[run] if run in RUNS else state_rates_run(run)


def read(url: str, run: str = "d340", check_only: bool = False) -> dict:
    _, raw, basis, source = _run(run)
    host = urlparse(url).hostname or ""
    row = {"url": url, "accessed_utc": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")}
    try:
        if check_only and source_access.registry().get(host):
            row["guard_basis"] = source_access.check(url)[:300]  # the recorded basis, not the read-only one
            row |= {"verdict": "guard allows (check only; no data read)"}
            return row
        source_access.register_gated([host], basis)
        source_access.check(url)
        if check_only:
            source_access.unregister_gated([host])
            row |= {"verdict": "robots and AI-agent rule allow (check only; host has no recorded terms basis yet; no data read)"}
            return row
        with bandwidth.source(source):
            b = fetch_bytes(url, timeout=30)
        sha = hashlib.sha256(b).hexdigest()
        raw.mkdir(parents=True, exist_ok=True)
        (raw / f"{sha}.bin").write_bytes(b)
        row |= {"verdict": "read", "bytes": len(b), "sha256": sha}
    except source_access.AccessRefused as e:
        row |= {"verdict": "refused by guard", "reason": str(e)[:300]}
    except Exception as e:  # network or HTTP error (a 403 among them): recorded, not retried around the guard
        row |= {"verdict": "error", "reason": f"{type(e).__name__}: {str(e)[:250]}"}
    return row


def main(argv: list[str]) -> None:
    run, check_only = "d340", False
    while argv and argv[0].startswith("--"):
        flag = argv.pop(0)
        if flag == "--run":
            run = argv.pop(0)
        elif flag == "--check":
            check_only = True
        else:
            raise SystemExit(f"unknown flag {flag}")
    out, raw, _, _ = _run(run)
    sid, urls = argv[0], argv[1:]
    old = json.loads(out.read_text()) if out.exists() else {
        "what": f"{run.upper()} reads (pipeline/terms_hunt.py); bodies in {raw.relative_to(ROOT)}/<sha256>.bin",
        "reads": {}}
    out.parent.mkdir(parents=True, exist_ok=True)
    for u in urls:
        r = read(u, run, check_only)
        old["reads"].setdefault(sid, []).append(r)
        print(sid, r["verdict"], u, r.get("sha256", ""), r.get("reason", ""), flush=True)
        out.write_text(json.dumps(old, indent=1) + "\n")  # after every read, so an interrupted run keeps its record


if __name__ == "__main__":
    main(sys.argv[1:])
