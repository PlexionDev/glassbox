"""USDA Forest Service Wildfire Risk to Communities (2nd edition) — county wildfire hazard from the rasters.

What:   For every county: (a) the housing-unit-weighted mean Risk to Potential Structures (RPS), (b) the share of
        housing units standing in 30 m cells the Forest Service classes as "directly exposed" (Exposure Type = 1),
        and (c) the housing-unit-weighted mean annual burn probability. Also the share in "directly exposed or
        indirectly exposed: high" cells (Exposure Type above 0.66, the archive's 5-class legend), the shares that
        are indirectly exposed or not exposed, and the housing-unit total the weights sum to.
Why:    Wildfire raises construction cost where homes sit in or beside burnable vegetation (ember-resistant vents,
        noncombustible eaves and decks, tempered glazing; see the cost memo). Counties need a tier, and the tier
        has to come from where the homes are, not from where the land is: a county of mostly empty forest with a
        few homes in town is lower-risk for housing than its land area suggests. The housing-unit weights are the
        Forest Service's own HUCount raster, so the mean is "what the average home in the county faces".
        RPS is used for (a) because it asks the per-home question ("what is the relative risk to a house if one
        stood here?"), RPS = cRPS x BP, so its housing-weighted mean does not grow with county size. HURisk
        (RDS-2020-0060-2) already multiplies by housing-unit count, so it ranks big counties above small ones for
        the same per-home hazard; it is not used. BP (c) is the pure likelihood part. Units: BP is a fraction per
        year; RPS is annual burn probability x conditional consequence (0-100, "percent of structure value
        lost per fire"), so RPS 0.01 is 0.01 percentage points of home value per year, a relative index
        and not a dollar loss.
Input:  Per state, three layers from the Research Data Archive state zip RDS-2020-0016-2 (BP, RPS, Exposure) and
        HUCount from the RDS-2020-0060-2 state zip, plus Census TIGER/Line county boundaries. The zips are
        10 MB to 27 GB, so the layers are read out of the zip by HTTP range requests (pure standard library).
        The zonal statistics are a heavy step (about 30 s for New Hampshire; see the snippet for a national
        estimate), so `make data` reads the precomputed per-county CSV `wildfire_county.csv`, which the command
        line below writes:
            uv run python -m adapters.national.usfs_wildfire --states 42 33
Output: table `wildfire_county`, one row per county (geoid, state_fips, housing_units, hu_weighted_rps,
        hu_weighted_bp, hu_share_direct, hu_share_direct_or_high, hu_share_indirect, hu_share_nonexposed,
        hu_share_unscored), plus wildfire_tier (0 none/low, 1 moderate WUI, 2 high/very high: see TIER_*_RPS).
        Counties with no housing units in the raster keep a row with null statistics and a null tier.
Source: https://www.fs.usda.gov/rds/archive/catalog/RDS-2020-0016-2 (Scott et al. 2024, doi:10.2737/RDS-2020-0016-2)
        https://www.fs.usda.gov/rds/archive/catalog/RDS-2020-0060-2 (Jaffe et al. 2024, doi:10.2737/RDS-2020-0060-2)
        https://www2.census.gov/geo/tiger/ (county boundaries, public domain)
Terms:  Both catalog pages: "These data were collected using funding from the U.S. Government and can be used
        without additional permissions or fees." The Archive's Conditions of Use add that published datasets are
        released under the Creative Commons CC-BY license structure (cite the publication).
Needs:  rasterio (BSD-3, bundles GDAL), numpy (BSD-3), pyshp (MIT) — only for the zonal-statistics step.
"""

from __future__ import annotations

import argparse
import csv
import io
import re
import shutil
import sys
import time
import urllib.error
import urllib.request
import zipfile
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import polars as pl

TABLE = "wildfire_county"
ROOT = Path(__file__).resolve().parents[2]
CSV_NAME = "wildfire_county.csv"
CATALOG = "https://www.fs.usda.gov/rds/archive/catalog/"
PUBS = {"landscape": "RDS-2020-0016-2", "populated": "RDS-2020-0060-2"}
TIGER = "https://www2.census.gov/geo/tiger/TIGER{v}/COUNTY/tl_{v}_us_county.zip"
COLUMNS = ["geoid", "state_fips", "housing_units", "hu_weighted_rps", "hu_weighted_bp",
           "hu_share_direct", "hu_share_direct_or_high", "hu_share_indirect", "hu_share_nonexposed", "hu_share_unscored"]
# Layers read per state: (publication, layer name inside the zip).
LAYERS = {"hu": ("populated", "HUCount"), "bp": ("landscape", "BP"),
          "rps": ("landscape", "RPS"), "exp": ("landscape", "Exposure")}
DIRECT = 0.999  # Exposure Type is exactly 1 on burnable cells; the tolerance absorbs float storage.
# Tier cut points on hu_weighted_rps (RPS units: annual burn probability x consequence 0-100). They are the CONUS
# landscape percentiles the Forest Service publishes for RPS (WRC_V2_DataPercentiles.xlsx, RDS-2020-0016-2
# Supplements): 25th percentile = 0.0061, 50th = 0.0320, rounded to 0.006 and 0.030. An average home at or above
# the national median of the landscape is "high/very high"; below the 25th percentile there is no wildfire add-on.
TIER_MODERATE_RPS = 0.006
TIER_HIGH_RPS = 0.030
HIGH = 0.66  # the archive's 5-class legend: above 0.66 is "Indirectly Exposed: High" (up to 0.9999) or "Directly Exposed" (1)

# State FIPS -> name as it appears in the Research Data Archive zip file names. 50 states plus DC;
# the archive has no data for Puerto Rico or the other territories.
STATE_ZIP_NAMES = {
    "01": "Alabama", "02": "Alaska", "04": "Arizona", "05": "Arkansas", "06": "California", "08": "Colorado",
    "09": "Connecticut", "10": "Delaware", "11": "DistrictOfColumbia", "12": "Florida", "13": "Georgia",
    "15": "Hawaii", "16": "Idaho", "17": "Illinois", "18": "Indiana", "19": "Iowa", "20": "Kansas",
    "21": "Kentucky", "22": "Louisiana", "23": "Maine", "24": "Maryland", "25": "Massachusetts",
    "26": "Michigan", "27": "Minnesota", "28": "Mississippi", "29": "Missouri", "30": "Montana",
    "31": "Nebraska", "32": "Nevada", "33": "NewHampshire", "34": "NewJersey", "35": "NewMexico",
    "36": "NewYork", "37": "NorthCarolina", "38": "NorthDakota", "39": "Ohio", "40": "Oklahoma",
    "41": "Oregon", "42": "Pennsylvania", "44": "RhodeIsland", "45": "SouthCarolina", "46": "SouthDakota",
    "47": "Tennessee", "48": "Texas", "49": "Utah", "50": "Vermont", "51": "Virginia", "53": "Washington",
    "54": "WestVirginia", "55": "Wisconsin", "56": "Wyoming",
}


# --- pipeline contract -------------------------------------------------------------------------------

FIXTURE_FILES = [CSV_NAME]  # offline runs use the committed county extract


def requests(source: dict) -> list[tuple[str, str, dict | None]]:
    """The two catalog pages (terms and citation, kept as provenance), plus the county CSV if it is hosted."""
    out = [(f"{CATALOG}{PUBS['landscape']}", f"catalog_{PUBS['landscape']}.html", None),
           (f"{CATALOG}{PUBS['populated']}", f"catalog_{PUBS['populated']}.html", None)]
    if source["fetch"].get("county_csv_url"):
        out.append((source["fetch"]["county_csv_url"], CSV_NAME, None))
    return out


def files(source: dict) -> list[tuple[str, str]]:
    return [(u, n) for u, n, _ in requests(source)]


def clean(raw_dir: Path, source: dict) -> pl.DataFrame:
    path = raw_dir / CSV_NAME
    if not path.exists():  # live runs read the locally computed county figures (heavy raster step, run separately)
        path = ROOT / "data/cache" / source["id"] / CSV_NAME
    if not path.exists():
        raise FileNotFoundError(f"{path}: run `uv run --with rasterio --with pyshp python -m adapters.national.usfs_wildfire` to compute it")
    df = pl.read_csv(path, schema_overrides={"geoid": pl.String, "state_fips": pl.String})
    if df.columns != COLUMNS:
        raise ValueError(f"{path}: columns {df.columns} != {COLUMNS}")
    if df["geoid"].str.len_chars().ne(5).any() or df["geoid"].is_duplicated().any():
        raise ValueError(f"{path}: geoid must be unique 5-digit codes")
    for share in ("hu_share_direct", "hu_share_direct_or_high", "hu_share_indirect", "hu_share_nonexposed", "hu_share_unscored"):
        if not df[share].drop_nulls().is_between(0, 1.000001).all():
            raise ValueError(f"{path}: {share} outside 0-1")
    tier = (pl.when(pl.col("hu_weighted_rps").is_null()).then(None)
            .when(pl.col("hu_weighted_rps") >= TIER_HIGH_RPS).then(2)
            .when(pl.col("hu_weighted_rps") >= TIER_MODERATE_RPS).then(1).otherwise(0))
    return df.with_columns(tier.cast(pl.Int8).alias("wildfire_tier")).sort("geoid")


# --- reading layers out of the archive zips ----------------------------------------------------------

def _headers() -> dict[str, str]:
    from pipeline.http import user_agent  # same identification as every other download
    return {"User-Agent": user_agent(), "Accept": "*/*"}


class RangeFile(io.RawIOBase):
    """Read-only file over an HTTP URL that supports Range requests (the archive's hosts do)."""

    def __init__(self, url: str, retries: int = 5):
        self.url, self.retries, self.pos, self.final = url, retries, 0, url
        self.size = self._resolve()

    def _resolve(self) -> int:
        for attempt in range(self.retries + 1):
            try:
                req = urllib.request.Request(self.url, headers=_headers() | {"Range": "bytes=0-0"})
                with urllib.request.urlopen(req, timeout=120) as resp:
                    self.final = resp.geturl()  # Box redirects to a signed host; re-resolved on failure
                    return int(resp.headers["Content-Range"].split("/")[1])
            except (urllib.error.URLError, TimeoutError, ConnectionError, KeyError):
                if attempt == self.retries:
                    raise
                time.sleep(2 ** attempt * 2)
        raise RuntimeError("unreachable")

    def seekable(self) -> bool:
        return True

    def readable(self) -> bool:
        return True

    def tell(self) -> int:
        return self.pos

    def seek(self, offset: int, whence: int = 0) -> int:
        self.pos = offset if whence == 0 else self.pos + offset if whence == 1 else self.size + offset
        return self.pos

    def readinto(self, buf) -> int:
        n = min(len(buf), self.size - self.pos)
        if n <= 0:
            return 0
        for attempt in range(self.retries + 1):
            try:
                req = urllib.request.Request(self.final, headers=_headers() | {"Range": f"bytes={self.pos}-{self.pos + n - 1}"})
                with urllib.request.urlopen(req, timeout=120) as resp:
                    data = resp.read()
                if len(data) != n:
                    raise ConnectionError("short read")
                break
            except (urllib.error.URLError, TimeoutError, ConnectionError):
                if attempt == self.retries:
                    raise
                time.sleep(2 ** attempt * 2)
                self._resolve()
        buf[:n] = data
        self.pos += n
        return n


def catalog_links(html: str) -> dict[str, str]:
    """{zip file name: absolute URL} from an archive catalog page."""
    out = {}
    for href, name in re.findall(r'<a href="([^"]+\.zip)"[^>]*>(RDS-[\w.\-]+\.zip)</a>', html):
        out[name] = href if href.startswith("http") else "https://www.fs.usda.gov" + href
    return out


def fetch_state_layers(fips: str, dest: Path, links: dict[str, dict[str, str]]) -> dict[str, Path]:
    """Extract the four layers for one state into dest by range request; returns {key: tif path}."""
    dest.mkdir(parents=True, exist_ok=True)
    name = STATE_ZIP_NAMES[fips]

    def one(item: tuple[str, tuple[str, str]]) -> tuple[str, Path]:
        key, (pub, layer) = item
        url = links[PUBS[pub]][f"{PUBS[pub]}_{name}.zip"]
        with zipfile.ZipFile(io.BufferedReader(RangeFile(url), buffer_size=8 << 20)) as z:
            member = next(m for m in z.namelist() if re.fullmatch(rf"(?:.*/)?{layer}_[A-Za-z]+\.tif", m))
            out = dest / f"{layer}_{name}.tif"
            if not out.exists():  # kept from an earlier run (--keep-rasters)
                with z.open(member) as src, out.with_suffix(".part").open("wb") as dst:
                    shutil.copyfileobj(src, dst, 4 << 20)
                out.with_suffix(".part").replace(out)
        return key, out

    with ThreadPoolExecutor(max_workers=4) as pool:  # one connection per layer; the host caps each at about 5 MB/s
        return dict(pool.map(one, LAYERS.items()))


# --- zonal statistics --------------------------------------------------------------------------------

def _densify(coords, step: float = 0.005):
    """Insert points so no segment is longer than `step` degrees (straight lines in lon/lat curve in Albers)."""
    import numpy as np
    pts = np.asarray(coords, dtype="float64")
    out = [pts[:1]]
    for a, b in zip(pts[:-1], pts[1:]):
        k = int(np.ceil(np.abs(b - a).max() / step))
        if k > 1:
            t = np.linspace(0, 1, k + 1)[1:, None]
            out.append(a + (b - a) * t)
        else:
            out.append(b[None, :])
    return np.vstack(out).tolist()


def _densify_geom(geom: dict) -> dict:
    polys = [geom["coordinates"]] if geom["type"] == "Polygon" else geom["coordinates"]
    return {"type": "MultiPolygon", "coordinates": [[_densify(r) for r in poly] for poly in polys]}


def read_counties(tiger_zip: Path, state_fips: set[str] | None = None) -> dict[str, dict]:
    """{geoid: GeoJSON geometry (lon/lat, NAD83)} from the Census county shapefile."""
    import shapefile  # pyshp
    with zipfile.ZipFile(tiger_zip) as z:
        parts = {ext: io.BytesIO(z.read(next(n for n in z.namelist() if n.endswith("." + ext)))) for ext in ("shp", "shx", "dbf")}
    rdr = shapefile.Reader(**parts)
    names = [f[0] for f in rdr.fields[1:]]
    geoid_i, state_i = names.index("GEOID"), names.index("STATEFP")
    out = {}
    for rec, shp in zip(rdr.iterRecords(), rdr.iterShapes()):
        if state_fips is None or rec[state_i] in state_fips:
            out[rec[geoid_i]] = shp.__geo_interface__
    return out


def zonal_stats(tifs: dict[str, Path], counties: dict[str, dict], log: Callable[[str], None] = lambda s: None) -> list[dict]:
    """Housing-unit-weighted statistics per county from one state's four rasters (same 30 m grid).

    Every housing unit (HUCount > 0) is assigned to the county polygon covering its cell centre. Cells where a
    layer has no data are left out of that statistic's weights (and counted in `hu_share_unscored`: the share of
    housing units whose RPS or Exposure value is missing).
    """
    import numpy as np
    import rasterio
    from rasterio import features
    from rasterio.warp import transform_geom
    from rasterio.windows import Window, transform as win_transform

    ids = sorted(counties)
    n = len(ids)
    with rasterio.open(tifs["hu"]) as hu_ds, rasterio.open(tifs["bp"]) as bp_ds, \
            rasterio.open(tifs["rps"]) as rps_ds, rasterio.open(tifs["exp"]) as exp_ds:
        for ds in (bp_ds, rps_ds, exp_ds):
            # Same grid within a hundredth of a cell (some state files differ only in float rounding of the origin).
            if ds.shape != hu_ds.shape or not ds.transform.almost_equals(hu_ds.transform, precision=0.01 * abs(hu_ds.transform.a)):
                raise ValueError(f"{ds.name}: grid differs from {hu_ds.name}")
        crs = hu_ds.crs
        geoms = {g: transform_geom("EPSG:4269", crs, _densify_geom(counties[g])) for g in ids}
        bounds = np.array([_bounds(geoms[g]) for g in ids])  # xmin, ymin, xmax, ymax
        acc = {k: np.zeros(n + 1) for k in ("hu", "hu_rps", "w_rps", "hu_bp", "w_bp", "dir", "high", "ind", "non", "w_exp", "bad")}
        width = hu_ds.width
        rows = max(128, (24_000_000 // width) // 128 * 128)
        for r0 in range(0, hu_ds.height, rows):
            win = Window(0, r0, width, min(rows, hu_ds.height - r0))
            hu = hu_ds.read(1, window=win)
            has_hu = (hu > 0) & (hu < 1e6)  # nodata is 3.4e38
            if not has_hu.any():
                continue
            tr = win_transform(win, hu_ds.transform)
            x0, y1 = tr @ (0, 0)
            x1, y0 = tr @ (win.width, win.height)
            near = np.where((bounds[:, 0] < x1) & (bounds[:, 2] > x0) & (bounds[:, 1] < y1) & (bounds[:, 3] > y0))[0]
            if not len(near):
                continue
            zone = features.rasterize([(geoms[ids[i]], int(i) + 1) for i in near], out_shape=(win.height, win.width),
                                      transform=tr, fill=0, dtype="uint16")
            sel = has_hu & (zone > 0)
            if not sel.any():
                continue
            h = hu[sel].astype("float64")
            z = zone[sel].astype("int64")
            bp = bp_ds.read(1, window=win)[sel]
            rps = rps_ds.read(1, window=win)[sel]
            ex = exp_ds.read(1, window=win)[sel]
            ok_bp, ok_rps, ok_ex = bp >= 0, rps >= 0, ex >= 0  # nodata is -3.4e38; all three layers are non-negative
            def add(key, w):
                acc[key] += np.bincount(z, weights=w, minlength=n + 1)
            add("hu", h)
            add("hu_bp", np.where(ok_bp, h * bp, 0.0)); add("w_bp", np.where(ok_bp, h, 0.0))
            add("hu_rps", np.where(ok_rps, h * rps, 0.0)); add("w_rps", np.where(ok_rps, h, 0.0))
            add("dir", np.where(ok_ex & (ex >= DIRECT), h, 0.0))
            add("high", np.where(ok_ex & (ex > HIGH), h, 0.0))
            add("ind", np.where(ok_ex & (ex > 0) & (ex < DIRECT), h, 0.0))
            add("non", np.where(ok_ex & (ex == 0), h, 0.0))
            add("w_exp", np.where(ok_ex, h, 0.0))
            add("bad", np.where(ok_rps & ok_ex, 0.0, h))
            log(f"  rows {r0}-{r0 + win.height} of {hu_ds.height}")

    def ratio(a, b):
        return float(a / b) if b > 0 else None

    out = []
    for i, g in enumerate(ids, start=1):
        out.append({
            "geoid": g, "state_fips": g[:2], "housing_units": round(float(acc["hu"][i]), 1),
            "hu_weighted_rps": ratio(acc["hu_rps"][i], acc["w_rps"][i]),
            "hu_weighted_bp": ratio(acc["hu_bp"][i], acc["w_bp"][i]),
            "hu_share_direct": ratio(acc["dir"][i], acc["w_exp"][i]),
            "hu_share_direct_or_high": ratio(acc["high"][i], acc["w_exp"][i]),
            "hu_share_indirect": ratio(acc["ind"][i], acc["w_exp"][i]),
            "hu_share_nonexposed": ratio(acc["non"][i], acc["w_exp"][i]),
            "hu_share_unscored": ratio(acc["bad"][i], acc["hu"][i]),
        })
    return out


def _bounds(geom: dict) -> tuple[float, float, float, float]:
    xs, ys = [], []
    for poly in geom["coordinates"] if geom["type"] == "MultiPolygon" else [geom["coordinates"]]:
        for x, y, *_ in poly[0]:
            xs.append(x); ys.append(y)
    return min(xs), min(ys), max(xs), max(ys)


# --- command line: the heavy step --------------------------------------------------------------------

def build(states: list[str], out_csv: Path, work: Path, tiger_vintage: str = "2024", keep: bool = False) -> int:
    """Compute and append per-county rows for the given state FIPS codes; returns the rows written."""
    from pipeline.http import download
    tiger = work / f"tl_{tiger_vintage}_us_county.zip"
    if not tiger.exists():
        download(TIGER.format(v=tiger_vintage), tiger)
    links = {}
    for pub in PUBS.values():
        page = work / f"catalog_{pub}.html"
        if not page.exists():
            download(f"{CATALOG}{pub}", page)
        links[pub] = catalog_links(page.read_text(errors="ignore"))
    done = {}
    if out_csv.exists():
        done = {r["geoid"]: r for r in csv.DictReader(out_csv.open())}
    for fips in states:
        if any(g.startswith(fips) for g in done):
            print(f"[{fips}] already in {out_csv.name}; skipping (delete the file to recompute)", flush=True)
            continue
        t0 = time.monotonic()
        print(f"[{fips} {STATE_ZIP_NAMES[fips]}] reading layers", flush=True)
        tifs = fetch_state_layers(fips, work / "rasters" / fips, links)
        t1 = time.monotonic()
        rows = zonal_stats(tifs, read_counties(tiger, {fips}), log=lambda s: None)
        print(f"  {len(rows)} counties; download {t1 - t0:.0f}s, zonal statistics {time.monotonic() - t1:.0f}s,"
              f" {sum(p.stat().st_size for p in tifs.values()) / 1e6:.0f} MB of rasters", flush=True)
        if not keep:
            shutil.rmtree(work / "rasters" / fips)
        done |= {r["geoid"]: {k: ("" if v is None else v) for k, v in r.items()} for r in rows}
        out_csv.parent.mkdir(parents=True, exist_ok=True)
        with out_csv.open("w", newline="") as f:  # rewritten after every state so a long run can resume
            w = csv.DictWriter(f, COLUMNS)
            w.writeheader()
            w.writerows(done[g] for g in sorted(done))
    return len(done)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--states", nargs="*", help="state FIPS codes (default: all 50 states and DC)")
    ap.add_argument("--out", type=Path, default=ROOT / "data/cache/usfs_wildfire_county" / CSV_NAME)
    ap.add_argument("--work", type=Path, default=ROOT / "data/cache/usfs_wildfire_county/work")
    ap.add_argument("--tiger-vintage", default="2024")
    ap.add_argument("--keep-rasters", action="store_true")
    args = ap.parse_args()
    sys.path.insert(0, str(ROOT))
    args.work.mkdir(parents=True, exist_ok=True)
    n = build(args.states or sorted(STATE_ZIP_NAMES), args.out, args.work, args.tiger_vintage, args.keep_rasters)
    print(f"{n} counties in {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
