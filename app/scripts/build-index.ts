/**
 * Writes app/public/bundles/index.json: every configured state whose folder has an answer bundle, in config order, each
 * with its coverage label (app/lib/coverage.ts) worked out from the files in its folder; then every other state and
 * DC as not covered, with its reason (D-460 (states lane)).
 *
 * Why:  the State menu, the national map and the reading panel show one label per state from facts in the bundle; the
 *       index is rebuilt after every builder (answers, districts, fiscal, state panel) so the label follows the files.
 * Guards: a held-back state (bundles.config.json held_back: Montana) or a no-inspection state (D-157) is never listed
 *       with a folder, and the build stops if its folder exists.
 * Run:  node app/scripts/build-index.ts
 */
import { existsSync, readFileSync, readdirSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { coverageOf, dataGradeOf, type CoverageIndex, type IndexHeld } from "../lib/coverage.ts";
import { loadMaskedStates } from "./no-inspection-check.ts";

const ROOT = join(dirname(fileURLToPath(import.meta.url)), "..", "..");
type J = Record<string, any>; // eslint-disable-line @typescript-eslint/no-explicit-any

export interface HeldBack { fips: string; abbr: string; name: string; label: string }

/** Every jurisdiction (50 states and DC) from the State Data Availability Ledger, with FIPS codes from the config or the Gazetteer list below. */
export const ALL_FIPS: Record<string, string> = {
  AL: "01", AK: "02", AZ: "04", AR: "05", CA: "06", CO: "08", CT: "09", DE: "10", DC: "11", FL: "12", GA: "13", HI: "15", ID: "16", IL: "17", IN: "18",
  IA: "19", KS: "20", KY: "21", LA: "22", ME: "23", MD: "24", MA: "25", MI: "26", MN: "27", MS: "28", MO: "29", MT: "30", NE: "31", NV: "32", NH: "33",
  NJ: "34", NM: "35", NY: "36", NC: "37", ND: "38", OH: "39", OK: "40", OR: "41", PA: "42", RI: "44", SC: "45", SD: "46", TN: "47", TX: "48", UT: "49",
  VT: "50", VA: "51", WA: "53", WV: "54", WI: "55", WY: "56",
};

/** "eligible-lot counts at high confidence in 4 of the 67 counties the model fits": high confidence is a county parcel count (build-bundles.ts dataGrade). */
const PARCEL_RE = /eligible-lot counts at high confidence in (\d+) of the (\d+) counties the model fits/;

/**
 * D-535: the facts the data grade reads from a state's folder (app/lib/coverage.ts dataGradeOf). Counties fitted come
 * from the state data panel (data_mode.counties) or, for Pennsylvania (whose panels are its workspace), from the
 * workspace file's county paths over the permit history's counties; parcel counties from the answer bundle's data line.
 */
export function gradeFacts(dir: string, answers: J): { counties: { fitted: number; of: number } | null; parcelCounties: number | null; lawLedger: boolean; history: boolean; towns: number } {
  const read = (f: string): J | null => (existsSync(join(dir, f)) ? JSON.parse(readFileSync(join(dir, f), "utf8")) as J : null);
  const panel = read("state_panel.json");
  let counties: { fitted: number; of: number } | null = null;
  if (panel?.data_mode?.counties) counties = { fitted: Number(panel.data_mode.counties.fitted), of: Number(panel.data_mode.counties.in_state) };
  else {
    const ws = read("workspace.json"), hist = read("history.json");
    if (ws && hist) counties = { fitted: Object.values(ws.counties as Record<string, J>).filter((c) => c.current?.five_year).length, of: Object.keys(hist.counties).length };
  }
  let parcelCounties: number | null = null;
  for (const c of (answers.choices ?? []) as J[]) {
    const m = PARCEL_RE.exec(String(c.confidence_inputs?.data?.reason ?? ""));
    if (m) { parcelCounties = Number(m[1]); break; }
  }
  const towns = ["pencils", "places"].reduce((n, d) => {
    const m = join(dir, d, "municipality");
    return Math.max(n, existsSync(m) ? readdirSync(m).filter((f) => f.endsWith(".json")).length : 0);
  }, 0);
  return { counties, parcelCounties, lawLedger: existsSync(join(dir, "baseline_laws.json")), history: existsSync(join(dir, "history.json")), towns };
}

export function buildIndex(root = ROOT): CoverageIndex {
  const cfg = JSON.parse(readFileSync(join(root, "app", "bundles.config.json"), "utf8")) as J;
  const out = join(root, cfg.out_dir as string);
  const held = (cfg.held_back ?? []) as HeldBack[];
  const masked = loadMaskedStates(join(root, "validation", "no_inspection.json"));
  for (const h of [...held, ...masked]) {
    if (existsSync(join(out, h.abbr.toLowerCase()))) throw new Error(`${h.name} is held back (bundles.config.json held_back or validation/no_inspection.json): its bundle folder must not exist`);
  }
  const index: CoverageIndex = { states: [], not_covered: [] };
  const listed = new Set<string>();
  for (const s of cfg.states as J[]) {
    if (held.some((h) => h.abbr === s.abbr) || masked.some((m) => m.abbr === s.abbr)) throw new Error(`${s.name} is held back and cannot be in the states list`);
    const folder = String(s.abbr).toLowerCase();
    const dir = join(out, folder);
    const read = (f: string): J | null => (existsSync(join(dir, f)) ? JSON.parse(readFileSync(join(dir, f), "utf8")) as J : null);
    const answers = read("answers.json");
    if (!answers) continue;
    const draws = read("districts/draws.json");
    const chambers = draws ? (["house", "senate"] as const).filter((c) => Object.keys(draws.districts?.[c] ?? {}).length > 0) : null;
    const manifest = read("districts/manifest.json");
    const coverage = coverageOf({ abbr: s.abbr, answers: answers as never, districtChambers: chambers ? [...chambers] : null,
      shapes: existsSync(join(dir, "districts", "shapes.json")), fiscal: existsSync(join(dir, "fiscal.json")), statePanel: existsSync(join(dir, "state_panel.json")), shareCheck: (manifest?.share_check ?? null) as never,
      allocationExperiment: typeof manifest?.allocation_experiment === "string" ? manifest.allocation_experiment : undefined });
    const grade = dataGradeOf({ abbr: s.abbr, coverage, ...gradeFacts(dir, answers) });
    index.states.push({ abbr: s.abbr, name: s.name, fips: s.fips, folder, districts: !!draws, coverage, grade });
    listed.add(s.abbr);
  }
  const ledger = JSON.parse(readFileSync(join(root, "data-catalog/coverage-matrix.json"), "utf8")) as { state: string; name: string }[];
  const rest: IndexHeld[] = [];
  for (const r of [...ledger].sort((a, b) => a.name.localeCompare(b.name))) {
    if (listed.has(r.state)) continue;
    const h = held.find((x) => x.abbr === r.state);
    rest.push({ abbr: r.state, name: r.name, level: "not yet", label: "Not yet",
      reason: h ? h.label : "No bill or reform results for this state are on this site yet; the national map shows its current-law path." });
  }
  index.not_covered = rest;
  return index;
}

function main(): void {
  const cfg = JSON.parse(readFileSync(join(ROOT, "app", "bundles.config.json"), "utf8")) as J;
  const index = buildIndex();
  writeFileSync(join(ROOT, cfg.out_dir, "index.json"), JSON.stringify(index) + "\n");
  const by = (l: string) => index.states.filter((s) => s.coverage?.level === l).map((s) => s.abbr);
  console.log(`index.json: ${index.states.length} states (complete ${by("complete").join(",") || "none"}; partial ${by("partial").join(",") || "none"}); not covered ${index.not_covered!.map((x) => x.abbr).join(",")}`);
}

if (process.argv[1] && fileURLToPath(import.meta.url) === process.argv[1]) main();
