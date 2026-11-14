# F5 wiring note, group D: reach_population (HB 2185 § 602(d))

Decision D-381. Spec: docs/F4-LEVER-DESIGN.md section 4.9 and levers/f4/levers_f4.yaml (D-373). This note is for the integrator, who owns `cli/run.ts`, `app/scripts/lever-grid.ts`, `app/lib/levers.ts`, `model/index.ts` and `model/src/benchmarks.ts`. Group D changed none of them.

## What group D built

- **Data.** `data/frozen/census_cousub_reach/cousub_reach_pa.csv` (2,572 Pennsylvania county-subdivision parts, 2,560 municipalities, 12 in more than one county) and `cousub_reach_county_pa.csv` (67 counties), both listed with SHA-256 in `data/frozen/manifest.json` (`pipeline_frozen: false`: make data does not copy them). Columns: `geoid` (10 digits), `county`, `muni` (state + 5-digit county subdivision code), `name`, `funcstat`, `pop_2020` (PL 94-171 P1), `aland_m2`, `aland_sqmi` (2020 Gazetteer), `homes_all`, `sf_detached` and their 90% margins (ACS 2020-2024 B25024), `acs_vintage`. The B25024 file is byte-identical (SHA-256 26ff26c6…d2ef) to the one behind `acs5_place_housing`, which the `--exclude-places` runs read, so county totals agree with the published exclusion.
- **Adapter.** `adapters/national/census_cousub_reach.py` (source `census_cousub_reach` in `pipeline/sources.yaml`, `f4_only: true`). `python -m adapters.national.census_cousub_reach freeze` refetches through `pipeline/http.py` and the guard and rewrites the CSVs; it raises if any part fails to sum to its county.
- **Model.** `model/src/exclusions.ts` (exported through the existing `export *` in `model/index.ts`, no edit there):
  - `reformReach(excluded)` accepts 10-digit county-subdivision codes as `place` (first 5 digits must equal `county`), and sums a county's excluded counts before one division. With one place per county this is bit-for-bit the previous arithmetic (tested on the SB 1346 pair); parts that make up a whole county give exactly 0.
  - `reachExclusions(parts, counties, setting, alreadyExcluded)` returns `ExcludedPlace[]` for the county parts a setting does not reach. `setting` is `"statewide"` (returns `[]`), `{ minPopulation }`, `{ hb2185Homes: 2 | 3 | 4, districtShare? }` or `{ counties: [...] }`. Parts of a municipality already excluded as a 7-digit place are skipped, so the SB 1346 exclusion nests.
  - `hb2185MaxHomes(parts)`, `wholeMunicipalities(parts)`, `municipality(geoid)`, `HB2185_TIERS` (equal to `bills/definitions/hb2185.json` threshold values; tested).
  - `reachExclusions` throws when `alreadyExcluded` holds a code that is not a municipality of the given county subdivisions (a CDP or another state's place cannot be nested).
- **District allocation** (`cli/district-increments.ts`, not integrator-owned, edited by D): `placeSplitShares(dir, exclude, blockCousubFile?)` accepts 10-digit county-subdivision codes as `place`. It then reads `data/frozen/census_cousub_reach/block_cousub_pa.parquet` (2020 block to county subdivision, built offline from the archived `pa2020.pl.zip`, SHA-256 checked against `data/frozen/manifest.json`) and puts a block inside the exclusion when its county subdivision is excluded. With 7-digit places only, the map is never read and the shares are deep-equal to the previous code's.

## Exact call (cli/run.ts, inside the existing municipal-exclusions block near the `reformReach(EXCLUDE.map(...))` call)

```ts
// read once; verify each file's SHA-256 against data/frozen/manifest.json first (as use_frozen does in pipeline/run.py)
const parts: MunicipalPart[] = rows("data/frozen/census_cousub_reach/cousub_reach_pa.csv").filter((r) => r.geoid.startsWith(stateFips))
  .map((r) => ({ geoid: r.geoid, pop2020: +r.pop_2020, landSqM: +r.aland_m2, sfDetached: +r.sf_detached, housingUnits: +r.homes_all }));
const countyHomes: CountyHomes = new Map(rows("data/frozen/census_cousub_reach/cousub_reach_county_pa.csv")
  .map((r) => [r.county, { sfDetached: +r.sf_detached, housingUnits: +r.homes_all }]));
const placeRows = EXCLUDE.map(/* unchanged: the current ExcludedPlace rows from acs5_place_housing */);
const reachRows = reachExclusions(parts, countyHomes, REACH_SETTING, EXCLUDE.map((e) => e.place));
const reach = reformReach([...placeRows, ...reachRows]);
for (const c of contexts) { const r = reach.get(c.geoid); if (r) c.reformReach = { lots: r.lots, units: r.units }; }
```

**District split.** Pass the same county-subdivision rows to the district allocation, so districts inside excluded municipalities get no share (the call at `cli/run.ts` `placeSplitShares(DATA, [...EXCLUDE, ...reached])`):

```ts
const reachForDistricts = reachRows.map((e) => ({ place: e.place, county: e.county })); // 10-digit codes
const { outside, inside } = await placeSplitShares(DATA, [...EXCLUDE, ...reachForDistricts, ...reached]);
```

For `hb2185` with a district share above 0, the excluded parts are only partly out: the district split should use the 0-share rows for `outside` and scale by reach as the D-229 split does; state this in the run's allocation note.

When `REACH_SETTING` is `"statewide"` and no `--exclude-places` is given, skip the block entirely (as today), so no run file gains a field.

## Flags and defaults (proposed)

| Flag | Values | Default | Notes |
| --- | --- | --- | --- |
| `--reach-population` | `statewide`, a whole number (5000, 10000, 20000), `hb2185`, `counties:<5-digit>,<5-digit>,...` | `statewide` | Population and county settings act on every scenario that reads `c.reformReach` (the same scope as `--exclude-places`, D-205). `hb2185` acts on `missing_middle_benchmark` only (section 602(d) is HB 2185's own clause). Refuse with `--as-of` and `--place`, as `--exclude-places` does. Refuse outside Pennsylvania until another state's table is frozen. |
| `--reach-district-share` | 0 to 0.5 | 0 | Only with `hb2185`; the assumed sensitivity `f4_district_reading_share`. |

Both flags enter the run key (D-254) and the Reproduce command line only when not at their defaults.

**HB 2185 tiers in `runMissingMiddleBenchmark` (integrator).** Reach scales a county's increment linearly (tests/model/exclusions.test.ts), so the tiered increment per county is

    MM(maxUnits 4) × r4 + MM(maxUnits 3) × (r3 minus r4) + MM(maxUnits 2) × (r2 minus r3)

where `rk` is `reformReach(reachExclusions(parts, countyHomes, { hb2185Homes: k, districtShare }, placesExcluded)).get(county).lots` (1 when absent), and `minUnits` stays 2. `r4 ≤ r3 ≤ r2` is tested. With the bill's own run (`--set middle_max_units=4 --middle-parking market`), `hb2185` replaces the single `maxUnits 4` run.

**Output.** `exclusionOut.counties[*].places` would list up to a few hundred 10-digit codes per county; write the count of parts and municipalities excluded instead, plus the setting.

## Published runs that must stay identical in value

- Every published run at the default (`statewide`, no new flag): all PA, NH and other-state runs, the workspace and answer bundles, district figures, every `combos.json` cite.
- The SB 1346 runs (`--exclude-places 4260000:42101,4261000:42003`): `reformReach` with one place per county is unchanged bit for bit (tested: `Object.is` on both reaches).
- The HB 2185 run (`--set middle_max_units=4 --middle-parking market`) and HB 2186 run: no exclusion, unchanged. (Freeze-5, D-405: HB 2185's official run now adds `--reach-population hb2185`; the statewide reading is the stored what-if `f5_reach_statewide_hb2185`.)

Run IDs and the model code hash change (exclusions.ts changed); values do not.

## Full-run checks (wave 2/3, integrator)

1. Default runs: every published figure identical in value to the pre-change files (the freeze-5 comparison).
2. One full run per setting: `5000`, `10000`, `20000`, `hb2185` (district share 0 and 0.5), one `counties:` example. Statewide and every county's five-year P50 for lot-based scenarios non-increasing from statewide to 5000 to 10000 to 20000; a threshold above 1,603,797 (Philadelphia) gives 0 for every scenario that reads reach.
3. Counties and districts sum to the state in every run; same seed gives identical results; P10 ≤ P50 ≤ P90.
4. With `--exclude-places` added to any setting, each county's reach is at most the place-only reach (nesting), and the run does not throw "larger than its county".
5. `hb2185` at district share 0.5: each county's excluded lot share is half that at 0.
6. District allocation: with `--reach-population 20000`, every district whose 2020 populated blocks all lie in municipalities under 20,000 shows 0 homes for every scenario the reach applies to (`checks.districts_not_reached` lists it), districts still sum to the state draw by draw, and with only `--exclude-places 4260000:42101,4261000:42003` the district file is identical in value to today's.
7. The on-screen disclosure from the register (`reach_population.disclosure.limit`), bias "under".
