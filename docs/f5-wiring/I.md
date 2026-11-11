# F5 wiring note, group I: opt_out (local opt-out and the floor clause)

Decision D-388. Spec: docs/F4-LEVER-DESIGN.md section 4.11 and levers/f4/levers_f4.yaml (D-373), with the coordinator's rulings (the share is a user setting shown with its range; the label "assumption-driven: shows direction, not size"; D-384's distribution rule; nothing from portal.ct.gov). This note is for the integrator, who owns `cli/run.ts`, `app/scripts/lever-grid.ts`, `app/lib/levers.ts`, `model/index.ts` and `model/src/benchmarks.ts`. Group I changed none of them.

## What group I built

- **Model** (`model/src/exclusions.ts`, exported through the existing `export *` in `model/index.ts`, no edit there):
  - `optOutExclusions(parts, counties, setting, rng, alreadyExcluded)` returns `{ rows, municipalities, reachedSfDetached, targetSfDetached, optedOutSfDetached }`. `rows` are `ExcludedPlace` rows keyed by 10-digit county subdivision codes, the same shape `reachExclusions` returns, so `reformReach` and D-381's district path take them unchanged. `setting` is `"none"` (official, returns no rows) or `{ share, floor, restrictiveWeight, restrictive }`.
  - Whole municipalities opt out: one uniform per municipality is drawn from `rng` in code order (always all 2,560, whatever the setting or the exclusions), the key is ln(u) / weight (weight `restrictiveWeight` for restrictive towns, 1 otherwise), and municipalities are taken highest key first while the opted-out single-family detached homes are below `share` of those the run reaches. Every county part of a taken municipality is a row, its counts times (1 minus `floor`).
  - `alreadyExcluded`: municipality codes (state + 5-digit county subdivision) already out of the run. They cannot opt out and are not in the base, so `reformReach` never sees a part twice. Unknown codes are refused.
  - `restrictiveTowns(tracker.municipalities)`: the municipalities whose ADU status is `not_adopted` or `partial` in `assumptions/local_implementation/42.json` (33 of 73 tracked).
- **Assumptions** (`assumptions/levers/opt_out.yaml`, read only with the flag): `f4_opt_out_share` 0.25 (user setting, 0 to 0.7), `f4_opt_out_restrictive_weight` 2 (1 to 4), `f4_floor_credit` 0.2 (0 to 0.5), all `fixed` (not drawn; see "One selection per run"); `evidence_label`; the three settings.
- **Tests**: `tests/model/opt-out.test.ts`.

## One selection per run (stated choice; differs from the register's "per draw")

The register words the change as "a per-draw opted-out share of each county's lots". It is built as one seeded selection per run, the same municipalities in every draw, because the coordinator's ruling requires the district split to give the districts inside opted-out municipalities no share through D-381's 10-digit path, and that path, like `c.reformReach`, takes one fixed list per run. A selection that changed draw by draw would need per-draw reach in every consumer of `c.reformReach` (benchmarks.ts and five other groups' files) and a per-draw district split, which D's path does not have. Consequences, for the coordinator to accept or overrule: (1) the run's band does not include the uncertainty about which towns opt out; that uncertainty is shown by the seed sensitivity below and by the assumption-driven label; (2) `f4_opt_out_restrictive_weight` and `f4_floor_credit` are fixed at their centrals, their ranges run as full-run sensitivities, so `validation/input_medians.json` gains no rows (checked: its tests pass unchanged). If per-draw selection is ruled in later, the same function is called once per draw (one `rng` per draw) and the county draws are multiplied by (reach with opt-out) / (reach without), which is linear in reach; the district split then needs new per-draw code.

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
const opt = optOutExclusions(parts, countyHomes, setting, makeRng(streamSeed(seed, "f4_opt_out")), already);
const reach = reformReach([...placeRows, ...reachRows, ...opt.rows]);
for (const c of contexts) { const r = reach.get(c.geoid); if (r) c.reformReach = { lots: r.lots, units: r.units }; }
```

`parts` and `countyHomes` are D's (docs/f5-wiring/D.md: the frozen `cousub_reach_pa.csv` and `cousub_reach_county_pa.csv`, SHA-256 checked against `data/frozen/manifest.json`). With `--reach-population hb2185` and a district share above 0, D's rows are only partly out; skipping those municipalities keeps them at D's reach (they cannot opt out). Refuse that combination or state it in the run's note.

**District split.** Pass the opt-out rows' 10-digit codes with D's:

```ts
const { outside, inside } = await placeSplitShares(DATA, [...EXCLUDE, ...reachForDistricts, ...opt.rows.map((e) => ({ place: e.place, county: e.county })), ...reached]);
```

At floor 0 this is exact: districts wholly inside opted-out municipalities get 0 (tested on lower district 018, Bensalem and Hulmeville, Bucks County). At a floor above 0 the opted-out towns keep the floor share of their homes, but the "excluded" path puts a county's homes on the outside shares only, so the floor's homes go to districts outside the opted-out towns (a misplacement of floor x opted-out homes within the county; county and state totals are right). Either state this in the run's allocation note or allocate those counties with D-229's split (outside and inside shares weighted by the reach), as D.md describes for `hb2185` with a district share.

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
5. Sensitivities: weight 1 and 4 and floor 0 and 0.5 at share 0.25; three selection seeds (stream keys `f4_opt_out`, `f4_opt_out_2`, `f4_opt_out_3`) at share 0.25 to show how much the choice of towns moves county figures.
6. With `--exclude-places` (SB 1346) at any share: each county's reach is at most the place-only reach, Philadelphia and Pittsburgh never opt out, and nothing throws "listed twice".
7. Counties and districts sum to the state in every run; same seed gives identical results; P10 <= P50 <= P90.
8. District allocation at `no-floor`: every district whose 2020 populated blocks all lie in opted-out municipalities shows 0 homes for every scenario the reach applies to.
9. On screen: the evidence label and the disclosure ("How many towns opt out, and which, is assumed and set by the user; the result moves almost one for one with that share."), bias unknown.
