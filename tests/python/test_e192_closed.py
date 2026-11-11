"""D-394: the Minnesota and North Carolina Part C parcel records (data/partc_parcels/27*/, 37*/ and their archived page
bytes) are refused by every pipeline reader until E-192 and its fail path are closed; no file is opened."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from pipeline import e192_closed as G
from pipeline import partc_parcels as PP
from pipeline import release_archive as RA

ROOT = Path(__file__).resolve().parents[2]


def test_not_released_now():
    assert not G.released()


@pytest.mark.parametrize("call", [
    lambda: PP.read_year_built("27001", Path("/nonexistent/x.csv.gz")),
    lambda: PP.read_year_built("37183"),
    lambda: PP._publishes("27053", "emv_bldg"),
    lambda: PP._publishes("37001", "improvval"),
    lambda: PP.sanity("27001"),
    lambda: PP.sanity_state("MN"),
    lambda: PP.sanity_state("NC"),
    lambda: PP.acquire_state("MN"),
    lambda: PP.acquire_state("NC"),
])
def test_every_reader_refuses_before_opening_a_file(call, monkeypatch):
    opened = []
    monkeypatch.setattr(PP.gzip, "open", lambda *a, **k: opened.append(a) or (_ for _ in ()).throw(AssertionError("opened")))
    with pytest.raises(G.RecordsClosed):
        call()
    assert not opened


def test_closed_paths():
    for p in ("data/partc_parcels/27001/parcels.csv.gz", "data/partc_parcels/gated/37063_year_built.csv.gz",
              "partc_parcels_mn/2026-10-26/page.json", "data/archive/partc_parcels_nc/x.json"):
        assert G.is_closed_path(p), p
        with pytest.raises(G.RecordsClosed):
            G.refuse_path(p)
    for p in ("data/partc_parcels/55001/parcels.csv.gz", "data/archive/partc_parcels_wi/x.json", "data/raw/census_bps_county/co2025a.txt"):
        assert not G.is_closed_path(p), p


def test_archive_verify_skips_the_closed_sources(monkeypatch, tmp_path):
    m = {"releases": [{"archive_path": "partc_parcels_mn/2026-10-26/p.json", "sha256": "0" * 64, "bytes": 1},
                      {"archive_path": "partc_parcels_wi/2026-10-26/p.json", "sha256": "0" * 64, "bytes": 1}]}
    monkeypatch.setattr(RA, "archive_dir", lambda: tmp_path)
    assert RA.verify(m) == ["missing: partc_parcels_wi/2026-10-26/p.json"]


def test_no_other_code_names_the_closed_records():
    """Only the guard (and release_archive.verify's skip list, D-394) names the closed sources; no other pipeline, tools or
    cli file builds a path to them by hand."""
    pat = re.compile(r"partc_parcels_(mn|nc)\b|partc_parcels/(gated/)?(27|37)\d{3}", re.I)
    hits = []
    for d in ("pipeline", "tools", "cli"):
        for f in (ROOT / d).rglob("*"):
            if f.suffix in (".py", ".ts") and f.name not in ("e192_closed.py", "release_archive.py") and pat.search(f.read_text(errors="ignore")):
                hits.append(f.relative_to(ROOT).as_posix())
    assert hits == []
