"""Release archive (Paul, 2026-10-21; pipeline/release_archive.py): an entry is written on acquisition, entries are
never overwritten, the manifest's checksums match the archived bytes, and the as-of resolver refuses dates before the
first archived release. Local fakes only (R17): urllib is replaced by the in-memory server of test_bandwidth."""

from __future__ import annotations

import hashlib
import json
import random
import stat
import urllib.request

import pytest

from pipeline import bandwidth, http
from pipeline import release_archive as ra
from test_bandwidth import FakeServer, Opener


@pytest.fixture
def arch(monkeypatch, tmp_path):
    monkeypatch.setenv(ra.DIR_ENV, str(tmp_path / "archive"))
    monkeypatch.setenv(ra.MANIFEST_ENV, str(tmp_path / "manifest.json"))
    return tmp_path


@pytest.fixture
def srv(monkeypatch, tmp_path, arch):
    server = FakeServer()
    monkeypatch.setattr(urllib.request, "urlopen", server)
    monkeypatch.setattr(urllib.request, "build_opener", lambda *a: Opener(server))
    monkeypatch.setattr(bandwidth.time, "sleep", lambda s: None)
    bandwidth.configure(dict(bandwidth.DEFAULTS), tmp_path / "bw")
    yield server
    bandwidth._meter = None


def _sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def test_archive_is_off_in_tests_unless_pointed_at_a_folder(monkeypatch):
    monkeypatch.delenv(ra.DIR_ENV, raising=False)
    assert not ra.enabled()  # other test files never write to data/archive or the committed manifest


def test_an_archive_entry_is_written_on_acquisition(srv, arch):
    url = "https://a.test/files/data.csv"
    srv.put(url, b"v1 bytes", etag='"v1"', last_modified="Mon, 05 Oct 2026 10:00:00 GMT")
    with bandwidth.source("demo_source"):
        http.download(url, arch / "dl" / "data.csv")
    [r] = ra.load()["releases"]
    assert (r["source_id"], r["file"], r["url"], r["sha256"], r["bytes"]) == ("demo_source", "data.csv", url, _sha(b"v1 bytes"), 8)
    assert r["download_date"] == r["downloaded_at"][:10] and r["date_basis"] == "recorded at acquisition"
    assert r["publisher_last_modified"] == "Mon, 05 Oct 2026 10:00:00 GMT" and r["terms_basis"]
    stored = ra.archive_dir() / r["archive_path"]
    assert r["archive_path"] == f"demo_source/{r['download_date']}/data.csv" and stored.read_bytes() == b"v1 bytes"
    assert not stored.stat().st_mode & (stat.S_IWUSR | stat.S_IWGRP | stat.S_IWOTH)  # read-only
    # fetch_bytes is archived too, under a name from the URL
    srv.put("https://a.test/api?x=1", b'{"a":1}')
    with bandwidth.source("demo_api"):
        http.fetch_bytes("https://a.test/api?x=1")
    api = [x for x in ra.load()["releases"] if x["source_id"] == "demo_api"]
    assert len(api) == 1 and api[0]["sha256"] == _sha(b'{"a":1}') and api[0]["file"].startswith("a.test/api__")
    # a directory listing, then a file below it (pipeline/g1_data.py): both archived, distinct names
    srv.put("https://a.test/County/", b"listing")
    srv.put("https://a.test/County/co2020a.txt", b"county file")
    with bandwidth.source("demo_api"):
        http.fetch_bytes("https://a.test/County/")
        http.fetch_bytes("https://a.test/County/co2020a.txt")
    files = {x["file"] for x in ra.load()["releases"] if x["source_id"] == "demo_api"}
    assert {"a.test/County__index", "a.test/County/co2020a.txt"} <= files


def test_entries_are_never_overwritten(srv, arch):
    url, dest = "https://a.test/files/data.csv", arch / "dl" / "data.csv"
    srv.put(url, b"release one", etag='"v1"')
    with bandwidth.source("demo_source"):
        http.download(url, dest)
        http.download(url, dest)  # 304: the same release, confirmed; no second copy
        srv.put(url, b"release two", etag='"v2"')
        http.download(url, dest)  # a new release on the same day: a new dated entry beside the first
        dest.unlink()
        srv.put(url, b"release two", etag='"v2b"')
        http.download(url, dest)  # identical bytes again (checksum): unchanged, no copy
    rels = sorted(ra.load()["releases"], key=lambda r: r["downloaded_at"])
    assert [r["sha256"] for r in rels] == [_sha(b"release one"), _sha(b"release two")]
    assert ra.as_of("demo_source", "2030-01-01", file="data.csv")["sha256"] == _sha(b"release two")
    one, two = (ra.archive_dir() / r["archive_path"] for r in rels)
    assert one != two and one.read_bytes() == b"release one" and two.read_bytes() == b"release two"
    assert sum(1 for p in ra.archive_dir().rglob("*") if p.is_file() and p.name == "data.csv") == 2
    # placing bytes at an existing path never replaces it
    a = ra.Archive()
    stage = arch / "stage"
    stage.write_bytes(b"other")
    rel = a._place(stage, "demo_source", rels[0]["archive_path"].split("/")[1], "data.csv", ra._now())
    assert rel not in (rels[0]["archive_path"], rels[1]["archive_path"]) and one.read_bytes() == b"release one"


def test_manifest_checksums_match_the_archived_bytes(srv, arch):
    for i in range(3):
        srv.put(f"https://a.test/f{i}.bin", bytes([i]) * (1000 + i))
        with bandwidth.source("demo_source"):
            http.download(f"https://a.test/f{i}.bin", arch / "dl" / f"f{i}.bin")
    assert ra.verify() == []
    r = ra.load()["releases"][0]
    p = ra.archive_dir() / r["archive_path"]
    p.chmod(0o644)
    p.write_bytes(b"tampered")
    assert ra.verify() == [f"checksum mismatch: {r['archive_path']}"]


def test_committed_manifest_is_consistent_and_matches_local_bytes():
    m = ra.load(ra.DEFAULT_MANIFEST)
    rels = m["releases"]
    assert rels, "validation/release_archive_manifest.json has no releases"
    keys: dict = {}
    for r in rels:
        assert len(r["sha256"]) == 64 and r["bytes"] >= 0 and r["terms_basis"] and r["archive_path"].startswith(r["source_id"] + "/")
        assert (r["downloaded_at"] is None) == r["date_basis"].startswith("unknown")
        assert r.get("sealed") in (None, True)
        if r["downloaded_at"] is None:
            assert r["note"].endswith("original download date unknown") and "_date-unknown" in r["archive_path"]
        k = (r["source_id"], r["file"], r["sha256"])
        assert k not in keys or keys[k] == r["archive_path"]  # identical bytes are never stored twice (a revert reuses the copy)
        keys[k] = r["archive_path"]
    assert not any(ra.RESTRICTED.search(r["source_id"] + " " + (r["url"] or "")) for r in rels)
    # Where the git-ignored bytes are on this machine, a sample of the smaller files must match (the full check is
    # `python -m pipeline.release_archive verify`).
    local = [r for r in rels if (ra.DEFAULT_DIR / r["archive_path"]).exists() and r["bytes"] < 5_000_000]
    for r in random.Random(0).sample(local, min(25, len(local))):
        assert ra.sha256_file(ra.DEFAULT_DIR / r["archive_path"]) == (r["sha256"], r["bytes"])


def _rel(date: str | None, sha: str, archived: str = "2026-10-21T00:00:00+00:00", file: str = "x.csv", at: str = "T12:00:00+00:00") -> dict:
    return {"source_id": "s", "file": file, "sha256": sha, "download_date": date, "downloaded_at": date and date + at, "archived_at": archived}


def test_resolver_refuses_dates_before_the_first_archived_release():
    m = {"releases": [_rel("2026-10-15", "a" * 64), _rel("2026-10-18", "b" * 64), _rel(None, "c" * 64, file="y.csv")]}
    with pytest.raises(ra.ArchiveRefused, match="before the first archived release"):
        ra.as_of("s", "2026-10-14", m=m)
    with pytest.raises(ra.ArchiveRefused, match="before the first archived release"):
        ra.as_of("s", "2020-01-01", file="x.csv", m=m)
    with pytest.raises(ra.ArchiveRefused, match="no archived release"):
        ra.as_of("other", "2026-10-20", m=m)
    assert ra.as_of("s", "2026-10-15", file="x.csv", m=m)["sha256"] == "a" * 64
    assert ra.as_of("s", "2026-10-17", file="x.csv", m=m)["sha256"] == "a" * 64
    assert ra.as_of("s", "2026-10-30", file="x.csv", m=m)["sha256"] == "b" * 64
    # an undated release counts only from its archive date
    assert [r["file"] for r in ra.as_of("s", "2026-10-20", m=m)] == ["x.csv"]
    assert [r["file"] for r in ra.as_of("s", "2026-10-21", m=m)] == ["x.csv", "y.csv"]
    with pytest.raises(ra.ArchiveRefused, match="before the first archived release"):
        ra.as_of("s", "2026-10-20", file="y.csv", m=m)
    # two undated releases of one file: their order is unknown, refused on every later date
    tied = {"releases": [_rel(None, "c" * 64), _rel(None, "d" * 64, archived="2026-10-21T00:05:00+00:00")]}
    for d in ("2026-10-21", "2027-06-01"):
        with pytest.raises(ra.ArchiveRefused, match="which was current is unknown"):
            ra.as_of("s", d, m=tied)
    # two dated releases on one day: the later fetch is current that day and after
    sameday = {"releases": [_rel("2026-10-21", "e" * 64, at="T10:00:00+00:00"), _rel("2026-10-21", "f" * 64, at="T15:00:00+00:00")]}
    assert ra.as_of("s", "2026-10-21", file="x.csv", m=sameday)["sha256"] == "f" * 64
    assert ra.as_of("s", "2027-06-01", file="x.csv", m=sameday)["sha256"] == "f" * 64
    # a dated fetch after an undated release was archived is certainly newer; one before it is not
    mixed = {"releases": [_rel(None, "g" * 64, archived="2026-10-21T17:00:00+00:00"), _rel("2026-10-22", "h" * 64)]}
    assert ra.as_of("s", "2026-10-30", file="x.csv", m=mixed)["sha256"] == "h" * 64
    early = {"releases": [_rel(None, "g" * 64, archived="2026-10-21T17:00:00+00:00"), _rel("2026-10-18", "h" * 64)]}
    assert ra.as_of("s", "2026-10-19", file="x.csv", m=early)["sha256"] == "h" * 64
    with pytest.raises(ra.ArchiveRefused, match="order is unknown"):
        ra.as_of("s", "2026-10-30", file="x.csv", m=early)


def test_seed_keeps_recorded_dates_and_marks_the_rest_unknown(arch):
    co1, co2 = arch / "co1", arch / "co2"
    for co in (co1, co2):
        (co / "data/raw/demo_src").mkdir(parents=True)
    (co1 / "data/raw/demo_src/dated.csv").write_bytes(b"dated bytes")
    (co1 / "data/raw/demo_src/undated.csv").write_bytes(b"undated bytes")
    (co2 / "data/raw/demo_src/dated.csv").write_bytes(b"dated bytes")  # the same bytes in a second checkout
    (co1 / "data/raw_asof/acs5_seq_2015").mkdir(parents=True)
    (co1 / "data/raw_asof/acs5_seq_2015/f.zip").write_bytes(b"zip")
    (co1 / "data/raw/fannie_mae_hpsi").mkdir(parents=True)
    (co1 / "data/raw/fannie_mae_hpsi/x.csv").write_bytes(b"restricted")
    (co1 / "data/processed").mkdir(parents=True)
    (co1 / "data/processed/provenance.json").write_text(json.dumps({"sources": [{"id": "demo_src", "fetched_at": "2026-10-16T12:00:00+00:00",
                                                                                  "files": [{"url": "https://x.gov/dated.csv", "sha256": _sha(b"dated bytes")}]}]}))
    stats = ra.seed([co1, co2])
    assert stats["new"] == 3 and stats["unchanged"] == 1 and stats["restricted"] == 1
    rels = {(r["source_id"], r["file"]): r for r in ra.load()["releases"]}
    d, u = rels[("demo_src", "dated.csv")], rels[("demo_src", "undated.csv")]
    assert d["downloaded_at"] == "2026-10-16T12:00:00+00:00" and d["url"] == "https://x.gov/dated.csv" and d["archive_path"] == "demo_src/2026-10-16/dated.csv"
    assert u["downloaded_at"] is None and u["date_basis"] == "unknown" and u["note"].endswith("original download date unknown")
    assert "census_acs5_asof" in {k[0] for k in rels}
    assert ra.verify() == []
    assert ra.seed([co1, co2])["new"] == 0  # seeding again adds nothing


def test_sealed_releases_resolve_only_through_the_seal_helpers(arch, monkeypatch):
    import inspect

    from pipeline import sealed
    case = sorted(ra.sealed_case_ids())[0]
    co = arch / "co"
    sealed_dir, open_dir = co / f"data/raw_asof/bps_place_{case}", co / "data/raw_asof/bps_place_other_case"
    locked_dir = co / "data/raw_asof/g2/locked_set"
    for d in (sealed_dir, open_dir, locked_dir):
        d.mkdir(parents=True)
    (sealed_dir / "mw2016a.txt").write_bytes(b"region file")  # the same bytes in an unsealed folder are sealed too
    (open_dir / "mw2016a.txt").write_bytes(b"region file")
    (open_dir / "mw2015a.txt").write_bytes(b"older file")
    (locked_dir / "x.csv").write_bytes(b"locked")
    assert ra.is_sealed_path(f"/x/permit-d-sealfilter/data/raw_asof/bps_place_{case}/a.txt")
    assert not ra.is_sealed_path("/x/permit-d-sealfilter/data/raw/census_pl_blocks/a.zip")  # the checkout name and "block" do not seal
    assert ra.seed([co])["sealed"] == 2
    rels = {r["file"]: r for r in ra.load()["releases"]}
    assert rels["mw2016a.txt"]["sealed_by"] == [f"case:{case}"] and "sealed" not in rels["mw2015a.txt"]
    assert rels["locked_set/x.csv"]["sealed_by"] == ["folder:locked_set"]
    assert ra.as_of("census_bps_place", "2030-01-01", file="mw2015a.txt")["file"] == "mw2015a.txt"
    for sid, kw in (("census_bps_place", {"file": "mw2016a.txt"}), ("census_bps_place", {}), ("g2", {})):
        with pytest.raises(ra.ArchiveRefused, match="sealed release"):
            ra.as_of(sid, "2030-01-01", **kw)
    # no flag or argument returns a sealed release: the signature has no override, and extra arguments are rejected
    assert list(inspect.signature(ra.as_of).parameters) == ["source_id", "when", "file", "m"]
    for bad in ({"include_sealed": True}, {"include_sealed": True, "reason": "x"}, {"unseal": True}, {"force": True}):
        with pytest.raises(TypeError):
            ra.as_of("census_bps_place", "2030-01-01", file="mw2016a.txt", **bad)
    # a supplied manifest with the seal stripped is still refused (the records carry it)
    stripped = ra.load()
    for r in stripped["releases"]:
        r.pop("sealed", None), r.pop("sealed_by", None)
    monkeypatch.setattr(ra, "DEFAULT_MANIFEST", ra.manifest_path())
    with pytest.raises(ra.ArchiveRefused, match="sealed release"):
        ra.as_of("census_bps_place", "2030-01-01", file="mw2016a.txt", m=stripped)
    # the CLI has no override either
    monkeypatch.setattr("sys.argv", ["release_archive", "as-of", "census_bps_place", "2030-01-01", "--file", "mw2016a.txt"])
    assert ra.main() == 2
    # only the seal helper ends a case seal: once the case leaves validation/sealed_county_years.json (the approved
    # scoring change), the release resolves; a locked folder's seal never ends here
    rules = [r for r in sealed.sealed_rules() if r["case_id"] != case]
    monkeypatch.setattr(sealed, "sealed_rules", lambda: rules)
    assert sealed.active_seals([f"case:{case}"]) == [] and sealed.active_seals(["folder:locked_set"]) == ["folder:locked_set"]
    assert ra.as_of("census_bps_place", "2030-01-01", file="mw2016a.txt")["sha256"] == _sha(b"region file")
