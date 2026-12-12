/**
 * Accuracy (docs/GLASSBOX-DASHBOARD-SPEC.md Section 8.7; Phase F): how well tested this kind of result is, from the
 * approved calibration card (app/public/bundles/accuracy.json, copied by app/scripts/build-accuracy.ts).
 *
 * What: picks the rows that test the selected policy's kind of reform (the display rules' mechanism list: ADU, missing
 *       middle, parking, transit, fees) and always the two blind tests, both of which failed, so the screen never shows
 *       only the cases that went well. Every value is read as stored. Plain words replace the card's internal labels.
 *       D-362: every row also carries its role (tuned on the case, or scored once), the years it scored and its stored
 *       simple benchmark, and the post-freeze tests (E-188, E-189, E-191) come back as `tests`.
 * Inputs/outputs: plain JSON values; no I/O.
 */
import { RANGE_INSIDE, RANGE_OUTSIDE } from "./knownFacts.ts";

export interface Trio { p10: number; p50: number; p90: number }
export interface AccuracyItem { kind: "retrocast" | "blind" | "episode" | "note" | "record"; id: string; ptr: string; value: Record<string, unknown> }
export interface AccuracyFile { about: string; decision: string; source: { path: string; sha256: string; approved: string }; items: AccuracyItem[] }

export type Mechanism = "adu" | "missing_middle" | "parking" | "tod" | "fees";
/** Scenario to kind of reform (the display rules' scenario_mechanism). */
export const MECHANISM: Record<string, Mechanism> = {
  adu_benchmark: "adu", adu_all_types: "adu", missing_middle_benchmark: "missing_middle", parking_benchmark: "parking",
  tod_benchmark: "tod", fee_benchmark: "fees", fee_companion_documented_fees: "fees",
};
const RETRO: Record<Mechanism, string[]> = {
  adu: ["ca_adu_2017", "nh_adu_2017"], missing_middle: ["mpls_2040_2019", "portland_rip_2020", "austin_home_2023"], parking: [], tod: [], fees: [],
};
const EPISODE_FAMILY: Record<Mechanism, string | null> = { adu: "ADU", missing_middle: null, parking: "parking", tod: null, fees: "fees" };
export const MECHANISM_LABEL: Record<Mechanism, string> = {
  adu: "accessory dwelling units", missing_middle: "missing middle (2 to 6 homes on a lot)", parking: "parking minimums", tod: "transit-oriented density", fees: "fee cuts",
};

export interface AccuracyRow {
  id: string; kind: "past reform, tuning" | "blind test" | "held-out reform"; what: string; forecast: Trio | null; actual: number | null;
  inside: boolean | null; verdict: string; plain: string; ptr: string;
  /** D-362, from the card's accuracy record: tuning or confirmatory, the years scored, the stored simple benchmark. */
  role?: Role; window?: string; benchmark?: string | null;
}
/** D-362: a check's role. Tuning cases are in-sample; the other roles are scored once on outcomes not used to set the model. */
export type Role = "tuning" | "held_out" | "blind" | "confirmation" | "development" | "scored_once";
export const ROLE_LABEL: Record<Role, string> = {
  tuning: "tuned on this case (in-sample)", held_out: "held out, scored once", blind: "blind test, scored once",
  confirmation: "post-freeze test, scored once", development: "development only, decides nothing",
  scored_once: "a case seen while the model was set, then scored once as registered in advance (not a blind test)",
};
/**
 * D-429: the role shown for a record row. A tuning case that was then scored once as pre-registered (Spokane, D-427)
 * keeps role "tuning" in the record (validation/calibration_card.json); the screen shows it as scored once, never as a
 * blind test and never as a plain in-sample check.
 */
export function shownRole(v: Record<string, unknown>): Role {
  const role = v.role as Role;
  return role === "tuning" && /\bscored once\b/i.test(String(v.kind ?? "")) ? "scored_once" : role;
}
/** D-362: a check from the card's accuracy record (every check, the post-freeze tests E-188, E-189 and E-191 included). */
export interface RecordRow { id: string; role: Role; confirmatory: boolean; kind: string; window: string; inside: boolean | null; verdict: string; benchmark: string | null; ptr: string }

/** The scored years in words ("2018 to 2019"), or the stored window text. */
export function windowText(v: Record<string, unknown>): string {
  if (typeof v.scored_first === "number" && typeof v.scored_last === "number") return v.scored_first === v.scored_last ? String(v.scored_first) : `${v.scored_first} to ${v.scored_last}`;
  return typeof v.scored_window === "string" ? v.scored_window : "";
}
function benchmarkText(v: Record<string, unknown>): string | null {
  const b = v.naive_benchmark as { what?: unknown; reading?: unknown } | undefined;
  if (!b) return null;
  return typeof b.reading === "string" ? `${String(b.what)}: ${b.reading}` : String(b.what ?? "") || null;
}
/** Every check in the card's accuracy record, tuning rows first and marked, so they are never read as tests. */
export function accuracyRecord(f: AccuracyFile): RecordRow[] {
  return f.items.filter((i) => i.kind === "record").map((it): RecordRow => {
    const v = it.value, role = shownRole(v);
    return { id: it.id, role, confirmatory: role !== "tuning" && role !== "development" && role !== "scored_once", kind: String(v.kind ?? ""), window: windowText(v),
      inside: typeof v.inside_80pct === "boolean" ? v.inside_80pct : null, verdict: String(v.verdict ?? (v.inside_80pct === true ? RANGE_INSIDE : v.inside_80pct === false ? RANGE_OUTSIDE : "")),
      benchmark: benchmarkText(v), ptr: it.ptr };
  });
}
const trio = (x: unknown): Trio | null => x && typeof x === "object" && "p50" in (x as object) ? x as Trio : null;
const num = (x: unknown) => typeof x === "number" ? x : null;

/** Which way the median missed, in words, from the stored forecast and actual. */
export function direction(f: Trio | null, actual: number | null): string {
  if (!f || actual === null) return "";
  return f.p50 > actual ? "The median ran high." : f.p50 < actual ? "The median ran low." : "The median matched.";
}

export function accuracyFor(f: AccuracyFile, mech: Mechanism | null): { rows: AccuracyRow[]; blind: AccuracyRow[]; notes: Record<string, Record<string, unknown>>; none: string | null; record: RecordRow[]; tests: RecordRow[] } {
  const notes = Object.fromEntries(f.items.filter((i) => i.kind === "note").map((i) => [i.id, i.value]));
  const rows: AccuracyRow[] = [];
  if (mech) {
    for (const id of RETRO[mech]) {
      const it = f.items.find((i) => i.kind === "retrocast" && i.id === id);
      if (!it) continue;
      const v = it.value;
      rows.push({ id, kind: "past reform, tuning", what: String(v.reform ?? id), forecast: trio(v.forecast_80pct), actual: num(v.actual), inside: typeof v.inside_80pct === "boolean" ? v.inside_80pct : null,
        verdict: v.inside_80pct ? RANGE_INSIDE : RANGE_OUTSIDE, plain: direction(trio(v.forecast_80pct), num(v.actual)), ptr: it.ptr });
    }
    const fam = EPISODE_FAMILY[mech];
    for (const it of f.items.filter((i) => i.kind === "episode" && fam && i.value.family === fam)) {
      const v = it.value;
      rows.push({ id: it.id, kind: "held-out reform", what: it.id, forecast: trio(v.forecast_80pct), actual: num(v.actual), inside: typeof v.inside_80pct === "boolean" ? v.inside_80pct : null,
        verdict: v.inside_80pct ? RANGE_INSIDE : RANGE_OUTSIDE, plain: `Scored once against the frozen model (${String(v.settings ?? "")}).`, ptr: it.ptr });
    }
  }
  const blind = f.items.filter((i) => i.kind === "blind").map((it): AccuracyRow => {
    const v = it.value;
    return { id: it.id, kind: "blind test", what: String(v.reform ?? it.id).split(":")[0]!, forecast: trio(v.forecast_80pct), actual: num(v.actual), inside: typeof v.inside_80pct === "boolean" ? v.inside_80pct : null,
      verdict: String(v.verdict ?? "").startsWith("FAIL") ? "failed" : String(v.verdict ?? ""), plain: String(v.summary ?? ""), ptr: it.ptr };
  });
  const none = mech && rows.length === 0 ? `No past ${MECHANISM_LABEL[mech]} reform has been scored for this kind of result.` : null;
  // D-362: each row carries its role, scored window and stored benchmark from the accuracy record (by case id)
  const record = accuracyRecord(f);
  for (const r of [...rows, ...blind]) {
    const x = record.find((y) => y.id === r.id);
    if (x) Object.assign(r, { role: x.role, window: x.window, benchmark: x.benchmark });
  }
  const tests = record.filter((x) => x.id.startsWith("E-") || x.role === "scored_once");
  return { rows, blind, notes, none, record, tests };
}

/** Plain name for a case id (shown on screen; the id stays in the sources view). */
export function caseName(id: string): string {
  const m: Record<string, string> = {
    ca_adu_2017: "California ADU laws, 2017", nh_adu_2017: "New Hampshire ADU law, 2017", mpls_2040_2019: "Minneapolis 2040 plan, 2019",
    portland_rip_2020: "Portland Residential Infill, 2020", houston_lot_size_2013: "Houston lot size, 2013", austin_home_2023: "Austin HOME, 2023",
    raleigh_missing_middle_2021: "Raleigh missing middle, 2021", grand_rapids_housing_now_2018: "Grand Rapids Housing NOW!, 2018",
    dc_zr16_adu_2016: "Washington, DC ADUs, 2016", vt_act179_2020: "Vermont Act 179, 2020", ut_hb82_2021: "Utah HB 82, 2021",
    tucson_casitas_2022: "Tucson casitas, 2022", saint_paul_parking_2021: "Saint Paul parking, 2021", fl_impact_fee_caps_2021: "Florida impact fee caps, 2021",
    // coordinator ruling after D-396: no experiment codes on screen; plain names (the codes stay in the sources view)
    "E-188": "the county baseline range check", "E-189": "the 2026 county permit check", "E-191": "the missing-middle uptake refit",
    "E-192": "the lot room check", "E-193": "the builder test",
  };
  return m[id] ?? id.replace(/_/g, " ");
}
