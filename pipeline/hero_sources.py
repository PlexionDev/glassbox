"""Downloads for the home page hero prototype (docs/HERO-PROTOTYPE.md): sharper boundaries and terrain styling.

What:   Fetches, through pipeline.http (terms and robots guard, bandwidth protection, release archive):
          - Census cartographic boundary files, 1:500,000, 2024: states, counties and Pennsylvania's state legislative
            districts (upper and lower chambers) -> data/raw/hero_cb_500k/;
          - USGS small-scale grayscale shaded relief of the conterminous United States, 200 m, made from the National
            Elevation Dataset (now the 3D Elevation Program) -> data/raw/hero_usgs_shaded_relief/;
          - NLCD 2021 land cover (conterminous United States) rendered by the MRLC GeoServer WMS at two downsampled
            sizes in Web Mercator (national and Pennsylvania views) -> data/raw/hero_nlcd/.
        pipeline/hero_geo.py and pipeline/hero_terrain.py turn them into the app's files.
Why:    Counties and districts only (never parcels), from public-domain U.S. Government sources, served from the app's
        own origin with no tile server. The 3DEP ImageServer (elevation.nationalmap.gov) was refused by the guard
        (its robots.txt answers 403), so the shaded relief comes from The National Map's staged products instead.
Licences: all public domain (U.S. Government works, 17 U.S.C. 105); hosts and terms bases in pipeline/sources.yaml
        (www2.census.gov) and pipeline/access_extra.yaml (prd-tnm.s3.amazonaws.com, www.mrlc.gov).
Run:    uv run --frozen python -m pipeline.hero_sources
"""

from __future__ import annotations

from pathlib import Path

from pipeline import bandwidth, http

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"

CB = "https://www2.census.gov/geo/tiger/GENZ2024/shp/"
CB_FILES = ["cb_2024_us_state_500k.zip", "cb_2024_us_county_500k.zip", "cb_2024_42_sldu_500k.zip", "cb_2024_42_sldl_500k.zip"]
RELIEF = "https://prd-tnm.s3.amazonaws.com/StagedProducts/Small-scale/data/Elevation/srgy48i200a_nt00311.tar.gz"
NLCD_WMS = "https://www.mrlc.gov/geoserver/mrlc_display/wms"
NLCD_LAYER = "NLCD_2021_Land_Cover_L48"

# Web Mercator views (lon/lat bounds) and output widths; the height follows the Mercator aspect.
VIEWS = {
    "us": {"bounds": (-125.0, 24.2, -66.8, 49.6), "width": 2400},
    "pa": {"bounds": (-81.4, 39.2, -73.6, 42.8), "width": 2400},
}


def merc(lon: float, lat: float) -> tuple[float, float]:
    import math
    r = 6378137.0
    return r * math.radians(lon), r * math.log(math.tan(math.pi / 4 + math.radians(lat) / 2))


def view_size(name: str) -> tuple[int, int, tuple[float, float, float, float]]:
    w, s, e, n = VIEWS[name]["bounds"]
    (x0, y0), (x1, y1) = merc(w, s), merc(e, n)
    width = VIEWS[name]["width"]
    return width, round(width * (y1 - y0) / (x1 - x0)), (x0, y0, x1, y1)


def main() -> None:
    out = {}
    with bandwidth.source("hero_cb_500k"):
        for f in CB_FILES:
            out[f] = http.download(CB + f, RAW / "hero_cb_500k" / f)
    with bandwidth.source("hero_usgs_shaded_relief"):
        out["relief"] = http.download(RELIEF, RAW / "hero_usgs_shaded_relief" / RELIEF.rsplit("/", 1)[1])
    with bandwidth.source("hero_nlcd"):
        for name in VIEWS:
            w, h, (x0, y0, x1, y1) = view_size(name)
            url = (f"{NLCD_WMS}?service=WMS&version=1.1.1&request=GetMap&layers={NLCD_LAYER}&styles=&srs=EPSG:3857"
                   f"&bbox={x0:.1f},{y0:.1f},{x1:.1f},{y1:.1f}&width={w}&height={h}&format=image/png8&transparent=true")
            out[f"nlcd_{name}"] = http.download(url, RAW / "hero_nlcd" / f"nlcd_2021_{name}_{w}x{h}.png", expect="png")
    for k, v in out.items():
        print(f"{k}: {v['bytes']:,} bytes, sha256 {v['sha256']}")


if __name__ == "__main__":
    main()
