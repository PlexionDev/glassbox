# F5 wiring note, group I: opt_out (local opt-out and the floor clause)

Decision D-388. Spec: docs/F4-LEVER-DESIGN.md section 4.11 and levers/f4/levers_f4.yaml (D-373), with the coordinator's rulings (the share is a user setting shown with its range; the label "assumption-driven: shows direction, not size"; D-384's distribution rule; nothing from portal.ct.gov). This note is for the integrator, who owns `cli/run.ts`, `app/scripts/lever-grid.ts`, `app/lib/levers.ts`, `model/index.ts` and `model/src/benchmarks.ts`. Group I changed none of them; it extended `cli/district-increments.ts` `placeSplitShares` (not integrator-owned) under coordinator ruling 2.

## What group I built

- **Model** (`model/src/exclusions.ts`, exported through the existing `export *` in `model/index.ts`, no edit there):
  - `optOutExclusions(parts, counties, setting, rng, alreadyExcluded)` returns `{ rows, municipalities, reachedSfDetached, targetSfDetached, optedOutSfDetached }`. `rows` are `ExcludedPlace` rows keyed by 10-digit county subdivision codes, the same shape `reachExclusions` returns, so `reformReach` and D-381's district path take them unchanged. `setting` is `"none"` (official, returns no rows) or `{ share, floor, restrictiveWeight, restrictive }`.
  - Whole municipalities opt out: one uniform per municipality is drawn from `rng` in code order (always all 2,560, whatever the setting or the exclusions), the key is ln(u) / weight (weight `restrictiveWeight` for restrictive towns, 1 otherwise), and municipalities are taken highest key first while the opted-out single-family detached homes are below `share` of those the run reaches. Every county part of a taken municipality is a row, its counts times (1 minus `floor`).
  - `alreadyExcluded`: municipality codes (state + 5-digit county subdivision) already out of the run. They cannot opt out and are not in the base, so `reformReach` never sees a part twice. Unknown codes are refused.
  - `restrictiveTowns(tracker.municipalities)`: the municipalities whose ADU status is `not_adopted` or `partial` in `assumptions/local_implementation/42.json` (33 of 73 tracked).
- **Assumptions** (`assumptions/levers/opt_out.yaml`, read only with the flag): `f4_opt_out_share` 0.25 (user setting, 0 to 0.7), `f4_opt_out_restrictive_weight` 2 (1 to 4), `f4_floor_credit` 0.2 (0 to 0.5), all `fixed` (not drawn; see "One selection per run"); `evidence_label`; the three settings.
- **Tests**: `tests/model/opt-out.test.ts`.

## One selection per run (accepted by the coordinator on D-388)

The register words the change as "a per-draw opted-out share of each county's lots". It is built as one seeded selection per run, the same municipalities in every draw, because the coordinator's ruling requires the district split to give the districts inside opted-out municipalities no share through D-381's 10-digit path, and that path, like `c.reformReach`, takes one fixed list per run. A selection that changed draw by draw would need per-draw reach in every consumer of `c.reformReach` (benchmarks.ts and five other groups' files) and a per-draw district split, which D's path does not have. **Accepted (coordinator ruling 1):** which towns opt out is not knowable and staff set the share. Consequences: (1) the run's band does not include which towns opt out; the disclosure says so (`disclosure` in `assumptions/levers/opt_out.yaml`, shown on screen and in the limits), and the three-seed sensitivity runs below are **required**, with their spread shown beside the result; (2) `f4_opt_out_restrictive_weight` and `f4_floor_credit` are fixed at their centrals, their ranges run as full-run sensitivities, so `validation/input_medians.json` gains no rows (checked: its tests pass unchanged). 
## Exact call (cli/run.ts, in the municipal-exclusions block, after D's reach rows)

```ts
// once per run; OPT_OUT is "none" unless the flag is given
const tracker = TRACKER; // assumptions/local_implementation/42.json (already read by run.ts; absent under --as-of)
const optFile = loadYaml("assumptions/levers/opt_out.yaml"); // validateAssumptions as for the other lever files
const setting: OptOutSetting = OPT_OUT === "none" ? "none" : {
  share: OPT_OUT_SHARE ?? param(optFile, "f4_opt_out_share").value,
  floor: OPT_OUT === "opt_out_no_floor" ? 0 : (OPT_OUT_FLOOR ?? param(optFile, "f4_floor_credit").value),
  restrictiveWeight: OPT_OUT_WEIGHT ?? param(optFile, "f4_opt_out_restrictive_weight").value,
  restrictive: restrictiveTowns(tracker!.municipalities),
};
const already = [...EXCLUDE.map((e) => e.place), ...new Set(reachRows.map((e) => municipality(e.place)))];
const opt = optOutExclusions(parts, countyHomes, setting, makeRng(streamSeed(seed, OPT_OUT_STREAM /* "f4_opt_out"; sensitivity runs "f4_opt_out_2", "f4_opt_out_3" */)), already, REACH_SETTING);
const reach = reformReach([...placeRows, ...reachRows, ...opt.rows]);
for (const c of contexts) { const r = reach.get(c.geoid); if (r) c.reformReach = { lots: r.lots, units: r.units }; }
```

`parts` and `countyHomes` are D's (docs/f5-wiring/D.md: the frozen `cousub_reach_pa.csv` and `cousub_reach_county_pa.csv`, SHA-256 checked against `data/frozen/manifest.json`). **Refused (coordinator ruling 3):** `--opt-out` with `--reach-population hb2185` and `--reach-district-share` above 0. Under the district reading a non-qualifying municipality is only partly out, so it could neither opt out nor keep a floor without counting part of its lots twice, and the district split cannot hold two partial weights for one town. `optOutExclusions` throws when given that `REACH_SETTING` (tested); the CLI should refuse the flag pair before reading data, with the same reason.

**District split (coordinator ruling 2).** Pass the opt-out rows' 10-digit codes with their partial weight, 1 minus the floor:

```ts
const optForDistricts = opt.rows.map((e) => ({ place: e.place, county: e.county, weight: 1 - setting.floor }));
const { outside, inside } = await placeSplitShares(DATA, [...EXCLUDE, ...reachForDistricts, ...optForDistricts, ...reached]);
```

`placeSplitShares` (cli/district-increments.ts, extended by group I) counts a block in a part with weight w as w x pop inside and (1 minus w) x pop outside, so an opted-out town keeps the floor share of its districts' allocation: relative to a district outside the opted-out towns, a district wholly inside one gets f times its share without opt-out (tested at f 0.1, 0.2, 0.5 on lower district 018, Bensalem and Hulmeville, Bucks County). Weight 1 (floor 0, or no weight) is the full exclusion, bit for bit today's code; the SB 1346 Philadelphia and Pittsburgh shares are unchanged (tested). Weights are accepted on 10-digit codes only, in (0, 1]. In `districtIncrements` these counties take the "excluded" mode, whose outside shares now carry the floor population. Counties listed in the E-181 file use its own out and in components (built for the basis places), not these shares: check, before the first opt-out district run, that no opted-out county is in that file, or route those counties through the fixed shares and state it in the allocation note.

**Output.** In `exclusionOut`, write the setting, the seed stream key, `opt.municipalities.length`, `opt.optedOutSfDetached / opt.reachedSfDetached` (the share taken, at or just above the setting) and the opted-out municipality codes (up to about 2,560; or their count by county).

## Flags and defaults (proposed)

| Flag | Values | Default | Notes |
| --- | --- | --- | --- |
| `--opt-out` | `none`, `no-floor`, `floor` | `none` | Acts on every scenario that reads `c.reformReach` (the scope of `--exclude-places`, D-205; TOD excepted as today). Refuse with `--as-of` (the tracker is not read as of a date) and `--place`. Refuse outside Pennsylvania until another state's county-subdivision table and tracker are frozen. |
| `--opt-out-share` | 0 to 0.7 (the app's range); the function accepts 0 to 1 | 0.25 | The user setting. |
| `--opt-out-floor` | 0 to 0.5 | 0.2 | Only with `floor`. |
| `--opt-out-weight` | 1 to 4 | 2 | Sensitivity runs only. |

Each enters the run key (D-254) and the Reproduce command only when not at its default. `app/lib/levers.ts`: the lever shows the share slider with its range 0 to 0.7, the three settings, and the label "assumption-driven: shows direction, not size" beside every result away from "no opt-out"; disclosure from the register (`opt_out.disclosure.limit`, bias unknown, with its bias reason).

## Published runs that must stay identical in value

- Every published run at the default (`none`): all PA, NH and other-state runs, the workspace and answer bundles, district figures, every `combos.json` cite. With `none` skip the block entirely, so no run file gains a field.
- The SB 1346 runs (`--exclude-places 4260000:42101,4261000:42003`): at `none` and at share 0 `optOutExclusions` returns no rows and `reformReach` is identical bit for bit (tested with `Object.is`); the district shares for Allegheny and Philadelphia are deep-equal to today's.
- The HB 2185 and HB 2186 runs: no exclusion, unchanged.

Run IDs and the model code hash change (exclusions.ts changed); values do not.

## Full-run checks (wave 2/3, integrator)

1. Default runs: every published figure identical in value (the freeze-5 comparison).
2. Share grid (register emulator rule): full runs at 0, 0.25, 0.5 and 0.7, held-out at 0.125 and 0.375, with `no-floor` and `floor`; the straight line is shown only where both emulator thresholds pass at the held-out settings. Share 0 equals `none` exactly.
3. Statewide and every county's five-year P50 for each scenario that reads reach: non-increasing in the share at a fixed seed (the opted-out set only grows), non-decreasing in the floor.
4. Share 1 with `no-floor` gives 0 for every scenario that reads reach (statewide, every county and every district).
5. **Required (ruling 1):** three selection seeds (stream keys `f4_opt_out`, `f4_opt_out_2`, `f4_opt_out_3`, listed as `selection_seeds` in the lever file) at every stored share; the spread of the statewide, county and district P50 across the three is shown beside each opt-out result. Sensitivities: weight 1 and 4 and floor 0 and 0.5 at share 0.25.
6. With `--exclude-places` (SB 1346) at any share: each county's reach is at most the place-only reach, Philadelphia and Pittsburgh never opt out, and nothing throws "listed twice".
7. Counties and districts sum to the state in every run; same seed gives identical results; P10 <= P50 <= P90.
8. District allocation at `no-floor`: every district whose 2020 populated blocks all lie in opted-out municipalities shows 0 homes for every scenario the reach applies to; at `floor`, such a district shows homes, and districts still sum to the county and the state draw by draw.
9. On screen: the evidence label and the disclosure from the lever file ("How many towns opt out, and which, is assumed and set by the user; the result moves almost one for one with that share. The range shown does not include which towns opt out: the towns are one seeded choice, and the spread across three such choices is shown beside the result."), bias unknown, and the three-seed spread.
