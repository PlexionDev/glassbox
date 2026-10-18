# packages/law — Glassbox legal system

Build spec: [docs/LAW-MOTOR-BUILD.md](../../docs/LAW-MOTOR-BUILD.md). Decision: D-186. Version: see `package.json`
and `CHANGELOG.md`.

A separate package that will know each state's housing law and turn policy choices into a starter bill, a durability
(loophole) report and a reach check. It is coupled to the forecasting model through two JSON documents only, and it
runs without the model: impact sections then read "impact not computed".

## Separation rules (spec §1)

| Rule | How it holds |
| ---- | ------------ |
| Own package | Code here (TypeScript, no dependencies); acquisition in `pipeline/law/` (Python, through `pipeline.http`); own tests, rules check, version and changelog |
| Standalone | `tests/standalone.test.ts` runs a copy of this folder with no model beside it |
| One coupling | `law → model`: lever-settings document; `model → law`: run-bundle reference. `tests/contract.test.ts` fails on any import across the boundary, either way |
| Independent freezing | `model-pin.json` records the model code hash the package was tested against; a run from another model version still loads and says so |
| No effect on model outputs | No model, CLI or assumption file is changed; golden outputs are checked byte-identical in both modes |

## Interfaces

**law → model: lever-settings document** (`schemas/lever-settings.schema.json`). Jurisdiction, provisions (each
mapped to a lever of `levers/` or marked not modeled with its bias direction), and `model_inputs`, which map onto the
model's existing public command line only:

| Field | `cli/run.ts` input |
| ----- | ------------------ |
| `jurisdiction.state_fips` | `--state` |
| `model_inputs.set[]` | `--set id=value` (ids must exist in `assumptions/*.yaml`) |
| `model_inputs.options` | `--exclude-places`, `--middle-parking`, `--approval-clock`, `--adu-headline`, `--economy`, `--lot-size-cap`, `--single-stair`, `--manufactured`, `--commercial-by-right` |

No new model entry point was needed: the document becomes a command (`node packages/law/src/cli.ts levers <doc>`).

**model → law: run-bundle reference** (`schemas/run-bundle-ref.schema.json`). Run ID, model version (code hash and
assumption versions), the reproduce command, the baseline and each scenario's five-year 80% range, built from the run
file the command writes (`node packages/law/src/cli.ts bundle outputs/run_42.json`). For Washington, North Carolina,
Michigan and Montana (no-inspection rule, D-157) the results are a hash.

## Commands

```sh
make test-law                                             # typecheck, tests, rules (part of make test)
node packages/law/src/cli.ts status                       # version, model pin, model present or not
node packages/law/src/cli.ts levers packages/law/fixtures/lever-settings/pa_sb1346.json
node packages/law/src/cli.ts bundle outputs/run_42.json --levers <doc.json> --out bundle.json
node packages/law/src/cli.ts impact [bundle.json]         # "impact not computed" without a bundle
```

## Files

| Path | What |
| ---- | ---- |
| `schemas/` | JSON Schemas of the two interface documents |
| `src/jsonschema.ts` | Small schema validator (the subset these schemas use; unknown keywords throw) |
| `src/contract.ts` | Checks and converts both documents; impact text |
| `src/cli.ts` | Command line |
| `tools/rules.ts` | The package's rules: banned words, emails, neutrality of data, terms recorded per source |
| `fixtures/` | Lever-settings documents for the Pennsylvania bills; one synthetic run file (made-up numbers) |
| `model-pin.json`, `masked-states.json` | Pinned model version; pinned copy of the D-157 state list |
