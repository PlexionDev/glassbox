# adapters/

One module per data provider. Each exposes `fetch(dest)` (download raw files from the authoritative URL in `pipeline/sources.yaml`) and `clean(raw) -> canonical table`. `national/` covers every state; per-state adapters (PA, RI, CT) and bring-your-own-data adapters follow the same interface.

`city_permits/` holds city building-permit adapters (permit-level truth for ADUs, conversions and units; W2, D-107). They expose `fetch(raw_dir, y0, y1)` and `clean(raw_dir, y0, y1)` and are read only through `pipeline.city_permits.load`, which applies the sealing, ADU-lock and outcome-gate guards first; they are not part of `make data`.
