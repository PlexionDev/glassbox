# Rebuild state, county and district results offline

Use Python 3.11 or later at the repository root. These commands require only its standard library. The first command creates a new folder and refuses to overwrite an existing one. The second rebuilds in temporary storage and checks every file byte for byte.

```sh
python3 -B tools/rebuild_publication.py --out outputs/national_tables
python3 -B tools/rebuild_publication.py --check outputs/national_tables
python3 -B -m unittest discover -s tests/python -p test_rebuild_publication.py
```

The export uses 53 saved quantile summaries selected from the publication configuration, the run records and their checksums. It never needs the website bundles. A second pass looks up each exported figure by its original array position, checks its area and scenario identifiers, and compares the stored values. A wrong source hash, swapped district, missing expected scenario or changed output fails the check. It does not rerun simulations, independently test effects against observed outcomes, regenerate draws or recover annual estimates. See [replication](REPLICATION.md) for rerunning the model and [publication checks](VERIFY_PUBLISHED.md) for checking website displays.

## Coverage and units

The five-year period is 2027 to 2031 under a typical economy. The current-law row counts housing units authorized by building permits. Each other row counts additional units relative to current law. The estimate falls between P10 and P90 in four of every five of the model's simulated futures. Actual permit counts may fall outside those limits more often. Do not sum percentiles across places, policies or chambers. Do not add baseline and incremental percentiles to estimate total percentiles.

| Output | Contents |
| --- | --- |
| state.csv | P05 through P95 in steps of five. Each of the 49 states and DC has a baseline. Of 250 possible benchmark results, 248 are available. |
| county.csv | P10, P50 and P90 for the 2,950 modeled county GEOIDs. Coverage is incomplete. |
| district.csv | The same three percentiles for 6,625 state legislative districts, including current law. DC wards are excluded. Nebraska uses the upper chamber only. |
| coverage.csv | County and district counts, available benchmark count, missing policies and additional scenarios by state. |
| runs.json | Look up run_id to find the summary path, source hashes, input versions and original command. Live acquisitions can change inputs. |
| summary.json | Input and output hashes, counts of rows and exact quantile comparisons by geographic level. |

Four county-level IDs (23000, 26000, 35000 and 41000) require a geographic crosswalk before interpreting them as individual counties. Missing locations have no estimate. A zero median may coexist with a positive upper endpoint. A zero does not establish whether a law applies.

Import state_fips, chamber and area_id as text. The state FIPS is repeated as area_id on state rows. County identifiers are five-digit GEOIDs. District codes can contain letters, leading zeros and hyphens. Within each file use state_fips, chamber, area_id and scenario together as a key. The full_run_pointer field identifies the original run location. The matching quantile group uses asterisks for array positions and lists index and name separately.

The benchmark IDs are adu, middle, parking, tod and fees. Colorado and Ohio lack transit estimates because of missing rail stop data. These gaps are absent from the results and listed in coverage.csv. Explicit zero values remain numeric. The files omit policy-reach flags. Pennsylvania and Texas have an additional local fee comparison. Pennsylvania HB 2155 maps to the parking result through pa_bill. The separate PA runs cover HB 2186, SB 1346 and HB 2185. The two ADU proposals cover multiple types, while the benchmark covers detached ADUs. The separate approval-clock increment is outside the SB 1346 ADU row. All bills are analyzed as proposals.

See [the model guide](MODEL_AND_ASSUMPTIONS.md) for the scenario definitions, evidence limits and sensitivity analysis. The ADU and missing-middle estimates may run high. The fee scenario failed a literature check, and the parking and transit scenarios lack direct causal validation.
