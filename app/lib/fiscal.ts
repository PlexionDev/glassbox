/**
 * Public budgets (win plan N7, W8a; D-357): the contract for app/public/bundles/<abbr>/fiscal.json (a pruned copy of
 * validation/fiscal/fiscal_<fips>.json at the same JSON Pointers, app/scripts/build-fiscal.ts) and the pure helpers the
 * workspace panel, the state page and the generated outputs use to put it on screen.
 *
 * What: for a scenario and an area (the state or a county), revenue and costs for each level of government (state,
 *       county, municipality, school district), each as stored with its P10, P50 and P90 and the JSON Pointer it was
 *       read from, in two readings side by side: "new residents only" (net-new, the default for reform-added homes) and
 *       "every occupant counted" (gross, the bound on costs). A per-level net is shown only where the file stores one,
 *       and only inside the reading it belongs to (the reading named by by_attribution.default); there is no net across
 *       levels and none for the state, whose costs are not counted. Lines a state has no published rate for read "not
 *       available". Nothing is computed: every figure is read as stored; rounding is for display only.
 * Display rules (two independent public-finance reviews, D-355, D-356): homes stay the headline; neutral words only;
 *       every formula and assumption visible with its label (measured, estimated, assumed) and source.
 * Inputs/outputs: plain JSON values; no I/O.
 */
import { formatCount } from "./stats.ts";

export type Q3 = [number, number, number];
export interface Range { p10: number; p50: number; p90: number }
/** A figure as stored: its P10, P50 and P90 and the pointer of the {p10, p50, p90} object in the bundle. */
export interface FCite { ptr: string; q: Q3 }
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
  kinds: Record<string, string>; levels: Record<string, string>;
  closure: { what: string; method: string; tolerance_all_revenue_form: number; levels: Record<string, { gap_over_all_revenue: Record<string, number | boolean>; gap_over_property_tax: Record<string, number | string> }> };
  scenarios: Record<string, { key: string; label: string; homes_source: Record<string, string>; state: Record<string, unknown>; counties: Record<string, Record<string, unknown>> }>;
}

export const NA = "not available";
/** The states with fiscal outputs (pipeline/fiscal.py runs): the rest read "not available". */
export const FISCAL_STATES: Record<string, string> = { PA: "pa", IN: "in", KS: "ks" };

/** Plain-words framing for a legislative staffer (template text, no figures, so nothing in it needs an anchor). */
export const FISCAL_TEXT = {
  headline: "Homes are the headline result. These amounts are supporting detail: what the added homes would mean for each public budget, under the stated inputs. They inform; they do not recommend.",
  levels: "Each level of government has its own budget, so revenue and costs are shown level by level and are never added across levels.",
  state: "State: revenue only. State costs are not counted, so no state net is shown.",
  readings: "Two readings sit side by side for every local level. New residents only (the default) counts the residents and pupils of reform-added homes at an assumed share new to the county, because the costs of residents already in the county were already being paid. Every occupant counted treats all of them as new: the upper bound on costs. Current-law homes are counted in full in both.",
  counted: "Counted: property tax, other local revenue per resident or pupil (such as earned income and local services taxes and charges), realty transfer tax on resales, and, one time while the homes are built, sales tax on materials, permit and impact fees and state income tax on construction wages. Costs: yearly county, municipal and school spending per resident or pupil.",
  notCounted: "Not counted: multiplier effects of any kind; capital costs of new schools, roads and water or sewer capacity beyond yearly spending; and all state costs.",
  biases: [
    "Average cost: costs are average spending per resident or pupil; where services and schools have room, the added cost is lower (costs lean high). The marginal-cost reading shows the lower figure.",
    "Aid: a new pupil brings no state aid in the default reading, so school districts carry the full cost per pupil (school revenue leans low). The average-aid reading shows the other case.",
    "Residential share: county and municipal costs and revenue are both apportioned by residents over residents plus private jobs, so both lean high.",
    "Value: buildings of several homes and ADUs are valued at construction value, which runs below market value, so their property and transfer tax lean low. The market-value reading shows the higher figure.",
    "New residents: the share new to the county is assumed, not measured; every occupant counted bounds costs from above.",
    "Left out on the revenue side: ADU fees, the transfer tax on a new home's first sale and local transfer tax above the default rate, so revenue leans low.",
  ],
  check: "Consistency check: for the average existing home in each county, revenue and costs assembled the same way come out close. This is a consistency check, not validation: it cannot detect errors in aid, in who is new to the county, or in average versus marginal cost.",
  district: `${NA} for districts (counted by county)`,
  yours: "Your assumptions are on, but these public budget figures are for the official settings only: your changes are not reflected here.",
  economy: "Public budget figures are for the typical economy only.",
  memoLine: "Supporting detail; homes are the headline. Revenue and costs are shown by level of government and never added across levels; state costs, multiplier effects and capital costs are not counted; the share of residents new to the county is assumed.",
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
  const MAP: Record<string, string> = { current: "current_law", adu: "adu_benchmark", middle: "missing_middle_benchmark", parking: "parking_benchmark", tod: "tod_benchmark", fees: "fee_benchmark", hb2186: "hb2186", sb1346: "sb1346", hb2185: "hb2185", hb2155: "parking_benchmark" };
  const key = MAP[policy] ?? (policy in b.scenarios ? policy : null);
  if (!key || !(key in b.scenarios)) return null;
  return { key, note: policy === "hb2155" ? "This bill uses the parking benchmark's run, so these are the parking benchmark's figures." : null };
}
export const unavailableWhy = (policy: string): string => policy === "fees_documented"
  ? `${NA}: the fiscal figures cover current law, the five benchmarks and the bills with their own runs, not the fee cut on documented local fees`
  : `${NA} for this policy`;

// ---------------------------------------------------------------- the panel model

export type Cell = { fig: FCite } | { text: string };
export interface LevelRow { level: LevelId; label: string; revenue: Cell; costs: Cell; net: Cell }
export interface Reading { id: "net_new" | "gross"; label: string; plain: string; isDefault: boolean; note: string | null; netNote: string | null; rows: LevelRow[] }
/** Why a reading shows no net (the file stores a net for its default reading only). */
export const NET_NOT_STORED = "Net for this reading: not available, because the fiscal figures store a per-level net, with its range, for the default reading only (a range cannot be made by subtracting two ranges).";
export interface LineRow { level: LevelId; kind: "one_time" | "revenue" | "costs"; label: string; cell: Cell }
export interface SensRow { id: string; name: string; label: string; ptr: string; rows: { level: LevelId; label: string; revenue: Cell; costs: Cell }[] }
export interface FiscalView {
  ok: true; scenario: string; scenarioLabel: string; area: "state" | "county"; name: string; base: string;
  homes: FCite | null; readings: Reading[]; oneTime: { level: LevelId; label: string; cell: Cell }[];
  lines: LineRow[]; sensitivities: SensRow[]; ratesMissing: string | null; countyRangesNote: string | null;
}
export type FiscalPick = FiscalView | { ok: false; why: string };

const fig = (c: FCite | null, why = NA): Cell => (c ? { fig: c } : { text: why });
/** The stored note when the state has no published tax rates recorded (Indiana, Kansas), else null. */
export const ratesMissing = (b: FiscalBundle): string | null => b.not_available.find((s) => /published tax rates/.test(s)) ?? null;

export function fiscalView(b: FiscalBundle | null, policy: string, geo: { kind: string; id: string | null }, stateName: string): FiscalPick {
  if (!b) return { ok: false, why: `${NA} for ${stateName} (no fiscal figures are built for it)` };
  if (geo.kind === "house" || geo.kind === "senate") return { ok: false, why: FISCAL_TEXT.district };
  const pick = scenarioFor(b, policy);
  if (!pick) return { ok: false, why: unavailableWhy(policy) };
  const s = b.scenarios[pick.key]!;
  const sp = `/scenarios/${esc(pick.key)}`;
  const county = geo.kind === "county" && geo.id ? geo.id : null;
  if (geo.kind === "county" && (!county || !(county in s.counties))) return { ok: false, why: `${NA} for this county` };
  const base = county ? `${sp}/counties/${esc(county)}` : `${sp}/state`;
  const name = county ? String(s.counties[county]!.name ?? county) : b.state_name;
  const noRates = ratesMissing(b);
  const statePresent = LINES.some((l) => l.level === "state" && has(b, `${sp}/state/${l.kind === "one_time" ? "one_time_five_year" : "annual_revenue_at_build_out"}/state/${l.key}`));
  const stateRevenueCell = (ptr: string): Cell => (statePresent ? fig(cite(b, ptr)) : { text: `${NA} (no published state tax rates recorded)` });
  const def = String(get(b, `${sp}/state/by_attribution/default`) ?? "net_new") as "net_new" | "gross";
  const netNew = get(b, `${sp}/state/by_attribution/net_new`);
  const netNewApplies = typeof netNew === "object" && netNew !== null;
  const lvLabel = (l: LevelId) => LEVELS.find((x) => x.id === l)!.label;

  // the stored blocks of each reading: the default reading is the top-level block; the other is by_attribution (state) or gross_reading (county)
  const readingPtr = (rid: "net_new" | "gross", what: "annual_revenue_at_build_out" | "annual_costs_at_build_out", l: LevelId): string =>
    rid === def ? `${base}/${what}/${l}/total` : county ? `${base}/gross_reading/${what}/${l}` : `${sp}/state/by_attribution/${rid}/${what}/${l}`;
  const readings: Reading[] = (["net_new", "gross"] as const).map((rid) => {
    const applies = rid === "gross" || netNewApplies;
    const rows: LevelRow[] = LEVELS.map(({ id: l }) => {
      if (!applies) return { level: l, label: lvLabel(l), revenue: { text: "not applied" }, costs: { text: "not applied" }, net: { text: "not applied" } };
      if (l === "state") return { level: l, label: lvLabel(l), revenue: stateRevenueCell(readingPtr(rid, "annual_revenue_at_build_out", l)), costs: { text: "not counted" }, net: { text: "no state net" } };
      return {
        level: l, label: lvLabel(l),
        revenue: fig(cite(b, readingPtr(rid, "annual_revenue_at_build_out", l))),
        costs: fig(cite(b, readingPtr(rid, "annual_costs_at_build_out", l))),
        net: rid === def ? fig(cite(b, `${base}/annual_net_by_level_at_build_out/${l}`)) : { text: NA },
      };
    });
    return {
      id: rid, isDefault: rid === def, rows,
      label: rid === "net_new" ? "New residents only" : "Every occupant counted",
      plain: rid === "net_new" ? "residents and pupils of reform-added homes counted at the assumed share new to the county (assumed)" : "every resident and pupil counted as new, the upper bound on costs",
      note: rid === "net_new" && !netNewApplies ? String(netNew) : null,
      netNote: applies && rid !== def ? NET_NOT_STORED : null,
    };
  });
  const oneTime = LEVELS.map(({ id: l }) => {
    const ptr = `${base}/one_time_five_year/${l}/total`;
    const comps = Object.keys((get(b, `${sp}/state/one_time_five_year/${l}`) ?? {}) as object).filter((k) => k !== "total");
    const cell: Cell = l === "state" ? stateRevenueCell(ptr) : comps.length ? fig(cite(b, ptr)) : { text: "none counted" };
    return { level: l, label: lvLabel(l), cell };
  });
  const lines: LineRow[] = county ? [] : LINES.map((x) => {
    const block = x.kind === "one_time" ? "one_time_five_year" : x.kind === "revenue" ? "annual_revenue_at_build_out" : "annual_costs_at_build_out";
    const c = cite(b, `${sp}/state/${block}/${x.level}/${esc(x.key)}`);
    const optional = /fees_at_the_benchmark|fees_given_up/.test(x.key);
    if (!c && optional) return null;
    if (!c && x.key === "permit_connection_and_impact_fees" && has(b, `${sp}/state/${block}/${x.level}/fees_given_up_on_current_law_homes`)) return null;
    if (!c && x.level === "county" && x.key === "local_sales_tax_on_materials" && !has(b, `${sp}/state/${block}/municipality/local_sales_tax_on_materials`)) return { level: x.level, kind: x.kind, label: x.label, cell: { text: `${NA} (no local sales tax rate recorded)` } };
    return { level: x.level, kind: x.kind, label: x.label, cell: c ? { fig: c } : { text: x.rate && noRates ? `${NA} (no published tax rate recorded)` : NA } };
  }).filter((x): x is LineRow => !!x);
  const sensitivities: SensRow[] = SENSITIVITIES.filter((x) => has(b, `${sp}/state/sensitivities/${x.id}`)).map((x) => {
    const p = `${sp}/state/sensitivities/${x.id}`;
    return {
      id: x.id, name: x.name, label: String(get(b, `${p}/label`)), ptr: p,
      rows: LEVELS.map(({ id: l }) => ({
        level: l, label: lvLabel(l),
        revenue: l === "state" ? stateRevenueCell(`${p}/annual_revenue_at_build_out/${l}`) : fig(cite(b, `${p}/annual_revenue_at_build_out/${l}`)),
        costs: l === "state" ? { text: "not counted" } : fig(cite(b, `${p}/annual_costs_at_build_out/${l}`)),
      })),
    };
  });
  return {
    ok: true, scenario: pick.key, scenarioLabel: s.label, area: county ? "county" : "state", name, base,
    homes: cite(b, `${base}/homes_five_year`), readings, oneTime, lines, sensitivities, ratesMissing: noRates,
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
  if (typeof p.value === "number") return `${p.value}${p.units ? ` ${p.units}` : ""}`;
  if (typeof p.est === "number") return `${p.est}${p.se !== undefined ? ` (standard error ${p.se})` : ""}`;
  if (p.range && typeof p.range === "object") { const r = p.range as Record<string, unknown>; if ("low" in r) return `${r.low} to ${r.high}`; }
  if (typeof p.range === "string") return p.range;
  if (p.value && typeof p.value === "object") return Object.entries(p.value as Record<string, unknown>).map(([k, v]) => `${k.replace(/_/g, " ")} ${v}`).join(", ");
  return "see source";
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
  return `${sign}$${formatCount(a)}`;
}
export const rangeWords = (c: FCite): string => `${dollars(c.q[1])} (${dollars(c.q[0])} to ${dollars(c.q[2])})`;
export const exactWords = (c: FCite): string => `P10 ${formatCount(c.q[0])}, P50 ${formatCount(c.q[1])}, P90 ${formatCount(c.q[2])} dollars`;
