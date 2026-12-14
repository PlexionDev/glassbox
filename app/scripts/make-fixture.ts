/**
 * Generates the FIXTURE bundle: synthetic numbers on invented rectangles.
 *
 * What: writes app/public/fixtures/frozen-run-fixture/*.
 * Why:  the app is built and tested before any frozen model run exists.
 *       Nothing here reads a model run, a validation output or a real
 *       boundary file; the numbers are random draws from a fixed seed.
 * Run:  node app/scripts/make-fixture.ts
 */
import { mkdirSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const OUT = join(dirname(fileURLToPath(import.meta.url)), "..", "public", "fixtures", "frozen-run-fixture");
const DRAWS = 200;

// mulberry32: small seeded generator, so the fixture is reproducible.
function rng(seed: number): () => number {
  let a = seed >>> 0;
  return () => {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = a;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}
const rand = rng(20261016);
const normal = (): number => Math.sqrt(-2 * Math.log(1 - rand())) * Math.cos(2 * Math.PI * rand());

/** Split an integer total across weights (largest remainder). */
function split(total: number, w: number[]): number[] {
  const sum = w.reduce((a, b) => a + b, 0);
  const raw = w.map((x) => (total * x) / sum);
  const out = raw.map(Math.floor);
  let left = total - out.reduce((a, b) => a + b, 0);
  const order = raw.map((r, i) => [r - Math.floor(r), i] as const).sort((a, b) => b[0] - a[0]);
  for (const [, i] of order) {
    if (left <= 0) break;
    out[i] = (out[i] as number) + 1;
    left--;
  }
  return out;
}

const scenarios = [
  { id: "hb2186", bill: "HB 2186", chamber_of_origin: "house", label: "HB 2186 (House ADU bill)", measure: "Homes likely to be permitted over five years, relative to current law", unit: "homes", level: 9000 },
  { id: "sb1346", bill: "SB 1346", chamber_of_origin: "senate", label: "SB 1346 (Senate ADU bill)", measure: "Homes likely to be permitted over five years, relative to current law", unit: "homes", level: 6500 },
] as const;

const layout = { house: { cols: 4, rows: 3 }, senate: { cols: 3, rows: 2 } } as const;
const state_total: Record<string, number[]> = {};
for (const s of scenarios) state_total[s.id] = Array.from({ length: DRAWS }, () => Math.round(s.level * Math.exp(0.28 * normal())));

const districts: Record<string, Record<string, Record<string, number[]>>> = { house: {}, senate: {} };
const districtRows: unknown[] = [];
const features: unknown[] = [];
const crosswalk: unknown[] = [];

for (const ch of ["house", "senate"] as const) {
  const { cols, rows } = layout[ch];
  const n = cols * rows;
  const baseW = Array.from({ length: n }, () => Math.exp(0.6 * normal()));
  const ids = Array.from({ length: n }, (_, i) => String(i + 1).padStart(2, "0"));
  ids.forEach((id) => (districts[ch]![id] = {}));
  for (const s of scenarios) {
    const per: number[][] = ids.map(() => []);
    for (let i = 0; i < DRAWS; i++) {
      const w = baseW.map((b) => b * Math.exp(0.35 * normal()));
      split(state_total[s.id]![i]!, w).forEach((v, k) => per[k]!.push(v));
    }
    ids.forEach((id, k) => (districts[ch]![id]![s.id] = per[k]!));
  }
  ids.forEach((id, k) => {
    const c = k % cols;
    const r = Math.floor(k / cols);
    const w = 4 / cols;
    const h = 3 / rows;
    const x0 = c * w, x1 = x0 + w, y0 = r * h, y1 = y0 + h;
    districtRows.push({ district: id, chamber: ch, name: `Fixture ${ch} district ${id}`, population: Math.round(60000 * baseW[k]!) });
    features.push({ type: "Feature", properties: { district: id, chamber: ch }, geometry: { type: "Polygon", coordinates: [[[x0, y0], [x1, y0], [x1, y1], [x0, y1], [x0, y0]]] } });
    crosswalk.push({ district: id, chamber: ch, target_geography: "fixture-area-all", pop_share: 0, weight_method: "fixture" });
  });
  const pops = (districtRows as { chamber: string; population: number }[]).filter((d) => d.chamber === ch).map((d) => d.population);
  const tot = pops.reduce((a, b) => a + b, 0);
  const rowsCh = (crosswalk as { chamber: string; pop_share: number }[]).filter((c) => c.chamber === ch);
  rowsCh.forEach((row, k) => (row.pop_share = pops[k]! / tot));
}

const manifest = {
  schema_version: "0.1",
  fixture: true,
  run_id: "FIXTURE-0000",
  model_version: "fixture-not-a-model-version",
  freeze_tag: "fixture-not-frozen",
  created: "2026-10-16",
  state: "Fixture State",
  state_fips: "00",
  draws: DRAWS,
  scenarios: scenarios.map(({ level: _l, ...s }) => s),
  files: { draws: "draws.json", districts: "districts.json", crosswalk: "crosswalk.json", geometry: "districts-shapes.json", long_range: "long-range.json" },
  note: "Fixture: synthetic numbers on invented rectangles. Not model output.",
};

mkdirSync(OUT, { recursive: true });
const w = (f: string, v: unknown): void => writeFileSync(join(OUT, f), JSON.stringify(v) + "\n");
w("manifest.json", manifest);
w("draws.json", { mode: "draws", state_total, districts });
w("districts.json", districtRows);
w("crosswalk.json", crosswalk);
w("districts-shapes.json", { type: "FeatureCollection", features });
// Long-range context (E-094): a fixed, invented note on two districts so the panel can be checked. Not model output.
const fixtureNote = "Fixture text, not model output. Short-term shortage, possible long-term surplus (long-range context, outside the 5-year horizon): over 2027 to 2031, household growth exceeds homes added here in the median simulated future. By 2034, homes added since 2027 exceed household growth in at least 66.7% of simulated futures (\"likely\"), as projected household growth slows. Long-range projections are uncertain and ranges are wide; today's backlog is not counted.";
w("long-range.json", {
  label: "long-range context, outside the 5-year horizon", experiment: "E-094", run_id: "FIXTURE-0000",
  districts: {
    house: Object.fromEntries(Object.keys(districts.house!).map((id) => [id, id === "03" ? { status: "likely tips into surplus in the 2030s", first_likely_surplus_year: 2034, note: fixtureNote } : { status: "no likely surplus by 2040", first_likely_surplus_year: null, note: null }])),
    senate: Object.fromEntries(Object.keys(districts.senate!).map((id) => [id, id === "02" ? { status: "likely tips into surplus in the 2030s", first_likely_surplus_year: 2034, note: fixtureNote } : { status: "no likely surplus by 2040", first_likely_surplus_year: null, note: null }])),
  },
});
console.log(`fixture written to ${OUT}`);
