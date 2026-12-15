/**
 * How the state ranges hold in calm and bust years (D-535; the econometrician's item 5), from results already on record:
 * no new scoring. Every share and count is a display figure (app/public/bundles/display_figures.json,
 * app/scripts/build-display-figures.ts) copied from a committed record with its JSON Pointer: the calm and all-start-year
 * rows from validation/humming.json (criterion 0, rows 0, 12, 21 and 22), the bust rows from
 * validation/accuracy/e188_result.json (humming_criteria, freeze 3). The start years named in each row are tested
 * against those same records (tests/app/depth.test.ts).
 *
 * What: rangeHold() returns one row per window kind, each with the state and county share of real five-year counts that
 *       fell inside the published range, the count of windows, and a plain reading against the target (about four in
 *       five; the project's band is 70% to 90%). Where a share falls outside the band, or the evidence rests on one or
 *       two separate periods, the reading says so in plain words.
 * Inputs/outputs: plain JSON values; no I/O.
 */
import type { DisplayFiguresFile } from "./displayFigures.ts";

export interface HoldCell { text: string; value: number; n: string; cite: string; reading: string; weak: boolean }
export interface HoldRow { id: string; label: string; years: string; state: HoldCell; county: HoldCell; note: string | null }

/** The band the project holds its ranges to: four outcomes in five, give or take one in ten. */
export const HOLD_LOW = 0.7;
export const HOLD_HIGH = 0.9;

/** Start years behind each row, as the records give them (checked against the records by the tests). */
export const CALM_ORIGINS = ["2016", "2018", "2019"];
export const BUST_ORIGINS_Y1_5 = ["1999", "2000", "2001", "2002", "2003", "2004"];
export const BUST_ORIGINS_Y2_6 = ["2000", "2001", "2002", "2003", "2004"];

export function holdReading(v: number): string {
  if (v < HOLD_LOW) return v < 0.6 ? "held about half the time or less: too narrow here" : "held less often than four in five: too narrow here";
  if (v > HOLD_HIGH) return "held more often than four in five: wider than needed here";
  return "close to four in five";
}

const SPEC: { id: string; label: string; years: string; state: [string, string]; county: [string, string]; note: string | null; weakState?: boolean; weakCounty?: boolean }[] = [
  { id: "calm", label: "Calm years", years: "Start years 2016, 2018 and 2019, five growth years each; every range used only what was known at its start.",
    state: ["state_all_5y", "n_state_all_5y"], county: ["county_all_5y", "n_county_all_5y"],
    note: "Every start year with a range that used only what was known at the time falls in a growth period, so no bust year can be checked this cleanly." },
  { id: "all", label: "All start years, 2010 to 2019", years: "Ranges for the earlier start years were set partly from later outcomes, so this row is a looser check.",
    state: ["state_all_origins_5y", "n_state_all_origins_5y"], county: ["county_all_origins_5y", "n_county_all_origins_5y"], note: null },
  { id: "bust1", label: "Into a bust, years one to five", years: "Start years 1999 to 2004: five-year windows ending 2004 to 2009, most running into the 2007 to 2009 bust.",
    state: ["bust_state_y1_5", "n_bust_state_y1_5"], county: ["bust_county_y1_5", "n_bust_county_y1_5"],
    note: "Rests on two separate periods only, so it is a rough reading.", weakState: true, weakCounty: true },
  { id: "bust2", label: "Into a bust, years two to six", years: "Start years 2000 to 2004, counting years two to six, so more of each window falls in the bust.",
    state: ["bust_state_y2_6", "n_bust_state_y2_6"], county: ["bust_county_y2_6", "n_bust_county_y2_6"],
    note: "Rests on one period only, so it is a rough reading.", weakState: true, weakCounty: true },
];

export function rangeHold(f: DisplayFiguresFile | null): HoldRow[] | null {
  if (!f) return null;
  const ids = SPEC.flatMap((s) => [...s.state, ...s.county]);
  if (!ids.every((id) => f.figures[id])) return null;
  const cite = (id: string) => { const x = f.figures[id]!; return `${f.sources[x.src]?.path ?? x.src}#${x.ptr}`; };
  const cell = (pair: [string, string], weak: boolean): HoldCell => {
    const x = f.figures[pair[0]]!;
    const v = x.value ?? Number.NaN;
    return { text: x.text, value: v, n: f.figures[pair[1]]!.text, cite: cite(pair[0]), reading: holdReading(v), weak };
  };
  return SPEC.map((s) => ({ id: s.id, label: s.label, years: s.years, note: s.note, state: cell(s.state, !!s.weakState), county: cell(s.county, !!s.weakCounty) }));
}

/** The plain summary under the table: where the state ranges are weaker, in words. */
export function holdSummary(rows: HoldRow[]): string {
  const calm = rows.find((r) => r.id === "calm")!, b1 = rows.find((r) => r.id === "bust1")!, b2 = rows.find((r) => r.id === "bust2")!;
  return `State ranges held ${calm.state.text} of real counts in calm years, more than the four in five they aim for, so in calm years they are wider than needed. ` +
    `In windows that ran into the 2007 to 2009 bust they held only ${b1.state.text} over years one to five and ${b2.state.text} over years two to six, so when a downturn comes the real count falls outside a state range far more often than one time in five: read a state range as too narrow then. ` +
    `County ranges held closer to four in five in both (${calm.county.text} calm, ${b1.county.text} and ${b2.county.text} into the bust). ` +
    "These are results already on record; nothing was rescored for this table.";
}
