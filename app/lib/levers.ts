/**
 * Policy levers (docs/GLASSBOX-DASHBOARD-SPEC.md Section 7; Phase F): the lever list, which ones the model can move
 * today, the stored full runs behind each setting, and the straight-line estimate between two stored settings.
 *
 * What: LEVER_GROUPS lists every lever the spec names, each with what it does in plain words, its official setting and
 *       source, how well tested it is, and its status: "live" (stored full runs exist, app/public/bundles/pa/levers.json),
 *       or "coming later" with the reason and whether it needs a model change. OPTIONS lists the "options shown to
 *       increase likely homes"; none has a response estimate from published evidence in the model yet, so each reads
 *       "not yet available". resolveLevers turns a policy and the user's settings into:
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
import type { Cite, PolicyCites, PolicyId, WorkspaceFile } from "./workspace.ts";

export type Q = [number, number, number];
export interface LeverCite { run: string; ptr: string; q: Q | Q[] }
type Five = Partial<Record<Economy, LeverCite | null>>;
export interface LeverBlock {
  state: { added_by_year: Five; with_policy_by_year: Five; added_five_year: Five; with_policy_five_year: Five };
  counties: Record<string, LeverCite>;
  districts: Record<"house" | "senate", Record<string, { reached: boolean; added: LeverCite }>>;
  /** The 14-day approval clock's separate line (never added to the headline). */
  approval_clock?: LeverCite;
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
}
export type LeverId = keyof Settings;
export interface LeverRunRecord { path: string; run_id: string; sha256: string; command: string; held_out: boolean; settings: Settings }
export interface EmulatorCheck {
  run: string; value: number; scenario: string; between: [string, string];
  full_state: Q; estimate_state: Q; rel_error_state: Q;
  county_p50_median_abs_error: number; county_p50_max_abs_error: number;
}
export interface LeversFile {
  schema_version: string; about: string; decision: string; model_code_sha256: string; draws: number;
  grid: string[]; held_out: string[]; official: string[];
  runs: Record<string, LeverRunRecord>;
  blocks: Record<string, Record<string, LeverBlock>>;
  emulator: Record<string, { lever: string; checks: EmulatorCheck[]; max_abs_rel_error_state: Q }>;
}

// ---------------------------------------------------------------- stored runs and their settings

const MM = (n: number, p: "required" | "none"): Settings => ({ homes_per_lot: n, mm_parking: p });
const ADU = (size: number, reach: "covered" | "excluded", clock: "off" | "on"): Settings => ({ adu_min_size: size, adu_reach: reach, adu_clock: clock });
/** The settings each stored run was made at (app/scripts/lever-grid.ts holds the flags). */
export const LEVER_RUN_SETTINGS: Record<string, Settings> = {
  official_current: { ...MM(6, "required"), fee_cut: 0.5, tod_radius: 0.5 },
  official_hb2186: ADU(600, "covered", "off"),
  official_sb1346: ADU(600, "excluded", "on"),
  official_hb2185: MM(4, "none"),
  ...Object.fromEntries([2, 3, 4, 5].map((u) => [`mm_u${u}_required`, MM(u, "required")])),
  ...Object.fromEntries([2, 3, 5, 6].map((u) => [`mm_u${u}_market`, MM(u, "none")])),
  ...Object.fromEntries([0.1, 0.25, 0.4, 0.6, 0.75, 0.9, 1].map((s) => [`fee_cut_${Math.round(s * 100)}`, { fee_cut: s }])),
  ...Object.fromEntries([0.25, 0.35, 0.65, 0.75].map((r) => [`tod_r${Math.round(r * 100)}`, { tod_radius: r }])),
  ...Object.fromEntries([400, 500, 800, 900, 1000].map((s) => [`adu_min_${s}`, ADU(s, "covered", "off")])),
  adu_reach_out_noclock: ADU(600, "excluded", "off"),
};

type Family = "adu" | "mm" | "fee" | "tod";
export interface PolicyLevers { family: Family | null; scenario: string; official: Settings; levers: LeverId[] }
/** Each workspace policy's levers and official settings (the bill text or the contest benchmark definition). */
export const POLICY_LEVERS: Partial<Record<PolicyId, PolicyLevers>> = {
  hb2186: { family: "adu", scenario: "adu_all_types", official: { ...ADU(600, "covered", "off"), adu_types: "all" }, levers: ["adu_types", "adu_min_size", "adu_reach", "adu_clock"] },
  sb1346: { family: "adu", scenario: "adu_all_types", official: { ...ADU(600, "excluded", "on"), adu_types: "all" }, levers: ["adu_types", "adu_min_size", "adu_reach", "adu_clock"] },
  hb2185: { family: "mm", scenario: "missing_middle_benchmark", official: MM(4, "none"), levers: ["homes_per_lot", "mm_parking"] },
  middle: { family: "mm", scenario: "missing_middle_benchmark", official: MM(6, "required"), levers: ["homes_per_lot", "mm_parking"] },
  fees: { family: "fee", scenario: "fee_benchmark", official: { fee_cut: 0.5 }, levers: ["fee_cut"] },
  fees_documented: { family: "fee", scenario: "fee_companion_documented_fees", official: { fee_cut: 0.5 }, levers: ["fee_cut"] },
  tod: { family: "tod", scenario: "tod_benchmark", official: { tod_radius: 0.5 }, levers: ["tod_radius"] },
  hb2155: { family: null, scenario: "parking_benchmark", official: {}, levers: [] },
};

// ---------------------------------------------------------------- the lever list (spec Section 7)

export type LeverStatus = "live" | "coming later";
export interface LeverDef {
  id: string;
  group: "What's allowed" | "Costs and requirements" | "Where it applies" | "Process";
  label: string;
  plain: string;
  status: LeverStatus;
  /** Live levers: the control. */
  control?: { lever: LeverId; kind: "slider"; min: number; max: number; step: number; unit: string; format: (v: number) => string } |
    { lever: LeverId; kind: "choice"; options: { value: string; label: string }[] };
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
  { id: "adu_per_lot", group: "What's allowed", label: "ADUs per lot (0, 1 or 2)", plain: "How many ADUs one lot may have.", status: "coming later", source: "Contest ADU definition: one per lot", evidence: "untested",
    why: "The model counts one ADU per lot. A second ADU per lot needs a model change.", modelChange: true },
  { id: "owner_occupancy", group: "What's allowed", label: "Owner must live on site", plain: "Whether the owner must live in the house or the ADU.", status: "coming later", source: "HB 2186 and SB 1346 bar towns from requiring it (ADU bills)", evidence: "untested",
    why: "The model applies owner-occupancy rules to current local ADU law only; a switch for a bill needs a model change.", modelChange: true },
  { id: "homes_per_lot", group: "What's allowed", label: "Homes allowed per lot", plain: "How many homes a single-family lot may hold (2 to 6).", status: "live",
    control: { lever: "homes_per_lot", kind: "slider", min: 2, max: 6, step: 1, unit: "homes", format: (v) => `${v} homes` },
    source: "HB 2185: up to 4; contest missing-middle definition: 2 to 6", evidence: "limited evidence: the missing-middle result likely runs high (see the caveats)",
    caveat: "Settings of 4, 5 and 6 give nearly the same result: the rate is applied with homes per project held fixed, so the model has almost no response to building size there. Local standards (lot size, setbacks, lot coverage, height and the building code) are assumed not to bind, so no setting is checked against what fits on a lot." },
  { id: "max_stories", group: "What's allowed", label: "Maximum stories", plain: "The height limit for these buildings.", status: "coming later", source: "Contest missing-middle definition: 3 stories", evidence: "untested",
    why: "The height limit is recorded but not used in the calculation; using it needs a model change.", modelChange: true },
  { id: "min_lot_size", group: "What's allowed", label: "Minimum lot size", plain: "The smallest lot a home may sit on.", status: "coming later", source: "No Pennsylvania bill in the library sets one", evidence: "untested",
    why: "Modeled for other states' laws as a separate line; no Pennsylvania setting or stored full runs yet (no model change needed).", modelChange: false },
  { id: "setbacks", group: "What's allowed", label: "Setbacks and lot coverage", plain: "How far buildings sit from lot lines and how much of the lot they cover.", status: "coming later", source: "Contest definition: assumed not to bind", evidence: "untested",
    why: "The model assumes these do not bind; a setting needs a model change.", modelChange: true },
  { id: "single_stair", group: "What's allowed", label: "Single-stair buildings", plain: "Small apartment buildings with one stairway.", status: "coming later", source: "Modeled for New Hampshire's SB 282 (cost saving only)", evidence: "untested",
    why: "No Pennsylvania definition or stored full runs yet (no model change needed for a Pennsylvania definition in the lever file).", modelChange: false },
  { id: "mm_parking", group: "Costs and requirements", label: "Parking minimums for these homes", plain: "Whether towns may still require parking spaces for duplexes to sixplexes. Without a minimum, builders still add the spaces lenders and tenants want.", status: "live",
    control: { lever: "mm_parking", kind: "choice", options: [{ value: "required", label: "Current minimums stay" }, { value: "none", label: "No parking minimum" }] },
    source: "HB 2185: no parking minimums; contest missing-middle definition: current rules", evidence: "limited evidence: the parking response comes from Buffalo and Seattle studies",
    caveat: COST_RESPONSE_NOTE },
  { id: "parking_per_home", group: "Costs and requirements", label: "Parking per home (0, 0.5, 1 or 2)", plain: "A cap on how many spaces a town may require per home.", status: "coming later", source: "Parking benchmark and HB 2155: no minimum", evidence: "untested",
    why: "The parking calculation either keeps minimums or removes them; a partial cap needs a model change.", modelChange: true },
  { id: "fee_cut", group: "Costs and requirements", label: "Size of the fee cut", plain: "How much of the development fees per home are cut.", status: "live",
    control: { lever: "fee_cut", kind: "slider", min: 0.1, max: 1, step: 0.05, unit: "", format: pct },
    source: "Contest fee definition: 50% of $50,000 per home", evidence: "limited evidence: one past fee reform scored inside its range",
    caveat: COST_RESPONSE_NOTE },
  { id: "fee_amount", group: "Costs and requirements", label: "Fees per home before the cut", plain: "The fee level the cut applies to.", status: "coming later", source: "Contest fee definition: $50,000 per home", evidence: "untested",
    why: "Fixed at the contest's $50,000 in this version; no stored full runs at other amounts yet (no model change needed).", modelChange: false },
  { id: "adu_clock", group: "Costs and requirements", label: "Approval deadline (14 days, deemed approved)", plain: "A town must decide an ADU permit within 14 days or it is approved. Shown as its own line, never added to the headline.", status: "live",
    control: { lever: "adu_clock", kind: "choice", options: [{ value: "off", label: "No deadline" }, { value: "on", label: "14-day deadline" }] },
    source: "SB 1346's 14-day clause", evidence: "untested: no past reform scored for approval deadlines" },
  { id: "adu_reach", group: "Where it applies", label: "Philadelphia and Pittsburgh covered", plain: "Whether the ADU rules reach Philadelphia and Pittsburgh.", status: "live",
    control: { lever: "adu_reach", kind: "choice", options: [{ value: "covered", label: "Covered" }, { value: "excluded", label: "Not covered" }] },
    source: "HB 2186 covers them; SB 1346 is read as not covering them (a question for counsel)", evidence: "rule: a reading of the bill text" },
  { id: "reach_population", group: "Where it applies", label: "Only towns above a population, or chosen counties", plain: "Limit the policy to larger towns or to some counties.", status: "coming later", source: "Statewide in every library bill", evidence: "untested",
    why: "The model can leave out any list of places, but no stored full runs exist for other lists yet (no model change needed).", modelChange: false },
  { id: "tod_radius", group: "Where it applies", label: "Distance from a major transit stop", plain: "How far from a rail stop or frequent bus stop the higher density applies.", status: "live",
    control: { lever: "tod_radius", kind: "slider", min: 0.25, max: 0.75, step: 0.05, unit: "mile", format: (v) => `${v.toFixed(2)} mile` },
    source: "Glassbox's definition: half a mile, the most common radius in state laws", evidence: "limited evidence: no past transit-oriented reform scored" },
  { id: "tod_frequency", group: "Where it applies", label: "Transit frequency that counts", plain: "How often buses must run for a stop to count.", status: "coming later", source: "Rail stops and buses every 15 minutes or better", evidence: "untested",
    why: "Changing the frequency rule needs the stop table rebuilt from the transit data; no model change.", modelChange: false },
  { id: "opt_out", group: "Where it applies", label: "Local opt-out and the floor clause", plain: "Whether towns may opt out, and the minimum they must allow.", status: "coming later", source: "Not in the library bills as read", evidence: "untested",
    why: "Needs a model change.", modelChange: true },
  { id: "by_right", group: "Process", label: "By right or a relief path", plain: "Whether approval is automatic or needs a hearing, with approval rates from evidence.", status: "coming later", source: "Library bills: by right", evidence: "untested",
    why: "The model treats allowed homes as by right; a relief path with its odds needs a model change.", modelChange: true },
  { id: "design_standards", group: "Process", label: "Objective design standards", plain: "Clear, written design rules instead of case-by-case review.", status: "coming later", source: "Not in the model", evidence: "untested",
    why: "Needs a model change.", modelChange: true },
];

export interface OptionDef { id: string; label: string; plain: string; status: "not yet available"; why: string; evidence: string; cost: string }
const NO_ESTIMATE = "No response estimate from published evidence and no real program cost are in the model yet.";
/** Options shown to increase likely homes (spec Section 7): none is estimated yet. */
export const OPTIONS: OptionDef[] = [
  { id: "adu_grants", label: "Homeowner ADU grants or low-interest loans", plain: "Public money that lowers what an owner pays to build an ADU.", status: "not yet available", why: NO_ESTIMATE, evidence: "not yet available", cost: "not yet available" },
  { id: "tax_abatement", label: "Tax abatements", plain: "Lower property taxes on new homes for a set period (for example LERTA in Pennsylvania).", status: "not yet available", why: NO_ESTIMATE, evidence: "not yet available", cost: "not yet available" },
  { id: "residential_code", label: "3 and 4 unit buildings under the residential code", plain: "Build small multi-home buildings under the house code instead of the commercial code.", status: "not yet available", why: NO_ESTIMATE, evidence: "not yet available", cost: "not yet available" },
  { id: "preapproved_plans", label: "Pre-approved plans", plain: "Ready-made building plans a town approves in advance.", status: "not yet available", why: NO_ESTIMATE, evidence: "not yet available", cost: "not yet available" },
];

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
      if (Number.isFinite(n) && n >= d.control.min - 1e-9 && n <= d.control.max + 1e-9) (out as Record<string, unknown>)[k!] = n;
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

const SLIDERS: LeverId[] = ["fee_cut", "tod_radius", "adu_min_size"];
const near = (x: number, y: number) => Math.abs(x - y) < 1e-9;
/** The settings that pick a stored run for a family (the ADU kinds lever reads another scenario of the same run). */
function runKey(family: Family, s: Settings): Settings {
  if (family === "adu") return { adu_min_size: s.adu_min_size, adu_reach: s.adu_reach, adu_clock: s.adu_clock };
  if (family === "mm") return { homes_per_lot: s.homes_per_lot, mm_parking: s.mm_parking };
  if (family === "fee") return { fee_cut: s.fee_cut };
  return { tod_radius: s.tod_radius };
}
function matches(rec: Settings, want: Settings): boolean {
  return Object.entries(want).every(([k, v]) => {
    const r = (rec as Record<string, unknown>)[k];
    return typeof v === "number" ? typeof r === "number" && near(r, v) : r === v;
  });
}
export function findRun(f: Pick<LeversFile, "runs">, family: Family, s: Settings, opts: { gridOnly?: boolean; grid?: string[] } = {}): string | null {
  const want = runKey(family, s);
  const ids = Object.keys(f.runs).filter((id) => matches(f.runs[id]!.settings, want) && (!opts.gridOnly || opts.grid?.includes(id)));
  // the official run when it is one of them (it reproduces the published figures), else the first stored run
  return ids.find((id) => id.startsWith("official_")) ?? ids[0] ?? null;
}

export interface Estimate { between: [string, string]; state: Q; counties: Record<string, Q>; districts: Record<"house" | "senate", Record<string, Q>> }
const lerp = (a: Q, b: Q, t: number): Q => [0, 1, 2].map((i) => a[i]! + (b[i]! - a[i]!) * t) as Q;
const familyOf = (lever: string): Family => lever === "fee_cut" ? "fee" : lever === "tod_radius" ? "tod" : "adu";
/**
 * The straight line between the two nearest stored runs on either side of a slider setting, for the five-year figures
 * (typical economy). The other settings of the family stay at the value of the runs (ADU: Philadelphia and Pittsburgh
 * covered, no deadline). gridOnly: use the grid runs only (how the held-out error is measured; also what the app uses).
 */
export function interpolate(f: Pick<LeversFile, "runs" | "blocks" | "grid">, lever: string, value: number, scenario: string, opts: { gridOnly?: boolean } = { gridOnly: true }): Estimate | null {
  const fam = familyOf(lever);
  const base = fam === "adu" ? { adu_reach: "covered", adu_clock: "off" } as Settings : {};
  const cands = Object.keys(f.runs)
    .filter((id) => (!opts.gridOnly || f.grid.includes(id)) && matches(f.runs[id]!.settings, base) && typeof (f.runs[id]!.settings as Record<string, unknown>)[lever] === "number" && f.blocks[id]?.[scenario])
    .map((id) => ({ id, v: (f.runs[id]!.settings as Record<string, number>)[lever]! }))
    .sort((x, y) => x.v - y.v);
  const lo = [...cands].reverse().find((c) => c.v <= value + 1e-9);
  const hi = cands.find((c) => c.v >= value - 1e-9);
  if (!lo || !hi) return null;
  const t = near(hi.v, lo.v) ? 0 : (value - lo.v) / (hi.v - lo.v);
  const A = f.blocks[lo.id]![scenario]!, B = f.blocks[hi.id]![scenario]!;
  const q = (c: LeverCite | null | undefined) => (c?.q ?? null) as Q | null;
  const counties: Record<string, Q> = {};
  for (const [g, c] of Object.entries(A.counties)) { const b = q(B.counties[g]); if (b) counties[g] = lerp(q(c)!, b, t); }
  const districts: Estimate["districts"] = { house: {}, senate: {} };
  for (const ch of ["house", "senate"] as const) for (const [d, x] of Object.entries(A.districts[ch])) { const b = q(B.districts[ch][d]?.added); if (b) districts[ch][d] = lerp(q(x.added)!, b, t); }
  return { between: [lo.id, hi.id], state: lerp(q(A.state.added_five_year.typical)!, q(B.state.added_five_year.typical)!, t), counties, districts };
}

/** cli/run.ts refuses the clock with Philadelphia and Pittsburgh covered (bills/definitions/sb1346.json, clause jurisdiction). */
export const CLOCK_REACH = "The 14-day deadline is SB 1346's clause. It amends the Municipalities Planning Code, which is read as not reaching Philadelphia and Pittsburgh, so the model runs it only with those two cities not covered. Set \"Philadelphia and Pittsburgh covered\" to \"Not covered\" to see it.";
export type Resolved =
  | { kind: "official" }
  | { kind: "exact"; run: string; scenario: string; block: LeverBlock }
  | { kind: "approximate"; lever: LeverId; value: number; scenario: string; estimate: Estimate; error: LeversFile["emulator"][string] | null; nearest: { run: string; value: number }[] }
  | { kind: "none"; reason: string };

export function resolveLevers(f: LeversFile, policy: PolicyId, user: Settings): Resolved {
  const p = POLICY_LEVERS[policy];
  if (!p || !p.family || ledger(policy, user).length === 0) return { kind: "official" };
  const s = effectiveSettings(policy, user);
  const scenario = p.family === "adu" && s.adu_types === "detached" ? "adu_benchmark" : p.scenario;
  if (p.family === "adu" && s.adu_clock === "on" && s.adu_reach === "covered") return { kind: "none", reason: CLOCK_REACH };
  const run = findRun(f, p.family, s);
  if (run && f.blocks[run]?.[scenario]) return { kind: "exact", run, scenario, block: f.blocks[run]![scenario]! };
  const slider = SLIDERS.find((k) => k in runKey(p.family!, s) && s[k] !== p.official[k]) ?? SLIDERS.find((k) => k in runKey(p.family!, s));
  if (slider) {
    const others = { ...s, [slider]: p.official[slider] } as Settings;
    const fam = p.family;
    const baseOk = fam !== "adu" || (others.adu_reach === "covered" && others.adu_clock === "off");
    const value = Number(s[slider]);
    const est = baseOk ? interpolate(f, slider, value, scenario, { gridOnly: true }) : null;
    if (est) {
      const nearest = est.between.map((id) => ({ run: id, value: (f.runs[id]!.settings as Record<string, number>)[slider]! }));
      return { kind: "approximate", lever: slider, value, scenario, estimate: est, error: f.emulator[slider] ?? null, nearest };
    }
  }
  return { kind: "none", reason: "No stored full run for this combination of changes. Change one lever at a time from the bill's settings, or reset to official." };
}

/**
 * The workspace extract with the policy's figures replaced by the lever result, so every panel reads the same figures
 * through lib/workspace.ts forecastFor. Exact: cites of the stored run (state by year and five-year under each economy;
 * counties and districts five-year, typical). Approximate: five-year figures only, marked as estimates in their cite.
 */
export function overlayWorkspace(w: WorkspaceFile, f: LeversFile, policy: PolicyId, r: Resolved): WorkspaceFile {
  if (r.kind === "official" || r.kind === "none") return w;
  const runs = { ...w.runs };
  const est = (q: Q, what: string): Cite => ({ run: "estimate", ptr: what, q: q.map((v) => Math.round(v)) as Q });
  let state: WorkspaceFile["state"]["policy"][string];
  const counties: Record<string, PolicyCites> = {};
  const districts: Record<"house" | "senate", Record<string, PolicyCites>> = { house: {}, senate: {} };
  if (r.kind === "exact") {
    const rec = f.runs[r.run]!;
    runs[r.run] = { path: rec.path, run_id: rec.run_id, sha256: rec.sha256, command: rec.command };
    state = r.block.state as never;
    for (const [g, c] of Object.entries(r.block.counties)) counties[g] = { added_five_year: { typical: c }, added_by_year: null, with_policy_by_year: null, with_policy_five_year: null };
    for (const ch of ["house", "senate"] as const) for (const [d, x] of Object.entries(r.block.districts[ch])) districts[ch][d] = { reached: x.reached, added_five_year: { typical: x.added }, added_by_year: null, with_policy_by_year: null, with_policy_five_year: null };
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

/** The plain line that marks a changed result everywhere it appears. */
export const YOUR_ASSUMPTIONS = "Your assumptions";
export function resultLabel(r: Resolved): string {
  if (r.kind === "official") return "Official figures: published runs, no assumption changed";
  if (r.kind === "exact") return "Your assumptions: a full model run at your settings (untested combination)";
  if (r.kind === "approximate") return "Your assumptions: approximate, a straight line between two full model runs (untested combination)";
  return "Your assumptions: not available for this combination";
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
  } else if (s.tod_radius !== 0.5) f.push(`--set tod_radius_miles=${s.tod_radius}`);
  return `make setup && make data-live && node cli/run.ts ${f.join(" ")}`;
}
