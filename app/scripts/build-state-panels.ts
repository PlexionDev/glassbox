/**
 * Builds the per-state baseline panel and data panel (win plan N1 shown, N4; W4, W8; D-353):
 * app/public/bundles/<abbr>/state_panel.json for every state in STATES below.
 *
 * What: copies, never computes, from the state's published app runs (outputs/app-runs/<abbr>-<run>/run_<fips>.json,
 *       the same files its answer bundle was built from):
 *         - baseline panel: the current-law path over five years and by year for the state, every county and every
 *           House and Senate district (P10, P50, P90 as stored), and "what is already in the baseline": each state
 *           housing law in the statute register (validation/statute_register.json) with its effect where a stored run
 *           carries one; a law the trend cannot carry yet (enacted after the last permit year) is its own line,
 *           never added to the path;
 *         - data panel: for each model input, what is available in the state, what the run used, what is missing and
 *           how each gap was filled (measured, borrowed from other places, assumed, or not filled), with county counts
 *           read from the run's own per-county basis fields (a count is the number of rows whose field has the stated
 *           value; the Rules Gate's number check recounts it), plus the state's own open data from the State Data
 *           Availability Ledger (data-catalog/coverage-matrix.json, data-catalog/catalog.json).
 *       Every figure is { run, ptr, q } (run key, JSON Pointer, [P10, P50, P90]) or a count with its pointer and rule.
 * Guards (the build stops on any failure): each run's SHA-256 and run ID must equal the record in the state's committed
 *       answer bundle (app/public/bundles/<abbr>/answers.json, runs.<key>), so the panel reads the very runs behind the
 *       published answers; a law run must share the current run's baseline (same draws); masked states are refused.
 * Data mode rule (stated on screen, decided before the runs were read): "full data" when at least half of the state's
 *       counties have eligible lots measured from open parcel counts; otherwise "thin data" (N4).
 * Run:  node app/scripts/build-state-panels.ts [--only KS,OK]   (after build-bundles.ts --run and the law runs below)
 *       Kansas law lines (D-439): read from the current run's baseline_laws block (the separate D-375 law run is no longer made)
 */
import { spawnSync } from "node:child_process";
import { createHash } from "node:crypto";
import { existsSync, readFileSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { loadMaskedStates } from "./no-inspection-check.ts";
import { CHAMBER_NOTES } from "../lib/coverage.ts";

const ROOT = join(dirname(fileURLToPath(import.meta.url)), "..", "..");
type J = Record<string, any>; // eslint-disable-line @typescript-eslint/no-explicit-any
export type Q = [number, number, number];
export interface Cite { run: string; ptr: string; q: Q }
export interface Count { n: number; of: number; ptr: string; field: string; values: string[] }

/** A stored law run: the flags it adds to the state's current run, and which blocks of it are the law's effect. */
interface LawRun { key: string; flags: string[]; lines: { register_id: string; clause: string; block: string; ptr?: string; in_trend?: string; law?: string; also_register_id?: string; effect_label?: string }[] }
interface StateDef { abbr: string; fips: string; name: string; lawRuns: LawRun[]; bundleLaws?: { register_id: string; clause: string; choice: string }[] }

/** States with their own law runs or notes; every other state in app/bundles.config.json (except Pennsylvania, whose
 *  data panels are its workspace) gets a plain entry (D-460 (states lane)). */
export const SPECIAL_STATES: StateDef[] = [
  { abbr: "IN", fips: "18", name: "Indiana", lawRuns: [] },
  // D-375 (review): Kansas's clock laws as one line (HB 2088's 60-day deemed approval of every single-family building permit,
  // SB 418's 30-day by-right deemed approval and New Sec. 2's opt-in review, each home credited the larger uplift), then
  // HB 2088 alone (prior law) and what SB 418's clocks add over it. The parts are not added to each other or to the path.
  // D-439 (model version 6): Kansas's SB 418 and HB 2088 are inside the current-law path (bills/ledger/ks.json), read from
  // the current run's baseline_laws block; the separate law run (D-353, D-375) is no longer made (its flags are refused).
  { abbr: "KS", fips: "20", name: "Kansas", lawRuns: [] },
  { abbr: "OK", fips: "40", name: "Oklahoma", lawRuns: [] },
  // D-439: New Hampshire's single-stair law is inside the current-law path (bills/ledger/nh.json), so it is no longer a bundle line.
  { abbr: "NH", fips: "33", name: "New Hampshire", lawRuns: [] },
];
/** Every state the panel builder covers: the configured states but Pennsylvania, held-back and masked states refused later. */
export function panelStates(root = ROOT): StateDef[] {
  const cfg = JSON.parse(readFileSync(join(root, "app", "bundles.config.json"), "utf8")) as { states: { abbr: string; fips: string; name: string }[] };
  return cfg.states.filter((s) => s.abbr !== "PA").map((s) => SPECIAL_STATES.find((x) => x.abbr === s.abbr) ?? { abbr: s.abbr, fips: s.fips, name: s.name, lawRuns: [] });
}
export const STATES: StateDef[] = panelStates();
/** The state ADU law a run's ADU comparison point stands for (only New Hampshire's runs carry one today). */
export const ADU_LAW_CITATIONS: Record<string, string> = { NH: "RSA 674:71 to 73 (2016 law as amended by HB 577, 2025)" };
export const FULL_DATA_SHARE = 0.5;
/** The parking assumption every state's run reads (assumptions/scenarios.yaml): a Pennsylvania judgment range. */
export const PARKING_ASSUMPTION = "parking_spaces_required_per_unit";
/**
 * Each law line's reach, as the statute register records it (validation/statute_register.json claims); only what the
 * register states, plus what Glassbox has not assessed. tests/app/statePanels.test.ts checks each phrase against the register.
 */
export const REACH_NOTES: Record<string, string> = {
  "KS-SB418-2026": "Reach, as the statute register records it: the lot-size section binds all political subdivisions and makes conflicting local rules null and void as applied; the third-party review section applies only where a political subdivision opts in by ordinance or resolution. Glassbox has not assessed home rule or charter ordinances in Kansas: its reach check covers Pennsylvania and New Hampshire only.",
};
/** The zoning-share note every data panel carries: what the single-family-only share is in this state's run. */
export function zoningNote(z: { own: number; sibling: number; assumed: number; of: number }, name: string): string {
  if (z.assumed && z.assumed === z.of) return `Zoning is assumed, not measured, in every county of ${name}: with no sibling zoning data, the single-family-only share is set to one (every single-family lot treated as restricted) with no range. That is the upper end of what a missing-middle reform can change, so the missing-middle figure leans high, and its range carries no zoning error at all.`;
  if (z.assumed) return `Zoning is assumed, not measured, in some counties of ${name}: there the single-family-only share is set to one with no range (the upper end of what a missing-middle reform can change); elsewhere it is measured or borrowed (see the zoning row).`;
  if (z.sibling) return `Zoning is borrowed, not measured, in ${z.sibling === z.of ? "every county of" : "most of"} ${name}: the single-family-only share comes from same-state sibling places, with the errors seen when zoning is borrowed as its range. No county's share is set to one.`;
  return `Zoning is measured from each county's own open layer in ${name}; no county's share is set to one.`;
}
export const RULE = "Lot data mode: full when at least half of the state's counties have eligible lots measured from open parcel counts, thin when fewer. Zoning is a separate input: where it is assumed, the label says so.";

const sha = (s: string) => createHash("sha256").update(s).digest("hex");
export function at(doc: J, ptr: string): J {
  let x: J = doc;
  for (const t of ptr.split("/").slice(1)) { x = x?.[t.replace(/~1/g, "/").replace(/~0/g, "~")]; if (x === undefined) throw new Error(`pointer ${ptr} not found`); }
  return x;
}
export function cite(doc: J, run: string, ptr: string): Cite {
  const v = at(doc, ptr);
  const q: Q = [v.p10, v.p50, v.p90];
  if (!q.every((x) => Number.isInteger(x)) || !(q[0] <= q[1] && q[1] <= q[2])) throw new Error(`${run} ${ptr}: not an ordered integer P10/P50/P90`);
  return { run, ptr, q };
}
/** The number of rows of the array at ptr whose field is one of values. */
export function count(doc: J, ptr: string, field: string, values: string[]): Count {
  const rows = at(doc, ptr) as unknown as J[];
  return { n: rows.filter((r) => values.includes(String(r[field]))).length, of: rows.length, ptr, field, values };
}
/** On-screen text: no en or em dashes. */
export function plain(s: string): string {
  return s.replace(/(\d)\s*[\u2013\u2014]\s*(\d)/g, "$1 to $2").replace(/\s*[\u2013\u2014]\s*/g, ", ");
}

/** The state's full county list: the committed 2024 Census Gazetteer county file (every county, fitted or not). */
export const GAZETTEER = "data/sample/census_gazetteer_counties/2024_Gaz_counties_national.zip";
export function gazetteerCounties(fips: string, text?: string): { geoid: string; name: string }[] {
  const t = text ?? (() => {
    const r = spawnSync("unzip", ["-p", join(ROOT, GAZETTEER)], { encoding: "utf8", maxBuffer: 64 << 20 });
    if (r.status !== 0) throw new Error(`could not read ${GAZETTEER}: ${r.stderr}`);
    return r.stdout;
  })();
  return t.split(/\r?\n/).slice(1).map((l) => l.split("\t").map((x) => x.trim())).filter((c) => c[1]?.startsWith(fips) && c[1].length === 5).map((c) => ({ geoid: c[1]!, name: c[3]! }));
}
/**
 * D-432: what a county count on screen counts. The model fits the counties with a full permit history in its fit
 * window; the state may have more. in_state: the Gazetteer's count; fitted: the run's baseline counties; the rest are named
 * with the reason they are not fitted (a year missing from their permit history, or no rows in the permit files).
 */
export interface CountyCoverage { in_state: number; fitted: number; missing_year: string[]; no_permit_rows: string[]; source: string }
export function countyCoverage(run: J, all: { geoid: string; name: string }[]): CountyCoverage {
  // D-488 (sigma lane, found by the regeneration): a statewide pseudo-county (geoid <state>000: permits the Census files
  // keep outside any county, as in Maine, Michigan, New Mexico and Oregon) is fitted but is not a county, so it is not counted
  const fitted = (run.baseline.counties as J[]).map((c) => String(c.geoid)).filter((g) => !g.endsWith("000"));
  const excluded = run.excluded_counties as J[];
  const inRun = new Set([...fitted, ...excluded.map((c) => String(c.geoid))]);
  if (all.length && !fitted.every((g) => all.some((c) => c.geoid === g))) throw new Error("a fitted county is not in the Gazetteer");
  return { in_state: all.length || inRun.size, fitted: fitted.length, missing_year: excluded.map((c) => String(c.name)),
    no_permit_rows: all.filter((c) => !inRun.has(c.geoid)).map((c) => c.name), source: GAZETTEER };
}
const names = (xs: string[]) => xs.length <= 2 ? xs.join(" and ") : `${xs.slice(0, -1).join(", ")} and ${xs.at(-1)}`;
/** Why the counties the model does not fit are left out, in plain words ("" when it fits every county). */
export function notFittedText(cc: CountyCoverage): string {
  const parts = [
    cc.missing_year.length ? `${names(cc.missing_year)} ${cc.missing_year.length === 1 ? "has" : "have"} a year missing from ${cc.missing_year.length === 1 ? "its" : "their"} permit history in the years the model is fitted to` : "",
    cc.no_permit_rows.length ? `${names(cc.no_permit_rows)} ${cc.no_permit_rows.length === 1 ? "has" : "have"} no rows in the Census county permit files the model reads` : "",
  ].filter(Boolean);
  return parts.join("; ");
}
/** "n of the 102 counties the model fits" (or "n of Kansas's 105 counties" when it fits them all), then what the rest are. */
export function ofCounties(n: number, cc: CountyCoverage, name: string): string {
  return cc.fitted === cc.in_state ? `${n} of ${name}'s ${cc.in_state} counties` : `${n} of the ${cc.fitted} counties the model fits`;
}
export function coverageSentence(cc: CountyCoverage, name: string): string {
  if (cc.fitted === cc.in_state) return `The model fits all ${cc.in_state}.`;
  const rest = cc.in_state - cc.fitted;
  return `${name} has ${cc.in_state} counties; ${rest === 1 ? "one is" : `${rest} are`} not fitted: ${notFittedText(cc)}.`;
}

export function dataPanel(run: J, def: StateDef, ledger: J, catalog: J[], register: J[], cc?: CountyCoverage): J[] {
  const nCounties = (run.baseline.counties as J[]).length;
  const cov = cc ?? countyCoverage(run, []);
  // the statewide pseudo-county is left out here as in countyCoverage (D-488 (sigma lane))
  if ((run.eligible_lots.counties as J[]).filter((c) => !String(c.geoid).endsWith("000")).length !== cov.fitted) throw new Error(`${def.abbr}: the eligible-lot table does not cover exactly the fitted counties`);
  const lots = count(run, "/eligible_lots/counties", "basis", ["parcel count"]);
  const lotsNat = count(run, "/eligible_lots/counties", "basis", ["national estimate"]);
  const room = count(run, "/eligible_lots/counties", "lot_room_basis", ["county parcel lot areas"]);
  const zRows = run.zoning_single_family_only_share.counties as J[];
  const zVals = [...new Set(zRows.map((c) => String(c.basis)))];
  const zOwn = count(run, "/zoning_single_family_only_share/counties", "basis", zVals.filter((v) => /own/.test(v)));
  const zSib = count(run, "/zoning_single_family_only_share/counties", "basis", zVals.filter((v) => /sibling/.test(v) && !/no sibling/.test(v)));
  const zNone = count(run, "/zoning_single_family_only_share/counties", "basis", zVals.filter((v) => /no sibling/.test(v)));
  const excluded = (run.excluded_counties as J[]).map((c) => String(c.name));
  const feesMissing = ((run.not_estimated_outputs ?? []) as J[]).some((x) => x.output === "fee_companion_documented_fees");
  const demand = (run.demand_absorption.counties as J[]).length;
  const tax = (run.value_gap.counties as J[]);
  const own = state(catalog, def.abbr);
  const usable = own.filter((c) => c.status === "usable");
  const pending = own.filter((c) => c.status === "pending_terms");
  const restricted = own.filter((c) => /restricted/.test(String(c.status)) || c.license_ok === "no" || c.license_ok === "restricted");
  const laws = register.filter((r) => r.jurisdiction === def.abbr);
  const usedLaws = new Set([...def.lawRuns.flatMap((l) => l.lines.map((x) => x.register_id)), ...(def.bundleLaws ?? []).map((x) => x.register_id)]);
  const aduLaw = (run.scenarios as J[]).find((s) => s.scenario === "adu_benchmark")?.current_law_alone_five_year;
  if (!JSON.stringify(run).includes(PARKING_ASSUMPTION)) throw new Error(`${def.abbr}: the run does not carry ${PARKING_ASSUMPTION} (the parking row would be wrong)`);
  const filled = (m: number, b: number, a: number) => [m && "measured", b && "borrowed", a && "assumed"].filter(Boolean).join(", ") || "not filled";
  return [
    { id: "permits", input: "Building permits by county (the outcome measure and the current-law path)",
      available: "Census Building Permits Survey, county files 2000 to 2025 (public domain), every county.",
      used: cov.fitted === cov.in_state ? `Fitted for all ${cov.in_state} of ${def.name}'s counties.` : `Fitted for ${nCounties} of ${def.name}'s ${cov.in_state} counties.`,
      counts: { fitted: { n: nCounties, of: nCounties + excluded.length, ptr: "/baseline/counties", field: "", values: [] } },
      missing: cov.fitted === cov.in_state ? "None." : `${cov.in_state - cov.fitted} ${cov.in_state - cov.fitted === 1 ? "county is" : "counties are"} not fitted: ${notFittedText(cov)}.`,
      filled: cov.fitted === cov.in_state ? "measured" : "not filled",
      how: cov.fitted === cov.in_state ? "Measured for every county." : "Left out of the path and of every scenario, so the state totals leave out their permits (stated beside the totals)." },
    { id: "eligible_lots", input: "Eligible single-family lots",
      available: usable.some((c) => c.data_type === "parcels") ? `Open statewide parcel layer: ${usable.filter((c) => c.data_type === "parcels").map((c) => c.title).join("; ")}.` : "No open parcel layer for the state (see the state's own data below).",
      used: `${ofCounties(lots.n, cov, def.name)} measured from open parcel counts; ${lotsNat.n} from the national estimate.`, counts: { measured: lots, borrowed: lotsNat },
      missing: lotsNat.n ? `Parcel counts for ${lotsNat.n} ${lotsNat.n === 1 ? "county" : "counties"}.` : "None.",
      filled: filled(lots.n, lotsNat.n, 0),
      how: lotsNat.n ? "Borrowed: Census ACS detached homes times a ratio validated on parcel counts in other states, with that class's observed errors as the range (wider than a measured count)." : "Measured from parcel counts." },
    { id: "lot_room", input: "Room on the lot (share of lots of about 5,000 sq ft or more)",
      available: room.n ? "County parcel lot areas." : "No county lot areas.",
      used: `${ofCounties(room.n, cov, def.name)} from their own lot areas.`, counts: { measured: room },
      missing: room.of - room.n ? `Lot areas for ${room.of - room.n} counties.` : "None.", filled: filled(room.n, room.of - room.n, 0),
      how: room.of - room.n ? "Borrowed: a model of lot room from density and housing age, fitted on counties with parcel data in other states." : "Measured." },
    { id: "zoning", input: "Share of single-family land zoned for single-family homes only (missing middle)",
      available: ledger.zoning_tier === "T4" ? "No open zoning layer the model reads for this state." : `Zoning layers rated ${ledger.zoning_tier} in the ledger (R: restricted terms).`,
      used: zOwn.n ? `${zOwn.n} counties from their own open layer.` : zSib.n ? `${zSib.n} counties drawn from same-state sibling places.` : "None.",
      counts: { measured: zOwn, borrowed: zSib, assumed: zNone },
      missing: zOwn.n === zRows.length ? "None." : `A county zoning layer for ${zRows.length - zOwn.n} counties.`, filled: filled(zOwn.n, zSib.n, zNone.n),
      how: zNone.n ? "Assumed: with no sibling zoning data in the state, every single-family lot is treated as restricted (the model's documented fallback), which is the upper end for what the reform can change." : zSib.n ? "Borrowed from same-state sibling places, with the errors seen when zoning is borrowed (Pennsylvania and Washington tuning places) as the range; a rough figure." : "Measured." },
    { id: "fees", input: "Local development fees",
      available: feesMissing ? "No documented local fee schedules in the repository for this state's towns." : "Documented local fee schedules.",
      used: "The contest fee benchmark ($50,000 per home cut by half) needs no local data; the documented-fee companion " + (feesMissing ? "is not estimated." : "is estimated."),
      missing: feesMissing ? "Documented local fees." : "None.", filled: feesMissing ? "not filled" : "measured",
      how: feesMissing ? "No documented local fee data for this state; the fee benchmark uses the contest's $50,000 per home, and the cost of a home uses the pooled fee prior (fee rows from other states, by county density class)." : "Measured." },
    { id: "parking", input: "Local parking minimums (spaces zoning requires per home)",
      available: "No compilation of local parking minimums for this state's towns.",
      used: `One judgment range for the spaces zoning typically requires per home, set for Pennsylvania${def.abbr === "PA" ? "" : ` and used unchanged for ${def.name}`}.`,
      missing: "Local parking minimums.", filled: "assumed",
      how: `Assumed: the same Pennsylvania judgment range in every county${def.abbr === "PA" ? "" : `; nothing about ${def.name}'s own parking rules is measured`}. The parking benchmark's figure is the gap between those minimums and none, so it rests on this assumption.` },
    { id: "adu_uptake", input: "ADU uptake (how many owners build one)", available: "No state ADU permit series with clear terms.", used: "California's ADU permits (HCD) scaled by the out-of-state transfer prior.",
      missing: "A local ADU uptake series.", filled: "borrowed", how: "Borrowed from California, scaled by a judgment transfer factor (0.25 to 1.2) labelled as such." },
    { id: "middle_uptake", input: "Missing-middle uptake", available: "No local series.", used: "Portland's middle-housing reform (Multnomah County) as the sibling.",
      missing: "A local series.", filled: "borrowed", how: "Borrowed from Portland, with its observed ramp." },
    { id: "laws", input: "State housing laws (what is already in the baseline)",
      available: laws.length ? `${laws.length} in the statute register: ${laws.map((r) => `${r.bill} (${r.status})`).join("; ")}.` : "None in the statute register.",
      used: [...(aduLaw ? ["the state ADU law in force, in the ADU benchmark's comparison point"] : []), ...laws.filter((r) => usedLaws.has(r.id)).map((r) => `${r.bill}, run as its own line`)].join("; ") || "None.",
      missing: laws.filter((r) => !usedLaws.has(r.id)).map((r) => `${r.bill}: no stored run`).join("; ") || (laws.length ? "None." : "A law ledger for the state (not built)."),
      filled: laws.length || aduLaw ? "measured" : "not filled",
      how: laws.length || aduLaw ? "Each law's effect comes from its own stored run, on the same simulated futures as the path; a law with no stored run shows no effect figure." : "Not filled: the path is the state's permit trend through 2025 and carries the laws in force in those years only implicitly." },
    { id: "demand", input: "Demand (jobs, labour force, vacancy, households)", available: "BLS QCEW and LAUS, Census ACS and population estimates (public domain), every county.",
      used: cov.fitted === cov.in_state ? `All ${demand} counties.` : `The ${demand} counties the model fits.`, missing: "None.", filled: "measured", how: "Measured for every county the run fits." },
    { id: "prices", input: "Home values, rents, property tax and insurance", available: "FHFA house price index, Census ACS values, rents and taxes paid, Treasury FIO insurance (public domain).",
      used: `${tax.length} counties with a value gap; each county's property tax rate is partly pooled with the state's (weight on its own rate stored per county).`,
      missing: "None at county level.", filled: "measured", how: "Measured; within-county land prices are not modelled (a stated limit)." },
    { id: "transit", input: "Major transit stops (TOD)", available: "FTA National Transit Database, its Facility Inventory for rail stations with map coordinates (public domain), frequent bus stops from agency GTFS where the terms allow.",
      used: "The national stop files.", missing: ledger.transit_gtfs === "restricted/blocked" ? "Agency GTFS feeds whose terms are not clear." : "None noted in the ledger.", filled: "measured", how: "Measured from the national files." },
    { id: "districts", input: "Legislative districts", available: "Census TIGER/Line 2026 House and Senate districts and 2020 block populations (public domain).",
      used: CHAMBER_NOTES[def.abbr]?.chambers.length === 0 ? "None." : "Every district.", missing: CHAMBER_NOTES[def.abbr]?.note ?? "None.", filled: CHAMBER_NOTES[def.abbr]?.chambers.length === 0 ? "not filled" : "measured", how: CHAMBER_NOTES[def.abbr]?.chambers.length === 0 ? "Not filled: figures are for the whole jurisdiction." : "County figures shared out by where people live (population-weighted crosswalk)." },
    { id: "state_sources", input: "The state's own open data (State Data Availability Ledger)",
      available: `Ledger tier ${ledger.overall_tier} (parcels ${ledger.parcels_tier}, zoning ${ledger.zoning_tier}, land use ${ledger.land_use_tier}); usable: ${usable.map((c) => c.id).join(", ") || "none"}.`,
      used: usable.some((c) => c.data_type === "parcels") && lots.n ? "Parcel counts (eligible lots)." : "None: national data only.",
      missing: [pending.length ? `terms not clear, left out: ${pending.map((c) => c.id).join(", ")}` : "", restricted.length ? `restricted, refused: ${restricted.map((c) => c.id).join(", ")}` : ""].filter(Boolean).join("; ") || "None listed.",
      filled: usable.some((c) => c.data_type === "parcels") && lots.n ? "measured" : "not filled", how: "A source whose terms are not clearly open stays out; the national stack fills its place." },
  ].map((r) => ({ ...r, ...Object.fromEntries(["available", "used", "missing", "how"].map((k) => [k, plain(String((r as J)[k]))])) }));
}
function state(catalog: J[], abbr: string): J[] { return catalog.filter((c) => String(c.id).startsWith(`${abbr}-`)); }

export function baselinePanel(run: J, key: string): J {
  const counties = (run.baseline.counties as J[]).map((c, i) => ({ geoid: c.geoid, name: c.name,
    five_year: cite(run, key, `/baseline/counties/${i}/five_year_total`), by_year: (c.by_year as J[]).map((_, y) => cite(run, key, `/baseline/counties/${i}/by_year/${y}`)) }));
  const dist = (ch: "lower" | "upper") => ((run.yearly_outputs?.districts?.[ch] ?? []) as J[]).map((d, i) => ({ district: d.district,
    five_year: cite(run, key, `/yearly_outputs/districts/${ch}/${i}/current_law/five_year_from_years`),
    by_year: (d.current_law.by_year as J[]).map((_, y) => cite(run, key, `/yearly_outputs/districts/${ch}/${i}/current_law/by_year/${y}`)) }));
  return {
    years: run.forecast_years,
    state: { five_year: cite(run, key, "/baseline/five_year_total"), by_year: (run.baseline.by_year as J[]).map((_, y) => cite(run, key, `/baseline/by_year/${y}`)) },
    counties, districts: { house: dist("lower"), senate: dist("upper") },
    note: "County and district medians do not add up to the state median: each is the middle of its own range. District five-year figures are summed from the yearly draws; the state's are the run's own.",
  };
}

function lawLines(def: StateDef, runs: Record<string, { doc: J }>, answers: J, register: J[], current: J): J[] {
  const reg = (id: string) => register.find((r) => r.id === id) ?? (() => { throw new Error(`${def.abbr}: ${id} not in the statute register`); })();
  const out: J[] = [];
  const adu = (current.scenarios as J[]).findIndex((s) => s.scenario === "adu_benchmark" && s.current_law_alone_five_year);
  if (adu >= 0 && !ADU_LAW_CITATIONS[def.abbr]) throw new Error(`${def.abbr}: the run carries a current-law ADU comparison point but no citation is recorded (ADU_LAW_CITATIONS)`);
  if (adu >= 0) out.push({ law: "State ADU law in force", citation: ADU_LAW_CITATIONS[def.abbr]!, status: "in force since 2017",
    effect_label: "ADUs this law alone produces over five years (the ADU benchmark's comparison point)", effect: cite(current, "current", `/scenarios/${adu}/current_law_alone_five_year`),
    in_trend: "In force before the last permit year, so its homes are already in the permit history the path is fitted to." });
  for (const lr of def.lawRuns) for (const l of lr.lines) {
    const r = reg(l.register_id);
    const r2 = l.also_register_id ? reg(l.also_register_id) : null;
    out.push({ law: l.law ?? `${r.bill} (${r.session})`,
      citation: r2 ? `${r.bill}: ${plain(String(r.codified_at))}; ${r2.bill}: ${plain(String(r2.codified_at))}` : plain(String(r.codified_at)),
      status: r2 ? `${r.bill}: ${r.status}, effective ${plain(String(r.effective_date))}; ${r2.bill}: ${r2.status}, effective ${plain(String(r2.effective_date))}` : `${r.status}; effective ${plain(String(r.effective_date))}`,
      clause: l.clause,
      effect_label: l.effect_label ?? "Added homes over five years relative to the path (typical economy)", effect: cite(runs[lr.key]!.doc, lr.key, l.ptr ?? `/${l.block}/increment_vs_baseline/five_year_total`),
      ...(REACH_NOTES[l.register_id] && !out.some((o) => o.reach === REACH_NOTES[l.register_id]) ? { reach: REACH_NOTES[l.register_id] } : {}),
      in_trend: l.in_trend ?? "Enacted in 2026, after the last permit year (2025), so the trend path does not carry it yet; shown as its own line and never added to the path. Each clause is a separate estimate on the same futures; the two are not added." });
  }
  // D-439: the ledger laws inside the current-law path, each with its part of the path (the run's baseline_laws block).
  const ledgerPath = join(ROOT, "bills/ledger", `${def.abbr.toLowerCase()}.json`);
  const ledgerIds = new Set(existsSync(ledgerPath) ? (JSON.parse(readFileSync(ledgerPath, "utf8")).laws as J[]).flatMap((l) => [l.id, l.register_id].filter(Boolean)) : []);
  ((current.baseline_laws?.laws ?? []) as J[]).forEach((l, i) => out.push({ law: plain(String(l.law)), citation: plain(String(l.citation)), status: `enacted; in force ${plain(String(l.effective_date))}`,
    effect_label: "Its part of the current-law path over five years", effect: cite(current, "current", `/baseline_laws/laws/${i}/five_year_total`),
    ...(REACH_NOTES[String(l.id)] ? { reach: REACH_NOTES[String(l.id)] } : {}),  // D-452: the register's reach stays beside a ledger law (D-360)
    in_trend: "Inside the path: only the part of its ramp-up the 2023 to 2025 permits do not already show. Not checked against observed permits." }));
  for (const b of def.bundleLaws ?? []) {
    const r = reg(b.register_id);
    const i = (answers.choices as J[]).findIndex((c) => c.id === b.choice);
    if (i < 0) throw new Error(`${def.abbr}: no choice ${b.choice} in the answer bundle`);
    const q = answers.choices[i].conditions.typical.five_year;
    out.push({ law: `${r.bill} (${r.session})`, citation: plain(String(r.codified_at)), status: `${r.status}; effective ${plain(String(r.effective_date))}`, clause: b.clause,
      effect_label: "Added homes over five years from the cost saving (typical economy)", effect: { file: `bundles/${def.abbr.toLowerCase()}/answers.json`, ptr: `/choices/${i}/conditions/typical/five_year`, q: [q.p10, q.p50, q.p90] },
      in_trend: "Took effect in 2025, too late to show in the fitted trend; shown as its own line and never added to the path." });
  }
  for (const r of register.filter((x) => x.jurisdiction === def.abbr && !ledgerIds.has(x.id) && !out.some((o) => o.law.startsWith(`${x.bill} `)) && !(adu >= 0 && /674:7[1-3]/.test(String(x.codified_at)))))
    out.push({ law: `${r.bill} (${r.session})`, citation: plain(String(r.codified_at)), status: `${r.status}; effective ${plain(String(r.effective_date))}`, effect_label: "Effect", effect: null,
      in_trend: "No stored run for this law, so no effect figure is shown." });
  return out;
}

export function buildPanel(def: StateDef, runs: Record<string, { doc: J; path: string; sha256: string }>, answers: J, ledger: J, catalog: J[], register: J[], all?: { geoid: string; name: string }[]): J {
  const current = runs.current!.doc;
  const cc = countyCoverage(current, all ?? gazetteerCounties(def.fips));
  const lots = count(current, "/eligible_lots/counties", "basis", ["parcel count"]);
  const mode = lots.n >= FULL_DATA_SHARE * lots.of ? "full" : "thin";
  const laws = lawLines(def, runs, answers, register, current);
  const zr = current.zoning_single_family_only_share.counties as J[];
  const z = { own: zr.filter((c) => /own/.test(String(c.basis))).length, sibling: zr.filter((c) => /sibling/.test(String(c.basis)) && !/no sibling/.test(String(c.basis))).length,
    assumed: zr.filter((c) => /no sibling/.test(String(c.basis))).length, of: zr.length };
  const zoningAssumed = z.assumed > 0;
  return {
    schema_version: "0.1", decision: "D-353", state: def.name, abbr: def.abbr, fips: def.fips,
    about: "Baseline panel and data panel (app/scripts/build-state-panels.ts): every figure copied from the state's published runs with its run and JSON Pointer; counts are rows of the run's own per-county basis fields. No model was run here.",
    runs: Object.fromEntries(Object.entries(runs).map(([k, r]) => [k, { path: r.path, run_id: r.doc.run_id, sha256: r.sha256, model_code_sha256: r.doc.reproduce.model_code_sha256, command: r.doc.reproduce.command }])),
    // D-360: "full" (the lot rule) is not full data where zoning is assumed; the label says what is measured and what is not.
    data_mode: { mode, label: mode === "full" ? (zoningAssumed ? "Lots measured, zoning assumed" : "Full data") : "Thin data", rule: RULE, measured_lots: lots,
      // D-432: what the count counts, in plain words (the fitted counties, not the state's full county count)
      counted: `${ofCounties(lots.n, cc, def.name)} ${lots.n === 1 ? "has" : "have"} eligible lots measured from open parcel counts. ${coverageSentence(cc, def.name)}`,
      counties: cc,
      confidence: mode === "thin" ? "Every lot-based scenario is built on statewide averages: lots, lot room and zoning are borrowed or assumed (labelled in the data panel)."
        : zoningAssumed ? "Lot counts are measured for most counties, but zoning is assumed, not measured (the single-family-only share is set to one), parking minimums use Pennsylvania judgment values, and uptake is borrowed from other places (each labelled in the data panel). Parcel counts also include lots that cannot be built on (no slope, wetland or flood test)."
        : "Lot inputs measured for most counties; uptake is still borrowed from other places (labelled)." },
    zoning_note: plain(zoningNote(z, def.name)),
    baseline: baselinePanel(current, "current"),
    laws: laws.length ? laws : [],
    laws_note: laws.length ? (current.baseline_laws ? "The current-law path includes the state laws in its ledger that are statewide mandates, adding only the part of each law's ramp-up the 2023 to 2025 permits do not already show; other laws are their own lines. The law parts have not been checked against observed permits." : "Laws enacted before the last permit year are already in the permit history the path is fitted to; later laws are their own lines.") : `No state housing law for ${def.name} is in the statute register, so no law line is shown. The path is the state's permit trend through 2025 and carries the laws in force in those years only implicitly.`,
    data_panel: dataPanel(current, def, ledger, catalog, register, cc),
    ranges_note: `Thin-data mode widens ranges only through the model's existing mechanisms: borrowed eligible lots carry the observed errors of the national estimate (wider than a measured count), and ${zoningAssumed ? "assumed zoning (the share set to one) carries no error at all, so it adds no width; borrowed zoning, where used, carries the borrowing errors" : "borrowed zoning carries the borrowing errors"}. The current-law path's range comes from the same back-test errors in every state; data thinness does not widen it (that would be a model change, not made: the model is frozen).`,
  };
}

function main(): void {
  const args = process.argv.slice(2);
  const oi = args.indexOf("--only");
  const only = oi >= 0 ? args[oi + 1]!.toUpperCase().split(",") : null;
  const masked = new Set(loadMaskedStates(join(ROOT, "validation", "no_inspection.json")).map((m) => m.abbr));
  const ledgerRows = JSON.parse(readFileSync(join(ROOT, "data-catalog/coverage-matrix.json"), "utf8")) as J[];
  const catalog = JSON.parse(readFileSync(join(ROOT, "data-catalog/catalog.json"), "utf8")) as J[];
  const register = (JSON.parse(readFileSync(join(ROOT, "validation/statute_register.json"), "utf8")) as J).statutes as J[];
  for (const def of STATES.filter((s) => !only || only.includes(s.abbr))) {
    if (masked.has(def.abbr)) throw new Error(`${def.abbr}: no-inspection state (D-157)`);
    const folder = def.abbr.toLowerCase();
    const answers = JSON.parse(readFileSync(join(ROOT, "app/public/bundles", folder, "answers.json"), "utf8")) as J;
    const runs: Record<string, { doc: J; path: string; sha256: string }> = {};
    for (const key of ["current", ...def.lawRuns.map((l) => l.key)]) {
      const path = `outputs/app-runs/${folder}-${key}/run_${def.fips}.json`;
      if (!existsSync(join(ROOT, path))) throw new Error(`${def.abbr}: ${path} missing (build-bundles.ts --run, or the law run in this file's header)`);
      const text = readFileSync(join(ROOT, path), "utf8");
      const doc = JSON.parse(text) as J;
      const rec = answers.runs[key];
      if (rec && (rec.run_id !== doc.run_id || rec.run_json_sha256 !== sha(text))) throw new Error(`${def.abbr} ${key}: ${path} is not the run behind the committed answer bundle`);
      if (!rec && key === "current") throw new Error(`${def.abbr}: the answer bundle records no current run`);
      runs[key] = { doc, path, sha256: sha(text) };
    }
    for (const lr of def.lawRuns) {
      const cmd = String(runs[lr.key]!.doc.reproduce.command);
      if (!lr.flags.every((f) => cmd.includes(f))) throw new Error(`${def.abbr} ${lr.key}: run not made with ${lr.flags.join(" ")}`);
      if (JSON.stringify(runs[lr.key]!.doc.baseline.five_year_total) !== JSON.stringify(runs.current!.doc.baseline.five_year_total)) throw new Error(`${def.abbr} ${lr.key}: the law run does not share the current run's draws`);
    }
    const ledger = ledgerRows.find((r) => r.state === def.abbr);
    if (!ledger) throw new Error(`${def.abbr}: no ledger row`);
    const panel = buildPanel(def, runs, answers, ledger, catalog, register);
    const ctx = answers.context.baseline_five_year;
    if (panel.baseline.state.five_year.q.join() !== [ctx.p10, ctx.p50, ctx.p90].join()) throw new Error(`${def.abbr}: baseline differs from the answer bundle`);
    // Machine fields copied from the run (count rules) keep the run's own text; dashes are written as JSON escapes so no
    // dash character sits in the published file (the on-screen text has none, plain()).
    writeFileSync(join(ROOT, "app/public/bundles", folder, "state_panel.json"), JSON.stringify(panel).replace(/[\u2013\u2014]/g, (c) => `\\u${c.charCodeAt(0).toString(16)}`) + "\n");
    console.log(`${def.abbr}: ${panel.data_mode.label}, baseline ${panel.baseline.state.five_year.q.join(" / ")}, ${panel.laws.length} law lines`);
  }
}

if (process.argv[1] && fileURLToPath(import.meta.url) === process.argv[1]) main();
