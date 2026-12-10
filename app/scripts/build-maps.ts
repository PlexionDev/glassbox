/**
 * Builds app/public/bundles/<abbr>/map.json (contract: app/lib/mapfile.ts, docs/MAP-FILE.md) for each configured state
 * with an answer bundle (D-460 (states lane); Paul: "also all states need counties/house/senate districts").
 *
 * What: Counties layer: shapes from outputs/app-districts/<abbr>/counties.json (districts lane), figures from the
 *       current run: current law at /baseline/counties/<i>/five_year_total, each benchmark at
 *       /scenarios/<k>/counties/<i>/five_year_total (the run's own county percentiles). House and Senate layers: shapes
 *       from the state's district bundle (bundles/<abbr>/districts/shapes.json, the crosswalk-checked copy), figures from
 *       the run's /yearly_outputs/districts/<chamber> (current law) and /district_increments/<chamber> (each choice; a
 *       district a bill does not reach reads 0, as in the district bundle). Copies only; no arithmetic on figures.
 * Guards: every run file read must have the SHA-256 the answer bundle records; a choice whose run file is absent is left
 *       out of the map (listed in the build log), never filled from another run. Held-back and masked states are refused.
 * Run:  node app/scripts/build-maps.ts [--only NJ,GA]
 */
import { createHash } from "node:crypto";
import { existsSync, readFileSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { encodeRing, parseMapFile, MAP_SCHEMA, type LayerId, type MapChoice, type MapFeature, type MapFile, type MapLayer, type Triple } from "../lib/mapfile.ts";
import { CHAMBER_NOTES } from "../lib/coverage.ts";
import { loadMaskedStates } from "./no-inspection-check.ts";

const ROOT = join(dirname(fileURLToPath(import.meta.url)), "..", "..");
type J = Record<string, any>; // eslint-disable-line @typescript-eslint/no-explicit-any
export const SCALE = 1000; // about 100 m
const RUN_CH: Record<"house" | "senate", "lower" | "upper"> = { house: "lower", senate: "upper" };

const tri = (x: J | null | undefined): Triple | null => (x && typeof x.p50 === "number" ? [x.p10, x.p50, x.p90] : null);
const at = (doc: J, ptr: string): J => ptr.split("/").slice(1).reduce((x: J, t) => x?.[t.replace(/~1/g, "/").replace(/~0/g, "~")], doc);
const polys = (g: { type: string; coordinates: any }): number[][][] => // eslint-disable-line @typescript-eslint/no-explicit-any
  (g.type === "Polygon" ? [g.coordinates] : g.coordinates).map((p: number[][][]) => p.map((r) => encodeRing(r, SCALE)).filter((r) => r.length >= 6)).filter((p: number[][]) => p.length);

export function buildMap(abbr: string, created: string, root = ROOT, log: (s: string) => void = () => {}): MapFile {
  const folder = abbr.toLowerCase();
  const dir = join(root, "app/public/bundles", folder);
  const answers = JSON.parse(readFileSync(join(dir, "answers.json"), "utf8")) as J;
  const fips = String(answers.state_fips);
  const runs: Record<string, J> = {};
  const runRefs: MapFile["runs"] = {};
  for (const [key, ref] of Object.entries(answers.runs as Record<string, J>)) {
    const f = join(root, "outputs/app-runs", `${folder}-${key}`, `run_${fips}.json`);
    if (!existsSync(f)) { log(`${abbr}: run ${key} file absent; its choices are left out of the map`); continue; }
    const text = readFileSync(f, "utf8");
    if (createHash("sha256").update(text).digest("hex") !== ref.run_json_sha256) throw new Error(`${abbr} run ${key}: ${f} is not the run behind the answer bundle`);
    runs[key] = JSON.parse(text) as J;
    runRefs[key] = { run_id: ref.run_id, run_json_sha256: ref.run_json_sha256, command: ref.command };
  }
  if (!runs.current) throw new Error(`${abbr}: the current run file is needed (outputs/app-runs/${folder}-current)`);
  const cur = runs.current;
  const choices: MapChoice[] = [{ id: "current", label: "Current law", kind: "current", scenario: null, measure: "Homes likely to be permitted over five years under current law" }];
  for (const c of answers.choices as J[]) if (runs[c.run] && !c.not_available) choices.push({ id: c.id, label: c.label, kind: c.kind, scenario: c.scenario, measure: "Added homes likely to be permitted over five years, relative to current law" });
  const layers: MapFile["layers"] = {};
  const missing: MapFile["missing"] = {};

  // Counties: the districts lane's simplified county shapes (outputs/app-districts/<abbr>/counties.json, Census 1:500,000
  // county file, true coordinates), matched to the run's county codes. Where most run counties have no shape (Connecticut:
  // the 2024 file has planning regions, the runs use the former counties) the layer is left out with that reason.
  const cf = join(root, "outputs/app-districts", folder, "counties.json");
  if (existsSync(cf)) {
    const shapes = JSON.parse(readFileSync(cf, "utf8")) as { features: { properties: { geoid: string; name: string }; geometry: J }[] };
    const meta = existsSync(join(root, "outputs/app-districts", folder, "meta_counties.json")) ? JSON.parse(readFileSync(join(root, "outputs/app-districts", folder, "meta_counties.json"), "utf8")) as J : {};
    const src: MapLayer["src"] = { current: { run: "current", array: "/baseline/counties", key: "geoid", field: "five_year_total" } };
    for (const c of choices.slice(1)) {
      const run = (answers.choices as J[]).find((x) => x.id === c.id)!.run as string;
      const i = (runs[run]!.scenarios as J[]).findIndex((x) => x.scenario === c.scenario);
      if (i >= 0 && Array.isArray(runs[run]!.scenarios[i].counties)) src[c.id] = { run, array: `/scenarios/${i}/counties`, key: "geoid", field: "five_year_total" };
    }
    const runCounties = new Set([...(cur.baseline.counties as J[]), ...((cur.excluded_counties ?? []) as J[])].map((c) => String(c.geoid)));
    const matched = shapes.features.filter((f) => runCounties.has(f.properties.geoid)).length;
    if (matched < 0.5 * runCounties.size) {
      missing.counties = `The county shapes (Census 2024) use different county codes from the model's runs (${matched} of ${runCounties.size} match)${abbr === "CT" ? ": Connecticut's 2024 file has its nine planning regions, while the permit data and the runs use its eight former counties" : ""}, so the county layer is not drawn; county figures are in the state data page.`;
    } else {
      const features: MapFeature[] = shapes.features.map((s) => ({ id: s.properties.geoid, name: s.properties.name, polygons: polys(s.geometry),
        fig: Object.fromEntries(Object.entries(src).map(([cid, x]) => [cid, tri(((at(runs[x.run]!, x.array) as unknown as J[]) ?? []).find((r) => r[x.key] === s.properties.geoid)?.[x.field])])) }));
      const unfitted = features.filter((f) => f.fig.current === null).length;
      layers.counties = { label: "Counties", shapes: `${meta.source ?? "Census cartographic boundary file 2024, counties 1:500,000"} (public domain), simplified`, tolerance_degrees: Number(meta.tolerance_degrees ?? 0), src, features,
        ...(unfitted ? { note: `${unfitted} ${unfitted === 1 ? "county has" : "counties have"} no figure: not fitted by the model (a year missing from the permit history, or no permit rows).` } : {}) };
    }
  } else missing.counties = "County shapes are not built for this state yet.";

  // House and Senate
  const need = CHAMBER_NOTES[abbr]?.chambers ?? ["house", "senate"];
  const sf = join(dir, "districts", "shapes.json");
  const shapes = existsSync(sf) ? (JSON.parse(readFileSync(sf, "utf8")) as { features: { properties: J; geometry: J }[] }).features : null;
  for (const ch of ["house", "senate"] as const) {
    if (!need.includes(ch)) { missing[ch] = CHAMBER_NOTES[abbr]!.note; continue; }
    if (!shapes) { missing[ch] = "District shapes are not in this state's bundle (not built, or their crosswalk did not match the run's district shares), so the map has no district layer; the district figures are in the chamber and district pages."; continue; }
    const rc = RUN_CH[ch];
    const src: MapLayer["src"] = { current: { run: "current", array: `/yearly_outputs/districts/${rc}`, key: "district", field: "current_law/five_year_from_years" } };
    for (const c of choices.slice(1)) {
      const run = (answers.choices as J[]).find((x) => x.id === c.id)!.run as string;
      if ((runs[run]!.district_increments?.scenarios as string[] | undefined)?.includes(c.scenario!)) src[c.id] = { run, array: `/district_increments/${rc}`, key: "district", field: `homes_added_five_year/${c.scenario}` };
    }
    const features: MapFeature[] = shapes.filter((f) => f.properties.chamber === ch).map((f) => ({ id: String(f.properties.district), name: String(f.properties.name), polygons: polys(f.geometry),
      fig: Object.fromEntries(Object.entries(src).map(([cid, x]) => {
        const row = ((at(runs[x.run]!, x.array) as unknown as J[]) ?? []).find((r) => String(r[x.key]) === String(f.properties.district));
        const v = at(row ?? {}, `/${x.field}`);
        // D-205 / D-241: a district a bill does not reach reads 0 (as the district bundle shows it)
        return [cid, cid === "current" ? tri(v) : v ? (v.reached && v.homes_added_five_year ? tri(v.homes_added_five_year) : [0, 0, 0]) : null];
      })) }));
    if (!features.length) { missing[ch] = "No district shapes for this chamber."; continue; }
    const dj = join(dir, "districts", "districts.json");
    const lab = existsSync(dj) ? (JSON.parse(readFileSync(dj, "utf8")) as J[]).find((x) => x.chamber === ch)?.chamber_label as string | undefined : undefined;
    layers[ch] = { label: lab ? `${lab} districts`.replace(/\(one chamber\) districts$/, "districts (one chamber)") : ch === "house" ? "House districts" : "Senate districts", shapes: "Census TIGER/Line 2026 state legislative districts (public domain), simplified (make districts; districts.app_shapes)", tolerance_degrees: 0.004, src, features,
      ...(CHAMBER_NOTES[abbr]?.note ? { note: CHAMBER_NOTES[abbr]!.note } : {}) };
  }
  const m: MapFile = { schema: MAP_SCHEMA, state: String(answers.state), abbr, fips, created, years: cur.forecast_years, economy: "typical", unit: "homes", scale: SCALE,
    choices, runs: runRefs, layers, missing,
    notes: ["Each area's range is its own (the 10th to 90th percentile of its simulated futures); area medians do not add up to the state median.",
      "Typical economy. Homes are permits counted by the Census Bureau, not completions.",
      "Shapes are simplified for display (about 100 m to 400 m); not for legal boundary use."] };
  return parseMapFile(m);
}

function main(): void {
  const args = process.argv.slice(2);
  const oi = args.indexOf("--only");
  const only = oi >= 0 ? args[oi + 1]!.toUpperCase().split(",") : null;
  const cfg = JSON.parse(readFileSync(join(ROOT, "app/bundles.config.json"), "utf8")) as J;
  const blocked = new Set([...(cfg.held_back ?? []).map((h: J) => h.abbr), ...loadMaskedStates(join(ROOT, "validation", "no_inspection.json")).map((m) => m.abbr)]);
  const created = process.env.GLASSBOX_BUILD_DATE ?? new Date().toISOString().slice(0, 10);
  for (const s of cfg.states as J[]) {
    if (only && !only.includes(s.abbr)) continue;
    if (blocked.has(s.abbr)) throw new Error(`${s.abbr} is held back`);
    if (!existsSync(join(ROOT, "app/public/bundles", s.abbr.toLowerCase(), "answers.json"))) continue;
    const m = buildMap(s.abbr, created, ROOT, (x) => console.warn(x));
    const out = join(ROOT, "app/public/bundles", s.abbr.toLowerCase(), "map.json");
    writeFileSync(out, JSON.stringify(m) + "\n");
    console.log(`${s.abbr}: map.json ${(readFileSync(out).length / 1024).toFixed(0)} KB; layers ${Object.keys(m.layers).join(", ") || "none"}; missing ${Object.keys(m.missing).join(", ") || "none"}; choices ${m.choices.map((c) => c.id).join(",")}`);
  }
}

if (process.argv[1] && fileURLToPath(import.meta.url) === process.argv[1]) main();
