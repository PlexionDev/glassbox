/**
 * Policy levers (docs/GLASSBOX-DASHBOARD-SPEC.md Section 7; Phase F): the lever list, which ones the model can move
 * today, the stored full runs behind each setting, and the straight-line estimate between two stored settings.
 *
 * What: LEVER_GROUPS lists every lever the spec names, each with what it does in plain words, its official setting and
 *       source, how well tested it is, and its status: "live" (stored full runs exist, app/public/bundles/pa/levers.json),
 *       or "coming later" with the reason and whether it needs a model change (every lever is now live). The former
 *       "options shown to increase likely homes" are candidate future levers (docs/CANDIDATE-LEVERS.md), not on screen.
 *       resolveLevers turns a policy and the user's settings into:
 *         - official: nothing changed; the published figures (workspace.json) stand;
 *         - exact: a stored full run at exactly these settings (your assumptions);
 *         - approximate: a setting between two stored full runs; the straight line between them for the five-year
 *           figures (state, counties, districts; typical economy), labelled approximate, with the error measured on
 *           held-out full runs (levers.json emulator);
 *         - none: no stored run for this combination; the screen says so and offers the reset.
 *       The only arithmetic is that straight line (and its rounding to whole homes for display).
 * Inputs/outputs: plain JSON values; no I/O.
 */
import type { Economy } from "./answers.ts";
import type { Cite, Geo, PolicyCites, PolicyId, WorkspaceFile } from "./workspace.ts";

export type Q = [number, number, number];
export interface LeverCite { run: string; ptr: string; q: Q | Q[] }
type Five = Partial<Record<Economy, LeverCite | null>>;
export interface LeverBlock {
  state: { added_by_year: Five; with_policy_by_year: Five; added_five_year: Five; with_policy_five_year: Five };
  counties: Record<string, LeverCite | null>;
  districts: Record<"house" | "senate", Record<string, { reached: boolean; added: LeverCite | null }>>;
  /** The 14-day approval clock's separate line (never added to the headline). */
  approval_clock?: LeverCite;
  /** Paul (2026-11-30): the run has no figure for this scenario at all (rail stop data missing); every cite is null. */
  not_available?: string;
  /** Paul (2026-11-30): the reason an area's cite is null (rail stop data missing there), shown in place of a number. */
  area_not_available?: string;
}
export interface Settings {
  homes_per_lot?: number;
  mm_parking?: "required" | "none";
  fee_cut?: number;
  tod_radius?: number;
  adu_min_size?: number;
  adu_reach?: "covered" | "excluded";
  adu_clock?: "off" | "on";
  adu_types?: "all" | "detached";
  // F5 levers (D-387; docs/f5-wiring/*.md; cli/run.ts flags in brackets)
  /** ADUs per lot: 0, 1 (official) or 2 [--adu-per-lot]. */
  adu_per_lot?: "0" | "1" | "2";
  /** Owner occupancy: towns barred from requiring it (official, the ADU bills) or may require it [--owner-occupancy]. */
  owner_occupancy?: "barred" | "may_require";
  /** ADU side and rear setbacks [--setbacks]. */
  setbacks?: "local" | "bill_4ft" | "none";
  /** Story limit for 2 to 6 home buildings: 1 to 4, 3 official [--max-stories]. */
  max_stories?: "1" | "2" | "3" | "4";
  /** Cap on parking spaces a town may require per home: 0 (official), 0.5, 1, 2 [--parking-cap]. */
  parking_per_home?: "0" | "0.5" | "1" | "2";
  /** Fees per home before the cut, USD (official $50,000) [--set fee_baseline_per_unit_usd]. */
  fee_amount?: number;
  /** Where the policy applies [--reach-population]: statewide (official), towns of at least 5,000, 10,000 or 20,000
   *  people, or HB 2185 section 602(d)'s tiers (missing middle in HB 2185 only). */
  reach_population?: "statewide" | "5000" | "10000" | "20000" | "hb2185";
  /** Bus frequency that counts for TOD [--tod-stops]: rail only, 10, 15 (official), 20 or 30 minutes. */
  tod_frequency?: "rail" | "10" | "15" | "20" | "30";
  /** By right (official) or a hearing [--by-right], with the hearing's approval odds [--relief-odds]. */
  by_right?: "by_right" | "hearing";
  relief_odds?: number;
  /** Objective design standards (official) or local case-by-case review [--design-standards], with its cost premium [--design-premium]. */
  design_standards?: "objective" | "local_review";
  design_premium?: number;
  /** D-388 local opt-out [--opt-out]: none (official), no floor, or a floor; the share of reached lots in towns that opt
   *  out [--opt-out-share, 0 to 0.7]; the selection seed of the stored run [--opt-out-seed] (1 is shown, 2 and 3 give the spread). */
  opt_out?: "none" | "no_floor" | "floor";
  opt_out_share?: number;
  opt_out_seed?: number;
  /** D-400: what-if lines of their own, never added to a headline: a statewide cap on minimum lot size (sq ft) and
   *  single-stair buildings allowed to a height (stories) [--lot-size-cap pa_cap_*, --single-stair pa_whatif_*]. */
  min_lot_size?: "none" | "3000" | "5000" | "10000";
  single_stair?: "off" | "4" | "5" | "6";
}
/** D-387: the official value of each F5 lever; a stored run that records no value for one was made at this value. */
export const F5_OFFICIAL: Settings = {
  adu_per_lot: "1", owner_occupancy: "barred", setbacks: "local", max_stories: "3", parking_per_home: "0", fee_amount: 50000,
  reach_population: "statewide", tod_frequency: "15", by_right: "by_right", relief_odds: 0.8, design_standards: "objective", design_premium: 0.02,
  opt_out: "none", opt_out_share: 0.25, opt_out_seed: 1, min_lot_size: "none", single_stair: "off",
};
/** D-396 M2: the stored opt-out shares; the slider snaps to them (no straight line between opt-out runs). */
export const OPT_SHARES = [0.125, 0.25, 0.375, 0.5, 0.7];

/** Evidence labels the register asks for beside a result moved by these levers (D-373 M11; D-383). */
export const ASSUMPTION_DRIVEN = "assumption-driven: shows direction, not size";
export const DISAGREES_WITH_EVIDENCE = "disagrees with published evidence: see limits";
export type LeverId = keyof Settings;
export interface LeverRunRecord { path: string; run_id: string; sha256: string; command: string; held_out: boolean; settings: Settings }
export interface EmulatorCheck {
  run: string; value: number; scenario: string; between: [string, string];
  full_state: Q; estimate_state: Q; rel_error_state: Q;
  county_p50_median_abs_error: number; county_p50_max_abs_error: number;
}
/** freeze-5 (R4: no committed file over 5 MB): the lever file's per-run blocks are written in shards
 *  (levers_blocks/<n>.json, each { blocks }) named by `block_files`; readers join them before use. */
export function joinLevers(head: LeversFile & { block_files?: string[] }, shards: { blocks: LeversFile["blocks"] }[]): LeversFile {
  if (!head.block_files) return head;
  if (shards.length !== head.block_files.length) throw new Error("lever file: shard count differs from block_files");
  return { ...head, blocks: Object.assign({}, head.blocks ?? {}, ...shards.map((s) => s.blocks)) };
}
/** Loads levers.json and its shards through a JSON getter (relative to bundles/pa). */
export async function loadLevers(get: (path: string) => Promise<unknown>): Promise<LeversFile> {
  const head = (await get("levers.json")) as LeversFile & { block_files?: string[] };
  return joinLevers(head, (await Promise.all((head.block_files ?? []).map(get))) as { blocks: LeversFile["blocks"] }[]);
}
export interface LeversFile {
  schema_version: string; about: string; decision: string; model_code_sha256: string; draws: number;
  grid: string[]; held_out: string[]; official: string[];
  runs: Record<string, LeverRunRecord>;
  blocks: Record<string, Record<string, LeverBlock>>;
  emulator: Record<string, { lever: string; checks: EmulatorCheck[]; max_abs_rel_error_state: Q }>;
  /** D-396 M2: each area's largest town, and which of them each opt-out run's seeded choice opted out. */
  opt_out_towns?: {
    source: string;
    largest: { state: { muni: string; name: string } | null; county: Record<string, { muni: string; name: string }>; house: Record<string, { muni: string; name: string }>; senate: Record<string, { muni: string; name: string }> };
    opted_out: Record<string, string[]>;
  };
}

// ---------------------------------------------------------------- stored runs and their settings

const MM = (n: number, p: "required" | "none"): Settings => ({ homes_per_lot: n, mm_parking: p });
const ADU = (size: number, reach: "covered" | "excluded", clock: "off" | "on"): Settings => ({ adu_min_size: size, adu_reach: reach, adu_clock: clock });
/** The settings each stored run was made at (app/scripts/lever-grid.ts holds the flags). */
export const LEVER_RUN_SETTINGS: Record<string, Settings> = {
  official_current: { ...MM(6, "required"), fee_cut: 0.5, tod_radius: 0.5, fee_amount: 50000 },
  official_hb2186: ADU(600, "covered", "off"),
  official_sb1346: ADU(600, "excluded", "on"),
  // freeze-5: HB 2185's official run is its own section 602(d) reading (tiers by town size)
  official_hb2185: { ...MM(4, "none"), reach_population: "hb2185" },
  ...Object.fromEntries([2, 3, 4, 5].map((u) => [`mm_u${u}_required`, MM(u, "required")])),
  ...Object.fromEntries([2, 3, 5, 6].map((u) => [`mm_u${u}_market`, MM(u, "none")])),
  ...Object.fromEntries([0.1, 0.25, 0.4, 0.6, 0.75, 0.9, 1].map((s) => [`fee_cut_${Math.round(s * 100)}`, { fee_cut: s }])),
  ...Object.fromEntries([0.25, 0.35, 0.65, 0.75].map((r) => [`tod_r${Math.round(r * 100)}`, { tod_radius: r }])),
  ...Object.fromEntries([400, 500, 800, 900, 1000].map((s) => [`adu_min_${s}`, ADU(s, "covered", "off")])),
  adu_reach_out_noclock: ADU(600, "excluded", "off"),
  ...F5_RUN_SETTINGS(),
};
/** Settings of the F5 grid runs (app/scripts/lever-grid.ts F5_GRID and F5_HELD_OUT hold the flags). */
function F5_RUN_SETTINGS(): Record<string, Settings> {
  const out: Record<string, Settings> = {};
  const adu = { hb2186: ADU(600, "covered", "off"), sb1346: ADU(600, "excluded", "on") } as const;
  const mm = { middle: MM(6, "required"), hb2185: { ...MM(4, "none"), reach_population: "hb2185" } as Settings } as const;
  const tag = (x: number | string) => String(x).replace(".", "p").replace("-", "_");
  for (const b of ["hb2186", "sb1346"] as const) {
    for (const n of ["0", "2"] as const) out[`f5_adu_per_lot_${n}_${b}`] = { ...adu[b], adu_per_lot: n };
    out[`f5_owner_may_require_${b}`] = { ...adu[b], owner_occupancy: "may_require" };
    out[`f5_setbacks_bill_4ft_${b}`] = { ...adu[b], setbacks: "bill_4ft" };
    out[`f5_setbacks_none_${b}`] = { ...adu[b], setbacks: "none" };
  }
  for (const b of ["middle", "hb2185"] as const) for (const n of ["1", "2", "4"] as const) out[`f5_max_stories_${n}_${b}`] = { ...mm[b], max_stories: n };
  for (const c of ["0.5", "1", "2"] as const) { out[`f5_parking_cap_${tag(c)}_parking`] = { parking_per_home: c }; out[`f5_parking_cap_${tag(c)}_hb2185`] = { ...mm.hb2185, parking_per_home: c }; }
  // The middle runs carry the detached ADU benchmark too (no ADU flags), so they also serve HB 2186's detached setting.
  const bases: [string, Settings][] = [["sb1346_detached", adu.sb1346], ["middle", { ...mm.middle, ...adu.hb2186 }], ["hb2185", mm.hb2185]];
  for (const [base, st] of bases) {
    for (const o of [0.5, 0.6, 0.7, 0.8, 0.875, 0.95]) out[`f5_hearing_${tag(o)}_${base}`] = { ...st, by_right: "hearing", relief_odds: o };
    for (const x of [0, 0.02, 0.035, 0.05, 0.08]) out[`f5_local_review_${tag(x)}_${base}`] = { ...st, design_standards: "local_review", design_premium: x };
  }
  for (const n of ["5000", "10000", "20000"] as const) {
    out[`f5_reach_${n}_current`] = { ...MM(6, "required"), fee_cut: 0.5, tod_radius: 0.5, reach_population: n };
    out[`f5_reach_${n}_hb2186`] = { ...adu.hb2186, reach_population: n };
    out[`f5_reach_${n}_sb1346`] = { ...adu.sb1346, reach_population: n };
    out[`f5_reach_${n}_hb2185`] = { ...MM(4, "none"), reach_population: n };
  }
  // freeze-5: HB 2185 applied in every municipality (a what-if; the 602(d) reading is official)
  out.f5_reach_statewide_hb2185 = { ...MM(4, "none"), reach_population: "statewide" };
  for (const n of ["3000", "5000", "10000"] as const) out[`f5_min_lot_size_${n}`] = { min_lot_size: n };
  for (const n of ["4", "5", "6"] as const) out[`f5_single_stair_${n}`] = { single_stair: n };
  for (const x of ["rail", "10", "20", "30"] as const) out[`f5_tod_stops_${x}`] = { tod_radius: 0.5, tod_frequency: x };
  for (const x of [0, 10000, 25000, 37500, 62500, 75000, 87500, 100000]) out[`f5_fee_amount_${x}`] = { fee_cut: 0.5, fee_amount: x };
  const optBases: [string, Settings][] = [["current", { ...MM(6, "required"), fee_cut: 0.5, tod_radius: 0.5, fee_amount: 50000 }], ["hb2186", adu.hb2186], ["sb1346", adu.sb1346], ["hb2185", mm.hb2185], ["hb2185sw", { ...MM(4, "none"), reach_population: "statewide" }]];
  for (const [base, st] of optBases) for (const m of ["no_floor", "floor"] as const) {
    // D-396 M2: every stored share at the three selection seeds (the slider snaps to these shares)
    for (const x of OPT_SHARES) for (const sd of [1, 2, 3]) out[`f5_opt_${m}_${tag(x)}_s${sd}_${base}`] = { ...st, opt_out: m, opt_out_share: x, opt_out_seed: sd };
  }
  return out;
}

type Family = "adu" | "mm" | "fee" | "tod" | "parking";
export interface PolicyLevers { family: Family | null; scenario: string; official: Settings; levers: LeverId[] }
/** Each workspace policy's levers and official settings (the bill text or the contest benchmark definition). */
const F5_ADU: LeverId[] = ["adu_per_lot", "owner_occupancy", "setbacks", "by_right", "relief_odds", "design_standards", "design_premium", "reach_population", "opt_out", "opt_out_share"];
const F5_MM: LeverId[] = ["max_stories", "by_right", "relief_odds", "design_standards", "design_premium", "reach_population", "opt_out", "opt_out_share"];
const off = (ks: LeverId[]): Settings => Object.fromEntries(ks.map((k) => [k, F5_OFFICIAL[k]])) as Settings;
export const POLICY_LEVERS: Partial<Record<PolicyId, PolicyLevers>> = {
  hb2186: { family: "adu", scenario: "adu_all_types", official: { ...ADU(600, "covered", "off"), adu_types: "all", ...off(F5_ADU) }, levers: ["adu_types", "adu_min_size", "adu_reach", "adu_clock", ...F5_ADU] },
  sb1346: { family: "adu", scenario: "adu_all_types", official: { ...ADU(600, "excluded", "on"), adu_types: "all", ...off(F5_ADU) }, levers: ["adu_types", "adu_min_size", "adu_reach", "adu_clock", ...F5_ADU] },
  // freeze-5: HB 2185's official reach is its own section 602(d) reading
  hb2185: { family: "mm", scenario: "missing_middle_benchmark", official: { ...MM(4, "none"), ...off([...F5_MM, "parking_per_home"]), reach_population: "hb2185" }, levers: ["homes_per_lot", "mm_parking", ...F5_MM, "parking_per_home"] },
  middle: { family: "mm", scenario: "missing_middle_benchmark", official: { ...MM(6, "required"), ...off(F5_MM) }, levers: ["homes_per_lot", "mm_parking", ...F5_MM] },
  fees: { family: "fee", scenario: "fee_benchmark", official: { fee_cut: 0.5, ...off(["fee_amount", "reach_population", "opt_out", "opt_out_share"]) }, levers: ["fee_cut", "fee_amount", "reach_population", "opt_out", "opt_out_share"] },
  fees_documented: { family: "fee", scenario: "fee_companion_documented_fees", official: { fee_cut: 0.5 }, levers: ["fee_cut"] },
  tod: { family: "tod", scenario: "tod_benchmark", official: { tod_radius: 0.5, ...off(["tod_frequency"]) }, levers: ["tod_radius", "tod_frequency"] },
  // D-400: current law carries the two what-if lines of their own (no bill sets either in Pennsylvania)
  current: { family: null, scenario: "current", official: { min_lot_size: "none", single_stair: "off" }, levers: ["min_lot_size", "single_stair"] },
  hb2155: { family: "parking", scenario: "parking_benchmark", official: off(["parking_per_home", "reach_population", "opt_out", "opt_out_share"]), levers: ["parking_per_home", "reach_population", "opt_out", "opt_out_share"] },
};

// ---------------------------------------------------------------- the lever list (spec Section 7)

export type LeverStatus = "live" | "planned";
export interface LeverDef {
  id: string;
  group: "What's allowed" | "Costs and requirements" | "Where it applies" | "Process";
  label: string;
  plain: string;
  status: LeverStatus;
  /** Live levers: the control. */
  /** stops: the slider moves only between these values (D-396 M2: the stored opt-out shares). */
  control?: { lever: LeverId; kind: "slider"; min: number; max: number; step: number; unit: string; format: (v: number) => string; stops?: number[] } |
    { lever: LeverId; kind: "choice"; options: { value: string; label: string; /** offered only on these policies (D-387) */ only?: PolicyId[] }[] };
  /** Source of the official setting. */
  source: string;
  /** How well tested: tested, limited evidence or untested (spec Section 0 rule 5). */
  evidence: string;
  /** Live levers: a caveat shown beside the control (a fixed sentence, no figure). */
  caveat?: string;
  /** Coming later: why, and whether the model itself must change. */
  why?: string;
  modelChange?: boolean;
}
const pct = (v: number) => `${Math.round(v * 100)}%`;
/** Beside the cost levers: the response to a cost change rests on a fit across California counties. */
export const COST_RESPONSE_NOTE = "The response to a cost change rests on a spread of project returns fitted across California counties: an association, not a measured cause, and below the published long-run US estimates of how construction responds.";
export const LEVER_GROUPS: LeverDef[] = [
  { id: "adu_types", group: "What's allowed", label: "Kinds of ADU counted", plain: "Count every kind of ADU the bill allows (detached, attached additions, garage and interior conversions), or detached ADUs only.", status: "live",
    control: { lever: "adu_types", kind: "choice", options: [{ value: "all", label: "Every kind the bill allows" }, { value: "detached", label: "Detached ADUs only" }] },
    source: "Bill text (HB 2186, SB 1346); detached ADUs are the contest's ADU definition", evidence: "limited evidence: ADU results agree in direction with past reforms, none conclusive" },
  { id: "adu_min_size", group: "What's allowed", label: "Smallest ADU allowed", plain: "The smallest ADU a builder may put on a lot. Bigger minimums cost more to build.", status: "live",
    control: { lever: "adu_min_size", kind: "slider", min: 400, max: 1000, step: 50, unit: "sq ft", format: (v) => `${v} sq ft` },
    source: "Contest ADU definition: at least 600 sq ft", evidence: "untested away from 600 sq ft" },
  { id: "adu_per_lot", group: "What's allowed", label: "ADUs per lot (0, 1 or 2)", plain: "How many ADUs one lot may have. A second unit is a detached or attached ADU; garage and interior conversions cannot repeat on one lot.", status: "live",
    control: { lever: "adu_per_lot", kind: "choice", options: [{ value: "0", label: "None" }, { value: "1", label: "One per lot" }, { value: "2", label: "Two per lot" }] },
    source: "Contest ADU definition and the ADU bills: one per lot", evidence: `${ASSUMPTION_DRIVEN} (at two per lot; Seattle 2024: 28 of 353 ADU-only sites built two)`,
    caveat: "A second ADU per lot uses Seattle's 2024 share of ADU-only sites that built two (8%). California's reference rate already includes some second units; an assumed share (0 to 30%) is removed from the second-unit increment only. Seattle's counts mostly reflect lots that built both units at once, but the model uses them as a yearly rate on lots already holding one ADU. Likely bias: over. Why two per lot adds only a few homes statewide (about 4 over five years): the second unit's yearly rate is 8% of the first ADU's, and it applies only to lots that already have a first ADU, which within five years are a small share of lots; garage and interior conversions add no second unit." },
  { id: "owner_occupancy", group: "What's allowed", label: "Owner must live on site", plain: "Whether towns may require the owner to live in the house or the ADU. The ADU bills bar it.", status: "live",
    control: { lever: "owner_occupancy", kind: "choice", options: [{ value: "barred", label: "Towns may not require it" }, { value: "may_require", label: "Towns may require it" }] },
    source: "HB 2186 § 6305(10) and SB 1346 § 603.2(l) bar towns from requiring it; ADU runs only (HB 2185's own bar, § 603(a)(6), is untouched; family-only rules are § 6305(11), not this lever)", evidence: `${ASSUMPTION_DRIVEN}`,
    caveat: "Where towns may require owners on site, the model removes ADUs on rented houses by an assumed blocked share and an adopting share between Pennsylvania's tracked towns (7 of 20 owner-only, 35%) and New Hampshire's survey (179 of 227, 79%), shown separately. The 12 Pennsylvania towns with family-only rules fall under § 6305(11), which this lever leaves alone. Bias: unknown." },
  { id: "homes_per_lot", group: "What's allowed", label: "Homes allowed per lot", plain: "How many homes a single-family lot may hold (2 to 6).", status: "live",
    control: { lever: "homes_per_lot", kind: "slider", min: 2, max: 6, step: 1, unit: "homes", format: (v) => `${v} homes` },
    source: "HB 2185: up to 4; contest missing-middle definition: 2 to 6", evidence: "limited evidence: the missing-middle result likely runs high (see the caveats)",
    caveat: "Settings of 4, 5 and 6 give nearly the same result: the rate is applied with homes per project held fixed, so the model has almost no response to building size there. Local standards (lot size, setbacks, lot coverage, height and the building code) are assumed not to bind, so no setting is checked against what fits on a lot." },
  { id: "max_stories", group: "What's allowed", label: "Maximum stories", plain: "The height limit for 2 to 6 home buildings. Above three stories a taller building is an option a builder takes only where it adds homes and still pays.", status: "live",
    control: { lever: "max_stories", kind: "choice", options: [{ value: "1", label: "1 story" }, { value: "2", label: "2 stories" }, { value: "3", label: "3 stories" }, { value: "4", label: "4 stories" }] },
    source: "Contest missing-middle definition: 3 stories", evidence: `${ASSUMPTION_DRIVEN}`,
    caveat: "Whether a building fits rests on an assumed coverage limit and typical lot, with homes sized at the published gross floor area; Pennsylvania's local height and coverage rules were not surveyed. Results are relative to the 3-story official fit. Bias: unknown. Why 4 stories gives the same result as 3: on the typical lot a fourth story adds well under 1% more homes per building (the building's size is capped by the homes allowed per lot), while it adds about 13% to hard cost (a structural premium and a second stair), so no county takes the taller form and the 3-story figures stand." },
  { id: "min_lot_size", group: "What's allowed", label: "Minimum lot size", plain: "A statewide cap on the smallest lot a home may sit on, for lot splits and new subdivisions. Shown as its own line, never added to a headline.", status: "live",
    control: { lever: "min_lot_size", kind: "choice", options: [{ value: "none", label: "No cap (current law)" }, { value: "3000", label: "3,000 sq ft" }, { value: "5000", label: "5,000 sq ft" }, { value: "10000", label: "10,000 sq ft" }] },
    source: "No Pennsylvania bill in the library sets one (what-if)", evidence: "limited evidence: the split mechanism was tuned on one place, Houston",
    caveat: "No Pennsylvania bill sets a lot-size cap; the setting is a what-if. The split mechanism was tuned on one place, Houston, six of its parameters come from that case, and its split-rate prior pools published counts that include Houston; Pennsylvania's sewer limits and subdivision review are carried only as assumed shares. The new-subdivision channel has no binding share, a likely upward bias. Bias: over." },
  { id: "setbacks", group: "What's allowed", label: "Setbacks and lot coverage", plain: "How close an ADU may sit to the side and rear lot lines. Smaller setbacks let more lots fit an ADU.", status: "live",
    control: { lever: "setbacks", kind: "choice", options: [{ value: "local", label: "Local rules" }, { value: "bill_4ft", label: "4 ft side and rear (HB 2186, SB 1346)" }, { value: "none", label: "No side or rear setback" }] },
    source: "Local rules (contest definition: assumed not to bind); HB 2186 § 6305(6) and SB 1346 § 603.2(h): at most 4 ft", evidence: `${ASSUMPTION_DRIVEN}`,
    caveat: "The bills' 4-foot cap on ADU side and rear setbacks opens a lot only where an ADU setback is the binding dimension; where the house's width and its own side setbacks bind, as at central values, the cap changes nothing. Smallest usable lot sizes come from assumed footprints, setbacks and lot shapes, and lot areas inside a size bin are assumed log-uniform. California's reference keeps its official room share. Bias: unknown." },
  { id: "single_stair", group: "What's allowed", label: "Single-stair buildings", plain: "Small apartment buildings with one stairway, allowed up to a height. Shown as its own line, never added to a headline.", status: "live",
    control: { lever: "single_stair", kind: "choice", options: [{ value: "off", label: "Off (three stories, today's code)" }, { value: "4", label: "Up to 4 stories" }, { value: "5", label: "Up to 5 stories" }, { value: "6", label: "Up to 6 stories" }] },
    source: "No Pennsylvania single-stair bill in the library (what-if); the terms of New Hampshire's SB 282 and Montana's SB 213", evidence: "untested: no past single-stair reform scored",
    caveat: "Pennsylvania has no single-stair bill in the library; the setting is a what-if. The headline is the cost channel only; the small-lot channel is a possible additional effect, shown apart and never added. Bias: unknown." },
  { id: "mm_parking", group: "Costs and requirements", label: "Parking minimums for these homes", plain: "Whether towns may still require parking spaces for duplexes to sixplexes. Without a minimum, builders still add the spaces lenders and tenants want.", status: "live",
    control: { lever: "mm_parking", kind: "choice", options: [{ value: "required", label: "Current minimums stay" }, { value: "none", label: "No parking minimum" }] },
    source: "HB 2185: no parking minimums; contest missing-middle definition: current rules", evidence: `${DISAGREES_WITH_EVIDENCE} (with no parking minimum); limited evidence: the parking response comes from Buffalo and Seattle studies`,
    caveat: "With no parking minimum, builders provide the spaces they would build anyway. Two checks give different answers on the share of required spaces builders drop: the model's range of draws, 0.229 to 0.381, leaves out the published centre, 0.400 (Buffalo 0.205, Seattle 0.400, Champaign 0.540), and is narrower than the published spread, so results with no minimum likely run low. The assumption is not re-tuned. " + COST_RESPONSE_NOTE },
  { id: "parking_per_home", group: "Costs and requirements", label: "Parking per home (0, 0.5, 1 or 2)", plain: "A cap on how many spaces a town may require per home. A cap saves only the spaces between the cap and what builders would build anyway.", status: "live",
    control: { lever: "parking_per_home", kind: "choice", options: [{ value: "0", label: "No minimum" }, { value: "0.5", label: "0.5 per home" }, { value: "1", label: "1 per home" }, { value: "2", label: "2 per home" }] },
    source: "Parking benchmark and HB 2155: no minimum; with HB 2185, for its missing-middle homes", evidence: DISAGREES_WITH_EVIDENCE,
    caveat: "A partial cap saves only the spaces between the cap and what builders would build anyway. One representative project per county and draw gives a kink where the cap meets builders' own choice. Bias: under. Why a cap of 0.5 equals no minimum: builders already provide about 1 space per home without a minimum, more than the cap, so the cap never binds; at 1 space it binds only where builders would provide fewer, which cuts the parking result by about a fifth and barely moves HB 2185's missing-middle homes. Two checks give different answers on the share of required parking spaces builders drop when a minimum is removed: the model's range of draws, 0.229 to 0.381, leaves out the published centre, 0.400, and is narrower than the published spread, so the parking results likely run low. The assumption is not re-tuned." },
  { id: "fee_cut", group: "Costs and requirements", label: "Size of the fee cut", plain: "How much of the development fees per home are cut.", status: "live",
    control: { lever: "fee_cut", kind: "slider", min: 0.1, max: 1, step: 0.05, unit: "", format: pct },
    source: "Contest fee definition: 50% of $50,000 per home", evidence: "limited evidence: one past fee reform scored inside its range",
    caveat: COST_RESPONSE_NOTE },
  { id: "fee_amount", group: "Costs and requirements", label: "Fees per home before the cut", plain: "The fee level the cut applies to.", status: "live",
    control: { lever: "fee_amount", kind: "slider", min: 0, max: 100000, step: 2500, unit: "USD", format: (v) => `$${Math.round(v).toLocaleString("en-US")}` },
    source: "Contest fee definition: $50,000 per home",
    // D-387: the register's published comparison (K1, short run: 1.00 to 2.77, median 1.74, n 4) passed at every grid
    // setting from $10,000 to $100,000 (validation/d387/checks.json); $0 has no cut to compare
    // D-480 (coordinator): the response is read from the published run (bundles/display_figures.json fee_response_*,
    // copied from docs/generated/runs/pa.json), never typed here; leverEvidence() fills {fee_response}
    evidence: "fails its check against published studies: the implied construction response per 1% cost cut ({fee_response}) is below what long-run studies find; it falls inside the range of four short-run studies (1.00 to 2.77) at every fee level, but the check is against the long-run studies",
    caveat: "A higher fee level means a larger dollar cut at the same share. The response comes from the spread of project returns fitted across California counties; the full cut is assumed to reach builders. Part of a fee cut may go to land sellers over time, so the result likely runs high. Bias: over." },
  { id: "adu_clock", group: "Costs and requirements", label: "Approval deadline (14 days, deemed approved)", plain: "A town must decide an ADU permit within 14 days or it is approved. Shown as its own line, never added to the headline.", status: "live",
    control: { lever: "adu_clock", kind: "choice", options: [{ value: "off", label: "No deadline" }, { value: "on", label: "14-day deadline" }] },
    source: "SB 1346's 14-day clause", evidence: "untested: no past reform scored for approval deadlines" },
  { id: "adu_reach", group: "Where it applies", label: "Philadelphia and Pittsburgh covered", plain: "Whether the ADU rules reach Philadelphia and Pittsburgh.", status: "live",
    control: { lever: "adu_reach", kind: "choice", options: [{ value: "covered", label: "Covered" }, { value: "excluded", label: "Not covered" }] },
    source: "HB 2186 covers them; SB 1346 is read as not covering them (a question for counsel)", evidence: "rule: a reading of the bill text" },
  { id: "reach_population", group: "Where it applies", label: "Only towns above a population, or HB 2185's tiers", plain: "Limit the policy to towns of at least a given 2020 population, or apply HB 2185's own tiers (section 602(d)) to its missing-middle homes.", status: "live",
    control: { lever: "reach_population", kind: "choice", options: [{ value: "statewide", label: "Statewide" }, { value: "5000", label: "Towns of 5,000 or more (what-if)" }, { value: "10000", label: "Towns of 10,000 or more (what-if)" }, { value: "20000", label: "Towns of 20,000 or more (what-if)" }, { value: "hb2185", label: "HB 2185 section 602(d) tiers (the bill's own reading)", only: ["hb2185"] }] },
    source: "Statewide in every library bill except HB 2185, whose official setting is its own section 602(d) tiers by whole municipality (2020 census population and Census land area)", evidence: "rule: a reading of the bill text",
    caveat: "Towns of 5,000, 10,000 or 20,000 people or more are what-if settings: no library bill limits its reach that way. HB 2185 section 602(d)'s tiers are the bill's own reading and its official setting, applied to its missing-middle homes only; for HB 2185, Statewide applies its four homes per lot in every municipality, a what-if. HB 2185's thresholds are applied with 2020 census population and Census land area by municipality, as the bill reads; if a zoning district's own density were meant instead, more lots would qualify (shown as a sensitivity up to half of the excluded lots). Bias: under." },
  { id: "tod_radius", group: "Where it applies", label: "Distance from a major transit stop", plain: "How far from a rail stop or frequent bus stop the higher density applies.", status: "live",
    control: { lever: "tod_radius", kind: "slider", min: 0.25, max: 0.75, step: 0.05, unit: "mile", format: (v) => `${v.toFixed(2)} mile` },
    source: "Glassbox's definition: half a mile, the most common radius in state laws", evidence: `${DISAGREES_WITH_EVIDENCE}; limited evidence: no past transit-oriented reform scored` },
  { id: "tod_frequency", group: "Where it applies", label: "Transit frequency that counts", plain: "How often buses must run in both weekday peaks for a stop to count as a major transit stop.", status: "live",
    control: { lever: "tod_frequency", kind: "choice", options: [{ value: "rail", label: "Rail only" }, { value: "10", label: "Every 10 minutes" }, { value: "15", label: "Every 15 minutes" }, { value: "20", label: "Every 20 minutes" }, { value: "30", label: "Every 30 minutes" }] },
    source: "Rail stops and buses every 15 minutes or better (California PRC 21155(b))", evidence: DISAGREES_WITH_EVIDENCE,
    caveat: "Five studies of upzonings near transit and in high-income areas found added homes over about five years of 0 to 4.5% of the homes already there, with a median of 2.4%. The model's range in Pennsylvania is about 0.5% to 2.4% of station-area homes, below that median and narrower than the studies' spread, which on its own would make TOD results run low; Auckland's strong-market rate and the one direct US study, which found no effect, point the other way, so the net lean is unknown. The assumption is not re-tuned. Looser frequency rules add bus stops whose areas take a rate measured mostly around rail and citywide upzonings; Los Angeles's bus-defined incentive areas showed no permitted-home effect. Bias: over. SEPTA and Pittsburgh Regional Transit bus feeds are excluded under their terms; in Pennsylvania rail only, 10 and 15 minutes give the same result, and looser settings add stops in smaller systems only." },
  { id: "opt_out", group: "Where it applies", label: "Local opt-out and the floor clause", plain: "Whether towns may opt out, and whether an opted-out town must still allow a minimum share (the floor clause). Whole towns opt out; towns that restrict ADUs today are assumed more likely to.", status: "live",
    control: { lever: "opt_out", kind: "choice", options: [{ value: "none", label: "No opt-out" }, { value: "no_floor", label: "Opt-out, no floor" }, { value: "floor", label: "Opt-out with a floor (20%)" }] },
    source: "Not in the library bills as read (no opt-out)", evidence: ASSUMPTION_DRIVEN,
    caveat: "How many towns opt out, and which, is assumed and set by the user; the result moves almost one for one with that share. The range shown does not include which towns opt out: the towns are one seeded choice, and the spread across three such choices is shown beside the result. Bias: unknown. If large suburban towns opt out first, the result runs high; if small towns do, low." },
  { id: "opt_out_share", group: "Where it applies", label: "Share of lots in towns that opt out", plain: "The share of the reached single-family lots that lie in towns that opt out (only with an opt-out).", status: "live",
    control: { lever: "opt_out_share", kind: "slider", min: 0.125, max: 0.7, step: 0.125, unit: "", format: (v) => `${+(v * 100).toFixed(1)}%`, stops: OPT_SHARES },
    source: "A user setting (register range 0 to 0.7, central 0.25); the stored shares are 12.5%, 25%, 37.5%, 50% and 70%, each run in full at three choices of towns", evidence: ASSUMPTION_DRIVEN },
  { id: "by_right", group: "Process", label: "By right or a relief path", plain: "Whether approval is automatic or needs a hearing; a hearing adds months, deters some owners and approves a share of applications.", status: "live",
    control: { lever: "by_right", kind: "choice", options: [{ value: "by_right", label: "By right" }, { value: "hearing", label: "Hearing" }] },
    source: "Library bills: by right", evidence: `${ASSUMPTION_DRIVEN}`,
    caveat: "Approval odds (set by the user, 0.5 to 0.95), delay and the share of owners a hearing deters are assumptions; no Pennsylvania hearing data were read. On ADUs it runs on detached ADUs only. Bias: unknown. Why a hearing cuts output so much: about one owner in five is assumed never to apply (deterrence, central 20%), the default assumption is that 4 in 5 of the remaining applications are approved each year, and the wait adds about 2 months on average, raising cost and the return builders need; together they cut missing-middle homes by about 40% and detached ADUs by about 45% at the central odds. Limits: the risk channel likely runs low (the bounded form of the clock's premium); the wait uses the single-family permit mean for every building type (overstates it for missing middle, understates it for ADUs); one statewide review share; approval odds act on the yearly rate, so denied owners apply again (leans over on hearing output)." },
  { id: "relief_odds", group: "Process", label: "Hearing approval odds", plain: "The share of hearing applications approved (only with a hearing).", status: "live",
    control: { lever: "relief_odds", kind: "slider", min: 0.5, max: 0.95, step: 0.05, unit: "", format: pct },
    source: "A user setting (register range 0.5 to 0.95, central 0.8)", evidence: `${ASSUMPTION_DRIVEN}` },
  { id: "design_standards", group: "Process", label: "Objective design standards", plain: "Clear, written design rules instead of case-by-case review; review adds a cost premium and months on reviewed lots.", status: "live",
    control: { lever: "design_standards", kind: "choice", options: [{ value: "objective", label: "Objective standards" }, { value: "local_review", label: "Local case-by-case review" }] },
    source: "Objective standards, no premium (the official setting)", evidence: `${ASSUMPTION_DRIVEN}`,
    caveat: "The cost (set by the user, 0 to 8%) and delay of case-by-case design review are assumptions; no study measuring them was read. This is the lever with the least evidence. On ADUs it runs on detached ADUs only. Bias: unknown." },
  { id: "design_premium", group: "Process", label: "Design review cost premium", plain: "Extra hard cost on lots under case-by-case review (only with local review).", status: "live",
    control: { lever: "design_premium", kind: "slider", min: 0, max: 0.08, step: 0.005, unit: "", format: (v) => `${(v * 100).toFixed(1)}%` },
    source: "A user setting (register range 0 to 8%, central 2%)", evidence: `${ASSUMPTION_DRIVEN}` },
];

/* Coordinator ruling after D-396: the four options once listed as "not yet available" (ADU grants or loans, tax
   abatements, 3 and 4 unit buildings under the residential code, pre-approved plans) are not on screen; they are recorded
   as candidate future levers, with what each would need, in docs/CANDIDATE-LEVERS.md. */

// ---------------------------------------------------------------- settings, the address and the ledger

export function officialSettings(policy: PolicyId): Settings {
  return { ...(POLICY_LEVERS[policy]?.official ?? {}) };
}
/** The user's settings merged over the policy's official ones; only the policy's own levers count. */
export function effectiveSettings(policy: PolicyId, user: Settings): Settings {
  const p = POLICY_LEVERS[policy];
  if (!p) return {};
  const out: Settings = { ...p.official };
  for (const k of p.levers) if (user[k] !== undefined) (out as Record<string, unknown>)[k] = user[k];
  return out;
}
export interface LedgerRow { lever: LeverId; label: string; from: string; to: string }
export function ledger(policy: PolicyId, user: Settings): LedgerRow[] {
  const p = POLICY_LEVERS[policy];
  if (!p) return [];
  const eff = effectiveSettings(policy, user);
  return p.levers.filter((k) => eff[k] !== p.official[k]).map((k) => {
    const d = LEVER_GROUPS.find((x) => x.control?.lever === k)!;
    return { lever: k, label: d.label, from: settingText(k, p.official[k]), to: settingText(k, eff[k]) };
  });
}
/**
 * A lever's evidence text as shown: figures it quotes are read from the checked figures file (the fee response from the
 * published run, as its median over the draws and 80% range). Without the file the figure is named, not quoted.
 */
export const FEE_RESPONSE_IDS = ["fee_response_p50", "fee_response_p10", "fee_response_p90"] as const;
export function leverEvidence(d: Pick<LeverDef, "evidence">, figs: { figures: Record<string, { text: string }> } | null): string {
  const ev = d.evidence ?? "";
  if (!ev.includes("{fee_response}")) return ev;
  const [m, lo, hi] = FEE_RESPONSE_IDS.map((id) => figs?.figures[id]?.text);
  return ev.replace("{fee_response}", m && lo && hi ? `median ${m}% more homes per 1% cut, range ${lo} to ${hi}, in the published run` : "as stated in the published run");
}

/** D-396 minor 7: the evidence labels of the changed levers (assumption-driven, disagrees with evidence), shown beside
 *  every result under your assumptions, on screen and in the documents. */
export function evidenceLabels(policy: PolicyId, user: Settings): string[] {
  const out = new Set<string>();
  for (const r of ledger(policy, user)) {
    const ev = LEVER_GROUPS.find((x) => x.control?.lever === r.lever)?.evidence ?? "";
    if (ev.includes(ASSUMPTION_DRIVEN)) out.add(ASSUMPTION_DRIVEN);
    if (ev.includes(DISAGREES_WITH_EVIDENCE)) out.add(DISAGREES_WITH_EVIDENCE);
  }
  return [...out];
}
export function settingText(k: LeverId, v: unknown): string {
  const d = LEVER_GROUPS.find((x) => x.control?.lever === k);
  if (!d?.control || v === undefined) return String(v ?? "");
  if (d.control.kind === "slider") return d.control.format(Number(v));
  return d.control.options.find((o) => o.value === v)?.label ?? String(v);
}
/** Lever settings in the address: lv=fee_cut:0.4,adu_types:detached (only values that differ from official). */
export function parseLevers(search: string): Settings {
  const raw = new URLSearchParams(search).get("lv");
  const out: Settings = {};
  if (!raw) return out;
  for (const part of raw.split(",")) {
    const [k, v] = part.split(":");
    const d = LEVER_GROUPS.find((x) => x.control?.lever === k && x.status === "live");
    if (!d?.control || v === undefined) continue;
    if (d.control.kind === "slider") {
      const n = Number(v);
      if (Number.isFinite(n) && n >= d.control.min - 1e-9 && n <= d.control.max + 1e-9 && (!d.control.stops || d.control.stops.some((x) => Math.abs(x - n) < 1e-9))) (out as Record<string, unknown>)[k!] = n;
    } else if (d.control.options.some((o) => o.value === v)) (out as Record<string, unknown>)[k!] = v;
  }
  return out;
}
export function leversQuery(policy: PolicyId, user: Settings): string {
  const rows = ledger(policy, user);
  if (!rows.length) return "";
  const eff = effectiveSettings(policy, user);
  return `lv=${rows.map((r) => `${r.lever}:${String(eff[r.lever])}`).join(",")}`;
}

// ---------------------------------------------------------------- resolving settings to stored runs

// D-396 M2: the opt-out share is not a straight-line slider; it snaps to the stored shares
const SLIDERS: LeverId[] = ["fee_cut", "tod_radius", "adu_min_size", "fee_amount", "relief_odds", "design_premium"];
/** D-387: sliders whose straight line is shown only when both emulator thresholds pass at every held-out setting
 *  (register: one tenth of the statewide P10 to P90 width; one fifth of a county's width where its P90 exceeds 10). */
const GATED: LeverId[] = ["fee_amount", "relief_odds", "design_premium"];
const near = (x: number, y: number) => Math.abs(x - y) < 1e-9;
/** The settings that pick a stored run for a family (the ADU kinds lever reads another scenario of the same run). */
function runKey(family: Family, s: Settings): Settings {
  const pick = (ks: LeverId[]) => Object.fromEntries(ks.filter((k) => s[k] !== undefined).map((k) => [k, s[k]])) as Settings;
  // the hearing odds and the review premium count only with their own setting on
  // D-388: the opt-out keys count only with an opt-out (the seed picks the stored run; 1 is the one shown)
  const opt = s.opt_out && s.opt_out !== "none" ? { opt_out: s.opt_out, opt_out_share: s.opt_out_share ?? F5_OFFICIAL.opt_out_share, opt_out_seed: s.opt_out_seed ?? 1 } : pick(["opt_out"]);
  const process = { ...opt, ...pick(["by_right", "design_standards"]), ...(s.by_right === "hearing" ? pick(["relief_odds"]) : {}), ...(s.design_standards === "local_review" ? pick(["design_premium"]) : {}) };
  if (family === "adu") return { adu_min_size: s.adu_min_size, adu_reach: s.adu_reach, adu_clock: s.adu_clock, ...pick(["adu_per_lot", "owner_occupancy", "setbacks", "reach_population"]), ...process };
  if (family === "mm") return { homes_per_lot: s.homes_per_lot, mm_parking: s.mm_parking, ...pick(["max_stories", "reach_population"]), ...(s.mm_parking === "none" ? pick(["parking_per_home"]) : {}), ...process };
  if (family === "fee") return { fee_cut: s.fee_cut, ...pick(["fee_amount", "reach_population"]), ...opt };
  if (family === "parking") return { ...pick(["parking_per_home", "reach_population"]), ...opt };
  return { tod_radius: s.tod_radius, ...pick(["tod_frequency"]) };
}
function matches(rec: Settings, want: Settings): boolean {
  return Object.entries(want).every(([k, v]) => {
    // a run that records no value for an F5 lever was made at its official value (runs made before D-387)
    const r = (rec as Record<string, unknown>)[k] ?? (F5_OFFICIAL as Record<string, unknown>)[k];
    return typeof v === "number" ? typeof r === "number" && near(r, v) : r === v;
  });
}
/**
 * D-414: the funnel and lens setting key for a stored run shown on one of its blocks. A run is keyed by its id; an ADU run
 * that holds the all-types block and is shown on its detached ADU benchmark (Kinds of ADU counted: detached only) is a
 * different result from the same run, so it has its own key, the run id with "__detached".
 */
export const DETACHED_SUFFIX = "__detached";
export function f5SettingKey(f: Pick<LeversFile, "blocks">, run: string, scenario: string): string {
  return scenario === "adu_benchmark" && f.blocks[run]?.["adu_all_types"] ? `${run}${DETACHED_SUFFIX}` : run;
}
export function findRun(f: Pick<LeversFile, "runs"> & Partial<Pick<LeversFile, "blocks">>, family: Family, s: Settings, opts: { gridOnly?: boolean; grid?: string[]; scenario?: string } = {}): string | null {
  const want = runKey(family, s);
  // D-387: only runs that hold the scenario asked for (a parking cap run and a missing-middle run can share settings)
  const ids = Object.keys(f.runs).filter((id) => matches(f.runs[id]!.settings, want) && (!opts.gridOnly || opts.grid?.includes(id)) && (!opts.scenario || !f.blocks || !!f.blocks[id]?.[opts.scenario]));
  // the official run when it is one of them (it reproduces the published figures), else the first stored run
  return ids.find((id) => id.startsWith("official_")) ?? ids[0] ?? null;
}

/**
 * D-396 C1: a run may anchor a slider only when every F5 key that is neither the slider nor in the base is at its
 * official value. A key that counts only with another setting is not compared when that setting is off (the opt-out
 * share and seed without an opt-out, the hearing odds without a hearing, the review premium without local review).
 */
export function pinnedOfficial(rec: Settings, base: Settings, lever: string): boolean {
  const r = rec as Record<string, unknown>;
  const val = (k: string) => r[k] ?? (F5_OFFICIAL as Record<string, unknown>)[k];
  return Object.entries(F5_OFFICIAL).every(([k, v]) => {
    if (k === lever || k in base) return true;
    if ((k === "opt_out_share" || k === "opt_out_seed") && val("opt_out") === "none") return true;
    if (k === "relief_odds" && val("by_right") !== "hearing") return true;
    if (k === "design_premium" && val("design_standards") !== "local_review") return true;
    const x = val(k);
    return typeof v === "number" ? typeof x === "number" && near(x, v) : x === v;
  });
}

export interface Estimate { between: [string, string]; /** the slider value at each anchor (D-396 minor 5) */ at: [number, number]; state: Q; counties: Record<string, Q>; districts: Record<"house" | "senate", Record<string, Q>> }
const lerp = (a: Q, b: Q, t: number): Q => [0, 1, 2].map((i) => a[i]! + (b[i]! - a[i]!) * t) as Q;
const familyOf = (lever: string): Family => lever === "fee_cut" || lever === "fee_amount" ? "fee" : lever === "tod_radius" ? "tod" : "adu";
/**
 * The straight line between the two nearest stored runs on either side of a slider setting, for the five-year figures
 * (typical economy). The other settings of the family stay at the value of the runs (ADU: Philadelphia and Pittsburgh
 * covered, no deadline). gridOnly: use the grid runs only (how the held-out error is measured; also what the app uses).
 */
export function interpolate(f: Pick<LeversFile, "runs" | "blocks" | "grid">, lever: string, value: number, scenario: string, opts: { gridOnly?: boolean; base?: Settings } = { gridOnly: true }): Estimate | null {
  const fam = familyOf(lever);
  // D-387: the sliders interpolate between runs at the user's other settings (opts.base, the run key without the slider).
  // D-396 C1: every F5 key outside the base is pinned at its official value, so no run made at another F5 setting (an
  // opt-out, a reach, a fee level, another slider) can anchor this slider's line.
  const base = opts.base ?? (fam === "adu" ? { adu_reach: "covered", adu_clock: "off" } as Settings : {});
  const ok = (id: string) => matches(f.runs[id]!.settings, base) && pinnedOfficial(f.runs[id]!.settings, base, lever);
  const cands = Object.keys(f.runs)
    .filter((id) => (!opts.gridOnly || f.grid.includes(id)) && ok(id) && typeof (f.runs[id]!.settings as Record<string, unknown>)[lever] === "number" && f.blocks[id]?.[scenario])
    .map((id) => ({ id, v: (f.runs[id]!.settings as Record<string, number>)[lever]! }))
    .sort((x, y) => x.v - y.v);
  const lo = [...cands].reverse().find((c) => c.v <= value + 1e-9);
  const hi = cands.find((c) => c.v >= value - 1e-9);
  if (!lo || !hi) return null;
  const t = near(hi.v, lo.v) ? 0 : (value - lo.v) / (hi.v - lo.v);
  const A = f.blocks[lo.id]![scenario]!, B = f.blocks[hi.id]![scenario]!;
  const q = (c: LeverCite | null | undefined) => (c?.q ?? null) as Q | null;
  const counties: Record<string, Q> = {};
  if (A.not_available || B.not_available || A.area_not_available || B.area_not_available) return null; // Paul (2026-11-30): no line through a missing figure
  for (const [g, c] of Object.entries(A.counties)) { const b = q(B.counties[g]), a = q(c); if (a && b) counties[g] = lerp(a, b, t); }
  const districts: Estimate["districts"] = { house: {}, senate: {} };
  for (const ch of ["house", "senate"] as const) for (const [d, x] of Object.entries(A.districts[ch])) { const b = q(B.districts[ch][d]?.added), a = q(x.added); if (a && b) districts[ch][d] = lerp(a, b, t); }
  return { between: [lo.id, hi.id], at: [lo.v, hi.v], state: lerp(q(A.state.added_five_year.typical)!, q(B.state.added_five_year.typical)!, t), counties, districts };
}

/** freeze-5: HB 2185's section 602(d) reading sets the homes allowed per lot by town size. */
export const TIERS_HOMES = "Under HB 2185's section 602(d) reading, the homes allowed per lot are set by town size: 4, 3 or 2. Set \"Only towns above a population, or HB 2185's tiers\" to \"Statewide\" to change them.";
/** D-385: cli/run.ts refuses a hearing or local review on the shared all-types lot ledger. */
export const PROCESS_DETACHED = "A hearing or local design review is modelled on detached ADUs only: the shared lot ledger for every ADU type carries no approval odds, deterrence or review split. Set \"Kinds of ADU counted\" to detached ADUs only.";
/** cli/run.ts refuses the clock with Philadelphia and Pittsburgh covered (bills/definitions/sb1346.json, clause jurisdiction). */
export const CLOCK_REACH = "The 14-day deadline is SB 1346's clause. It amends the Municipalities Planning Code, which is read as not reaching Philadelphia and Pittsburgh, so the model runs it only with those two cities not covered. Set \"Philadelphia and Pittsburgh covered\" to \"Not covered\" to see it.";
/** No stored full run and no straight line for these settings: no figure is shown (the command to make one is offered). */
export const NO_STORED_RUN = "No stored full run for this combination of changes, so no figure is shown. To get one, run the full model at these settings on your computer, or change one lever at a time from the bill's settings.";
export type Resolved =
  | { kind: "official" }
  | { kind: "exact"; run: string; scenario: string; block: LeverBlock; /** D-388: the statewide P50 at the three selection seeds (seed 1 shown) */ seedSpread?: { p50: number[]; runs: string[] } }
  | { kind: "approximate"; lever: LeverId; value: number; scenario: string; estimate: Estimate; error: LeversFile["emulator"][string] | null; nearest: { run: string; value: number }[] }
  | { kind: "none"; reason: string };

export function resolveLevers(f: LeversFile, policy: PolicyId, user: Settings): Resolved {
  const p = POLICY_LEVERS[policy];
  if (!p || !p.family || ledger(policy, user).length === 0) return { kind: "official" };
  const s = effectiveSettings(policy, user);
  const processOn = s.by_right === "hearing" || s.design_standards === "local_review";
  if (p.family === "adu" && processOn && s.adu_types !== "detached") return { kind: "none", reason: PROCESS_DETACHED };
  const scenario = p.family === "adu" && s.adu_types === "detached" ? "adu_benchmark" : p.scenario;
  if (p.family === "adu" && s.adu_clock === "on" && s.adu_reach === "covered") return { kind: "none", reason: CLOCK_REACH };
  if (s.reach_population === "hb2185" && policy !== "hb2185") return { kind: "none", reason: "HB 2185 section 602(d)'s tiers are that bill's own reach; they apply to HB 2185 only." };
  // freeze-5: under section 602(d) the homes allowed per lot are set by town size (4, 3 or 2), so that lever moves only
  // with the bill applied in every municipality
  if (policy === "hb2185" && s.reach_population === "hb2185" && s.homes_per_lot !== 4) return { kind: "none", reason: TIERS_HOMES };
  const run = findRun(f, p.family, s, { scenario });
  if (run && f.blocks[run]?.[scenario]) {
    const block = f.blocks[run]![scenario]!;
    if (s.opt_out && s.opt_out !== "none") {
      const seeds = [1, 2, 3].map((sd) => findRun(f, p.family!, { ...s, opt_out_seed: sd }, { scenario })).filter((x): x is string => !!x);
      const p50 = seeds.map((id) => ((f.blocks[id]![scenario]!.state.added_five_year.typical!.q as Q)[1]));
      return { kind: "exact", run, scenario, block, ...(seeds.length === 3 ? { seedSpread: { p50, runs: seeds } } : {}) };
    }
    return { kind: "exact", run, scenario, block };
  }
  const slider = SLIDERS.find((k) => k in runKey(p.family!, s) && s[k] !== p.official[k]) ?? SLIDERS.find((k) => k in runKey(p.family!, s));
  if (slider) {
    const fam = p.family;
    const gated = GATED.includes(slider);
    if (gated && !(f.emulator[slider] as { thresholds_pass?: boolean } | undefined)?.thresholds_pass) {
      return { kind: "none", reason: "Between stored settings the straight-line estimate is shown only when it passed both emulator checks on held-out full runs; it did not, so only the stored settings are available." };
    }
    // D-396 C1: every slider interpolates at the policy's run key without the slider (other F5 keys pinned official)
    const key = runKey(fam, s);
    delete (key as Record<string, unknown>)[slider];
    const value = Number(s[slider]);
    const est = interpolate(f, slider, value, scenario, { gridOnly: true, base: key });
    if (est) {
      // D-396 minor 5: each anchor's value as the line read it, so no anchor shows blank
      const nearest = est.between.map((id, i) => ({ run: id, value: est.at[i]! }));
      return { kind: "approximate", lever: slider, value, scenario, estimate: est, error: f.emulator[slider] ?? null, nearest };
    }
  }
  // Paul (2026-11-30): where the scenario has no figure (rail stop data missing), say so rather than "no stored run"
  const na = Object.values(f.blocks).map((b) => b[scenario]).find((b) => b?.not_available || b?.area_not_available);
  if (na) return { kind: "none", reason: (na.not_available ?? na.area_not_available)! };
  return { kind: "none", reason: NO_STORED_RUN };
}

/**
 * D-396 M3: the opt-out share is measured on single-family detached lots in every scenario (one definition). Fee and
 * parking results fall faster than the share because large cities hold far more of all homes than of detached lots.
 * The example: at a 25% share, how far the statewide median falls under each, across both opt-out forms and the three
 * choices of towns (stored runs on the current-law base). Null when the runs are not in the file.
 */
/** D-396 M4: shown with any opt-out result in a district view (in plain words: the E-181 spread is not applied there). */
export const OPT_DISTRICT_NOTE = "District ranges are narrower here because the spread for where homes are built is not applied in counties with towns that opt out (what-if setting).";
export const OPT_SHARE_DEFINITION = "The opt-out share is the share of single-family detached lots in towns that opt out, the same measure in every policy. Fee and parking results fall faster than that share, because large cities hold far more of all homes than of detached lots.";
export function optOutShareExample(f: Pick<LeversFile, "blocks">): { scenario: "fee_benchmark" | "parking_benchmark"; low: number; high: number }[] | null {
  const out: { scenario: "fee_benchmark" | "parking_benchmark"; low: number; high: number }[] = [];
  for (const scenario of ["fee_benchmark", "parking_benchmark"] as const) {
    const base = (f.blocks.official_current?.[scenario]?.state.added_five_year.typical?.q as Q | undefined)?.[1];
    const falls = (["no_floor", "floor"] as const).flatMap((m) => [1, 2, 3].map((sd) => (f.blocks[`f5_opt_${m}_0p25_s${sd}_current`]?.[scenario]?.state.added_five_year.typical?.q as Q | undefined)?.[1]));
    if (!base || falls.some((x) => x === undefined)) return null;
    const pc = falls.map((x) => 1 - x! / base);
    out.push({ scenario, low: Math.min(...pc), high: Math.max(...pc) });
  }
  return out;
}

/**
 * D-396 M2: for an opt-out result, the area in view's median added homes at the three selection seeds (seed 1 shown),
 * and the area's largest town when the shown seed's choice opted it out. Null without an opt-out or a seed missing.
 */
export function optOutView(f: LeversFile, r: Resolved, geo: Geo): { p50: number[]; largestOut: string | null } | null {
  if (r.kind !== "exact" || !r.seedSpread) return null;
  const at = (id: string): number | null => {
    const b = f.blocks[id]?.[r.scenario];
    if (!b) return null;
    const c = geo.kind === "state" || !geo.id ? b.state.added_five_year.typical : geo.kind === "county" ? b.counties[geo.id] : b.districts[geo.kind]?.[geo.id]?.added;
    return c ? (c.q as Q)[1] : null;
  };
  const p50 = r.seedSpread.runs.map(at);
  if (p50.some((x) => x === null)) return null;
  const t = f.opt_out_towns;
  const town = !t ? null : geo.kind === "state" || !geo.id ? t.largest.state : t.largest[geo.kind][geo.id] ?? null;
  return { p50: p50 as number[], largestOut: town && t!.opted_out[r.run]?.includes(town.muni) ? town.name : null };
}

/**
 * The workspace extract with the policy's figures replaced by the lever result, so every panel reads the same figures
 * through lib/workspace.ts forecastFor. Exact: cites of the stored run (state by year and five-year under each economy;
 * counties and districts five-year, typical). Approximate: five-year figures only, marked as estimates in their cite.
 */
export function overlayWorkspace(w: WorkspaceFile, f: LeversFile, policy: PolicyId, r: Resolved): WorkspaceFile {
  if (r.kind === "official") return w;
  const runs = { ...w.runs };
  const est = (q: Q, what: string): Cite => ({ run: "estimate", ptr: what, q: q.map((v) => Math.round(v)) as Q });
  let state: WorkspaceFile["state"]["policy"][string];
  const counties: Record<string, PolicyCites> = {};
  const districts: Record<"house" | "senate", Record<string, PolicyCites>> = { house: {}, senate: {} };
  // Paul (2026-11-30): a block or area with no figure (rail stop data missing) carries the reason, never a 0
  const naP = (w: string): PolicyCites => ({ added_five_year: {}, added_by_year: null, with_policy_by_year: null, with_policy_five_year: null, not_available: w });
  if (r.kind === "none") {
    // demofix: changed settings with no stored run and no straight line show no figure anywhere (never the official
    // figure under a "your assumptions" label); the reason stands in place of every number. A not_available text has no
    // closing full stop (the sentences that quote it add their own), so a reason written as a sentence drops its own:
    // otherwise two lever changes with no stored run end a sentence in two full stops (D-550 follow-up)
    const why = r.reason.replace(/\.$/, "");
    state = { added_by_year: {}, with_policy_by_year: {}, added_five_year: {}, with_policy_five_year: {}, not_available: why };
    for (const g of Object.keys(w.counties)) counties[g] = naP(why);
    for (const ch of ["house", "senate"] as const) for (const d of Object.keys(w.districts[ch])) districts[ch][d] = naP(why);
  } else if (r.kind === "exact") {
    const rec = f.runs[r.run]!;
    runs[r.run] = { path: rec.path, run_id: rec.run_id, sha256: rec.sha256, command: rec.command };
    const why = (c: LeverCite | null) => (r.block.not_available ?? (c ? undefined : r.block.area_not_available));
    state = r.block.not_available ? { added_by_year: {}, with_policy_by_year: {}, added_five_year: {}, with_policy_five_year: {}, not_available: r.block.not_available } : r.block.state as never;
    for (const [g, c] of Object.entries(r.block.counties)) { const w = why(c); counties[g] = w ? naP(w) : { added_five_year: { typical: c }, added_by_year: null, with_policy_by_year: null, with_policy_five_year: null }; }
    for (const ch of ["house", "senate"] as const) for (const [d, x] of Object.entries(r.block.districts[ch])) { const w = why(x.added); districts[ch][d] = w ? { ...naP(w), reached: false } : { reached: x.reached, added_five_year: { typical: x.added }, added_by_year: null, with_policy_by_year: null, with_policy_five_year: null }; }
  } else {
    const what = `estimate: straight line between stored runs ${r.estimate.between.join(" and ")} (${f.runs[r.estimate.between[0]]!.run_id}, ${f.runs[r.estimate.between[1]]!.run_id})`;
    state = { added_by_year: {}, with_policy_by_year: {}, added_five_year: { typical: est(r.estimate.state, what) }, with_policy_five_year: {} };
    for (const [g, q] of Object.entries(r.estimate.counties)) counties[g] = { added_five_year: { typical: est(q, what) }, added_by_year: null, with_policy_by_year: null, with_policy_five_year: null };
    for (const ch of ["house", "senate"] as const) for (const [d, q] of Object.entries(r.estimate.districts[ch])) districts[ch][d] = { reached: q[2] > 0, added_five_year: { typical: est(q, what) }, added_by_year: null, with_policy_by_year: null, with_policy_five_year: null };
  }
  const out: WorkspaceFile = {
    ...w, runs,
    state: { ...w.state, policy: { ...w.state.policy, [policy]: state } },
    counties: Object.fromEntries(Object.entries(w.counties).map(([g, c]) => [g, { ...c, policy: { ...c.policy, [policy]: counties[g] ?? { added_five_year: {}, added_by_year: null, with_policy_by_year: null, with_policy_five_year: null } } }])),
    districts: Object.fromEntries((["house", "senate"] as const).map((ch) => [ch, Object.fromEntries(Object.entries(w.districts[ch]).map(([d, x]) => [d, { ...x, policy: { ...x.policy, [policy]: districts[ch][d] ?? { added_five_year: {}, added_by_year: null, with_policy_by_year: null, with_policy_five_year: null } } }]))])) as WorkspaceFile["districts"],
  };
  return out;
}

/** D-400: the what-if lines of their own (min_lot_size, single_stair): the stored full run at the setting, statewide
 *  and by county, never added to a headline. Null at the official setting or with no stored run. */
export const SEPARATE_LINES: { lever: "min_lot_size" | "single_stair"; scenario: string; run: (v: string) => string; label: (v: string) => string }[] = [
  { lever: "min_lot_size", scenario: "lot_size_cap_scenario", run: (v) => `f5_min_lot_size_${v}`, label: (v) => `Minimum lot size capped at ${Number(v).toLocaleString("en-US")} sq ft (what-if)` },
  { lever: "single_stair", scenario: "single_stair_scenario", run: (v) => `f5_single_stair_${v}`, label: (v) => `Single-stair buildings allowed to ${v} stories (what-if)` },
];
export function separateLines(f: Pick<LeversFile, "runs" | "blocks">, user: Settings): { lever: string; label: string; run: string; block: LeverBlock }[] {
  const out: { lever: string; label: string; run: string; block: LeverBlock }[] = [];
  for (const l of SEPARATE_LINES) {
    const v = user[l.lever];
    if (!v || v === F5_OFFICIAL[l.lever]) continue;
    const id = l.run(v), block = f.blocks[id]?.[l.scenario];
    if (f.runs[id] && block) out.push({ lever: l.lever, label: l.label(v), run: id, block });
  }
  return out;
}

/** The plain line that marks a changed result everywhere it appears. */
export const YOUR_ASSUMPTIONS = "Your assumptions";
export function resultLabel(r: Resolved): string {
  if (r.kind === "official") return "Official figures: published runs, no assumption changed";
  if (r.kind === "exact") return "Your assumptions: a full model run at your settings (untested combination)";
  if (r.kind === "approximate") return "Your assumptions: approximate, a straight line between two full model runs (untested combination)";
  return "Your assumptions: no stored full run for this combination of changes";
}

/** The exact command that runs the full model at these settings (the Phase G live path at the production draw count). */
export function commandFor(policy: PolicyId, user: Settings): string | null {
  const p = POLICY_LEVERS[policy];
  if (!p?.family) return null;
  const s = effectiveSettings(policy, user);
  const f: string[] = ["--state 42 --live --draws 5000 --economy typical"];
  if (p.family === "adu") {
    if (s.adu_reach === "excluded") f.push("--exclude-places 4260000:42101,4261000:42003");
    if (s.adu_clock === "on") f.push("--approval-clock pa_sb1346");
    f.push("--adu-headline all_types");
    if (s.adu_min_size !== 600) f.push(`--set adu_min_size_sqft=${s.adu_min_size}`);
  } else if (p.family === "mm") {
    if (s.homes_per_lot !== 6) f.push(`--set middle_max_units=${s.homes_per_lot}`);
    if (s.mm_parking === "none") f.push("--middle-parking market");
  } else if (p.family === "fee") {
    if (s.fee_cut !== 0.5) f.push(`--set fee_cut_share=${s.fee_cut}`);
    if (s.fee_amount !== undefined && s.fee_amount !== F5_OFFICIAL.fee_amount) f.push(`--set fee_baseline_per_unit_usd=${s.fee_amount}`);
  } else if (p.family === "tod") {
    if (s.tod_radius !== 0.5) f.push(`--set tod_radius_miles=${s.tod_radius}`);
    if (s.tod_frequency !== undefined && s.tod_frequency !== F5_OFFICIAL.tod_frequency) f.push(`--tod-stops ${s.tod_frequency}`);
  }
  // D-387: the F5 lever flags, each only away from its official value (cli/run.ts treats an official value as absent)
  const flag = (k: LeverId, name: string, v: (x: never) => string = (x) => String(x)) => { if (s[k] !== undefined && s[k] !== F5_OFFICIAL[k]) f.push(`--${name} ${v(s[k] as never)}`); };
  if (p.family === "adu" && s.adu_types === "detached" && (s.by_right === "hearing" || s.design_standards === "local_review")) {
    const i = f.indexOf("--adu-headline all_types"); if (i >= 0) f.splice(i, 1);
  }
  flag("adu_per_lot", "adu-per-lot");
  flag("owner_occupancy", "owner-occupancy", (x: string) => x.replace("_", "-"));
  flag("setbacks", "setbacks", (x: string) => x.replace("_", "-"));
  flag("max_stories", "max-stories");
  if (p.family === "parking" || s.mm_parking === "none") flag("parking_per_home", "parking-cap");
  flag("reach_population", "reach-population");
  flag("by_right", "by-right");
  if (s.by_right === "hearing") f.push(`--relief-odds ${s.relief_odds ?? F5_OFFICIAL.relief_odds}`);
  flag("design_standards", "design-standards");
  if (s.opt_out && s.opt_out !== "none") {
    f.push(`--opt-out ${s.opt_out.replace("_", "-")}`);
    if (s.opt_out_share !== undefined && s.opt_out_share !== F5_OFFICIAL.opt_out_share) f.push(`--opt-out-share ${s.opt_out_share}`);
    f.push(`--opt-out-seed ${s.opt_out_seed ?? 1}`);
  }
  if (s.design_standards === "local_review") f.push(`--design-premium ${s.design_premium ?? F5_OFFICIAL.design_premium}`);
  return `make setup && make data-live && node cli/run.ts ${f.join(" ")}`;
}
