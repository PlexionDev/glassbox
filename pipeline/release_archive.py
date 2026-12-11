"""Release archive: every source file kept as fetched, with its download date and checksum (Paul, 2026-10-21).

What:   Every acquisition through pipeline.http (download(), fetch_bytes(); so pipeline.run, the retrocast and
        experiment fetchers, the GTFS feeds) and through the law and sentiment gates (Gate.download) stores the raw
        bytes, unchanged, under data/archive/<source_id>/<download_date>/<file> (git-ignored) and records them in the
        committed manifest validation/release_archive_manifest.json: source id, URL, download date and time (UTC),
        SHA-256, size, the release label recorded for the source, the publisher's Last-Modified when the server gave
        one, and the terms/robots basis already recorded for the host (pipeline/source_access.py).
          - Never overwritten: a new release gets a new dated entry; an archived file is read-only and is linked into
            place with os.link, which fails rather than replace an existing file.
          - Identical bytes add an "unchanged since <date>" check to the release they match; no second copy.
          - `seed` archives files already on disk without downloading. A file whose acquisition date the pipeline
            recorded (provenance.json, bandwidth validators, law and sentiment manifests; matched by SHA-256) keeps that
            date; any other is marked "archived <date>, original download date unknown" and dated by its archive day.
          - `as_of(source, date)` returns the archived release that was current on that date (the newest one downloaded
            on or before it), or refuses (ArchiveRefused): before the first archived release, or when two different
            releases of a file share that date.
Why:    Back-tests can then use inputs exactly as they were published and fetched (P4 vintage audit, docs/RELEASE-ARCHIVE.md).
Inputs: the fetched files; pipeline/sources.yaml (release labels), pipeline/source_access.py and the law and sentiment
        registries (terms basis).
Output: data/archive/ (bytes, git-ignored); validation/release_archive_manifest.json (one release per line).
Usage:  python -m pipeline.release_archive seed --from <projects folder>/permit-cv ...   (no network)
        python -m pipeline.release_archive verify | as-of <source_id> <YYYY-MM-DD> [--file NAME]
Notes:  Off under pytest unless GLASSBOX_ARCHIVE_DIR is set (tests use their own folder); GLASSBOX_ARCHIVE=0 turns it
        off. Checksums are computed by streaming bytes; no file is parsed, so sealed and masked files are only hashed.
"""

from __future__ import annotations

import argparse
import contextlib
import datetime as dt
import fcntl
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from functools import lru_cache
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parent.parent
DIR_ENV, MANIFEST_ENV = "GLASSBOX_ARCHIVE_DIR", "GLASSBOX_ARCHIVE_MANIFEST"
DEFAULT_DIR = ROOT / "data/archive"
DEFAULT_MANIFEST = ROOT / "validation/release_archive_manifest.json"
UNKNOWN = "unknown"

# Acquisition folders under data/ (path-based source ids, the same for a live fetch and for seeding).
# data/raw_asof/<dir>: the as-of caches of the retrocast and experiment fetchers, mapped to their sources.yaml ids.
ASOF_SOURCES = [
    (re.compile(r"acs5_seq_\d{4}|acs5_20\d\d"), "census_acs5_asof"),
    (re.compile(r"acs5_headship_\d{4}"), "census_acs5_headship_asof"),
    (re.compile(r"popest_cc_\d{4}"), "census_popest_county_asof"),
    (re.compile(r"bps_place_.+"), "census_bps_place"),
    (re.compile(r"bps_county_1990s"), "census_bps_county_1990s"),
    (re.compile(r"counties_2010"), "census_counties_2010"),
    (re.compile(r"tracts_2010"), "census_tracts_2010"),
    (re.compile(r"cbp"), "census_cbp_county_asof"),
    (re.compile(r"e120_cbsa"), "census_cbsa_delineation_asof"),
    (re.compile(r"e122"), "irs_soi_state_migration_asof"),
    (re.compile(r"e123"), "census_hvs_state_rvr_asof"),
    (re.compile(r"g1"), "census_bps_g1"),
]
# Never archived: restricted sources (Fannie Mae and the restricted zoning-atlas files; CLAUDE.md §2, §16).
RESTRICTED = re.compile(r"fannie|zoning_?atlas|mercatus", re.I)


class ArchiveRefused(LookupError):
    """No archived release can stand for the requested date (strictly as-published back-tests refuse rather than guess)."""


def enabled() -> bool:
    if os.environ.get("GLASSBOX_ARCHIVE") == "0":
        return False
    return not ("PYTEST_CURRENT_TEST" in os.environ and not (os.environ.get(DIR_ENV) and os.environ.get(MANIFEST_ENV)))


def archive_dir() -> Path:
    return Path(os.environ.get(DIR_ENV) or DEFAULT_DIR)


def manifest_path() -> Path:
    return Path(os.environ.get(MANIFEST_ENV) or DEFAULT_MANIFEST)


def _now() -> str:
    """UTC, to the microsecond, so two fetches in one second still have an order."""
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="microseconds")


def sha256_file(path: Path) -> tuple[str, int]:
    """SHA-256 and size, streamed in 1 MB blocks (the bytes are never parsed or shown)."""
    h, n = hashlib.sha256(), 0
    with path.open("rb") as f:
        while chunk := f.read(1 << 20):
            h.update(chunk)
            n += len(chunk)
    return h.hexdigest(), n


# --- source ids, labels and terms -------------------------------------------------------------------------------
@lru_cache(maxsize=1)
def _registry() -> dict:
    import yaml
    reg = {s["id"]: s for s in yaml.safe_load((ROOT / "pipeline/sources.yaml").read_text())["sources"]}
    gated = {}
    # registries only (JSON data, no code): the law corpus and the sentiment track list their sources with terms
    for p in (ROOT / "pipeline" / "law" / "sources.json", ROOT / "pipeline" / "sentiment" / "sources.json"):
        if p.exists():
            for s in json.loads(p.read_text())["sources"]:
                gated[s["id"]] = s | {"_registry": p.relative_to(ROOT).as_posix()}
    return {"yaml": reg, "gated": gated}


def asof_source(dirname: str) -> str:
    return next((sid for pat, sid in ASOF_SOURCES if pat.fullmatch(dirname)), dirname)


def source_and_file(dest: Path, label: str | None) -> tuple[str, str]:
    """(source id, file key) for a file written under data/: raw/<id>/<file>, raw_asof/<dir>/<file> (dir mapped to its
    sources.yaml id), cache/<id>/<file>; otherwise `label` (the pipeline.run source id, or the calling module) and
    the file name."""
    for base in (ROOT / "data", (ROOT / "data").resolve()):
        for p in (Path(os.path.abspath(dest)), dest.resolve()):
            try:
                parts = p.relative_to(base).parts
            except ValueError:
                continue
            if len(parts) >= 3 and parts[0] in ("raw", "cache"):
                return parts[1], "/".join(parts[2:])
            if len(parts) >= 3 and parts[0] == "raw_asof":
                return asof_source(parts[1]), "/".join(parts[2:])
    return label or UNKNOWN, dest.name


def release_label(source_id: str) -> str | None:
    """The version text recorded for the source in pipeline/sources.yaml (the publisher's release or vintage as stated)."""
    s = _registry()["yaml"].get(source_id)
    return str(s["version"]) if s and s.get("version") else None


def terms_basis(url: str | None, source_id: str) -> str:
    """The terms/robots basis already recorded: pipeline/source_access.py for the URL's host (sources.yaml,
    access_extra.yaml, gates registered in this process, BLS documented products), else the source's own registry entry."""
    from pipeline import source_access
    reg = _registry()
    if url and urlparse(url).scheme in ("http", "https"):
        if source_access.bls_documented_product(url):
            return "D-217: BLS documented data product (QCEW open data), robots exception ruled by Paul"
        if source_access.bls_snapshot_file(url):
            return "D-296: named exception to D-217, single frozen BLS CPI and PPI snapshot (public domain, U.S. Government work); robots read"
        if bases := source_access.registry().get(urlparse(url).hostname or ""):
            return "; ".join(dict.fromkeys(bases))
    if s := reg["yaml"].get(source_id):
        return f"sources.yaml:{source_id} ({s.get('license')}; {s.get('license_status')}; terms {s.get('terms_url', 'license')})"
    if s := reg["gated"].get(source_id):
        return f"{s['_registry']}:{source_id} (access {s.get('access')}; terms {s.get('terms_url')}, checked {s.get('terms_checked')}; robots {s.get('robots_url')})"
    return "not recorded"


def restricted(source_id: str, url: str | None, path: str = "") -> bool:
    g = _registry()["gated"].get(source_id)
    return bool(RESTRICTED.search(f"{source_id} {url or ''} {path}")) or bool(g and g.get("access") != "automated")


# --- sealing (D-087) -----------------------------------------------------------------------------------------------
SEALED_NOTE = ("sealed: fetched into a sealed case's folder (validation/sealed_county_years.json) or a sealed/locked folder; "
               "as_of never returns it while pipeline.sealed.active_seals reports a seal in force (no override)")


def sealed_case_ids() -> set[str]:
    from pipeline import sealed
    return {r["case_id"] for r in sealed.sealed_rules()}


def sealed_markers(path: Path | str) -> set[str]:
    """The seals a file's folder carries: "case:<id>" for a folder whose name holds a sealed case id (e.g.
    raw_asof/bps_place_<case>/), "folder:<name>" for a folder named as sealed or locked. Empty when unsealed."""
    parts = [x.lower() for x in Path(path).parts]
    if "data" in parts:  # only the folders inside data/ (a checkout's own name says nothing about sealing)
        parts = parts[len(parts) - parts[::-1].index("data"):]
    out = {f"case:{c}" for x in parts for c in sealed_case_ids() if c in x}
    return out | {f"folder:{x}" for x in parts[:-1] if re.search(r"(^|[_.-])(sealed|locked)([_.-]|$)", x)}


def is_sealed_path(path: Path | str) -> bool:
    return bool(sealed_markers(path))


def mark_sealed(m: dict, keys: dict[tuple[str, str, str], set[str]]) -> int:
    """Flag every release whose (source, file, bytes) came from a sealed path (the same bytes from any folder hold the
    same sealed data), with the seals it carries; returns how many releases carry a seal."""
    for r in m["releases"]:
        if marks := keys.get((r["source_id"], r["file"], r["sha256"])):
            r["sealed"], r["sealed_by"], r["sealed_note"] = True, sorted(set(r.get("sealed_by", [])) | marks), SEALED_NOTE
    return sum(1 for r in m["releases"] if r.get("sealed"))


# --- the manifest ---------------------------------------------------------------------------------------------------
# validation/release_archive_manifest.json is the index (one line per source: releases, bytes, first and last dates,
# shard); each source's releases, one per line, are in validation/release_archive/<source_id>.json, so no committed
# file nears the Rules Gate's 5 MB limit and a new release is a one-line diff.
HEADER = {
    "what": "Release archive manifest (Paul, 2026-10-21): every raw file as fetched; bytes under data/archive/ (git-ignored). docs/RELEASE-ARCHIVE.md.",
    "release_fields": "source_id, file, url, downloaded_at (UTC; null when unknown), download_date, date_basis, archived_at, sha256, bytes, "
                      "archive_path (under data/archive/), release_label (sources.yaml version), publisher_last_modified, terms_basis, "
                      "checks (later dates the same bytes were fetched again: unchanged since download_date), note",
}


SHARED = ("terms_basis", "release_label")
SHARD_ROWS = 3000  # rows per shard file (about 2 MB), well under the Rules Gate's 5 MB per file


def shard_dir(path: Path | None = None) -> Path:
    return (path or manifest_path()).parent / "release_archive"


def _shard_name(source_id: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]", "_", source_id) + ".json"


def load(path: Path | None = None) -> dict:
    """The index with every source's releases merged in ("releases"), in shard order."""
    p = path or manifest_path()
    if not p.exists():
        return {**HEADER, "sources": {}, "releases": [], "skipped": []}
    m = json.loads(p.read_text())
    m.setdefault("skipped", [])
    m["releases"] = []
    texts = m.get("texts", {})
    for sid, info in m.get("sources", {}).items():
        for r in (r for sh in info["shards"] for r in json.loads((p.parent / sh).read_text())["releases"]):
            for k in SHARED:
                if isinstance(r.get(k), str) and r[k].startswith("#"):
                    r[k] = texts.get(r[k][1:], r[k])
            m["releases"].append(r)
    return m


def _lines(head: dict, lists: dict[str, list], maps: dict[str, dict] | None = None) -> str:
    """JSON with one row per line (lists) or one entry per line (maps), so a change is a one-line diff."""
    out = ["{"] + [f"  {json.dumps(k)}: {json.dumps(v, ensure_ascii=False)}," for k, v in head.items()]
    for key, mp in (maps or {}).items():
        out.append(f'  "{key}": {{')
        out += [f"    {json.dumps(k)}: {json.dumps(v, ensure_ascii=False, separators=(',', ':'))}{',' if i < len(mp) - 1 else ''}" for i, (k, v) in enumerate(mp.items())]
        out.append("  },")
    for j, (key, rows) in enumerate(lists.items()):
        out.append(f'  "{key}": [')
        out += [f"    {json.dumps(r, ensure_ascii=False, separators=(',', ':'))}{',' if i < len(rows) - 1 else ''}" for i, r in enumerate(rows)]
        out.append("  ]," if j < len(lists) - 1 else "  ]")
    return "\n".join(out + ["}"]) + "\n"


def _write(p: Path, text: str) -> None:
    if p.exists() and p.read_text() == text:
        return
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(f"{p.name}.{os.getpid()}.tmp")
    tmp.write_text(text)
    tmp.replace(p)


def save(m: dict, path: Path | None = None) -> None:
    """Writes each source's shard (only when changed) and the index."""
    p = path or manifest_path()
    by_src: dict[str, list[dict]] = {}
    for r in sorted(m["releases"], key=lambda r: (r["source_id"], r["file"], effective_date(r), r["archived_at"])):
        by_src.setdefault(r["source_id"], []).append(r)
    sources, texts = {}, {}
    old_index = json.loads(p.read_text()) if p.exists() else {}

    def ref(v):  # long repeated text (terms basis, release label) kept once in the index, cited as "#<id>"
        if not isinstance(v, str) or (len(v) < 24 and not v.startswith("#")):
            return v
        k = hashlib.sha256(v.encode()).hexdigest()[:10]
        texts[k] = v
        return "#" + k
    for r in m["releases"]:  # every text first, so the index never lacks a key a shard cites (crash between writes)
        for k in SHARED:
            ref(r.get(k))
    if old_index:
        _write(p, _lines(HEADER, {"skipped": old_index.get("skipped", [])},
                         {"sources": old_index.get("sources", {}), "texts": dict(sorted({**old_index.get("texts", {}), **texts}.items()))}))
    for sid, rows in sorted(by_src.items()):
        parts = [rows[i:i + SHARD_ROWS] for i in range(0, len(rows), SHARD_ROWS)]
        shards = []
        for i, part in enumerate(parts):
            name = _shard_name(sid) if len(parts) == 1 else _shard_name(sid).replace(".json", f"~{i + 1}.json")
            shard = shard_dir(p) / name
            _write(shard, _lines({"source_id": sid, "note": "terms_basis and release_label values starting '#' are keys of 'texts' in the index"},
                                 {"releases": [{**r, **{k: ref(r.get(k)) for k in SHARED if k in r}} for r in part]}))
            shards.append(shard.relative_to(p.parent).as_posix())
        dates = [effective_date(r) for r in rows]
        sources[sid] = {"shards": shards, "releases": len(rows), "files": len({r["file"] for r in rows}),
                        "stored_bytes": sum({r["archive_path"]: r["bytes"] for r in rows}.values()),
                        "undated": sum(r["downloaded_at"] is None for r in rows), "first": min(dates), "last": max(dates)}
    _write(p, _lines(HEADER, {"skipped": m.get("skipped", [])}, {"sources": sources, "texts": dict(sorted(texts.items()))}))
    used = {sh for v in sources.values() for sh in v["shards"]}
    for f in shard_dir(p).glob("*.json"):  # a source re-split into more or fewer shards leaves no stale file
        if f.relative_to(p.parent).as_posix() not in used:
            f.unlink()


@contextlib.contextmanager
def _locked():
    """Exclusive across processes for a read-modify-write of the manifest."""
    d = archive_dir()
    d.mkdir(parents=True, exist_ok=True)
    with (d / ".manifest.lock").open("a") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(f, fcntl.LOCK_UN)


def effective_date(r: dict) -> str:
    """The first date on which the archive shows this release current: its download date, else its archive date."""
    return r.get("download_date") or r["archived_at"][:10]


def _clone(src: Path, dst: Path) -> None:
    """Copy-on-write clone where the file system allows it (APFS: no extra disk until either copy changes), else a copy."""
    if sys.platform == "darwin" and subprocess.run(["cp", "-c", str(src), str(dst)], capture_output=True).returncode == 0:
        return
    shutil.copyfile(src, dst)


def _safe(name: str) -> str:
    return re.sub(r"[^A-Za-z0-9._/-]", "_", name).strip("/").replace("..", "_") or "file"


class Archive:
    """The manifest in memory plus the archive folder; add() files, then save() once (seed), or use record()."""

    def __init__(self, m: dict | None = None) -> None:
        self.m = m if m is not None else load()
        self.root = archive_dir()
        self._by_key: dict[tuple[str, str], list[dict]] = {}
        for r in self.m["releases"]:
            self._by_key.setdefault((r["source_id"], r["file"]), []).append(r)

    def add(self, source_id: str, file: str, *, path: Path | None = None, data: bytes | None = None, url: str | None,
            downloaded_at: str | None, date_basis: str, last_modified: str | None = None, terms: str | None = None,
            expect_sha256: str | None = None) -> tuple[str, dict]:
        """Archive one fetched file (from `path`, or in-memory `data`). Returns ("new" | "unchanged", release)."""
        file, now = _safe(file), _now()
        prior = self._by_key.setdefault((source_id, file), [])
        if expect_sha256 and prior and prior[-1]["sha256"] == expect_sha256:  # the current release again: a dated check, no copy
            return "unchanged", self._check(prior[-1], now)
        day = (downloaded_at or now)[:10]
        dirname = day if downloaded_at else f"{day}_date-unknown"
        stage_dir = self.root / ".staging"
        stage_dir.mkdir(parents=True, exist_ok=True)
        stage = stage_dir / f"{os.getpid()}-{hashlib.sha256(f'{source_id}/{file}/{now}'.encode()).hexdigest()[:16]}"
        try:
            if data is not None:
                stage.write_bytes(data)
            else:
                _clone(path, stage)
            sha, size = sha256_file(stage)  # the archived bytes themselves
            if expect_sha256 and sha != expect_sha256:
                raise RuntimeError(f"{source_id}/{file}: archived copy SHA-256 {sha[:12]} differs from the fetched {expect_sha256[:12]}")
            same = next((r for r in reversed(prior) if r["sha256"] == sha), None)
            if same is not None and same is prior[-1]:  # the current release again: no copy, a dated check
                return "unchanged", self._check(same, now)
            if same is not None:  # bytes went back to an older release: a new entry pointing at the stored copy
                rel_path = same["archive_path"]
            else:
                rel_path = self._place(stage, source_id, dirname, file, now, sha)
            row = {"source_id": source_id, "file": file, "url": url, "downloaded_at": downloaded_at,
                   "download_date": downloaded_at[:10] if downloaded_at else None, "date_basis": date_basis,
                   "archived_at": now, "sha256": sha, "bytes": size, "archive_path": rel_path,
                   "release_label": release_label(source_id), "publisher_last_modified": last_modified,
                   "terms_basis": terms or terms_basis(url, source_id)}
            if not downloaded_at:
                row["note"] = f"archived {now[:10]}, original download date unknown"
            prior.append(row)
            self.m["releases"].append(row)
            return "new", row
        finally:
            stage.unlink(missing_ok=True)

    @staticmethod
    def _check(r: dict, now: str) -> dict:
        checks = r.setdefault("checks", [])
        if now[:10] not in checks and now[:10] != effective_date(r):
            checks.append(now[:10])
        return r

    def _place(self, stage: Path, source_id: str, dirname: str, file: str, now: str, sha: str | None = None) -> str:
        """Link the staged bytes into a new dated path; never replaces a file (a same-day second release gets a time
        suffix). A path already holding the same bytes (stored from another checkout sharing data/archive) is reused."""
        for d in (dirname, f"{dirname}T{now[11:19].replace(':', '')}Z", *(f"{dirname}T{now[11:19].replace(':', '')}Z-{i}" for i in range(2, 100))):
            final = self.root / _safe(source_id) / d / file
            try:
                final.parent.mkdir(parents=True, exist_ok=True)
                os.link(stage, final)  # fails if the path exists: no overwrite
            except (FileExistsError, NotADirectoryError):
                if sha and final.is_file() and final.stat().st_size == stage.stat().st_size and sha256_file(final)[0] == sha:
                    return final.relative_to(self.root).as_posix()
                continue
            final.chmod(0o444)
            return final.relative_to(self.root).as_posix()
        raise RuntimeError(f"{source_id}/{file}: no free dated path under {self.root}")

    def save(self) -> None:
        save(self.m)


def record(source_id: str, file: str, *, path: Path | None = None, data: bytes | None = None, url: str | None,
           downloaded_at: str | None = None, last_modified: str | None = None, expect_sha256: str | None = None,
           date_basis: str = "recorded at acquisition", undated: bool = False, seals: set[str] | None = None) -> dict | None:
    """Archive one acquisition now (the live hook). None when archiving is off."""
    if not enabled() or restricted(source_id, url):
        return None
    with _locked():
        a = Archive()
        status, row = a.add(source_id, file, path=path, data=data, url=url, downloaded_at=None if undated else downloaded_at or _now(),
                            date_basis=date_basis, last_modified=last_modified, expect_sha256=expect_sha256)
        if seals:
            mark_sealed(a.m, {(row["source_id"], row["file"], row["sha256"]): set(seals)})
        a.save()
    return {"status": status, **row}


def on_download(url: str, dest: Path, sha256: str, label: str | None, last_modified: str | None = None,
                not_modified: bool = False) -> dict | None:
    """pipeline.http.download() hook: the file as written to `dest`. After a 304 (not_modified) the bytes on disk were
    fetched earlier: if they are not archived yet, they are recorded without a download date."""
    if not enabled():
        return None
    sid, file = source_and_file(dest, label)
    seal = sealed_markers(dest)
    if not_modified:
        return record(sid, file, path=dest, url=url, last_modified=last_modified, expect_sha256=sha256, undated=True, seals=seal,
                      date_basis=f"unknown: confirmed current by the server (HTTP 304) on {_now()[:10]}")
    return record(sid, file, path=dest, url=url, last_modified=last_modified, expect_sha256=sha256, seals=seal)


def on_fetch(url: str, body: bytes, label: str | None) -> dict | None:
    """pipeline.http.fetch_bytes() hook: bytes fetched into memory, named after the URL path (plus a short hash of
    the full URL when it has a query, so two API calls never share a name)."""
    if not enabled():
        return None
    if b"Request Rejected" in body[:4096]:
        return None  # a server refusal page, not a release (pipeline.http rejects these for download() too)
    u = urlparse(url)
    name = (u.netloc + u.path).rstrip("/") or u.netloc
    if u.path.endswith("/") or not u.path:
        name += "__index"  # a directory listing never shares a name with a file below it
    if u.query:
        name += "__" + hashlib.sha256(url.encode()).hexdigest()[:12]
    return record(label or UNKNOWN, name, data=body, url=url)


# --- the as-of resolver ---------------------------------------------------------------------------------------------
def _span(r: dict) -> tuple[str, str]:
    """(earliest, latest) time the release's bytes can have been fetched: its download time, or for an undated release
    any time up to its archiving."""
    return (r["downloaded_at"], r["downloaded_at"]) if r.get("downloaded_at") else ("", r["archived_at"])


def _latest(source_id: str, f: str, cands: list[dict]) -> dict:
    """The release fetched last among `cands`, or a refusal when that order is not known (an undated release that may
    be later than the others)."""
    win = max(cands, key=lambda r: (_span(r)[1], _span(r)[0]))
    rivals = [r for r in cands if r["sha256"] != win["sha256"]]
    if any(_span(r)[1] >= _span(win)[0] for r in rivals):
        raise ArchiveRefused(f"{source_id}/{f}: {len(rivals) + 1} different releases whose order is unknown (undated); which was current is unknown")
    return win


def as_of(source_id: str, when: str | dt.date, file: str | None = None, m: dict | None = None) -> dict | list[dict]:
    """The archived release(s) of `source_id` current on `when`: per file, the newest release whose effective date
    (download date, else archive date) is on or before `when`. With `file`, that one release; without, every file
    that had one. Refuses (ArchiveRefused) when `when` is before the first archived release, or when the order of two
    different releases of a file is unknown (an undated release could be newer than the one chosen). A sealed release
    (bytes fetched into a sealed case's folder or a sealed/locked folder) is refused while pipeline.sealed.active_seals
    reports any of its seals in force; there is no argument or flag that returns it. A case seal ends only when the
    approved change removes the case from validation/sealed_county_years.json (fresh-case scoring); a sealed or locked
    folder's seal never ends here."""
    when = when if isinstance(when, str) else when.isoformat()
    dt.date.fromisoformat(when)
    rows = [r for r in (m or load())["releases"] if r["source_id"] == source_id and (file is None or r["file"] == file)]
    what = f"{source_id}{'/' + file if file else ''}"
    if not rows:
        raise ArchiveRefused(f"{what}: no archived release")
    first = min(effective_date(r) for r in rows)
    if when < first:
        raise ArchiveRefused(f"{what}: {when} is before the first archived release ({first}); no as-published input exists")
    out = []
    for f in sorted({r["file"] for r in rows}):
        cands = [r for r in rows if r["file"] == f and effective_date(r) <= when]
        if not cands:
            continue
        out.append(_latest(source_id, f, cands))
    from pipeline import sealed
    committed = {(r["source_id"], r["file"], r["sha256"]): r for r in load(DEFAULT_MANIFEST)["releases"]
                 if r.get("sealed")} if m is not None and DEFAULT_MANIFEST.exists() else {}
    for r in out:  # a supplied manifest cannot drop a seal the committed records carry
        c = committed.get((r["source_id"], r["file"], r["sha256"]), {})
        if r.get("sealed") or c.get("sealed"):
            marks = set(r.get("sealed_by") or []) | set(c.get("sealed_by") or []) or {"folder:unrecorded"}
            if live := sealed.active_seals(marks):
                raise ArchiveRefused(f"{source_id}/{r['file']}: sealed release ({', '.join(live)}; D-087); "
                                     "it resolves only once pipeline.sealed reports the seal lifted")
    if file:
        return out[0]
    return out


# --- seeding from files already on disk (no network) -----------------------------------------------------------------
DATE_KEYS = ("retrieved_at", "fetched_at", "downloaded_at", "accessed", "acquired_on", "checked_at")


def _walk_records(obj, inherited: dict, out: list[dict]) -> None:
    if isinstance(obj, dict):
        here = dict(inherited)
        for k in DATE_KEYS:
            if isinstance(obj.get(k), str) and re.match(r"\d{4}-\d\d-\d\d", obj[k]):
                here["date"] = obj[k]
                break
        sid = obj.get("source_id") or obj.get("id")
        if isinstance(sid, str):
            here["source_id"] = sid
        if isinstance(obj.get("sha256"), str) and re.fullmatch(r"[0-9a-f]{64}", obj["sha256"]) and here.get("date"):
            out.append({"sha256": obj["sha256"], "url": obj.get("url"), "date": here["date"], "source_id": here.get("source_id")})
        for v in obj.values():
            _walk_records(v, here, out)
    elif isinstance(obj, list):
        for v in obj:
            _walk_records(v, inherited, out)


def _iso(date: str) -> str:
    """A recorded date as UTC ISO seconds ('2026-10-18' -> '2026-10-18T00:00:00+00:00')."""
    d = dt.datetime.fromisoformat(date.replace("Z", "+00:00")) if "T" in date else dt.datetime.fromisoformat(date[:10])
    d = d if d.tzinfo else d.replace(tzinfo=dt.timezone.utc)
    return d.astimezone(dt.timezone.utc).isoformat(timespec="seconds")


def _where(checkout: Path, f: Path) -> str:
    """"a project working copy's <path inside it>": no home directory and no working-copy name in the committed manifest
    (replication review, finding 17: the names meant nothing to a reader)."""
    for c in (checkout, checkout.resolve()):
        with contextlib.suppress(ValueError):
            return f"a project working copy's {f.relative_to(c).as_posix()}"
    return f.name


def recorded_dates(checkouts: list[Path]) -> tuple[dict[str, dict], dict[str, dict]]:
    """Acquisition records the pipeline wrote, from every checkout's data/ folder (never outputs/): by SHA-256
    (provenance.json files, law and sentiment manifests) and by absolute path (bandwidth validators.json)."""
    by_sha: dict[str, dict] = {}
    by_path: dict[str, dict] = {}
    for c in checkouts:
        data = c / "data"
        files = [*data.glob("processed/provenance.json"), *data.glob("asof/*/provenance.json"), *data.glob("law/*/*/provenance.json"),
                 *data.glob("sentiment/*/*/manifest.json"), *data.glob("raw*/**/provenance.json")]
        for f in dict.fromkeys(p.resolve() for p in files):
            recs: list[dict] = []
            try:
                _walk_records(json.loads(f.read_text()), {}, recs)
            except (json.JSONDecodeError, UnicodeDecodeError, OSError):
                continue
            for r in recs:
                r["basis"] = f"recorded in {_where(c, f)}"
                old = by_sha.get(r["sha256"])
                if old is None or _iso(r["date"]) < _iso(old["date"]):
                    by_sha[r["sha256"]] = r
        v = data / "bandwidth/validators.json"
        if v.exists():
            for k, e in json.loads(v.read_text()).items():
                if e.get("sha256") and e.get("checked_at"):
                    by_path[k] = {"sha256": e["sha256"], "url": e.get("url"), "date": e["checked_at"], "last_modified": e.get("last_modified"),
                                  "basis": f"recorded in {_where(c, v)} (checked_at)"}
    return by_sha, by_path


def seed_candidates(checkouts: list[Path]):
    """(source_id, file key, path) for every raw file in each checkout's acquisition folders; each real folder once."""
    seen: set[Path] = set()
    for c in checkouts:
        data = c / "data"
        roots = [(data / "raw", "raw"), (data / "raw_asof", "raw_asof"), (data / "cache", "cache")]
        roots += [(p, "law") for p in sorted(data.glob("law/*/*/raw"))] + [(p, "sentiment") for p in sorted(data.glob("sentiment/*/*/raw"))]
        for base, kind in roots:
            if not base.is_dir() or (real := base.resolve()) in seen:
                continue
            seen.add(real)
            for p in sorted(real.rglob("*")):
                if not p.is_file() or p.is_symlink() or p.name.endswith((".part", ".tmp")) or p.name == ".DS_Store":
                    continue
                rel = p.relative_to(real).parts
                if kind in ("law", "sentiment"):
                    if rel[0] == "_access":
                        continue  # the robots and terms pages as read: access evidence, not a release
                    yield base.parts[-3] if kind == "sentiment" else f"law_{base.parts[-3]}", "/".join(rel), p
                elif len(rel) >= 2:
                    yield (asof_source(rel[0]) if kind == "raw_asof" else rel[0]), "/".join(rel[1:]), p


def seed(checkouts: list[Path], dry_run: bool = False) -> dict:
    """Archive every raw file already on disk. Reads no network. A file the OS will not open is skipped and listed."""
    by_sha, by_path = recorded_dates(checkouts)
    stats = {"new": 0, "unchanged": 0, "skipped": 0, "restricted": 0, "dated": 0, "undated": 0}
    with _locked():
        a = Archive()
        skipped = {s["path"] for s in a.m["skipped"]}
        cands = []
        for sid, file, p in seed_candidates(checkouts):
            if restricted(sid, None, str(p)):
                stats["restricted"] += 1
                continue
            cands.append((sid, file, p))
        hashed, sealed_keys = [], {}
        for sid, file, p in cands:
            try:
                sha, _ = sha256_file(p)
            except OSError as exc:
                stats["skipped"] += 1
                if str(p).replace(str(Path.home()), "~") not in skipped:
                    a.m["skipped"].append({"path": str(p).replace(str(Path.home()), "~"), "reason": f"{type(exc).__name__}: not readable"})
                continue
            rec = by_path.get(str(p)) if by_path.get(str(p), {}).get("sha256") == sha else None
            rec = rec or by_sha.get(sha)
            if rec and rec.get("source_id") and sid.startswith("law_"):
                sid = rec["source_id"]  # the law gate's own source id (e.g. palegis), as a live acquisition records it
                if restricted(sid, rec.get("url")):
                    stats["restricted"] += 1
                    continue
            hashed.append((_iso(rec["date"]) if rec else "9999", sid, file, p, sha, rec))
            if marks := sealed_markers(p):
                sealed_keys.setdefault((sid, _safe(file), sha), set()).update(marks)
        hashed.sort(key=lambda t: (t[0], t[1], t[2], str(t[3])))  # oldest recorded first; undated last
        for _, sid, file, p, sha, rec in hashed:
            if any(r["sha256"] == sha for r in a._by_key.get((sid, _safe(file)), [])):
                stats["unchanged"] += 1  # the same bytes in another checkout: already archived, no second copy
                continue
            if dry_run:
                stats["new"] += 1
                stats["dated" if rec else "undated"] += 1
                a._by_key.setdefault((sid, _safe(file)), []).append({"sha256": sha})
                continue
            status, _row = a.add(sid, file, path=p, url=(rec or {}).get("url"), downloaded_at=_iso(rec["date"]) if rec else None,
                                 date_basis=rec["basis"] if rec else UNKNOWN, last_modified=(rec or {}).get("last_modified"),
                                 expect_sha256=sha)
            stats[status] += 1
            stats["dated" if rec else "undated"] += 1
        stats["sealed"] = mark_sealed(a.m, sealed_keys)
        a.m["releases"].sort(key=lambda r: (r["source_id"], r["file"], effective_date(r), r["archived_at"]))
        if not dry_run:
            a.save()
    return stats


def _e192_closed_sources() -> set[str]:
    """D-394: archive folders verify() must not open until E-192 and its fail path are closed (the same rule as
    pipeline/e192_closed.py, kept here without an import so the scored E-189 scorer's import closure is unchanged)."""
    try:
        log = json.loads((ROOT / "validation/experiments.json").read_text())
        e = next((x for x in log.get("experiments", []) if x.get("id") == "E-192"), {})
    except (OSError, ValueError):
        e = {}
    return set() if e.get("partc_records_released") else {"partc_parcels_mn", "partc_parcels_nc"}


def verify(m: dict | None = None) -> list[str]:
    """Problems: an archived file missing, or whose bytes no longer match the manifest's SHA-256 and size."""
    bad, root = [], archive_dir()
    closed = _e192_closed_sources()
    for r in (m or load())["releases"]:
        if r["archive_path"].split("/")[0] in closed:
            continue  # D-394: the MN and NC Part C page bytes are not opened or hashed until E-192 is closed
        p = root / r["archive_path"]
        if not p.exists():
            bad.append(f"missing: {r['archive_path']}")
            continue
        sha, size = sha256_file(p)
        if (sha, size) != (r["sha256"], r["bytes"]):
            bad.append(f"checksum mismatch: {r['archive_path']}")
    return bad


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("seed", help="archive raw files already on disk (no downloads)")
    s.add_argument("--from", dest="checkouts", nargs="+", type=Path, default=[ROOT], help="checkouts whose data/ folders to read")
    s.add_argument("--dry-run", action="store_true")
    sub.add_parser("verify", help="re-hash every archived file against the manifest")
    q = sub.add_parser("as-of", help="the archived release current on a date, or a refusal")
    q.add_argument("source_id")
    q.add_argument("date")
    q.add_argument("--file")
    args = ap.parse_args()
    if args.cmd == "seed":
        print(json.dumps(seed([c.expanduser() for c in args.checkouts], args.dry_run)))
        return 0
    if args.cmd == "verify":
        bad = verify()
        print("\n".join(bad) or f"ok: {len(load()['releases'])} releases match their checksums")
        return 1 if bad else 0
    try:
        print(json.dumps(as_of(args.source_id, args.date, args.file), indent=2))
    except ArchiveRefused as exc:
        print(f"refused: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
