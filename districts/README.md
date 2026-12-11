# districts/

State legislative districts for all 50 states and DC (D-081): House/Assembly (SLDL) and Senate (SLDU) boundaries, every 2020 census block assigned to its districts, and population-weighted crosswalks from each district to counties, places and tracts. Built in the Legislative layer phase (CLAUDE.md §8). Pennsylvania's 203 House and 50 Senate districts are the showcase.

| File | What |
| --- | --- |
| `build.py` | `make districts`: fetches the bulk files and writes the tables below (no API key); one state at a time, peak memory under about 3 GB |
| `check.py` | `make districts-check`: the all-states check, one line per state |
| `seats.yaml` | Seats per district and chamber totals, with the official source for each state and chamber |
| `manifest.json` | Source URLs, vintages and SHA-256 of every raw file and output of the last full build (no data) |
| `app_shapes.py` | `uv run python -m districts.app_shapes --state PA`: display copy of one state's boundaries for the app's district map (shared borders simplified once, so neighbours meet without gaps; about 50 m; not for legal boundary use), the district table (with each chamber's display label) and the D-081 county shares, to `outputs/app-districts/<abbr>/` (D-174). `--all` builds every covered state and DC (Montana sealed), each at the smallest tolerance whose `shapes.json` fits 400 KB with every district kept (D-470 (districts states lane)) |
| `county_shapes.py` | `uv run python -m districts.county_shapes --all`: `counties.json` beside each state's district shapes, from the Census 1:500,000 county file already on disk, each within 150 KB (D-471 (districts states lane)); Connecticut's are its 8 former counties, from the 2020 file (`--fetch-2020`, through the source guard; D-472 (districts states lane)) |
| `district_index.py` | `uv run python -m districts.district_index`: `district_index.json` (committed, about 0.25 MB): every covered state's and DC's district codes, names and seats per chamber, no boundaries; the members build maps Open States district names to these codes, and the tests check seats against `seats.yaml` with no network |

**Sources** (public domain, U.S. Census Bureau; entries `census_tiger_sld`, `census_sld_bef`, `census_pl_blocks` in `pipeline/sources.yaml`): TIGER/Line 2026 SLDU/SLDL shapefiles (session year 2026 plans); the Redistricting Data Office's 2026 SLD block equivalency files (block → district); 2020 PL 94-171 block populations.

**Outputs** (git-ignored, `data/processed/districts/`, Parquet with snappy compression):

- `sld_districts.parquet` — one row per state, chamber and district: code, name, seats, 2020 population, block count, land/water area, internal point, boundary as WKB (NAD83 lon/lat). `is_unassigned` marks TIGER's "ZZZ" water areas, which have no residents and are left out of district counts and seat totals.
- `sld_block_assignment.parquet` — one row per 2020 block: population, county, tract, place, SLDU and SLDL district, and how each was assigned (`bef`, or `point` for the internal-point fallback).
- `sld_crosswalk.parquet` — district × target (`county`, `place`, `tract`): population in both, `share_of_district` (of the district's people, in the target), `share_of_target` (of the target's people, in the district), `weight_method`, `assignment`. Place `<st>99999` is the part of the state outside any place. ZZZ (water) areas appear as crosswalk rows with `is_unassigned = true` so that every target's blocks are accounted for; they hold no residents, so population-weighted use is unaffected, but any split by something other than population (block counts, area) should first filter `is_unassigned == false`.
- `state_totals.parquet` — each state's 2020 population from the PL 94-171 state record.

**Special cases:** Nebraska is unicameral (49 SLDU, no SLDL), labelled "Legislature (one chamber)"; DC has no legislature: its 8 Council wards are coded as SLDU and labelled "Council ward", and its at-large members and chair have no single district. Montana is left out of the app shapes and the index (reserve seal kept, D-284). Multi-member districts are listed in `seats.yaml` (AZ, ID, NJ, WA and most of ND and SD elect two House members per district; WV two Senators; Maryland subdistricts; Vermont; New Hampshire). New Hampshire's 39 floterial House districts (58 seats) overlap the base districts and have no polygons of their own, so their seats are listed separately.

**Limits:** 2020 block counts carry the Census Bureau's disclosure-avoidance noise, so small-area shares are approximate. Where a plan split a 2020 block, the equivalency file puts the whole block in one district.
