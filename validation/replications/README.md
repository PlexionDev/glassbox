# Replication attempts

One JSON file per outside attempt to rerun a published Glassbox result (W7, D-110). How to run one: [docs/REPLICATION.md](../../docs/REPLICATION.md).

- Copy `TEMPLATE.json` to `YYYY-MM-DD_<short-label>.json` (label: a role or "anonymous", never a personal email or phone number).
- Fill every field you can; leave `null` where you have nothing. Attach the `outputs/replication/e058_compare.json` that `make replicate` writes (its `rows` and `environment` blocks can be pasted in).
- Every attempt is recorded, whether it matched or not, with what was learned. Files are never edited after they are committed, except to add a project response under a new `project_response` key.
- A replicator is named only with their written consent (`named_in_publication`).
