# levers/

The lever library (D-103): every housing policy lever in docs/POLICY-LEVER-CATALOG.md, described the same way, as changes to seven mechanisms. It is documentation plus a validated mapping. **No model run reads these files**, so they cannot change any result; `make test` checks that every entry is well formed and that every model input it names exists.

## Mechanisms

| Code | Mechanism | Quantity the `direction` refers to |
| ---- | --------- | ---------------------------------- |
| M1 | Where you can build | Eligible lots or parcels where homes are allowed |
| M2 | Cost | Cost per home (hard, soft, land, fees, financing, hazards) |
| M3 | Value and subsidy | Value per home plus public money |
| M4 | Approval time and risk | Months to approval, carrying cost and required return |
| M5 | Uptake and capacity | Share of feasible lots actually built; builder capacity |
| M6 | Existing stock | Homes made from buildings that exist (rehab, conversion, sharing) |
| M7 | Demand | Households seeking homes, where |

`direction` is `raises`, `lowers`, `mixed` or `unknown`, applied to that quantity (a fee cut `lowers` M2).

## One file per lever: `levers/<id>.yaml`

Schema: `schema/lever.schema.json`. Fields:

| Field | Meaning |
| ----- | ------- |
| `id`, `name` | Stable id (equals the file name) and plain name |
| `catalog` | Section and row of the catalog the entry encodes (`row: null` only for repository items, with a note) |
| `priority` | Catalog priority: `none` (already modeled), `P1`, `P2`, `D` (disclose as a limit) |
| `status` | `modeled`, `partial`, `not_modeled` or `disclosed_only` |
| `jurisdictions` | Places and statutes, each with `primary_text: {status, register_id, verified_by}` |
| `mechanisms` | For each mechanism touched: the `change`, its `direction`, the model `inputs` and a `range` |
| `evidence` | `grade` (`strong`, `moderate`, `limited`), a one-line `reason`, and `provisional` (true on skeletons: the implementing helper re-grades) |
| `limits` | What it can't tell you |
| `bias` | Likely bias of the estimates: `over`, `under` or `unknown`, the `case` it applies to, and why |
| `not_modeled_reason` | Required unless `status: modeled` |
| `register` | Short row for the limits register (priority D only; D-104) |
| `stress_scenario` | Optional design for a stress run (`run: false` until it is built) |
| `cross_check` | A real implementation with data, if any, and a retrocast case id if one exists |
| `records` | Decision and experiment ids the entry rests on |

### Inputs

| `kind` | Must name | Checked against |
| ------ | --------- | --------------- |
| `parameter` | a parameter id (and optionally its `file`) | assumptions/*.yaml |
| `overlay_parameter` | a parameter id and its overlay `file` | validation/retrocasts/*/overlay*.yaml |
| `flag` | an option of cli/run.ts (without `--`) | the parseArgs options of cli/run.ts |
| `scenario` | a scenario name | model/src/benchmarks.ts |
| `stress_test` | a stress-test name | pipeline/stress_tests.py |
| `bill_definition` | a path | bills/definitions/*.json |
| `needs_capability` | `capability`: what is missing, in words | none (it does not exist yet) |

### Ranges

| `basis` | Meaning | Required fields |
| ------- | ------- | --------------- |
| `parameter` | The range is the named parameter's own distribution, with its own source | a `parameter` or `overlay_parameter` input in the same mechanism |
| `sourced` | Stated by a source | value, distribution, units, source, citation |
| `derived` | Our arithmetic on sourced figures | as sourced, plus rationale |
| `judgment` | No public source: a wide range labelled as judgment | value, a non-fixed distribution, units, rationale |
| `pending` | Left for the helper who implements a P1/P2 lever | note (P1/P2 levers not yet modeled only) |
| `not_quantified` | Direction only, no magnitude | note (disclosed-only levers only) |

Distributions use the format of assumptions/*.yaml (`fixed`, `uniform`, `triangular`, `normal`).

### Statute facts

Statute facts come from the catalog, which reports public sources, and are `unverified` until a statute register entry (`register_id`) or a committed record checked against the official text (`verified_by`, e.g. a bill definition built from hashed printer's-number text) confirms them. Figures quoted from the catalog in notes are leads, not inputs.

## Commands

```sh
uv run python -m levers.validate                 # check every entry; print counts by priority and status
uv run python -m levers.validate --limits-table  # the D-104 limits-register rows for docs/MODEL_AND_ASSUMPTIONS.md
```

Tests: tests/python/test_levers.py.
