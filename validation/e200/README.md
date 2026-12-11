# validation/e200: not used by the shipped model version 6

The bust-year range widening files here (`range_scales.json`, `calibration.json`) are kept as committed, but the shipped
model version 6 does not use them (D-458, Paul, 2026-12-10, option c). The script that fitted them opened the sealed
county-year list (seal rules only, contents never viewed; docs/DISCLOSURES.md), so the widening is left out:
`assumptions/baseline.yaml` `range_model_e200` is 0, every published range is freeze-5's, and no figure from these two
files is shown on screen, in a brief or in a document (docs/MODEL_AND_ASSUMPTIONS.md limit 100).
