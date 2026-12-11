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
import { existsSync, readFileSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { coverageOf, type CoverageIndex, type IndexHeld } from "../lib/coverage.ts";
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
    const coverage = coverageOf({ abbr: s.abbr, answers: answers as never, districtChambers: chambers ? [...chambers] : null,
      shapes: existsSync(join(dir, "districts", "shapes.json")), fiscal: existsSync(join(dir, "fiscal.json")), statePanel: existsSync(join(dir, "state_panel.json")), shareCheck: (read("districts/manifest.json")?.share_check ?? null) as never });
    index.states.push({ abbr: s.abbr, name: s.name, fips: s.fips, folder, districts: !!draws, coverage });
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
