# Per-state map file (bundles/<state>/map.json)

One small file per state with the map's Counties, House districts and Senate districts layers: simplified shapes and
each area's figures. Pennsylvania uses the same file as every other state. Contract in code: app/lib/mapfile.ts
(types, decoder and schema check); builder: app/scripts/build-maps.ts; county shapes: the districts lane's outputs/app-districts/<state>/counties.json (Census 1:500,000 county file);
district shapes: the state's district bundle (bundles/<state>/districts/shapes.json, from make districts and
districts.app_shapes). Schema test: tests/app/mapfile.test.ts.

## Top-level fields

| Field | Type | Meaning |
| --- | --- | --- |
| schema | "glassbox-map/1" | Contract version |
| state, abbr, fips | string | State name, two-letter code, two-digit FIPS code |
| created | YYYY-MM-DD | Build date |
| years | number[] | The five forecast years the figures cover |
| economy | "typical" | Economic conditions of every figure |
| unit | "homes" | Unit of every figure |
| scale | number | Coordinate units per degree (1000: about 100 m) |
| choices | {id, label, kind, scenario, measure}[] | "current" (current law) and each bill or reform with figures |
| runs | {key: {run_id, run_json_sha256, command}} | The runs the figures are copied from (the same records as answers.json) |
| layers | {counties?, house?, senate?} | Each layer the state has |
| missing | {counties?, house?, senate?: string} | Each layer the state does not have, with the reason to show (DC has no legislature; Nebraska has one chamber; shapes not built) |
| notes | string[] | Plain notes to show with the map |

Every one of counties, house and senate is either in layers or in missing.

## A layer

| Field | Type | Meaning |
| --- | --- | --- |
| label | string | Tab name |
| shapes, tolerance_degrees | string, number | Shape source and simplification |
| src | {choice: {run, array, key, field}} | Where each choice's figures come from: the run array (JSON Pointer), the row field matched to the feature id, and the path inside the row to {p10, p50, p90} |
| features | {id, name, polygons, fig}[] | One per county or district |
| note | string (optional) | Shown with the layer |

A feature's id is the county GEOID (five digits) or the district code as the run writes it ("001"). fig maps each choice
id to [P10, P50, P90] in homes over the five years, or null where there is no figure (a county the model does not fit).
Current law is homes permitted; every other choice is added homes relative to current law. A district a bill does not
reach reads [0, 0, 0], as in the district bundle.

## Figures

Copied from the runs, never computed. Counties: /baseline/counties (current law) and /scenarios/<k>/counties (each
benchmark), the run's own percentiles of each county's draws. Districts: /yearly_outputs/districts/<lower|upper>
(current law) and /district_increments/<lower|upper> (each choice), each district's own percentiles of its draws, which
add to the state in every draw. No sum of percentiles is shown: area medians do not add up to the state median.

## Coordinates

Longitude and latitude in degrees (not projected; Alaska and Hawaii are not moved into the national map's insets, which
the map applies from hero/geo.json), quantised to integers at scale units per degree. polygons is a list of polygons,
each a list of rings, each ring [x0, y0, dx1, dy1, ...]: the first point absolute, each later point the difference from
the one before; the ring closes back to its first point (not repeated). decodeRing and layerGeoJSON in app/lib/mapfile.ts
turn a layer into GeoJSON with p10, p50 and p90 properties for one choice.

## Size

Shapes are simplified by the districts lane, then quantised here: trial files
are 3 KB (DC) to about 290 KB (Pennsylvania).
