"""Lever tod_frequency (register levers/f4/levers_f4.yaml, D-373; built under D-378): the peak headway that makes a bus
stop count. The official 15-minute setting must give the current table exactly; a longer headway must give a superset
of stops; the rebuild reads only the cached feeds. Synthetic feeds carry no agency data."""

from __future__ import annotations

import hashlib
import json
import zipfile
from pathlib import Path

import polars as pl
import pytest
import yaml

from adapters.national import gtfs_frequent_stops as G

ROOT = Path(__file__).resolve().parents[2]


def _register() -> dict:
    lev = yaml.safe_load((ROOT / "levers/f4/levers_f4.yaml").read_text())["levers"]
    return next(x for x in lev if x["id"] == "tod_frequency")


def test_settings_match_the_register():
    r = _register()
    assert r["settings"]["official"] == G.OFFICIAL_HEADWAY == 15
    assert r["settings"]["values"] == ["rail only", *G.HEADWAYS]
    assert r["model_change"] is False
    h = next(i for i in r["inputs"] if i["id"] == "f4_headway_threshold")
    assert h["central"] == G.OFFICIAL_HEADWAY and h["label"] == "borrowed"
    assert all(h["range"][0] <= x <= h["range"][1] for x in G.HEADWAYS)
    assert G.RAIL_ONLY != "allow-rail-only-tod" and "D-247" in G.RAIL_ONLY_LABEL and "rail only" in G.RAIL_ONLY_LABEL


@pytest.mark.parametrize("h,n", [(10, 12), (15, 8), (20, 6), (30, 4), (7, 18), (25, 5)])
def test_departures_per_peak(h, n):
    assert G.min_departures(h) == n
    assert G.min_departures(G.OFFICIAL_HEADWAY) == G.MIN_DEPARTURES  # the official rule is today's constant


@pytest.mark.parametrize("bad", [0, -15, 15.0, True, "15", None])
def test_bad_headway_refused(bad):
    with pytest.raises(ValueError):
        G.min_departures(bad)


def _feed(path: Path, routes: dict[str, tuple[int, int, int]]) -> Path:
    """One synthetic weekday feed: route id -> (route_type, departures in the 07:00 to 09:00 peak, in the 16:00 to
    18:00 peak); each route serves its own stop S_<route> (then a terminal stop T, arrival only) and its stops sit
    0.01 degrees apart near 0 N 0 E."""
    stops = ["stop_id,stop_name,stop_lat,stop_lon"] + [f"S_{r},S {r},0.0,{0.01 * i:.2f}" for i, r in enumerate(routes)] + ["T,T,0.0,1.0"]
    trips, times = ["route_id,service_id,trip_id,direction_id"], ["trip_id,arrival_time,departure_time,stop_id,stop_sequence"]
    for r, (_t, am, pm) in routes.items():
        for k, (start, n) in enumerate(((7 * 3600, am), (16 * 3600, pm))):
            for j in range(n):
                tid = f"{r}_{k}_{j}"
                sec = start + j * (7200 // max(n, 1))
                hh, mm = divmod(sec // 60, 60)
                trips.append(f"{r},WK,{tid},0")
                times += [f"{tid},{hh:02d}:{mm:02d}:00,{hh:02d}:{mm:02d}:00,S_{r},1", f"{tid},{hh:02d}:{mm + 1 if mm < 59 else mm:02d}:00,,T,2"]
    files = {
        "routes.txt": "route_id,route_type\n" + "\n".join(f"{r},{t}" for r, (t, _a, _p) in routes.items()),
        "stops.txt": "\n".join(stops),
        "trips.txt": "\n".join(trips),
        "stop_times.txt": "\n".join(times),
        "calendar.txt": "service_id,monday,tuesday,wednesday,thursday,friday,saturday,sunday,start_date,end_date\nWK,1,1,1,1,1,0,0,20260105,20260109",
    }
    with zipfile.ZipFile(path, "w") as z:
        for n, t in files.items():
            z.writestr(n, t + "\n")
    return path


ROUTES = {"A": (3, 12, 12), "B": (3, 8, 8), "C": (3, 6, 6), "D": (3, 4, 4), "E": (3, 8, 5), "R": (2, 20, 20), "X": (702, 6, 9)}
EXPECTED = {10: {"S_A"}, 15: {"S_A", "S_B"}, 20: {"S_A", "S_B", "S_C", "S_X"}, 30: {"S_A", "S_B", "S_C", "S_D", "S_E", "S_X"}}


def test_stops_at_each_headway(tmp_path):
    p = _feed(tmp_path / "f.zip", ROUTES)
    got = {}
    for h in G.HEADWAYS:
        rows, why = G.frequent_stops(p, h)
        assert why is None
        got[h] = {r["stop_id"] for r in rows}
        assert "S_R" not in got[h] and "T" not in got[h]  # rail routes and arrival-only stops never count as bus stops
    assert got == EXPECTED
    for a, b in zip(G.HEADWAYS, G.HEADWAYS[1:]):
        assert got[a] < got[b]  # a longer headway gives a strict superset here


def test_official_default_is_current_law(tmp_path):
    p = _feed(tmp_path / "f.zip", ROUTES)
    assert G.frequent_stops(p) == G.frequent_stops(p, 15)
    raw = tmp_path / "raw"
    raw.mkdir()
    _feed(raw / "gtfs_1.zip", ROUTES)
    (raw / "selected_feeds.json").write_text(json.dumps([{"feed_id": 1, "ntd_id": "0", "provider": "P", "state": "XX", "licence": "L"}]))
    assert G.clean(raw, {}).equals(G.clean(raw, {}, 15))
    assert set(G.clean(raw, {}, 30)["stop_id"]) == EXPECTED[30]


def _cells(df: pl.DataFrame) -> set:
    return set(zip(df["feed_id"], (df["lat"] * 2000).round(0).cast(pl.Int64), (df["lon"] * 2000).round(0).cast(pl.Int64)))


def test_clean_cells_nest(tmp_path):
    """One row per feed per ~50 m cell: every cell counted at a stricter headway is counted at a looser one."""
    raw = tmp_path / "raw"
    raw.mkdir()
    _feed(raw / "gtfs_1.zip", ROUTES)
    (raw / "selected_feeds.json").write_text(json.dumps([{"feed_id": 1, "ntd_id": "0", "provider": "P", "state": "XX", "licence": "L"}]))
    t = {h: G.clean(raw, {}, h) for h in G.HEADWAYS}
    for a, b in zip(G.HEADWAYS, G.HEADWAYS[1:]):
        assert _cells(t[a]) <= _cells(t[b]) and t[a].height <= t[b].height


def test_table_path():
    d = Path("/x")
    assert G.table_path(15, d) == d / "frequent_bus_stops.parquet"
    assert G.table_path(20, d) == d / "frequent_bus_stops_h20.parquet"
    with pytest.raises(ValueError):
        G.table_path(0, d)


def test_cli_never_overwrites_the_official_table():
    with pytest.raises(SystemExit):
        G.main(["--headway", "15"])
    with pytest.raises(SystemExit):
        G.main(["--headway", "25", "--out", "/nonexistent/x.parquet"])  # only the register's settings


def _archive(tmp_path: Path):
    """A synthetic release archive: one weblinks file and two copies of each feed, before and after the fetch time."""
    arch = tmp_path / "archive"
    links = [{"ntd_id": "1", "agency_name": "Agency One", "state": "XX", "mode": "MB", "weblink": {"url": "https://a.example/g.zip"}},
             {"ntd_id": "2", "agency_name": "Agency Two", "state": "YY", "mode": "MB", "weblink": {"url": "https://b.example/g.zip"}}]
    rel = []

    def put(name: str, data: bytes, url: str, when: str, file: str | None = None):
        p = arch / when[:10] / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)
        rel.append({"file": file or name, "url": url, "downloaded_at": when, "sha256": hashlib.sha256(data).hexdigest(),
                    "bytes": len(data), "archive_path": str(p.relative_to(arch))})
        return rel[-1]["sha256"]
    put(G.WEBLINKS, json.dumps(links).encode(), "https://weblinks.example", "2026-01-01T00:00:00+00:00")
    old_a = put("a_old.zip", b"A-old", "https://a.example/g.zip", "2026-01-01T01:00:00+00:00")
    put("a_new.zip", b"A-new", "https://a.example/g.zip", "2026-01-02T01:00:00+00:00")
    put("a_late.zip", b"A-late", "https://a.example/g.zip", "2026-01-09T01:00:00+00:00")
    b_copy = put("b_copy.zip", b"B-copy", "https://b.example/g.zip", "2026-01-01T02:00:00+00:00")
    put("b_new.zip", b"B-new", "https://b.example/g.zip", "2026-01-02T02:00:00+00:00")
    basis = [{"link": "https://a.example/g.zip", "result": "kept"},
             {"link": "https://b.example/g.zip", "result": "kept", "copy": f"archived copy, fetched 2026-01-01, sha256 {b_copy}"},
             {"link": "https://c.example/g.zip", "result": "skipped"}]
    return arch, rel, basis, old_a


def test_cached_feeds_picks_the_official_copies(tmp_path):
    arch, rel, basis, _ = _archive(tmp_path)
    sel, files = G.cached_feeds("2026-01-03T00:00:00+00:00", basis, rel, arch)
    by = {f["url"]: f for f in sel}
    assert set(by) == {"https://a.example/g.zip", "https://b.example/g.zip"}  # skipped feeds stay out
    assert files[by["https://a.example/g.zip"]["feed_id"]].read_bytes() == b"A-new"  # newest at or before the fetch time
    assert files[by["https://b.example/g.zip"]["feed_id"]].read_bytes() == b"B-copy"  # the archived copy the record names
    assert by["https://b.example/g.zip"]["state"] == "YY" and by["https://a.example/g.zip"]["licence"] == G.BASIS
    assert by["https://a.example/g.zip"]["feed_id"] == G.feed_id("https://a.example/g.zip")


def test_cached_feeds_refuses_a_missing_or_altered_copy(tmp_path):
    arch, rel, basis, _ = _archive(tmp_path)
    with pytest.raises(FileNotFoundError):  # nothing archived before this time: the feed set would differ
        G.cached_feeds("2026-01-01T00:30:00+00:00", basis, rel, arch)
    (arch / "2026-01-02/a_new.zip").write_bytes(b"tampered")
    with pytest.raises(ValueError):
        G.cached_feeds("2026-01-03T00:00:00+00:00", basis, rel, arch)


OFFICIAL = ROOT / "data/processed/frequent_bus_stops.parquet"


@pytest.mark.skipif(not OFFICIAL.exists() or not (ROOT / "data/archive/gtfs_frequent_stops").is_dir(),
                    reason="needs the official table and the cached feeds (data/archive)")
def test_rebuild_at_15_reproduces_the_pinned_table(tmp_path):
    """The rebuild from the cached feeds at the official setting gives the official table's rows: same schema, same
    rows in every column once sorted, and in the order written. The file bytes depend on the polars version (D-376), so
    they are reported, not required; freeze-5 re-records this table's hash."""
    pin = G.official_pin()
    assert hashlib.sha256(OFFICIAL.read_bytes()).hexdigest() == pin["sha256"]
    rec = G.rebuild(15, tmp_path / "h15.parquet")
    assert rec["matches_official"] and rec["rows"] == pin["rows"], rec
    a, off = pl.read_parquet(tmp_path / "h15.parquet"), pl.read_parquet(OFFICIAL)
    assert a.schema == off.schema and a.sort(off.columns).equals(off.sort(off.columns)) and a.equals(off)
    assert isinstance(rec["bytes_match_official"], bool)
    rec20 = G.rebuild(20, tmp_path / "h20.parquet")
    b = pl.read_parquet(tmp_path / "h20.parquet")
    assert rec20["rows"] >= rec["rows"] and _cells(a) <= _cells(b)


def test_undated_copies_use_their_archive_time(tmp_path):
    """An undated copy is dated by archived_at: archived after the fetch time, it is refused (not the official copy)."""
    arch, rel, basis, _ = _archive(tmp_path)
    (arch / "late").mkdir()
    (arch / "late/a_undated.zip").write_bytes(b"A-undated")
    rel.append({"file": "a_undated.zip", "url": "https://a.example/g.zip", "downloaded_at": None, "archived_at": "2026-01-05T00:00:00+00:00",
                "sha256": hashlib.sha256(b"A-undated").hexdigest(), "archive_path": "late/a_undated.zip"})
    sel, files = G.cached_feeds("2026-01-03T00:00:00+00:00", basis, rel, arch)
    assert files[G.feed_id("https://a.example/g.zip")].read_bytes() == b"A-new"
    sel, files = G.cached_feeds("2026-01-06T00:00:00+00:00", basis, rel, arch)  # after its archive time it counts, dated by it
    assert files[G.feed_id("https://a.example/g.zip")].read_bytes() == b"A-undated"
    rel.append({**rel[-1], "archived_at": None})  # neither date: refused outright
    with pytest.raises(ValueError, match="neither"):
        G.cached_feeds("2026-01-06T00:00:00+00:00", basis, rel, arch)


def test_tied_copies_with_different_bytes_raise(tmp_path):
    arch, rel, basis, _ = _archive(tmp_path)
    a_new = next(r for r in rel if r["archive_path"].endswith("a_new.zip"))
    (arch / "2026-01-02/a_twin.zip").write_bytes(b"A-twin")
    rel.append({**a_new, "archive_path": "2026-01-02/a_twin.zip", "sha256": hashlib.sha256(b"A-twin").hexdigest()})
    with pytest.raises(ValueError, match="different bytes"):
        G.cached_feeds("2026-01-03T00:00:00+00:00", basis, rel, arch)
    rel[-1] = {**a_new, "archive_path": "2026-01-02/a_new.zip"}  # the same bytes recorded twice is not a conflict
    _, files = G.cached_feeds("2026-01-03T00:00:00+00:00", basis, rel, arch)
    assert files[G.feed_id("https://a.example/g.zip")].read_bytes() == b"A-new"


def test_rebuild_refuses_the_official_path(tmp_path):
    with pytest.raises(ValueError, match="official"):
        G.rebuild(15, ROOT / G.OFFICIAL_TABLE)
    link = tmp_path / "alias.parquet"  # another name for the official file is refused too
    link.symlink_to(ROOT / G.OFFICIAL_TABLE)
    with pytest.raises(ValueError, match="official"):
        G.rebuild(20, link)
    with pytest.raises(SystemExit):
        G.main(["--headway", "20", "--out", str(ROOT / G.OFFICIAL_TABLE)])


def test_pennsylvania_line_matches_the_register():
    r = _register()
    assert r["disclosure"]["pennsylvania"] == G.PENNSYLVANIA_NOTE
    assert any("rows identical at 15 minutes" in s and "freeze-5" in s for s in r["checks"]["invariants"])
    page = (ROOT / "docs/F4-LEVER-DESIGN.md").read_text()
    assert G.PENNSYLVANIA_NOTE in page and "rows identical at 15 minutes; hash re-recorded at freeze-5" in page
