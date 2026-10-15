# assumptions/

Every model parameter lives here, never in code (CLAUDE.md §10). Each entry:

| Field | Meaning |
| ----- | ------- |
| `id` | stable name used by the model |
| `label` | plain-language name shown in the app |
| `value` | central value used when the parameter is not varied |
| `distribution` | how it varies across Monte Carlo draws: `fixed`, `uniform {min,max}`, `triangular {min,mode,max}`, `normal {mean,sd}` |
| `units` | units of `value` |
| `source` | where the number comes from (dataset, rule text or study) |
| `citation` | full reference or URL |
| `rationale` | why this value / range — in plain language |
| `last_reviewed` | date a person last checked it |

Files: `baseline.yaml` (baseline forecast), `benchmarks.yaml` (the five benchmark scenario definitions fixed by the challenge rules). The schema is checked by `make test`.
