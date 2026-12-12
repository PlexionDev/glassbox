"""Cut the small offline test extracts in data/sample/ from a live `make data` run.

What:   Keeps Pennsylvania, New Hampshire and Rhode Island rows (and the reference rows the scenarios need: California, Multnomah County OR) (plus the header/notes rows each parser
        needs) from every raw file, in the source's original format, so the
        fixture run exercises exactly the same parsing code as a live run.
Why:    CI and tests must run offline and fast (Rules Gate R9, R17), and
        committed samples must be tiny (R4: ≤ 1 MB each). All sources are U.S.
        Government works, so these extracts may be redistributed.
Usage:  make data  &&  uv run python -m pipeline.make_fixtures
"""

from __future__ import annotations

import csv
import io
from pathlib import Path

import openpyxl

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data/raw"
OUT = ROOT / "data/sample"
# Demo states: Pennsylvania (county patchwork) and New Hampshire (D-047);
# Rhode Island stays runnable as a data-quality caution example (D-037).
DEMO_STATES = {"42": "PA", "33": "NH", "44": "RI"}
# Reference ("sibling") places for scenarios, needed offline too:
# California (state) for ADUs; Multnomah County, Oregon (Portland) for missing middle.
REF_STATE_FIPS = ("06", "41")
REF_COUNTY_GEOIDS = ("41051", "24031")  # Portland (missing middle), Montgomery County MD (TOD market anchor, D-053)
REF_FROM_YEAR = 2021
# Florida: the anchor of the housing-on-commercial-land lever (its observed rate, rents, recent multi-unit permits and their
# hazard costs), which New Hampshire's current law runs through its law ledger; so a run on these extracts can apply it.
ANCHOR_STATE_FIPS = ("12",)
VALIDATION_STATES = ("09", "24", "39", "36", "11", "49", "25", "53", "55", "18", "34", "50")  # + MA, WA, WI, IN, NJ, VT (D-057)
CALIBRATION_STATES = ("06",)  # California counties: σ calibration (D-051)
H15_FROM = "2000-01-01"  # first year of Treasury yields kept in the sample


def raw_of(source_id: str) -> Path:
    """data/raw/<id>, or, when a live run no longer keeps it there (a source the source guard now refuses), its newest
    copy in data/archive/<id>/ (the files the published tables were built from; their SHA-256 is in the archive record)."""
    if (RAW / source_id).exists():
        return RAW / source_id
    kept = sorted(d for d in (ROOT / "data/archive" / source_id).glob("*") if d.is_dir() and any(d.iterdir()))
    if not kept:
        raise FileNotFoundError(f"{source_id}: not in data/raw or data/archive")
    return kept[-1]


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    print(f"{path.relative_to(ROOT)}  {path.stat().st_size:,} bytes")


def bps() -> None:
    for f in sorted((RAW / "census_bps_county").glob("co*a.txt")):
        lines = f.read_text(encoding="latin-1").splitlines(keepends=True)
        year = int(f.name[2:6])
        keep = lines[:3] + [ln for ln in lines[3:] if (ln.split(",")[1:2] or [""])[0] in (*DEMO_STATES, "09")  # + CT (town step)
                            or (year >= REF_FROM_YEAR and ln.split(",")[1:2] == ["06"])
                            or (year >= REF_FROM_YEAR and (ln.split(",")[1:2] or [""])[0] in ANCHOR_STATE_FIPS)
                            or (year >= REF_FROM_YEAR and "".join(x.strip() for x in ln.split(",")[1:3]) in REF_COUNTY_GEOIDS)]
        write(OUT / "census_bps_county" / f.name, "".join(keep))
    # Connecticut town rows (place files) and the town-to-planning-region crosswalk.
    for f in sorted((RAW / "census_bps_county").glob("ne*a.txt")):
        lines = f.read_text(encoding="latin-1").splitlines(keepends=True)
        write(OUT / "census_bps_county" / f.name, "".join(lines[:3] + [ln for ln in lines[3:] if ln.split(",")[1:2] == ["09"]]))
    write(OUT / "census_bps_county" / "ct_cou_to_cousub_crosswalk.txt",
          (RAW / "census_bps_county" / "ct_cou_to_cousub_crosswalk.txt").read_text(encoding="utf-8-sig"))


def acs() -> None:
    # Connecticut's county-equivalents (planning regions) are validation counties for eligible lots.
    # Counties in the eligible-lots truth set (CT, MD, OH, NY, DC, UT) are validation counties.
    prefixes = (*(f"0400000US{s}|" for s in DEMO_STATES), *(f"0500000US{s}" for s in (*DEMO_STATES, *VALIDATION_STATES, *CALIBRATION_STATES)),
                *(f"0400000US{s}|" for s in (*REF_STATE_FIPS, *ANCHOR_STATE_FIPS)), *(f"0500000US{s}" for s in ANCHOR_STATE_FIPS),
                *(f"0500000US{g}|" for g in REF_COUNTY_GEOIDS))
    for source_id in ("census_acs5_county", "census_acs5_county_2021"):  # 2021: earlier vintage for vacancy change (D-061)
        for f in sorted((RAW / source_id).glob("*.dat")):
            with f.open(encoding="utf-8") as src:
                keep = [src.readline()] + [ln for ln in src if ln.startswith(prefixes)]
            write(OUT / source_id / f.name, "".join(keep))


def fhfa() -> None:
    src = openpyxl.load_workbook(RAW / "fhfa_hpi_county/hpi_at_county.xlsx", read_only=True)
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = src.worksheets[0].title
    in_table = False
    for rec in src.worksheets[0].iter_rows(values_only=True):
        if in_table and rec[0] not in DEMO_STATES.values():
            continue
        ws.append(list(rec))
        in_table = in_table or rec[0] == "State"
    path = OUT / "fhfa_hpi_county/hpi_at_county.xlsx"
    path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(path)
    print(f"{path.relative_to(ROOT)}  {path.stat().st_size:,} bytes")


def fed_sloos() -> None:
    from adapters.national import fed_sloos as S
    write(OUT / "fed_sloos_credit" / S.EXTRACT, S.extract(RAW / "fed_sloos_credit"))


def treasury() -> None:
    for path in sorted((RAW / "treasury_daily_yields").glob("daily_treasury_yield_curve_*.csv")):
        if int(path.stem.rsplit("_", 1)[1]) >= int(H15_FROM[:4]):
            write(OUT / "treasury_daily_yields" / path.name, path.read_text(encoding="utf-8"))


def ntd() -> None:
    text = (RAW / "dot_ntd_agency_service/ntd_agency_service.csv").read_text(encoding="utf-8")
    rows = list(csv.DictReader(io.StringIO(text)))
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=list(rows[0].keys()), lineterminator="\n")
    w.writeheader()
    w.writerows(r for r in rows if r["max_state"] in DEMO_STATES.values())
    write(OUT / "dot_ntd_agency_service/ntd_agency_service.csv", buf.getvalue())


def bls() -> None:
    # National series, already tiny: copy the API responses as they are.
    for f in sorted((RAW / "bls_ppi_residential_inputs").glob("*.json")):
        write(OUT / "bls_ppi_residential_inputs" / f.name, f.read_text(encoding="utf-8"))


def qcew() -> None:
    # County rows for the demo and validation states only (header kept).
    keep_states = (*DEMO_STATES, *VALIDATION_STATES)
    for f in sorted((RAW / "bls_qcew_county").glob("qcew_*_total.csv")):
        lines = f.read_text(encoding="utf-8").splitlines(keepends=True)
        rows = [ln for ln in lines[1:] if ln[1:3] in keep_states and ',"70",' in ln and ',"0","10",' in ln]
        write(OUT / "bls_qcew_county" / f.name, lines[0] + "".join(rows))


def bls_laus() -> None:
    # PA, NH, RI and CA county rows from each annual workbook, rewritten as a small xlsx with the same
    # title, header and data rows the adapter reads (footnotes dropped).
    # Years kept: 2000 and 2005 (old years; 2005 has the Louisiana "N.A." rows) and 2010 onward, to stay under 300 KB.
    for f in sorted((RAW / "bls_laus_county").glob("laucnty*.xlsx")):
        yy = int(f.stem[-2:])
        if yy not in (0, 5) and yy < 10:
            continue
        src = openpyxl.load_workbook(f, read_only=True).worksheets[0]
        rows = list(src.iter_rows(values_only=True))
        out = openpyxl.Workbook()
        ws = out.active
        ws.title = src.title
        for r in rows[:2] + [r for r in rows[2:] if r[0] and str(r[0]).startswith("CN") and r[1] in ("42", "33", "44", "06")]:
            ws.append(list(r))
        dest = OUT / "bls_laus_county" / f.name
        dest.parent.mkdir(parents=True, exist_ok=True)
        out.save(dest)
        print(f"{dest.relative_to(ROOT)}  {dest.stat().st_size:,} bytes")


def hcd() -> None:
    # Already an aggregate (county × year): copied as returned.
    for f in sorted((RAW / "hcd_apr_adu_county").glob("*.json")):
        write(OUT / "hcd_apr_adu_county" / f.name, f.read_text(encoding="utf-8"))


def gazetteer() -> None:
    # National and tiny (~140 KB zipped): copied as published.
    for f in sorted((RAW / "census_gazetteer_counties").glob("*.zip")):
        dest = OUT / "census_gazetteer_counties" / f.name
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(f.read_bytes())
        print(f"{dest.relative_to(ROOT)}  {dest.stat().st_size:,} bytes")


# Rough bounding boxes (lat/lon) of the demo states, for national point layers.
DEMO_BOXES = {"42": (39.7, 42.3, -80.6, -74.6), "33": (42.6, 45.4, -72.6, -70.6), "44": (41.1, 42.1, -71.95, -71.1)}


def rail_stops() -> None:
    """D-447: the NTD Facility Inventory rail stations inside the demo boxes, the demo states' stations listed by address
    only, and Colorado's and Ohio's (states whose stations are all address only), with the dataset's own description."""
    import json
    from adapters.national import ntd_facility_rail_stations as m
    src = RAW / "ntd_facility_rail_stations"
    inside = lambda xy: xy is not None and any(lo_lat <= xy[0] <= hi_lat and lo_lon <= xy[1] <= hi_lon  # noqa: E731
                                                for lo_lat, hi_lat, lo_lon, hi_lon in DEMO_BOXES.values())
    rows = [r for r in json.loads((src / m.ROWS_FILE).read_text())
            if inside(m.coordinates(r)) or (m.coordinates(r) is None and r.get("state") in {"PA", "NH", "RI", "CO", "OH"})]
    write(OUT / "ntd_facility_rail_stations" / m.ROWS_FILE, json.dumps(rows, separators=(",", ":")))
    view = json.loads((src / m.VIEW_FILE).read_text())  # the fields the adapter reads (no contact details)
    write(OUT / "ntd_facility_rail_stations" / m.VIEW_FILE, json.dumps({k: view.get(k) for k in ("id", "name", "attribution", "license", "rowsUpdatedAt")}, indent=1))


def county_shapes() -> None:
    # Projected outlines for the demo states only (the national file is for maps of misses).
    import json
    import polars as pl
    from adapters.national import census_cb_counties as m
    from pipeline.run import load_sources
    src = next(s for s in load_sources() if s["id"] == "census_cb_counties")
    df = m.clean(RAW / "census_cb_counties", src).filter(pl.col("state_fips").is_in(list(DEMO_STATES)))
    write(OUT / "census_cb_counties" / m.EXTRACT, json.dumps({"rows": df.to_dicts()}, separators=(",", ":")))
def pnnl_climate_zones() -> None:
    # Report pages (a PDF subset, same parser as live) holding the rows of the states the tests use.
    from pypdf import PdfReader, PdfWriter
    keep_states = {"PA", "NH", "FL", "CA", "MN", "AK", "OR", "MD"}
    src = RAW / "pnnl_climate_zones_county/pnnl33270_county_climate_zones.pdf"
    out = PdfWriter()
    for page in PdfReader(str(src)).pages:
        cells = []
        page.extract_text(visitor_text=lambda t, cm, tm, fd, fs: cells.append((tm[4], t.strip())))
        # State column of the left table is at x~61, of the right table at x~313.
        if any((x < 70 or 305 < x < 320) and t in keep_states for x, t in cells):
            out.add_page(page)
    dest = OUT / "pnnl_climate_zones_county/pnnl33270_county_climate_zones.pdf"
    dest.parent.mkdir(parents=True, exist_ok=True)
    with dest.open("wb") as f:
        out.write(f)
    print(f"{dest.relative_to(ROOT)}  {dest.stat().st_size:,} bytes")


def hud_zones() -> None:
    # One regulation section (76 KB), national and tiny: copied as fetched.
    f = RAW / "hud_mh_zones_county/ecfr_24cfr3280_305.html"
    write(OUT / "hud_mh_zones_county" / f.name, f.read_text(encoding="utf-8"))


def nri() -> None:
    # Only the columns the adapter reads, for every county: the wind and snow cost tiers start at national percentiles of
    # the loss ratios, so a subset of counties moves them. As a CSV that is just over the 1 MB fixture limit, so it is kept
    # in the publisher's own form, NRI_Table_Counties.zip holding NRI_Table_Counties.csv, which the adapter reads first.
    import zipfile
    from adapters.national.fema_nri import COLUMNS, EXTRACT_NAME, ZIP_NAME
    with zipfile.ZipFile(next(raw_of("fema_nri_county").glob("*.zip"))) as z:
        text = z.read("NRI_Table_Counties.csv").decode("utf-8-sig")
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(COLUMNS)
    for r in csv.DictReader(io.StringIO(text)):
        w.writerow([r[c] for c in COLUMNS])
    dest = OUT / "fema_nri_county" / ZIP_NAME
    dest.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(dest, "w", zipfile.ZIP_DEFLATED) as zout:
        zout.writestr(zipfile.ZipInfo("NRI_Table_Counties.csv", date_time=(2025, 1, 1, 0, 0, 0)), buf.getvalue(), zipfile.ZIP_DEFLATED)
    (OUT / "fema_nri_county" / EXTRACT_NAME).unlink(missing_ok=True)
    print(f"{dest.relative_to(ROOT)}  {dest.stat().st_size:,} bytes")


def nfip() -> None:
    """Policy-level pages are never committed: store the county aggregates (n >= 10) for PA, NH, FL inside nfip_dataset.json."""
    import json
    import polars as pl
    from adapters.national import openfema_nfip as m
    from pipeline.run import load_sources
    src = next(s for s in load_sources() if s["id"] == "openfema_nfip_policies")
    df = m.clean(RAW / "openfema_nfip_policies", src)
    keep = df.filter(pl.col("geoid").str.slice(0, 2).is_in(["42", "33", "12"]))
    meta = {k: keep[k][0] for k in ("data_as_of", "window_start", "window_end")}
    doc = {**meta, "rows": keep.drop(*meta).to_dicts()}
    ds = json.loads((RAW / "openfema_nfip_policies" / m.DATASET_FILE).read_text())
    ds["DataSets"] = [{k: ds["DataSets"][0][k] for k in ("name", "version", "recordCount", "lastDataSetRefresh")}]
    write(OUT / "openfema_nfip_policies" / m.DATASET_FILE, json.dumps({**ds, "aggregated": doc}, separators=(",", ":")))


def fio_homeowners() -> None:
    """Fixture: every 2022 ZIP row (zip, year and the five columns the adapter reads) as fio_zip_2022.csv.gz, owner-occupied
    homes for every ZCTA as acsdt5y2024-b25003.dat.gz (original lines), and the relationship rows of every ZIP. The national
    row is the owner-weighted mean over all ZIPs (the commercial-land anchor's insurance is priced against it), so a subset
    of ZIPs moves it; the two large files are gzip-compressed to stay under the 1 MB fixture limit (the adapter reads them)."""
    import gzip
    from adapters.national import treasury_fio_homeowners as m
    src = raw_of("treasury_fio_homeowners_zip")
    rel = [r for r in csv.DictReader((src / m.REL_FILE).open(encoding="utf-8-sig"), delimiter="|") if r["GEOID_ZCTA5_20"] and r["GEOID_COUNTY_20"]]
    lines = ["GEOID_ZCTA5_20|GEOID_COUNTY_20|AREALAND_PART"] + [f'{r["GEOID_ZCTA5_20"]}|{r["GEOID_COUNTY_20"]}|{r["AREALAND_PART"]}' for r in rel]
    write(OUT / "treasury_fio_homeowners_zip" / m.REL_FILE, "\n".join(lines) + "\n")
    fio = m._read_fio(src, 2022).select(list(m.FIO_COLUMNS.values()))
    acs = (src / m.ACS_FILE).read_text(encoding="utf-8-sig").splitlines()
    for name, text in ((m.FIO_CSV + ".gz", fio.write_csv()),
                       (m.ACS_FILE + ".gz", "\n".join([acs[0]] + [ln for ln in acs[1:] if ln.startswith("860Z200US")]) + "\n")):
        dest = OUT / "treasury_fio_homeowners_zip" / name
        with gzip.GzipFile(dest, "wb", mtime=0) as gz:
            gz.write(text.encode("utf-8"))
        print(f"{dest.relative_to(ROOT)}  {dest.stat().st_size:,} bytes")
    for old in (m.FIO_FILE, m.ACS_FILE):  # the earlier cut (ZIPs of six states), replaced by the files above
        (OUT / "treasury_fio_homeowners_zip" / old).unlink(missing_ok=True)


def fema_flood() -> None:
    import json
    src = RAW / "fema_nfhl_county"
    keep = ("42", "33", "12")  # Pennsylvania, New Hampshire, and Florida (every county: hurricane + flood test)
    for fips in keep:
        d = json.loads((src / f"nfhl_zone_area_{fips}.json").read_text())
        write(OUT / "fema_nfhl_county" / f"nfhl_zone_area_{fips}.json", json.dumps(d, separators=(",", ":")))
    d = json.loads((src / "nfhl_community_to_county.json").read_text())
    d["features"] = [x for x in d["features"] if x["attributes"]["ST_FIPS"] in keep]
    write(OUT / "fema_nfhl_county" / "nfhl_community_to_county.json", json.dumps(d, separators=(",", ":")))


def usgs_seismic() -> None:
    import json
    src = RAW / "usgs_seismic_county"
    keep = ("42", "33", "06", "53", "49", *ANCHOR_STATE_FIPS)  # PA, NH, California, Washington, Utah: a spread of seismic tiers; Florida (anchor)
    lines = (src / "CenPop2020_Mean_CO.txt").read_text(encoding="utf-8").splitlines(keepends=True)
    rows = [ln for ln in lines[1:] if ln[:2] in keep]
    write(OUT / "usgs_seismic_county" / "CenPop2020_Mean_CO.txt", "".join(lines[:1] + rows))
    for ln in rows:
        name = f"asce7_16_{ln[:2]}{ln.split(',')[1]}.json"
        d = json.loads((src / name).read_text())
        # Drop the long spectrum tables and arrays; sds/sd1/sdc and the request echo are all the adapter reads.
        d["response"]["data"] = {k: v for k, v in d["response"]["data"].items() if not isinstance(v, (dict, list))}
        write(OUT / "usgs_seismic_county" / name, json.dumps({"request": d["request"], "response": d["response"]}, separators=(",", ":")))


def usfs_wildfire() -> None:
    import csv
    from adapters.national import usfs_wildfire as U
    raw = RAW / "usfs_wildfire_county"
    for name in ("catalog_RDS-2020-0016-2.html", "catalog_RDS-2020-0060-2.html"):
        write(OUT / "usfs_wildfire_county" / name, (raw / name).read_text(encoding="utf-8", errors="ignore"))
    keep = {*DEMO_STATES, "06", "12", "24", "41"}
    with (raw / U.CSV_NAME).open(newline="") as f:
        rdr = csv.DictReader(f)
        rows = [r for r in rdr if r["state_fips"] in keep]
        cols = rdr.fieldnames
    out = OUT / "usfs_wildfire_county" / U.CSV_NAME
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", newline="") as f:
        w = csv.DictWriter(f, cols); w.writeheader(); w.writerows(rows)
    print(f"{out.relative_to(ROOT)}  {out.stat().st_size:,} bytes ({len(rows)} rows)")


def acs_households() -> None:
    # PA and NH rows (state, counties, legislative districts and county parts) from the four tables, original format.
    prefixes = ("0500000US", "0400000US", "610U900US", "620L900US", "612U900US", "622L900US")
    for f in sorted((RAW / "census_acs5_households").glob("acsdt5y*.dat")):
        with f.open(encoding="utf-8") as src:
            keep = [src.readline()] + [ln for ln in src if ln.startswith(prefixes) and ln[9:11] in ("42", "33")]
        write(OUT / "census_acs5_households" / f.name, "".join(keep))


def pums_crosstab() -> None:
    # The aggregated county cross-tab only (PA and NH); no PUMS records are committed.
    import polars as pl
    from adapters.national import census_pums_mismatch as pums
    src = {"fetch": {"vintage": 2024, "states": ["pa", "nh"]}}
    df = pums.aggregate(RAW / "census_pums_bedrooms", src).sort("geoid", "tenure", "age_band", "bedrooms", "persons")
    dest = OUT / "census_pums_bedrooms" / pums.CROSSTAB
    dest.parent.mkdir(parents=True, exist_ok=True)
    df.write_csv(dest)
    print(f"{dest.relative_to(ROOT)}  {dest.stat().st_size:,} bytes")


def popest_county() -> None:
    # PA, NH, CA county rows for July 1 2020 and July 1 2025 (YEAR codes 2 and 7), gzipped (the plain CSV is ~1.4 MB).
    import gzip
    src = RAW / "census_popest_county/cc-est2025-syasex.csv"
    dest = OUT / "census_popest_county/cc-est2025-syasex-extract.csv.gz"
    dest.parent.mkdir(parents=True, exist_ok=True)
    with src.open(encoding="utf-8-sig", newline="") as f, gzip.open(dest, "wt", encoding="utf-8", newline="") as out:
        r, w = csv.reader(f), csv.writer(out, lineterminator="\n")
        w.writerow(next(r))
        w.writerows(row for row in r if row and row[1] in ("42", "33", "06") and row[5] in ("2", "7"))
    print(f"{dest.relative_to(ROOT)}  {dest.stat().st_size:,} bytes")


def popproj_national() -> None:
    # Same raw files, all-groups rows for 2025-2030 only (population in 3 scenarios; fertility, death and survival components).
    for f in sorted((RAW / "census_popproj_national").glob("np2023_*.csv")):
        rows = list(csv.reader(f.open(encoding="utf-8")))
        h = rows[0]
        col = {c: i for i, c in enumerate(h)}
        def keep(r):
            if not 2025 <= int(r[col["YEAR"]]) <= 2030:
                return False
            if "ORIGIN" in col:
                return r[col["ORIGIN"]] == "0" and r[col["RACE"]] == "0"
            return r[col["GROUP"]] == "0" and r[col.get("NATIVITY", col["GROUP"])] == "0"
        buf = io.StringIO()
        w = csv.writer(buf, lineterminator="\n")
        w.writerow(h)
        w.writerows(r for r in rows[1:] if keep(r))
        write(OUT / "census_popproj_national" / f.name, buf.getvalue())


def nchs_life_tables() -> None:
    # Pennsylvania, New Hampshire and the U.S. workbooks, copied as published (~20 KB each).
    for name in [f"{st}{i}.xlsx" for st in ("PA", "NH") for i in (1, 2, 3)] + [f"Table0{i}.xlsx" for i in (1, 2, 3)]:
        dest = OUT / "nchs_state_life_tables" / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes((RAW / "nchs_state_life_tables" / name).read_bytes())
        print(f"{dest.relative_to(ROOT)}  {dest.stat().st_size:,} bytes")


def census_decennial_tenure_age() -> None:
    # Tidy county extract for PA and NH built by the adapter from the live zips (never commit the zips).
    import importlib
    import polars as pl
    m = importlib.import_module("adapters.national.census_decennial_tenure_age")
    raw = RAW / "census_decennial_tenure_age"
    df = m.clean(raw, {"fetch": {"states": ["PA", "NH"]}})
    out = OUT / "census_decennial_tenure_age" / m.EXTRACT
    out.parent.mkdir(parents=True, exist_ok=True)
    df.write_csv(out)


def census_pl_occupancy() -> None:
    # Tidy county extract for PA, NH and RI built by the adapter from the live zips (never commit the zips).
    import importlib
    m = importlib.import_module("adapters.national.census_pl_occupancy")
    raw = RAW / "census_pl_occupancy"
    df = m.clean(raw, {"fetch": {"states": ["PA", "NH", "RI"]}})
    out = OUT / "census_pl_occupancy" / m.EXTRACT
    out.parent.mkdir(parents=True, exist_ok=True)
    df.write_csv(out)


def tracts() -> None:
    import zipfile
    src = RAW / "census_tract_housing"
    for z in sorted(src.glob("*_Gaz_tracts_national.zip")):
        with zipfile.ZipFile(z) as zin:
            name = next(n for n in zin.namelist() if n.endswith(".txt"))
            lines = zin.read(name).decode("utf-8-sig").splitlines(keepends=True)
        # California too: the ADU uptake type of its calibration counties comes from tracts (E-019).
        keep = lines[:1] + [ln for ln in lines[1:] if ln.split("\t")[1][:2] in (*DEMO_STATES, "06")]
        dest = OUT / "census_tract_housing" / z.name
        dest.parent.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(dest, "w", zipfile.ZIP_DEFLATED) as zout:
            zout.writestr(name, "".join(keep))
        print(f"{dest.relative_to(ROOT)}  {dest.stat().st_size:,} bytes")
    for f in sorted(src.glob("acsdt5y*-b25001.dat")):
        with f.open(encoding="utf-8") as fh:
            keep = [fh.readline()] + [ln for ln in fh if ln.startswith(tuple(f"1400000US{s}" for s in (*DEMO_STATES, "06")))]
        write(OUT / "census_tract_housing" / f.name, "".join(keep))


if __name__ == "__main__":
    for step in (bps, acs, fhfa, treasury, fed_sloos, ntd, bls, gazetteer, qcew, rail_stops, tracts, hcd, county_shapes, pnnl_climate_zones, hud_zones, nri, nfip, fio_homeowners, fema_flood, usgs_seismic, usfs_wildfire, acs_households, pums_crosstab, popest_county, popproj_national, nchs_life_tables, census_decennial_tenure_age, census_pl_occupancy, bls_laus):
        step()
