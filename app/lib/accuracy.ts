/**
 * Accuracy (docs/GLASSBOX-DASHBOARD-SPEC.md Section 8.7; Phase F): how well tested this kind of result is, from the
 * approved calibration card (app/public/bundles/accuracy.json, copied by app/scripts/build-accuracy.ts).
 *
 * What: picks the rows that test the selected policy's kind of reform (the display rules' mechanism list: ADU, missing
 *       middle, parking, transit, fees) and always the two blind tests, both of which failed, so the screen never shows
 *       only the cases that went well. Every value is read as stored. Plain words replace the card's internal labels.
 * Inputs/outputs: plain JSON values; no I/O.
 */
export interface Trio { p10: number; p50: number; p90: number }
export interface AccuracyItem { kind: "retrocast" | "blind" | "episode" | "note"; id: string; ptr: string; value: Record<string, unknown> }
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
}
const trio = (x: unknown): Trio | null => x && typeof x === "object" && "p50" in (x as object) ? x as Trio : null;
const num = (x: unknown) => typeof x === "number" ? x : null;

/** Which way the median missed, in words, from the stored forecast and actual. */
export function direction(f: Trio | null, actual: number | null): string {
  if (!f || actual === null) return "";
  return f.p50 > actual ? "The median ran high." : f.p50 < actual ? "The median ran low." : "The median matched.";
}

export function accuracyFor(f: AccuracyFile, mech: Mechanism | null): { rows: AccuracyRow[]; blind: AccuracyRow[]; notes: Record<string, Record<string, unknown>>; none: string | null } {
  const notes = Object.fromEntries(f.items.filter((i) => i.kind === "note").map((i) => [i.id, i.value]));
  const rows: AccuracyRow[] = [];
  if (mech) {
    for (const id of RETRO[mech]) {
      const it = f.items.find((i) => i.kind === "retrocast" && i.id === id);
      if (!it) continue;
      const v = it.value;
      rows.push({ id, kind: "past reform, tuning", what: String(v.reform ?? id), forecast: trio(v.forecast_80pct), actual: num(v.actual), inside: typeof v.inside_80pct === "boolean" ? v.inside_80pct : null,
        verdict: v.inside_80pct ? "inside the 80% range" : "outside the 80% range", plain: direction(trio(v.forecast_80pct), num(v.actual)), ptr: it.ptr });
    }
    const fam = EPISODE_FAMILY[mech];
    for (const it of f.items.filter((i) => i.kind === "episode" && fam && i.value.family === fam)) {
      const v = it.value;
      rows.push({ id: it.id, kind: "held-out reform", what: it.id, forecast: trio(v.forecast_80pct), actual: num(v.actual), inside: typeof v.inside_80pct === "boolean" ? v.inside_80pct : null,
        verdict: v.inside_80pct ? "inside the 80% range" : "outside the 80% range", plain: `Scored once against the frozen model (${String(v.settings ?? "")}).`, ptr: it.ptr });
    }
  }
  const blind = f.items.filter((i) => i.kind === "blind").map((it): AccuracyRow => {
    const v = it.value;
    return { id: it.id, kind: "blind test", what: String(v.reform ?? it.id).split(":")[0]!, forecast: trio(v.forecast_80pct), actual: num(v.actual), inside: typeof v.inside_80pct === "boolean" ? v.inside_80pct : null,
      verdict: String(v.verdict ?? "").startsWith("FAIL") ? "failed" : String(v.verdict ?? ""), plain: String(v.summary ?? ""), ptr: it.ptr };
  });
  const none = mech && rows.length === 0 ? `No past ${MECHANISM_LABEL[mech]} reform has been scored for this kind of result.` : null;
  return { rows, blind, notes, none };
}

/** Plain name for a case id (shown on screen; the id stays in the sources view). */
export function caseName(id: string): string {
  const m: Record<string, string> = {
    ca_adu_2017: "California ADU laws, 2017", nh_adu_2017: "New Hampshire ADU law, 2017", mpls_2040_2019: "Minneapolis 2040 plan, 2019",
    portland_rip_2020: "Portland Residential Infill, 2020", houston_lot_size_2013: "Houston lot size, 2013", austin_home_2023: "Austin HOME, 2023",
    raleigh_missing_middle_2021: "Raleigh missing middle, 2021", grand_rapids_housing_now_2018: "Grand Rapids Housing NOW!, 2018",
    dc_zr16_adu_2016: "Washington, DC ADUs, 2016", vt_act179_2020: "Vermont Act 179, 2020", ut_hb82_2021: "Utah HB 82, 2021",
    tucson_casitas_2022: "Tucson casitas, 2022", saint_paul_parking_2021: "Saint Paul parking, 2021", fl_impact_fee_caps_2021: "Florida impact fee caps, 2021",
  };
  return m[id] ?? id.replace(/_/g, " ");
}
