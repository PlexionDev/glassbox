/**
 * Public budgets (win plan N7, W8a; D-357): the contract for app/public/bundles/<abbr>/fiscal.json (a pruned copy of
 * validation/fiscal/fiscal_<fips>.json at the same JSON Pointers, app/scripts/build-fiscal.ts) and the pure helpers the
 * workspace panel, the state page and the generated outputs use to put it on screen.
 *
 * What: for a scenario and an area (the state or a county), revenue and costs for each level of government (state,
 *       county, municipality, school district), each as stored with its P10, P50 and P90 and the JSON Pointer it was
 *       read from, in two readings side by side: "new residents only" (net-new, the default for reform-added homes) and
 *       "every occupant counted" (gross, the bound on costs). A per-level net is shown for each reading from the file
 *       (the default reading's net, and the gross reading's net stored from the same draws); there is no net across
 *       levels and none for the state, whose costs are not counted. Lines a state has no published rate for read "not
 *       available". Nothing is computed: every figure is read as stored; rounding is for display only.
 * Display rules (two independent public-finance reviews, D-355, D-356): homes stay the headline; neutral words only;
 *       every formula and assumption visible with its label (measured, estimated, assumed) and source.
 * Inputs/outputs: plain JSON values; no I/O.
 */
import { formatWhole } from "./stats.ts";

export type Q3 = [number, number, number];
export interface Range { p10: number; p50: number; p90: number }
/** A figure as stored: its P10, P50 and P90 and the pointer of the {p10, p50, p90} object in the bundle. */
export interface FCite { ptr: string; q: Q3; /** D-402: a district figure lives in its own file */ file?: string; src?: "fiscald" }
export type LevelId = "state" | "county" | "municipality" | "school_district";
export const LEVELS: { id: LevelId; label: string }[] = [
  { id: "state", label: "State government" },
  { id: "county", label: "County government" },
  { id: "municipality", label: "Municipalities (cities, boroughs, townships)" },
  { id: "school_district", label: "School districts" },
];
export const LOCAL: LevelId[] = ["county", "municipality", "school_district"];

export interface FiscalParam { id: string; label: string; source?: string; citation?: string; value?: unknown; est?: number; se?: number; range?: unknown; distribution?: Record<string, unknown>; why?: string; note?: string; applies_to?: string; units?: string; basis?: string; level?: string }
export interface FiscalBundle {
  _bundle: { about: string; decision: string; source: { path: string; sha256: string }; dropped: string[] };
  state_fips: string; state_name: string; what: string; decision: string; default_reading: string; built_by: string; draws: number; seed: number;
  cautions: string[]; not_available: string[]; formulas: Record<string, string>; parameters: FiscalParam[];
  /** Paul (2026-11-30): benchmarks the run carries with no figure (rail stop data missing), and why; no fiscal figures. */
  scenarios_not_available?: Record<string, string>;
  kinds: Record<string, string>; levels: Record<string, string>;
  closure: { what: string; method: string; tolerance_all_revenue_form: number; levels: Record<string, { gap_over_all_revenue: Record<string, number | boolean>; gap_over_property_tax: Record<string, number | string> }> };
  scenarios: Record<string, { key: string; label: string; homes_source: Record<string, string>; home_mix?: { rule?: string; statewide?: Record<string, number> }; state: Record<string, unknown>; counties: Record<string, Record<string, unknown>> }>;
  /** D-416: a tax line with no figure, by line key: the state levies none of it (from the statute
   *  text) or its rate is not read, with the one-line reason, keyed "<level>/<line>". Absent for a state with neither
   *  (Pennsylvania, Kansas). */
  state_tax_lines?: Record<string, StateTaxLine>;
  /** D-417: a plain note shown beside a counted tax line, keyed "<level>/<line>" (Oklahoma's income tax schedule) */
  tax_line_notes?: Record<string, string>;
}
export interface StateTaxLine { label: string; level?: LevelId; status: "levies none" | "not worked out"; why: string; source?: string; citation?: string }

export const NA = "not worked out";
/** The states with fiscal outputs (pipeline/fiscal.py runs): the rest read "not available". */
export const FISCAL_STATES: Record<string, string> = { PA: "pa", NH: "nh", IN: "in", KS: "ks", OK: "ok" }; // freeze-5: New Hampshire from Census and ACS inputs (D-404); Oklahoma the same way (D-416)

/** Plain-words framing for a legislative staffer (template text, no figures, so nothing in it needs an anchor). */
export const FISCAL_TEXT = {
  headline: "Homes are the headline result. These amounts are supporting detail: what the added homes would mean for each public budget, under the stated inputs. They inform; they do not recommend.",
  levels: "Each level of government has its own budget, so revenue and costs are shown level by level and are never added across levels.",
  state: "State: revenue only. State costs are not counted, so no state net is shown.",
  readings: "Two readings sit side by side for every local level. New residents only (the default) counts the residents and pupils of reform-added homes at an assumed share new to the county, because the costs of residents already in the county were already being paid. Every occupant counted treats all of them as new: the upper bound on costs. Current-law homes are counted in full in both.",
  counted: "Counted: property tax, other local revenue per resident or pupil (such as earned income and local services taxes and charges), realty transfer tax on resales, and, one time while the homes are built, sales tax on materials, permit and impact fees and state income tax on construction wages. Costs: yearly county, municipal and school spending per resident or pupil.",
  notCounted: "Not counted: multiplier effects of any kind; capital costs of new schools, roads and water or sewer capacity beyond yearly spending; and all state costs.",
  /** The fiscal ranges are spreads over the stated inputs (many assumed), not tested intervals: never "80% range". */
  range: "range under the stated assumptions",
  rangeNote: "Dollar ranges run from the tenth to the ninetieth percentile of draws over the stated inputs, several of them assumed (labelled below). They are ranges under the stated assumptions, not tested intervals: no dollar amount here has been checked against a past reform.",
  biasesHigh: [
    "Capital costs left out: new schools, roads and water or sewer capacity beyond yearly spending are not counted, and borrowing is taken out of the spending base, so capital paid for with debt is outside the costs. Local costs lean low, so local nets lean high.",
    "State costs left out: the state line counts revenue only, so it leans high.",
    "One-time construction revenue counted as wholly new: sales tax on materials and income tax on construction wages assume the work adds to building rather than displacing other construction work, so one-time revenue leans high.",
    "One share for every level: a household that moves between two municipalities or two school districts inside a county is not new to the county but is new to the one it moves into, so in the default reading municipal and school costs lean low and their nets lean high.",
  ],
  biasesLow: [
    "Average cost: costs are average spending per resident or pupil; where services and schools have room, the added cost is lower (costs lean high, nets lean low). The marginal-cost reading shows the lower figure.",
    "Aid: a new pupil brings no state aid in the default reading, so school districts carry the full cost per pupil (school revenue leans low). The average-aid reading shows the other case.",
    "Value: buildings of several homes and ADUs are valued at construction value, which runs below market value, so their property and transfer tax lean low. The market-value reading shows the higher figure.",
    "Left out on the revenue side: ADU fees, the transfer tax on a new home's first sale and local transfer tax above the default rate, so revenue leans low.",
  ],
  biasesOther: [
    "Residential share: county and municipal costs and revenue are both apportioned by residents over residents plus private jobs, so both lean high and the net can lean either way.",
    "New residents: the share new to the county is assumed, not measured, and the sign of a local net can turn on it (see the sign table); every occupant counted bounds costs from above.",
  ],
  biasesOverall: "Overall direction: none can be stated. The items above lean both ways and none is sized against the others, and the sign of each local net also turns on the assumed share new to the county.",
  /** The default valuation set against the supply model's own condition for building. */
  valuation: "The default values buildings of several homes and ADUs at construction cost. That is the opposite of the supply model's own condition for building, under which homes are counted only where their market value covers cost plus a required return, so the default reads their value low by construction; the market-value reading is the one consistent with that condition. The school-district net can change sign between the two readings.",
  /** Missing-middle scenarios: the home counts' known lean passes into every amount. */
  middle: "Missing-middle home counts likely run high: the blind tests and the Portland past-reform check of this kind of reform ran high. Every amount here takes the homes as given, so that lean passes straight into the dollars (revenue, costs and nets all larger in size than likely), and homes torn down to make way for the new buildings are not netted out.",
  signLead: "The sign of a local net depends on the assumed share of residents new to the county. The default reading spreads that share over its assumed range; every occupant counted sets it to one. Nets at single shares inside the range are not stored, so the share at which a net crosses zero is not reported.",
  check: "Consistency check: for the average existing home in each county, revenue and costs assembled the same way come out close. This is a consistency check, not validation: it cannot detect errors in aid, in who is new to the county, or in average versus marginal cost.",
  district: `${NA} for districts (counted by county)`,
  yours: "Your assumptions are on, but these public budget figures are for the official settings only: your changes are not reflected here.",
  economy: "Public budget figures are for the typical economy only.",
  memoLine: "Supporting detail; homes are the headline. Revenue and costs are shown by level of government and never added across levels; state costs, multiplier effects and capital costs are not counted; the share of residents new to the county is assumed, and the sign of a local net can turn on it. Dollar ranges are ranges under the stated assumptions, not tested intervals.",
};

/** Sensitivities, each with a plain name (the stored label says what changes). The first five are the reviews' list. */
export const SENSITIVITIES: { id: string; name: string }[] = [
  { id: "marginal_cost", name: "Marginal cost" },
  { id: "average_aid", name: "Average aid" },
  { id: "multi_home_at_market_value", name: "Market value" },
  { id: "occupancy", name: "Occupancy" },
  { id: "renter_turnover", name: "Renter turnover" },
  { id: "gross_attribution", name: "Every occupant counted" },
  { id: "gross_marginal", name: "Every occupant counted, at marginal cost" },
];

/** Revenue and cost lines by level, statewide (component keys of the stored blocks). */
export const LINES: { level: LevelId; kind: "one_time" | "revenue" | "costs"; key: string; label: string; rate: boolean }[] = [
  { level: "state", kind: "one_time", key: "sales_use_tax_on_materials", label: "Sales and use tax on materials", rate: true },
  { level: "state", kind: "one_time", key: "income_tax_on_construction_wages", label: "Income tax on construction wages", rate: true },
  { level: "state", kind: "revenue", key: "realty_transfer_tax_on_resales", label: "Realty transfer tax on resales", rate: true },
  { level: "county", kind: "one_time", key: "local_sales_tax_on_materials", label: "Local sales tax on materials", rate: false },
  { level: "county", kind: "revenue", key: "property_tax", label: "Property tax", rate: false },
  { level: "county", kind: "revenue", key: "other_revenue_per_resident", label: "Other revenue per resident", rate: false },
  { level: "county", kind: "costs", key: "services_for_residents", label: "Services for residents", rate: false },
  { level: "municipality", kind: "one_time", key: "permit_connection_and_impact_fees", label: "Permit, connection and impact fees", rate: false },
  { level: "municipality", kind: "one_time", key: "fees_at_the_benchmark_level_after_the_cut", label: "Fees at the benchmark level after the cut", rate: false },
  { level: "municipality", kind: "one_time", key: "fees_at_the_county_level_after_the_cut", label: "Fees at each county's documented level after the cut", rate: false },
  { level: "municipality", kind: "one_time", key: "fees_given_up_on_current_law_homes", label: "Fees given up on current-law homes", rate: false },
  { level: "municipality", kind: "one_time", key: "local_sales_tax_on_materials", label: "Local sales tax on materials", rate: false },
  { level: "municipality", kind: "revenue", key: "property_tax", label: "Property tax", rate: false },
  { level: "municipality", kind: "revenue", key: "other_revenue_per_resident", label: "Other revenue per resident", rate: false },
  { level: "municipality", kind: "revenue", key: "realty_transfer_tax_on_resales", label: "Realty transfer tax on resales", rate: true },
  { level: "municipality", kind: "costs", key: "services_for_residents", label: "Services for residents", rate: false },
  { level: "school_district", kind: "revenue", key: "property_tax", label: "Property tax", rate: false },
  { level: "school_district", kind: "revenue", key: "other_revenue_per_pupil", label: "Other revenue per pupil (no aid)", rate: false },
  { level: "school_district", kind: "costs", key: "schools", label: "Schools (full cost per pupil)", rate: false },
];

// ---------------------------------------------------------------- reading the bundle

export function esc(tok: string): string { return tok.replace(/~/g, "~0").replace(/\//g, "~1"); }
function at(doc: unknown, ptr: string): unknown {
  let x: unknown = doc;
  for (const raw of ptr.slice(1).split("/")) {
    const tok = raw.replace(/~1/g, "/").replace(/~0/g, "~");
    if (x && typeof x === "object" && !Array.isArray(x)) x = (x as Record<string, unknown>)[tok];
    else if (Array.isArray(x)) x = x[Number(tok)];
    else return undefined;
    if (x === undefined) return undefined;
  }
  return x;
}
const isRange = (x: unknown): x is Range => !!x && typeof x === "object" && ["p10", "p50", "p90"].every((k) => typeof (x as Record<string, unknown>)[k] === "number");
/** The stored range at a pointer, or null. */
export function cite(b: FiscalBundle, ptr: string): FCite | null {
  const x = at(b, ptr);
  return isRange(x) ? { ptr, q: [x.p10, x.p50, x.p90] } : null;
}
export const has = (b: FiscalBundle, ptr: string): boolean => at(b, ptr) !== undefined;
export const get = (b: FiscalBundle, ptr: string): unknown => at(b, ptr);

export function parseFiscal(x: unknown): FiscalBundle {
  const b = x as FiscalBundle;
  if (!b || typeof b !== "object" || !b._bundle?.source?.sha256 || !b.scenarios || !Array.isArray(b.cautions)) throw new Error("fiscal.json: not a public-budgets bundle");
  return b;
}

/** The fiscal scenario a workspace or state-page policy reads (null: no fiscal figures for it). */
export function scenarioFor(b: FiscalBundle, policy: string): { key: string; note: string | null } | null {
  const MAP: Record<string, string> = { current: "current_law", adu: "adu_benchmark", middle: "missing_middle_benchmark", parking: "parking_benchmark", tod: "tod_benchmark", fees: "fee_benchmark", hb2186: "hb2186", sb1346: "sb1346", hb2185: "hb2185", hb2155: "parking_benchmark", fees_documented: "fee_companion_documented_fees" };
  const key = MAP[policy] ?? (policy in b.scenarios ? policy : null);
  if (!key || !(key in b.scenarios)) return null;
  return { key, note: policy === "hb2155" ? "This bill uses the parking benchmark's run, so these are the parking benchmark's figures." : null };
}
export const unavailableWhy = (_policy: string): string => `${NA} for this policy`;

// ---------------------------------------------------------------- the panel model

export type Cell = { fig: FCite } | { text: string };
export interface LevelRow { level: LevelId; label: string; revenue: Cell; costs: Cell; net: Cell }
export interface Reading { id: "net_new" | "gross"; label: string; plain: string; isDefault: boolean; note: string | null; rows: LevelRow[] }
export interface LineRow { level: LevelId; kind: "one_time" | "revenue" | "costs"; label: string; cell: Cell; note?: string }
export interface SensRow { id: string; name: string; label: string; ptr: string; rows: { level: LevelId; label: string; revenue: Cell; costs: Cell }[] }
export interface FiscalView {
  ok: true; scenario: string; scenarioLabel: string; area: "state" | "county" | "district"; name: string; base: string;
  homes: FCite | null; readings: Reading[]; oneTime: { level: LevelId; label: string; cell: Cell }[];
  lines: LineRow[]; sensitivities: SensRow[]; ratesMissing: string | null; countyRangesNote: string | null;
  /** D-416: each tax line with no figure and why ("Label: reason"), as stored */
  stateTaxNotes: string[];
  /** D-402: a district's figures: the label and why district medians do not add to the county median */
  districtNotes: string[] | null;
}
export type FiscalPick = FiscalView | { ok: false; why: string };

const fig = (c: FCite | null, why = NA): Cell => (c ? { fig: c } : { text: why });
/** The stored note when the state has no published tax rates recorded (Indiana, Kansas), else null. */
export const ratesMissing = (b: FiscalBundle): string | null => b.not_available.find((s) => /published tax rates/.test(s)) ?? null;

export const districtFile = (abbr: string, key: string) => `app/public/bundles/${abbr}/fiscal_districts/${key}.json`;
/** D-545: the bundle folder of a state's fiscal files from its FIPS code (every covered state; Montana, 30, is sealed). */
const ABBR: Record<string, string> = Object.fromEntries((
  "01al 02ak 04az 05ar 06ca 08co 09ct 10de 11dc 12fl 13ga 15hi 16id 17il 18in 19ia 20ks 21ky 22la 23me 24md 25ma 26mi 27mn " +
  "28ms 29mo 31ne 32nv 33nh 34nj 35nm 36ny 37nc 38nd 39oh 40ok 41or 42pa 44ri 45sc 46sd 47tn 48tx 49ut 50vt 51va 53wa 54wv 55wi 56wy"
).split(" ").map((x) => [x.slice(0, 2), x.slice(2)]));
export const fiscalAbbr = (fips: string): string => ABBR[fips] ?? fips;
export function fiscalView(b: FiscalBundle | null, policy: string, geo: { kind: string; id: string | null }, stateName: string, areaName?: string, districts?: unknown): FiscalPick {
  if (!b) return { ok: false, why: `not worked out for ${stateName}: no public budget inputs are built for it` };
  const pick = scenarioFor(b, policy);
  // Paul (2026-11-30): a benchmark the run publishes with no figure (rail stop data missing): its reason, never a 0
  const naWhy = Object.entries(b.scenarios_not_available ?? {}).find(([k]) => k === ({ tod: "tod_benchmark" } as Record<string, string>)[policy] || k === policy)?.[1];
  if (!pick) return { ok: false, why: naWhy ?? unavailableWhy(policy) };
  const s = b.scenarios[pick.key]!;
  const sp = `/scenarios/${esc(pick.key)}`;
  // D-402: a House or Senate district reads its own block, built draw by draw from the run's district parts
  const chamber = geo.kind === "house" ? "lower" : geo.kind === "senate" ? "upper" : null;
  // the scenario names its district file; the caller loads it (districts) and passes it in
  const hasDistricts = !!(s as { districts?: { file?: string } }).districts?.file;
  if (chamber && !hasDistricts) return { ok: false, why: FISCAL_TEXT.district };
  if (chamber && !districts) return { ok: false, why: "the district figures are loading" };
  if (chamber && !((districts as Record<string, Record<string, unknown>>)[chamber]?.[geo.id!])) return { ok: false, why: FISCAL_TEXT.district };
  const county = geo.kind === "county" && geo.id ? geo.id : null;
  if (geo.kind === "county" && (!county || !(county in s.counties))) return { ok: false, why: `${NA} for this county` };
  const local = county ? `${sp}/counties/${esc(county)}` : chamber ? `/${chamber}/${esc(geo.id!)}` : null;
  const base = local ?? `${sp}/state`;
  const dfile = chamber ? districtFile(fiscalAbbr(b.state_fips), pick.key) : null;
  /** a figure of this area: from the district file for a district, else the bundle */
  const C = (ptr: string): FCite | null => {
    if (!chamber || !ptr.startsWith(base)) return cite(b, ptr);
    const c = cite(districts as FiscalBundle, ptr);
    return c ? { ...c, file: dfile!, src: "fiscald" } : null;
  };
  const name = county ? String(s.counties[county]!.name ?? county) : chamber ? areaName ?? `${geo.kind === "house" ? "State House" : "State Senate"} District ${Number(geo.id)}` : b.state_name;
  const noRates = ratesMissing(b);
  const statePresent = LINES.some((l) => l.level === "state" && has(b, `${sp}/state/${l.kind === "one_time" ? "one_time_five_year" : "annual_revenue_at_build_out"}/state/${l.key}`));
  // D-416: a state block with no tax line of its kind says why instead of showing zero dollars:
  // "levies none" (every such tax), "not worked out" (a rate not read), or "none counted" (no rate recorded)
  const stl = b.state_tax_lines ?? {};
  const taxText = (t: StateTaxLine): string => (t.status === "levies none" ? "levies none" : `${NA} (rate not read; reason below)`);
  const stateKindText = (kind: "one_time" | "revenue"): string => {
    const keys = LINES.filter((l) => l.level === "state" && l.kind === kind).map((l) => `state/${l.key}`);
    const ts = keys.map((k) => stl[k]).filter((t): t is StateTaxLine => !!t);
    if (ts.length && ts.length === keys.length && ts.every((t) => t.status === "levies none")) return "levies none";
    if (ts.some((t) => t.status === "not worked out")) return `${NA} (${ts.filter((t) => t.status === "not worked out").length > 1 ? "rates" : "rate"} not read; reason below)`;
    return !statePresent && noRates ? `${NA} (no published state tax rates recorded)` : "none counted";
  };
  const stateComps = (kind: "one_time" | "revenue"): boolean => Object.keys((get(b, `${sp}/state/${kind === "one_time" ? "one_time_five_year" : "annual_revenue_at_build_out"}/state`) ?? {}) as object).some((k) => k !== "total");
  const stateCell = (ptr: string, kind: "one_time" | "revenue" = "revenue"): Cell => (stateComps(kind) ? fig(C(ptr)) : { text: stateKindText(kind) });
  const stateRevenueCell = (ptr: string): Cell => stateCell(ptr, "revenue");
  const def = String(get(b, `${sp}/state/by_attribution/default`) ?? "net_new") as "net_new" | "gross";
  const netNew = get(b, `${sp}/state/by_attribution/net_new`);
  const netNewApplies = typeof netNew === "object" && netNew !== null;
  const lvLabel = (l: LevelId) => LEVELS.find((x) => x.id === l)!.label;

  // the stored blocks of each reading: the default reading is the top-level block; the other is by_attribution (state) or gross_reading (county)
  const readingPtr = (rid: "net_new" | "gross", what: "annual_revenue_at_build_out" | "annual_costs_at_build_out", l: LevelId): string =>
    rid === def ? `${base}/${what}/${l}/total` : local ? `${base}/gross_reading/${what}/${l}` : `${sp}/state/by_attribution/${rid}/${what}/${l}`;
  const readings: Reading[] = (["net_new", "gross"] as const).map((rid) => {
    const applies = rid === "gross" || netNewApplies;
    const rows: LevelRow[] = LEVELS.map(({ id: l }) => {
      if (!applies) return { level: l, label: lvLabel(l), revenue: { text: "not applied" }, costs: { text: "not applied" }, net: { text: "not applied" } };
      if (l === "state") return { level: l, label: lvLabel(l), revenue: stateRevenueCell(readingPtr(rid, "annual_revenue_at_build_out", l)), costs: { text: "not counted" }, net: { text: "no state net" } };
      return {
        level: l, label: lvLabel(l),
        revenue: fig(C(readingPtr(rid, "annual_revenue_at_build_out", l))),
        costs: fig(C(readingPtr(rid, "annual_costs_at_build_out", l))),
        net: fig(C(rid === def ? `${base}/annual_net_by_level_at_build_out/${l}` : local ? `${base}/gross_reading/annual_net_at_build_out/${l}` : `${sp}/state/by_attribution/${rid}/annual_net_at_build_out/${l}`)),
      };
    });
    return {
      id: rid, isDefault: rid === def, rows,
      label: rid === "net_new" ? "New residents only" : "Every occupant counted",
      plain: rid === "net_new" ? "residents and pupils of reform-added homes counted at the assumed share new to the county (assumed)" : "every resident and pupil counted as new, the upper bound on costs",
      note: rid === "net_new" && !netNewApplies ? String(netNew) : null,
    };
  });
  const oneTime = LEVELS.map(({ id: l }) => {
    const ptr = `${base}/one_time_five_year/${l}/total`;
    const comps = Object.keys((get(b, `${sp}/state/one_time_five_year/${l}`) ?? {}) as object).filter((k) => k !== "total");
    const cell: Cell = l === "state" ? stateCell(ptr, "one_time") : comps.length ? fig(C(ptr)) : { text: "none counted" };
    return { level: l, label: lvLabel(l), cell };
  });
  const lines: LineRow[] = local ? [] : LINES.map((x) => {
    const block = x.kind === "one_time" ? "one_time_five_year" : x.kind === "revenue" ? "annual_revenue_at_build_out" : "annual_costs_at_build_out";
    const c = C(`${sp}/state/${block}/${x.level}/${esc(x.key)}`);
    const optional = /fees_at_the_benchmark|fees_at_the_county_level|fees_given_up/.test(x.key);
    if (!c && optional) return null;
    if (!c && x.key === "permit_connection_and_impact_fees" && has(b, `${sp}/state/${block}/${x.level}/fees_given_up_on_current_law_homes`)) return null;
    // D-416: a tax the state levies none of, or whose rate is not read, says so
    const t = stl[`${x.level}/${x.key}`];
    if (!c && t) return { level: x.level, kind: x.kind, label: x.label, cell: { text: taxText(t) } };
    if (!c && x.level === "county" && x.key === "local_sales_tax_on_materials" && !has(b, `${sp}/state/${block}/municipality/local_sales_tax_on_materials`)) return { level: x.level, kind: x.kind, label: x.label, cell: { text: `${NA} (no local sales tax rate recorded)` } };
    // item 15: a state with recorded rates but none for this tax (Kansas levies no real estate transfer tax read here)
    const note = b.tax_line_notes?.[`${x.level}/${x.key}`];
    return { level: x.level, kind: x.kind, label: x.label, ...(c && note ? { note } : {}), cell: c ? { fig: c } : { text: x.rate && noRates ? `${NA} (no published tax rate recorded)` : x.rate ? "not counted (no rate is recorded for this tax in this state)" : NA } };
  }).filter((x): x is LineRow => !!x);
  const sensitivities: SensRow[] = SENSITIVITIES.filter((x) => has(b, `${sp}/state/sensitivities/${x.id}`)).map((x) => {
    const p = `${sp}/state/sensitivities/${x.id}`;
    return {
      id: x.id, name: x.name, label: String(get(b, `${p}/label`)), ptr: p,
      rows: LEVELS.map(({ id: l }) => ({
        level: l, label: lvLabel(l),
        revenue: l === "state" ? stateRevenueCell(`${p}/annual_revenue_at_build_out/${l}`) : fig(C(`${p}/annual_revenue_at_build_out/${l}`)),
        costs: l === "state" ? { text: "not counted" } : fig(C(`${p}/annual_costs_at_build_out/${l}`)),
      })),
    };
  });
  return {
    ok: true, scenario: pick.key, scenarioLabel: s.label, area: county ? "county" : chamber ? "district" : "state", name, base,
    homes: C(`${base}/homes_five_year`), readings, oneTime, lines, sensitivities, ratesMissing: noRates,
    stateTaxNotes: [...new Set(Object.values(stl).map((t) => `${t.label}: ${t.why}`))],
    districtNotes: chamber ? [`Figures ${String(get(b, `${sp}/districts/label`) ?? "")}, draw by draw, with each county's own revenue and cost rates.`, String(get(b, `${sp}/districts/medians_note`) ?? ""),
      "Line-by-line amounts and the sensitivities are computed statewide only."].filter((x) => x && !/Figures ,/.test(x)) : null,
    countyRangesNote: county ? "County ranges come from the county's own range of homes, so county ranges do not add up to the state range. Line-by-line amounts and the sensitivities are computed statewide only." : null,
  };
}

/** The statewide consistency check (closure) rows: gap over all revenue (tested) and over property tax (reported). */
export function closureRows(b: FiscalBundle): { level: LevelId; label: string; allPtr: string; all: number; within: boolean | null; ptPtr: string; pt: number }[] {
  return LOCAL.filter((l) => b.closure?.levels?.[l]).map((l) => {
    const c = b.closure.levels[l]!;
    return {
      level: l, label: LEVELS.find((x) => x.id === l)!.label,
      allPtr: `/closure/levels/${l}/gap_over_all_revenue/statewide_gap_weighted_by_residents`, all: Number(c.gap_over_all_revenue.statewide_gap_weighted_by_residents),
      within: typeof c.gap_over_all_revenue.within_tolerance === "boolean" ? c.gap_over_all_revenue.within_tolerance : null,
      ptPtr: `/closure/levels/${l}/gap_over_property_tax/statewide_gap_weighted_by_residents`, pt: Number(c.gap_over_property_tax.statewide_gap_weighted_by_residents),
    };
  });
}

/** A parameter's stored value in words (numbers as stored), for the formulas-and-assumptions list on screen. */
export function paramValue(p: FiscalParam): string {
  const d = p.distribution;
  if (d && d.type === "triangular") return `${d.min} to ${d.max}, most likely ${d.mode} (triangular)`;
  if (d && d.type === "uniform") return `${d.min} to ${d.max} (uniform)`;
  if (d && d.type === "two_piece_uniform") return `${d.min} to ${d.max}, median ${d.median} (two-piece uniform)`;
  if (typeof p.value === "number") return `${p.value}${p.units ? ` ${p.units}` : ""}`;
  if (typeof p.est === "number") return `${p.est}${p.se !== undefined ? ` (standard error ${p.se})` : ""}`;
  if (p.range && typeof p.range === "object") { const r = p.range as Record<string, unknown>; if ("low" in r) return `${r.low} to ${r.high}`; }
  if (typeof p.range === "string") return p.range;
  // after D-402: an income tax with brackets (Kansas), in words; a flat tax is stored as one open bracket [[null, rate]]
  // (Colorado, Georgia, Iowa, Kentucky, Louisiana, Massachusetts, Michigan, North Carolina), so there is no bracket below it
  const br = p.value as { brackets?: Record<string, [number | null, number][]>; standard_deduction?: Record<string, number>; exemption?: Record<string, number> } | undefined;
  if (br && typeof br === "object" && br.brackets) {
    const pc = (x: number) => `${+(x * 100).toFixed(2)}%`;
    const usd = (x: number) => `$${x.toLocaleString("en-US")}`;
    const one = (st: string, label: string) => `${label}: ${br.brackets![st]!.map(([hi, r], i, a) => (hi === null ? (i === 0 ? `${pc(r)} on all taxable income` : `${pc(r)} above ${usd(a[i - 1]![0]!)}`) : `${pc(r)} up to ${usd(hi)}`)).join(", ")}; standard deduction ${usd(br.standard_deduction![st]!)}, exemption ${usd(br.exemption![st]!)}`;
    return `${one("single", "single filers")}; ${one("joint", "married filing jointly")}`;
  }
  if (p.value && typeof p.value === "object") return Object.entries(p.value as Record<string, unknown>).map(([k, v]) => `${k.replace(/_/g, " ")} ${v}`).join(", ");
  return "see source";
}

// ---------------------------------------------------------------- the sign of local nets, and two cautions

export type SignWord = "positive" | "negative" | "crosses zero";
/** Where a stored net's range sits against zero (display only; the stored P10 and P90 are compared with zero). */
export function signOf(c: Cell): SignWord | null {
  if (!("fig" in c)) return null;
  const [lo, , hi] = c.fig.q;
  return lo > 0 ? "positive" : hi < 0 ? "negative" : "crosses zero";
}
export interface SignRow { level: LevelId; label: string; def: Cell; gross: Cell; defSign: SignWord | null; grossSign: SignWord | null; flips: boolean }
/**
 * Each local level's net in the two stored readings (the default, over the assumed share new to the county, and every
 * occupant counted, share one), with where each range sits against zero. flips: one reading is wholly positive and the
 * other wholly negative. Nothing is computed beyond comparing stored range ends with zero.
 */
export function signRows(v: FiscalView): SignRow[] {
  const nn = v.readings.find((r) => r.id === "net_new"), gr = v.readings.find((r) => r.id === "gross");
  if (!nn || !gr || nn.note !== null) return [];
  return LOCAL.map((l) => {
    const def = nn.rows.find((x) => x.level === l)!.net, gross = gr.rows.find((x) => x.level === l)!.net;
    const ds = signOf(def), gs = signOf(gross);
    return { level: l, label: LEVELS.find((x) => x.id === l)!.label, def, gross, defSign: ds, grossSign: gs, flips: (ds === "positive" && gs === "negative") || (ds === "negative" && gs === "positive") };
  });
}
/** One plain sentence on which levels' net changes sign between the two stored readings. */
export function signSentence(rows: SignRow[]): string {
  if (!rows.length) return "The share new to the county applies to reform-added homes only; current-law homes are counted in full in both readings, so their nets do not depend on it.";
  const flip = rows.filter((r) => r.flips), cross = rows.filter((r) => !r.flips && r.defSign !== r.grossSign);
  const names = (rs: SignRow[]) => { const n = rs.map((r) => r.label.split(" (")[0]!.toLowerCase()); return n.length > 1 ? `${n.slice(0, -1).join(", ")} and ${n[n.length - 1]}` : n[0]!; };
  const parts: string[] = [];
  for (const d of ["positive", "negative"] as const) {
    const g = flip.filter((r) => r.defSign === d);
    if (g.length) parts.push(`The sign changes with the share for ${names(g)}: wholly ${d} in the default reading and wholly ${g[0]!.grossSign} when every occupant is counted.`);
  }
  for (const r of cross) parts.push(`For ${names([r])}, the net's range ${r.defSign === "crosses zero" ? "crosses zero" : `is wholly ${r.defSign}`} in the default reading and ${r.grossSign === "crosses zero" ? "crosses zero" : `is wholly ${r.grossSign}`} when every occupant is counted, so its sign is not settled by the share alone.`);
  if (!parts.length) parts.push("Between the two stored readings, no local level's net range moves to the other side of zero.");
  return parts.join(" ");
}
/** True for missing-middle scenarios (the stored home mix rule is "mm"), where FISCAL_TEXT.middle applies. A current-law
 *  or benchmark mix that merely includes some buildings of 2 to 4 homes (rule "bps") is not one. */
export const isMiddle = (b: FiscalBundle, scenario: string): boolean => b.scenarios[scenario]?.home_mix?.rule === "mm";
/**
 * Statewide: the school district under the market-value reading against the default. The market-value reading stores
 * revenue and costs, not a net, so its medians are compared (not subtracted) with each other; changes is true when that
 * order disagrees with the side of zero the default net's median is on.
 */
export function marketValueSchool(b: FiscalBundle, v: FiscalView): { revenue: FCite; costs: FCite; net: FCite; changes: boolean } | null {
  if (v.area !== "state") return null;
  const p = `/scenarios/${esc(v.scenario)}/state/sensitivities/multi_home_at_market_value`;
  const revenue = cite(b, `${p}/annual_revenue_at_build_out/school_district`), costs = cite(b, `${p}/annual_costs_at_build_out/school_district`);
  const def = v.readings.find((r) => r.isDefault)?.rows.find((x) => x.level === "school_district")?.net;
  if (!revenue || !costs || !def || !("fig" in def)) return null;
  return { revenue, costs, net: def.fig, changes: (revenue.q[1] > costs.q[1]) !== (def.fig.q[1] > 0) };
}

// ---------------------------------------------------------------- display

const ROUND = (v: number) => { if (v === 0) return 0; const p = Math.floor(Math.log10(Math.abs(v))) - 2; const f = 10 ** p; return Math.round(v / f) * f; };
/** Dollars to three significant figures (display only; the exact stored value is on hover and in the sources). */
export function dollars(v: number): string {
  const r = ROUND(v);
  const sign = r < 0 ? "minus " : "";
  const a = Math.abs(r);
  if (a >= 1e9) return `${sign}$${(a / 1e9).toFixed(a >= 1e11 ? 0 : a >= 1e10 ? 1 : 2)} billion`;
  if (a >= 1e6) return `${sign}$${(a / 1e6).toFixed(a >= 1e8 ? 0 : a >= 1e7 ? 1 : 2)} million`;
  return `${sign}$${formatWhole(a)}`;
}
export const rangeWords = (c: FCite): string => `${dollars(c.q[1])} (${dollars(c.q[0])} to ${dollars(c.q[2])})`;
export const exactWords = (c: FCite): string => `P10 ${formatWhole(c.q[0])}, P50 ${formatWhole(c.q[1])}, P90 ${formatWhole(c.q[2])} dollars`;
