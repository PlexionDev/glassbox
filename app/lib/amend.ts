/**
 * The amendment bench (Pennsylvania bills only): change one term of a bill, or paste a bill and an amendment, and read
 * the change in homes statewide and in an area (county, House or Senate district), with a range for the difference
 * itself, the clauses that changed and the run IDs of both versions.
 *
 * What: AMEND_BILLS lists the Pennsylvania bills the bench starts from (each is a policy of lib/levers.ts with its own
 *       stored official run). AMEND_TERMS lists, per bill, the one-term changes an amendment usually makes, each as lever
 *       settings; NOT_MODELLED_TERMS lists the terms the model has no lever for (a sunset, a minimum lot size inside an
 *       ADU bill, a parking requirement for ADUs, ...), which give no figure and say why. benchDiff resolves both
 *       versions to stored full runs through lib/levers.ts (resolveLevers, the same path the bill upload and Build your
 *       own scenario read) and returns the paired difference stored in app/public/bundles/pa/amend.json: the
 *       difference of the two runs draw by draw (same seed, same 5,000 simulated futures), summarised as P10, P50 and
 *       P90 of the difference itself, never by subtracting two ranges. A version with no exact stored run (an untested
 *       combination between grid settings, or a combination the model refuses) gives no difference figure, with the
 *       reason. amendedParts merges an amendment's mapped clauses over a bill's (same lever: the amendment's wording
 *       replaces the bill's) for the paste path; clauseChanges lists what changed between the two versions.
 * Inputs/outputs: plain JSON values; no I/O.
 */
import { LEVER_GROUPS, POLICY_LEVERS, effectiveSettings, ledger, resolveLevers, settingText, type LeverId, type LeversFile, type Q, type Settings } from "./levers.ts";
import { partsOf, type Edits, type Mapping, type NotModelled } from "./billMapper.ts";
import { baseOf, type OwnState } from "./ownScenario.ts";
import { RANGE_CHANCE } from "./knownFacts.ts";
import type { Geo } from "./workspace.ts";

export type AmendPolicy = "hb2186" | "sb1346" | "hb2185";
export interface AmendBill { policy: AmendPolicy; number: string; family: "adu" | "mm"; scenario: string; kind: "adu" | "missing_middle" }
export const AMEND_BILLS: AmendBill[] = [
  { policy: "hb2186", number: "HB 2186", family: "adu", scenario: "adu_all_types", kind: "adu" },
  { policy: "sb1346", number: "SB 1346", family: "adu", scenario: "adu_all_types", kind: "adu" },
  { policy: "hb2185", number: "HB 2185", family: "mm", scenario: "missing_middle_benchmark", kind: "missing_middle" },
];
export const amendBill = (p: string | null | undefined): AmendBill | null => AMEND_BILLS.find((b) => b.policy === p) ?? null;

/** The kinds of term an amendment changes, in the order shown. */
export type TermKind = "population" | "owner" | "parking" | "size" | "carveout" | "per_lot" | "setbacks" | "height" | "process" | "review";
export const TERM_KINDS: Record<TermKind, string> = {
  population: "Population threshold",
  owner: "Owner occupancy",
  parking: "Parking",
  size: "Smallest ADU allowed",
  carveout: "City carve out",
  per_lot: "ADUs per lot",
  setbacks: "Setbacks",
  height: "Height limit",
  process: "Approval process",
  review: "Design review",
};
export interface AmendTerm { id: string; kind: TermKind; text: string; user: Settings }
const pop = (n: "5000" | "10000" | "20000"): Omit<AmendTerm, "kind"> => ({ id: `reach_${n}`, text: `Exempt towns under ${Number(n).toLocaleString("en-US")} people`, user: { reach_population: n } });
const ADU_COMMON: AmendTerm[] = [
  ...(["5000", "10000", "20000"] as const).map((n) => ({ kind: "population" as const, ...pop(n) })),
  { id: "owner_may", kind: "owner", text: "Let towns require the owner to live on site", user: { owner_occupancy: "may_require" } },
  { id: "per_lot_2", kind: "per_lot", text: "Allow two ADUs per lot", user: { adu_per_lot: "2" } },
  { id: "setbacks_none", kind: "setbacks", text: "No side or rear setback", user: { setbacks: "none" } },
];
/**
 * One-term changes per bill. Each is a setting of a lever the bill's stored runs hold; the official settings are the
 * bill as printed (lib/levers.ts POLICY_LEVERS). The stored bill runs read side and rear setbacks as local rules (the
 * contest definition: assumed not to bind), so the setback term offered is the one that is a change: no setback.
 */
export const AMEND_TERMS: Record<AmendPolicy, AmendTerm[]> = {
  hb2186: [
    ...ADU_COMMON,
    { id: "carve_out", kind: "carveout", text: "Exclude Philadelphia and Pittsburgh", user: { adu_reach: "excluded" } },
    { id: "size_400", kind: "size", text: "Smallest ADU 400 sq ft", user: { adu_min_size: 400 } },
    { id: "size_800", kind: "size", text: "Smallest ADU 800 sq ft", user: { adu_min_size: 800 } },
    { id: "size_1000", kind: "size", text: "Smallest ADU 1,000 sq ft", user: { adu_min_size: 1000 } },
  ],
  sb1346: ADU_COMMON,
  hb2185: [
    { id: "reach_statewide", kind: "population", text: "Apply in every municipality (no population tiers)", user: { reach_population: "statewide" } },
    ...(["5000", "10000", "20000"] as const).map((n) => ({ kind: "population" as const, ...pop(n), text: `Only towns of ${Number(n).toLocaleString("en-US")} people or more, every lot type the bill allows` })),
    { id: "parking_0p5", kind: "parking", text: "Let towns require up to 0.5 parking spaces per home", user: { parking_per_home: "0.5" } },
    { id: "parking_1", kind: "parking", text: "Let towns require up to 1 parking space per home", user: { parking_per_home: "1" } },
    { id: "parking_2", kind: "parking", text: "Let towns require up to 2 parking spaces per home", user: { parking_per_home: "2" } },
    { id: "stories_1", kind: "height", text: "Height limit of 1 story", user: { max_stories: "1" } },
    { id: "stories_2", kind: "height", text: "Height limit of 2 stories", user: { max_stories: "2" } },
    { id: "stories_4", kind: "height", text: "Height limit of 4 stories", user: { max_stories: "4" } },
    { id: "hearing", kind: "process", text: "Require a hearing instead of approval by right", user: { by_right: "hearing" } },
    { id: "review", kind: "review", text: "Allow local case-by-case design review", user: { design_standards: "local_review" } },
  ],
};
/** Terms an amendment may change that the model has no lever for: no figure, with why. */
export interface UnmodelledTerm { id: string; text: string; why: string }
export const NOT_MODELLED_TERMS: Record<"adu" | "mm", UnmodelledTerm[]> = {
  adu: [
    { id: "sunset", text: "Add a sunset date", why: "the stored runs model five years from the start with no end date, so a sunset is not modelled" },
    { id: "lot_size", text: "Set a minimum lot size for an ADU", why: "the model has no lot size condition inside an ADU bill; its minimum lot size lever is a statewide cap shown as a line of its own, never added to a bill's figure" },
    { id: "adu_parking", text: "Require a parking space for each ADU", why: "every ADU run assumes no parking is required for an ADU, so a requirement is not modelled" },
    { id: "rental", text: "Limit short-term rentals of ADUs", why: "the model has no lever for rental terms" },
    { id: "clock", text: "Add or drop the 14-day approval deadline", why: "the deadline is a line of its own in the model, never added to a bill's figure" },
  ],
  mm: [
    { id: "sunset", text: "Add a sunset date", why: "the stored runs model five years from the start with no end date, so a sunset is not modelled" },
    { id: "lot_size", text: "Set a minimum lot size for these homes", why: "the model has no lot size condition inside a missing-middle bill; its minimum lot size lever is a statewide cap shown as a line of its own" },
    { id: "affordability", text: "Require some homes to be affordable", why: "the model has no lever for affordability requirements" },
    { id: "homes_per_lot", text: "Change the homes allowed per lot", why: "under HB 2185's population tiers the homes allowed per lot are set by town size; the stored runs hold no other number with the tiers" },
  ],
};

// ---------------------------------------------------------------- the bundle (app/scripts/build-amend.ts)

/** A paired difference, later run minus earlier run, draw by draw: P10, P50, P90 (whole homes). */
export interface PairBlock {
  state: Q;
  /** Share of the simulated futures in which the second version gives fewer homes, the same, and more. */
  split: [number, number, number];
  counties: Record<string, Q>;
  house: Record<string, Q>;
  senate: Record<string, Q>;
}
export interface AmendBillFacts { number: string; title: string; chamber: string; prime_sponsor: string; printers_number: number; outcome: string | null; status_as_of: string; page: string }
export interface AmendRun { run_id: string; command: string; scenario: string }
export interface AmendFile {
  schema_version: string; about: string; method: string; draws: number; model_code_sha256: string;
  /** The date the data behind the runs was read (the lever file's runs). */
  data_date: string;
  runs: Record<string, AmendRun>;
  /** Each bench bill as recorded in bills/definitions: number, title, chamber, sponsor, printer's number, status. */
  bills: Record<AmendPolicy, AmendBillFacts>;
  /** "<grid id a>|<grid id b>" (a sorted before b) -> b minus a. */
  pairs: Record<string, PairBlock>;
  pair_files?: string[];
}
export function joinAmend(head: AmendFile, shards: { pairs: Record<string, PairBlock> }[]): AmendFile {
  if (!head.pair_files) return head;
  if (shards.length !== head.pair_files.length) throw new Error("amend file: shard count differs from pair_files");
  return { ...head, pairs: Object.assign({}, head.pairs ?? {}, ...shards.map((s) => s.pairs)) };
}
export async function loadAmend(get: (path: string) => Promise<unknown>): Promise<AmendFile> {
  const head = (await get("amend.json")) as AmendFile;
  return joinAmend(head, (await Promise.all((head.pair_files ?? []).map(get))) as { pairs: Record<string, PairBlock> }[]);
}
export const pairKey = (a: string, b: string): string => (a < b ? `${a}|${b}` : `${b}|${a}`);
const neg = (q: Q): Q => [-q[2] || 0, -q[1] || 0, -q[0] || 0];
/** The stored difference "to minus from", from the pair stored either way round (negated and reordered when reversed). */
export function pairOf(f: Pick<AmendFile, "pairs">, from: string, to: string): PairBlock | null {
  const p = f.pairs[pairKey(from, to)];
  if (!p) return null;
  if (from < to) return p;
  const m = (r: Record<string, Q>) => Object.fromEntries(Object.entries(r).map(([k, v]) => [k, neg(v)]));
  return { state: neg(p.state), split: [p.split[2], p.split[1], p.split[0]], counties: m(p.counties), house: m(p.house), senate: m(p.senate) };
}

// ---------------------------------------------------------------- one version to a stored run

export interface Version { run: string | null; runId: string | null; reason: string | null }
const NO_RUN = "No stored full run holds this combination of settings, so no difference is shown for it.";
const NOT_PAIRED = "Both versions have stored full runs, but their paired difference is not stored for this combination, so no difference is shown.";
/** The stored full run a bill's settings resolve to (exact only: an in-between estimate has no draws to pair). */
export function versionRun(lv: LeversFile, a: Pick<AmendFile, "runs">, policy: AmendPolicy, user: Settings): Version {
  const bill = amendBill(policy)!;
  const r = resolveLevers(lv, policy, user);
  if (r.kind === "official") {
    const id = Object.keys(a.runs).find((k) => k === `official_${policy}`) ?? null;
    return { run: id, runId: id ? a.runs[id]!.run_id : null, reason: id ? null : NO_RUN };
  }
  if (r.kind === "exact" && r.scenario === bill.scenario) return { run: r.run, runId: lv.runs[r.run]?.run_id ?? null, reason: a.runs[r.run] ? null : NOT_PAIRED };
  if (r.kind === "none") return { run: null, runId: null, reason: r.reason };
  if (r.kind === "approximate") return { run: null, runId: null, reason: "This setting lies between two stored full runs. The bench shows a difference only between two full runs, so it can pair their simulated futures; choose a stored setting." };
  return { run: null, runId: null, reason: NO_RUN };
}

export interface AreaDiff { level: "county" | "house" | "senate"; id: string; q: Q | null }
export interface BenchDiff {
  kind: "figure" | "zero" | "none";
  from: Version; to: Version;
  state: Q | null; split: [number, number, number] | null; area: AreaDiff | null;
  /** The settings that differ between the two versions, in words. */
  changed: { lever: LeverId; label: string; from: string; to: string }[];
  reason: string | null;
}
/** The change in homes from one version of a bill to another (to minus from), statewide and in the area in scope. */
export function benchDiff(lv: LeversFile, a: AmendFile, policy: AmendPolicy, fromUser: Settings, toUser: Settings, geo: Geo): BenchDiff {
  const from = versionRun(lv, a, policy, fromUser), to = versionRun(lv, a, policy, toUser);
  const changed = changedSettings(policy, fromUser, toUser);
  const base = { from, to, changed, area: null, split: null, state: null };
  if (!changed.length) return { ...base, kind: "zero", state: [0, 0, 0], split: [0, 1, 0], reason: null, area: areaZero(geo) };
  if (!from.run || !to.run) return { ...base, kind: "none", reason: (!from.run ? from.reason : to.reason) ?? NO_RUN };
  if (from.run === to.run) return { ...base, kind: "zero", state: [0, 0, 0], split: [0, 1, 0], reason: null, area: areaZero(geo) };
  const p = pairOf(a, from.run, to.run);
  if (!p) return { ...base, kind: "none", reason: NOT_PAIRED };
  return { ...base, kind: "figure", state: p.state, split: p.split, area: areaOf(p, geo), reason: null };
}
const areaZero = (geo: Geo): AreaDiff | null => (geo.kind !== "state" && geo.id ? { level: geo.kind, id: geo.id, q: [0, 0, 0] } : null);
function areaOf(p: PairBlock, geo: Geo): AreaDiff | null {
  if (geo.kind === "state" || !geo.id) return null;
  const tab = geo.kind === "county" ? p.counties : geo.kind === "house" ? p.house : p.senate;
  return { level: geo.kind, id: geo.id, q: tab[geo.id] ?? null };
}
/** The settings that differ between two versions of a bill (the bill as printed fills any lever a version leaves unset). */
export function changedSettings(policy: AmendPolicy, fromUser: Settings, toUser: Settings): BenchDiff["changed"] {
  const p = POLICY_LEVERS[policy]!;
  const a = effectiveSettings(policy, fromUser), b = effectiveSettings(policy, toUser);
  return p.levers.filter((k) => a[k] !== b[k]).map((k) => ({ lever: k, label: LEVER_GROUPS.find((d) => d.control?.lever === k)?.label ?? k, from: settingText(k, a[k]), to: settingText(k, b[k]) }));
}
/** The bill as printed, in words: each lever an amendment can change, at the bill's own setting. */
export function asPrinted(policy: AmendPolicy): { label: string; value: string }[] {
  return ledger(policy, {}).length ? [] : POLICY_LEVERS[policy]!.levers.filter((k) => AMEND_TERMS[policy].some((t) => k in t.user))
    .filter((k, i, all) => all.indexOf(k) === i)
    .map((k) => ({ label: LEVER_GROUPS.find((d) => d.control?.lever === k)?.label ?? k, value: settingText(k, POLICY_LEVERS[policy]!.official[k]) }));
}

// ---------------------------------------------------------------- the paste path: a bill and an amendment

/** The policy a mapped part reads against on the bench: an ADU part reads as HB 2186's settings, a missing-middle part as HB 2185's. */
export function benchPolicy(part: OwnState): AmendPolicy | null {
  const p = baseOf(part.base).policy;
  return p === "hb2186" ? "hb2186" : part.base === "middle" ? "hb2185" : null;
}
/**
 * The amended bill's parts: the bill's mapped clauses, with each lever the amendment sets taken from the amendment
 * (its wording replaces the bill's on that term). mode "full": the second text is the whole amended bill, read alone.
 */
export function amendedParts(bill: Mapping, amendment: Mapping, mode: "replace" | "full", edits: Edits = {}): OwnState[] {
  if (mode === "full") return partsOf(amendment, {});
  const levers = new Set(amendment.proposals.filter((p) => p.lever).map((p) => `${p.lever}`));
  const kept = bill.proposals.filter((p) => !p.lever || !levers.has(p.lever));
  return partsOf({ proposals: [...kept, ...amendment.proposals.map((p) => ({ ...p, id: `amend-${p.id}` }))] }, edits);
}
/** Clauses of the second text no rule reads (not modelled: no figure for them), less any the bill already had. */
export function newUnmodelled(bill: Mapping, second: Mapping): NotModelled[] {
  const seen = new Set(bill.notModelled.map((n) => n.quote));
  return second.notModelled.filter((n) => !seen.has(n.quote));
}
/** Part by part, the settings each version reads (an absent part has none). */
export function pairParts(fromParts: OwnState[], toParts: OwnState[]): { base: string; policy: AmendPolicy | null; from: Settings | null; to: Settings | null }[] {
  const bases = [...new Set([...fromParts, ...toParts].map((p) => p.base))];
  return bases.map((b) => {
    const f = fromParts.find((p) => p.base === b) ?? null, t = toParts.find((p) => p.base === b) ?? null;
    return { base: b, policy: benchPolicy((f ?? t)!), from: f?.user ?? null, to: t?.user ?? null };
  });
}

// ---------------------------------------------------------------- words on screen

/** Homes rounded for the screen (no false precision): whole homes under 100, tens under 1,000, hundreds above. */
export function roundHomes(n: number): number {
  const a = Math.abs(n);
  const step = a < 100 ? 1 : a < 1000 ? 10 : 100;
  return (Math.round(a / step) * step * Math.sign(n)) || 0;
}
/** One end of a range of change, in words: "350 fewer", "120 more", "no change". */
export function changeWords(n: number): string {
  const r = roundHomes(n);
  return r === 0 ? "no change" : `${Math.abs(r).toLocaleString("en-US")} ${r < 0 ? "fewer" : "more"}`;
}
/** The middle of a change in a sentence: "about 350 fewer homes", "about 120 more homes", "no change in homes". */
export function changeHead(q: Q): string {
  const r = roundHomes(q[1]);
  return r === 0 ? "no change in homes at the middle" : `about ${Math.abs(r).toLocaleString("en-US")} ${r < 0 ? "fewer" : "more"} ${Math.abs(r) === 1 ? "home" : "homes"}`;
}
/** The range of a change: "between 920 fewer and 140 fewer in four of every five of the model's simulated futures". */
export function changeRange(q: Q): string {
  return `between ${changeWords(q[0])} and ${changeWords(q[2])} ${RANGE_CHANCE}`;
}
/** "In 4,610 of the 5,000 futures this version gives fewer homes." */
export function splitLine(split: [number, number, number], draws: number): string {
  const n = (x: number) => Math.round(x * draws).toLocaleString("en-US");
  const parts = [split[0] > 0 ? `fewer homes in ${n(split[0])}` : null, split[1] > 0 ? `the same in ${n(split[1])}` : null, split[2] > 0 ? `more homes in ${n(split[2])}` : null].filter(Boolean);
  return `Of the ${draws.toLocaleString("en-US")} simulated futures, the amended version gives ${parts.join(", ")}.`;
}
/** A date as "December 1, 2026". */
export function longDate(iso: string): string {
  const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(iso);
  if (!m) return iso;
  const months = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"];
  return `${months[Number(m[2]) - 1]} ${Number(m[3])}, ${m[1]}`;
}
