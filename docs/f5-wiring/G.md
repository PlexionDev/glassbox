# Wiring note, group G: parking_per_home (D-383)

For the integrator (wave 2). Group G built the lever's model function, its lever file and its tests; it edited no integrator-owned file (`cli/run.ts`, `app/scripts/lever-grid.ts`, `app/lib/levers.ts`, `model/index.ts`, `model/src/benchmarks.ts`). Spec: docs/F4-LEVER-DESIGN.md section 4.7 and `levers/f4/levers_f4.yaml` (D-373).

## What group G delivers

| File | What |
| --- | --- |
| `model/src/parkingCap.ts` | `parkingSavedShare(R, s, c)`, `parkingSpacesSaved(R, s, c)`, `parkingSpacesBuilt(R, s, c)`, `PARKING_CAP_SETTINGS` (0, 0.5, 1, 2), `PARKING_CAP_OFFICIAL` (0) |
| `assumptions/levers/parking_cap.yaml` | The cap as a setting (`pc_cap_spaces_per_home`, fixed 0) and `settings: {official: 0, values: [0, 0.5, 1, 2]}`; R, s and the cost per space stay in `assumptions/scenarios.yaml` (no duplicate inputs, ruling M2) |
| `tests/model/parking-cap.test.ts` | The three register checks over 4,000 seeded input sets, plus the same checks through the real `runParkingBenchmark` and `runMissingMiddleBenchmark` |

The formula is the register's: spaces saved = clamp(R minus max(c, R(1 minus s)), 0, R s); spaces built = max(min(c, R), R(1 minus s)). Where the cap is at or below builders' own choice (c at most R(1 minus s), so always at c = 0), `parkingSavedShare` returns `s` itself and `parkingSpacesBuilt` returns `R * (1 - s)`, the same expressions `benchmarks.ts` uses today. The official setting is therefore identical bit for bit, not only within rounding.

## Exact calls

Add `export * from "./src/parkingCap.ts";` to `model/index.ts` and import the two functions in `benchmarks.ts`.

**runParkingBenchmark** (`model/src/benchmarks.ts`). Add an optional argument `parkingCap?: number` (spaces per home; omitted = 0 = official). Inside the draw loop replace the saving line:

```ts
// today
const saving = parkingCost * dropped[d]! * (1 + soft[d]!);
// with the lever
const saving = parkingCost * parkingSavedShare(req[d]!, dropped[d]!, args.parkingCap ?? 0) * (1 + soft[d]!);
```

and the reported spaces built anyway:

```ts
const built = new Float64Array(D).map((_, d) => parkingSpacesBuilt(req[d]!, dropped[d]!, args.parkingCap ?? 0));
```

`parkingCost` keeps its half-of-valuation bound unchanged; the share scales whatever that bound leaves. When the share is 0 the cost ratio is exactly 1 and `pencilAfterCostRatio` returns `pBefore` unchanged (its existing short cut), so the uplift is exactly 0.

**runMissingMiddleBenchmark** (`model/src/benchmarks.ts`). Add the same optional `parkingCap?: number`, used only when `marketParking` is true:

```ts
// today
const spacesPerHome = (d: number) => (dropped ? reqSpaces[d]! * (1 - dropped[d]!) : reqSpaces[d]!);
// with the lever
const spacesPerHome = (d: number) => (dropped ? parkingSpacesBuilt(reqSpaces[d]!, dropped[d]!, args.parkingCap ?? 0) : reqSpaces[d]!);
```

With `marketParking` false (today's minimums, the contest's missing-middle definition) the requirement R stays and the cap is not read. `marketParking` true with cap 0 is HB 2185 § 603(a)(7) as run today; a cap at or above R gives R, the minimums-kept run. The pro forma rounds spaces per project (`Math.round(parkingPerUnit * u)`), so partial caps move missing-middle results in whole spaces per building.

## Flags and defaults

- `cli/run.ts`: `--parking-cap <0|0.5|1|2>`. Read the allowed values and the official value from `assumptions/levers/parking_cap.yaml` (`settings`) and refuse any other value; the lever is discrete (register: one full run per setting, no straight line between settings). Absent = 0 = official. Pass the value to `runParkingBenchmark` and, when market parking is on (`--middle-parking market` or the HB 2185 overlay), to `runMissingMiddleBenchmark`.
- Read `pc_cap_spaces_per_home` as a setting only. Do not add it to the drawn parameters: it is fixed, and adding a lever file to the draw set must not shift any other parameter's stream.
- Reproduce block and run ID: include `--parking-cap X` when X is not 0. Whether an explicit `--parking-cap 0` also enters the run ID is the integrator's choice; its figures are identical either way.
- `app/lib/levers.ts`: `parking_per_home` moves from "coming later" to live on the parking scenario (`hb2155`, official 0). On the missing-middle entries (`hb2185`, `middle`) it applies only with `mm_parking: "none"`.
- `app/scripts/lever-grid.ts`: stored full runs for c = 0.5, 1 and 2 on the parking scenario, and on the missing-middle market-parking run (HB 2185); c = 0 is the existing official run.

## Published runs that must stay identical in value

At c = 0 (and with the flag absent):
- every state's `parking_benchmark` block, including PA's HB 2155 bill run, its `spacesBuiltAnywayPerUnit` and `spacesRequiredPerUnit` ranges, county and district figures;
- every `missing_middle_benchmark` block: the default (minimums kept) and the HB 2185 market-parking run (`--middle-parking market`, D-093);
- every other scenario in those runs (ADU, TOD, fees, levers), the workspace and answer bundles, `app/public/bundles/pa/levers.json` rows already stored, and every `combos.json` cite (HB 2155 and HB 2185 among them).

Run IDs and the model code hash change (new file in model/src); values do not.

## Full-run checks for the integrator

1. Flag absent against `--parking-cap 0`: every scenario block identical in value (run ID and reproduce block aside), for PA and one other golden state; the HB 2185 market-parking run likewise.
2. `--parking-cap 2`: `parking_benchmark` is 0 in every county, year and draw (R is at most 2 in every draw, uniform 1 to 2); the missing-middle market-parking run equals the minimums-kept run draw by draw.
3. Non-increasing in the cap: for the parking scenario and the HB 2185 run, every draw's state total at 0 is at least that at 0.5, at least that at 1, at least that at 2; P50 and P90 follow.
4. Spaces saved per home lie in [0, R s] (report `spacesBuiltAnywayPerUnit` per setting: it rises with the cap and reaches R at c = 2).
5. Same seed gives identical results; P10 at most P50 at most P90; counties and districts sum to the state; output at least 0; other scenarios unchanged.

`tests/model/parking-cap.test.ts` already runs checks 1 to 3 through the real benchmark functions by putting the cap's saved share in place of `parking_share_dropped` (exactly the wiring above, since the saving is the only place the share enters); the full runs confirm the wiring itself.

## Published comparison (register rule, for the on-screen label)

At c = 0 the implied share of spaces dropped is `parking_share_dropped` itself, uniform 0.21 to 0.40: P10 to P90 band 0.229 to 0.381, central 0.3. K3 (validation/evidence/k03_parking_supply.json): Buffalo 0.205, Seattle 0.400, Champaign 0.540; median 0.400, interquartile range 0.3025 to 0.47 (width 0.1675). Under the F4 rule (P10 to P90 band): the central value is inside the published range (passes), the band excludes the published centre 0.400 (fails), and the band (width 0.152) is narrower than the interquartile range (fails). So the result carries "disagrees with published evidence: see limits" and a line in the limits; the register forbids a re-tune. The same `parking_share_dropped` drives the published parking benchmark and the HB 2155 figures (cap 0 is those runs), so the label applies to those published results too, consistently, in every place they are shown (workspace and answer bundles, briefs, combos cites), with no re-tune. The integrator places it. The existing EVIDENCE-BASE synthesis, which compares the full 0.21 to 0.40 range, calls the same input consistent (borderline: the top equals the median). This was computed from the assumption distribution and the published table, not from any run. For 0 < c < R: none available.

## Law package pin

`packages/law/tests/contract.test.ts` (model pin, D-201) fails on this branch because model/src changed. This is expected on lever branches: the f5/build merge step re-pins the law package and refuses any golden change beyond the hashes (D-377 process).

## Disclosure (register text)

"A partial cap saves only the spaces between the cap and what builders would build anyway. One representative project per county and draw gives a kink where the cap meets builders' own choice." Bias: under (projects vary in the spaces they want; a cap near the typical choice still binds some of them).

## Not built here

Kansas SB 418 New Sec. 3(a)(2) (single-car garages for homes under 2,500 sq ft) stays "partly": the parking benchmark scales multi-home permits only.
