# adapters/

One module per data provider. Each exposes `fetch(dest)` (download raw files from the authoritative URL in `pipeline/sources.yaml`) and `clean(raw) -> canonical table`. `national/` covers every state; per-state adapters (PA, RI, CT) and bring-your-own-data adapters follow the same interface.
