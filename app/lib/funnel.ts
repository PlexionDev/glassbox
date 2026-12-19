/**
 * The workspace funnel (docs/GLASSBOX-DASHBOARD-SPEC.md Section 8.2; F5-FUNNEL-PLAN.md sections 1 to 3), read-only.
 *
 * Freeze-5 funnel (D-392): for every area (the state, a county, a House or Senate district, a municipality) and every
 *       bill and stored lever setting, the four stages read from the per-area bundles the data lanes write:
 *         - Unlocked and Fits with its step rows: app/public/bundles/pa/funnel_geo/<kind>/<id>.json (lane U/F);
 *         - Pencils: app/public/bundles/pa/pencils/ (lane P). The modelled stage shows only when the index records a
 *           pass with its pass record (coordinator ruling 4); otherwise the pre-declared observed measure stands in
 *           its place under OBSERVED_LABEL, and the modelled figures are never read;
 *         - Likely permitted: the stored run (workspace.json cite where the area has one, else the area file's copy);
 *         - the Five Lenses per area: app/public/bundles/pa/lenses/ (lane L).
 *       The schemas are app/schemas/*.schema.json; the wiring note for the lanes is docs/f5-wiring/APP.md. funnelView and
 *       lensView turn the stored figures into every string the funnel and lens panels show (tests/app/f5-funnel.test.ts
 *       checks that text). Nothing is computed beyond display rounding and a share shown as a percent.
 * Legacy: the next-version Part A stack (next_funnel.json, D-319) is no longer shown (D-395: the legacy card and its
 *       helpers are removed); its file types stay below for app/scripts/build-next-funnel.ts.
 * Inputs/outputs: plain JSON values; no I/O.
 */
import type { Geo, GeoKind, PolicyId, Q } from "./workspace.ts";
import { formatCount, formatWhole } from "./stats.ts";

export interface Trio { p10: number; p50: number; p90: number }
export interface FunnelStep {
  name: string; label: string; source: string; status: string; note?: string;
  removed: Trio | null; standalone: Trio | null;
  counted?: Trio | null; standalone_counted?: Trio | null;
  wording?: string; passed_through?: string;
}
export interface FunnelBlock { ptr: string; levels: Record<string, Trio | null>; steps: Record<string, FunnelStep> }
export interface Judgment {
  key: string; ptr: string; step: number; low: number | string; central: number | string; high: number | string;
  effect?: string; why?: string;
  settings?: Record<string, Record<string, { L8_p50: number; step_removed_p50: number } | null>>;
}
export interface NextFunnelFile {
  label: string; decision: string; source: { path: string; sha256: string };
  what: string; status: string; counting_rule: string; draws: number; seed: number; l0_seed: number;
  bills: Record<string, { name: string; housing_type: string }>;
  results: Record<string, { state: FunnelBlock; counties: Record<string, FunnelBlock> }>;
  judgment: Judgment[];
}

// ================================================================ freeze-5 funnel and lenses (D-392)

export type AreaKind = GeoKind | "municipality";
export interface Area { kind: AreaKind; id: string | null }
/** The per-area file path under bundles/pa/<funnel_geo|pencils|lenses>/. */
export const areaPath = (a: Area): string => (a.kind === "state" || !a.id ? "state/42" : `${a.kind}/${a.id}`);

export type BillId = "hb2186" | "sb1346" | "hb2185" | "hb2155";
export type StepId = "q2" | "room" | "q4" | "q5" | "q7" | "q8";
export const STEP_IDS: StepId[] = ["q2", "room", "q4", "q5", "q7", "q8"];
export type Basis = "measured" | "modelled" | "proxy" | "judgment";

export interface MuniEntry { id: string; name: string; county: string; house: string[]; senate: string[] }
export interface FunnelIndex {
  schema_version: string; fixture: boolean; decision: string; draws: number; seed: number;
  run: { path: string; run_id: string; sha256: string };
  bills: Partial<Record<BillId, { name: string; kind: "adu" | "middle" }>>;
  settings: Record<string, { lever_run: string | null; run_id?: string }>;
  steps: StepId[];
  areas: { state: string[]; county: string[]; house: string[]; senate: string[]; municipality: MuniEntry[] };
}
/** D-395 (lane U/F): homes is homes added, the headline; homes_gross (optional) is the detail, including the existing house. */
export interface LotsHomes { lots: Trio; homes: Trio; homes_gross?: Trio; note?: string; source: string }
export interface F5Step { applies: boolean; why_not_applied?: string; share: Trio; removed: Trio; basis: Basis; county_rate: boolean; source: string }
export interface F5Block {
  reach: "reached" | "partly_reached" | "not_reached" | "uncertain";
  /** Paul (2026-11-30): transit-oriented density with no station area while rail stop data is missing: the reason, no figure. */
  not_available?: string;
  homes_per_lot?: { min: number; max: number };
  unlocked: LotsHomes;
  fits: LotsHomes & { steps: Record<StepId, F5Step> };
  likely_built: { homes: Trio; source: string; basis: "run" | "shared_from_county_by_fits" };
  other_reading?: { label: string; unlocked: LotsHomes; fits: LotsHomes };
}
export interface FunnelArea {
  schema_version: string; kind: AreaKind; id: string; name: string; county?: string; split_municipalities?: number;
  bills: Partial<Record<BillId, { settings: Record<string, F5Block> }>>;
}
export interface PencilsIndex {
  schema_version: string; fixture: boolean; status: "passed" | "not_passed"; registration: string; tranche: "A" | "B" | "C" | null;
  pass_record: PassRecord | null; observed: { label: string; first_year: number; last_year: number; source: string };
}
/** The scored result that records the Pencils pass (coordinator review ruling 1): path, registration, tranche, SHA-256. */
export interface PassRecord { path: string; registration: string; tranche: "A" | "B" | "C"; sha256: string }
export interface PencilsModelled { share: Trio; lots: Trio; homes: Trio; source: string }
export interface PencilsArea {
  schema_version: string; kind: AreaKind; id: string; name: string;
  observed: { buildings: number; homes: number; places_with_any: number; places_total: number; /** D-395 */ covered?: boolean; /** D-401 */ office_note?: string; source: string };
  modelled?: { bills: Partial<Record<BillId, { settings: Record<string, PencilsModelled> }>> };
}
export interface LensStripItem { lens: LensId; outcome: string; basis: "full" | "limited" | "county_value"; basis_label?: string; fragile: boolean }
export interface LensCheck {
  lens: LensId; id: string; label: string; outcome: string; value: number | string | null; units: string; band: string; source: string;
  used: boolean; not_used_reason?: string; county_value?: boolean;
}
export interface LensResult { strip: LensStripItem[]; bottleneck: { lens: LensId | null; text: string }; checks: LensCheck[] }
export interface LensIndex {
  schema_version: string; fixture: boolean; register: string; package_version: string; money_builder_basis: "layer" | "fallback";
  results: Partial<Record<PolicyId, { label: string; settings: string[] }>>;
}
export interface LensArea { schema_version: string; kind: AreaKind; id: string; name: string; results: Partial<Record<PolicyId, { settings: Record<string, LensResult> }>> }

/** The four stages' headline labels and one-line explanations for staff (plan section 1.4). */
export const STAGE_TEXT = {
  unlocked: { label: "Homes the bill allows", plain: "Single-family lots where this bill lets an owner add homes, and how many homes that allows. It counts the law only, not whether the homes fit or pay." },
  fits: { label: "Homes that fit on the land", plain: "Of those lots, the ones with room for the homes at the bill's setbacks, with no deed rule, flood zone, missing sewer or protected land in the way. Some of these barriers are estimated, as marked." },
  pencils: { label: "Homes that pay to build", plain: "Of those lots, the ones where at least one common kind of builder would earn enough to go ahead at today's costs and rents." },
  built: { label: "Additional homes likely permitted in five years", plain: "Homes likely to be permitted over five years, relative to current law, from the model's run." },
} as const;
/** Coordinator ruling 4: the one label the observed stand-in carries (the only allow-listed disclaimer, tests/app/f5-funnel.test.ts). */
export const OBSERVED_LABEL = "Where small buildings were permitted in the last five years (observed, not a model estimate)";
export const OBSERVED_PLAIN = "Building permits for small buildings of two to four homes: where such buildings already get built. It is a count of what happened, not an estimate of what the bill would do.";
/** Why the observed count stands in: the registration id is read from the Pencils index, never written here. */
export function observedWhy(p: PencilsIndex): string {
  return pencilsPassed(p)
    ? `The model's test of whether buildings pay (the builder test) passed, but this area and setting have no modelled figure for this stage in the bundle; this observed count stands in its place.`
    : `The model's own test of whether buildings pay (the builder test) has not passed, so its figure for this stage is not shown; this observed count stands in its place.`;
}
export const BUILT_SHARED = "Shared from the county by homes that fit.";
/** D-398: the room step's fresh-evidence check, word for word, under Fits for every area (the urban caveat stays in the
 *  step's source in the sources view). */
export const ROOM_CHECK = "Room on the lot: checked on fresh Minnesota counties (10 rural and suburban counties; passed); not checked in dense urban counties";
export const STEP_WORDS: Record<StepId, string> = { q2: "deed rules", room: "room on the lot", q4: "flood zone", q5: "historic district review", q7: "sewer", q8: "protected land" };
export const BASIS_WORDS: Record<Basis, string> = {
  measured: "measured from county parcel records",
  modelled: "modelled",
  proxy: "estimated from a related measure, with range",
  judgment: "estimated (no measured source)",
};
const basisText = (s: F5Step) => `${BASIS_WORDS[s.basis]}${s.county_rate ? "; county rate" : ""}`;

const range = (t: Trio) => `range ${formatCount(t.p10)} to ${formatCount(t.p90)}`;
const homesText = (t: Trio) => `${formatCount(t.p50)} homes (${range(t)})`;
// D-387: added homes are the headline where the funnel carries them; the gross count is the detail
const headlineOf = (x: LotsHomes) => `${homesText(x.homes)} added`;
const grossOf = (x: LotsHomes) => (x.homes_gross && JSON.stringify(x.homes_gross) !== JSON.stringify(x.homes) ? `; ${homesText(x.homes_gross)} in all, including the existing house` : "");
/** The note under Unlocked: the area's own note, else the lots note lane U/F writes into the source. */
export const unlockedNote = (x: LotsHomes): string | null => noteOf(x);
const noteOf = (x: LotsHomes) => x.note ?? (/lots (estimated from [^;]+)/.exec(x.source)?.[1] ? `Lots ${/lots (estimated from [^;]+)/.exec(x.source)![1]}.` : null);
/** Pennsylvania's city classes by name (Philadelphia the first class, Pittsburgh the second). */
const CITY_CLASS: Record<string, string> = { "city of the first class": "Philadelphia", "city of the second class": "Pittsburgh" };
/**
 * D-396: the funnel lane's other-reading label ("Reach is a question for counsel. city of the first class: run reading
 * reached (D-228); other reading not reached; ...") as a plain lead-in with no decision codes ("Under the other reading,
 * which does not reach Philadelphia or Pittsburgh"). Any other label loses its codes and its closing stop.
 */
export function otherReadingText(label: string): string {
  const parts = [...label.matchAll(/(city of the [a-z]+ class): run reading (?:reached|not reached)[^;]*; other reading (reached|not reached)/g)];
  if (parts.length) {
    const name = (m: RegExpMatchArray) => CITY_CLASS[m[1]!] ?? m[1]!;
    const yes = parts.filter((m) => m[2] === "reached").map(name), no = parts.filter((m) => m[2] === "not reached").map(name);
    return `Under the other reading, which ${[yes.length ? `reaches ${yes.join(" and ")}` : "", no.length ? `does not reach ${no.join(" or ")}` : ""].filter(Boolean).join(" but ")}`;
  }
  return label.replace(/\s*\((?:[A-Z]{1,2}-\d+[a-z]?(?:,\s*)?)+\)/g, "").replace(/^Reach is a question for counsel\.\s*/, "").replace(/[.\s]+$/, "") || "Under the other reading";
}
const lotsText = (t: Trio) => `on ${formatCount(t.p50)} lots (${range(t)})`;
const pct = (x: number) => `${Math.round(x * 100)}%`;

export interface StepRow { id: StepId; name: string; text: string; basis: string; src: string; applies: boolean }
export interface StageView {
  id: "unlocked" | "fits" | "pencils" | "built"; label: string; plain: string;
  headline: string; detail: string | null; src: string; homes: Trio | null; observed: boolean; rows: StepRow[]; notes: Note[];
}
/** A sentence under a stage or the funnel, with the file and pointer of any figure it carries (null: no figure). */
export interface Note { text: string; src: string | null }
export interface FunnelView { area: string; bill: string; setting: string; fixture: boolean; stages: StageView[]; notes: Note[]; sources: string[] }
export type FunnelViewPick = { ok: true; view: FunnelView } | { ok: false; message: string };

/** Whether the modelled Pencils stage may show: a recorded pass with its pass record (ruling 4); never otherwise. */
export function pencilsPassed(p: PencilsIndex): boolean {
  const r = p.pass_record;
  return p.status === "passed" && !!p.tranche && !!r && typeof r === "object" && /^validation\/builder_econ\//.test(r.path)
    && r.registration === p.registration && r.tranche === p.tranche && /^[0-9a-f]{64}$/.test(r.sha256);
}

/**
 * The one setting a funnel shows (review ruling 4): the stored run the user's settings resolve to, if every file the
 * funnel reads holds it (the funnel file for the bill, the modelled Pencils block once passed, the lens result);
 * otherwise official everywhere, so settings never mix within a funnel.
 */
export function commonSetting(want: string, policy: PolicyId, files: { fa: FunnelArea; pi: PencilsIndex; pa: PencilsArea; la?: LensArea | null }[]): string {
  if (want === "official") return want;
  const bill = policy as BillId;
  const ok = files.every(({ fa, pi, pa, la }) => {
    if (!fa.bills[bill]?.settings[want]) return false;
    const m = pencilsPassed(pi) ? pa.modelled?.bills[bill] : undefined;
    if (m && !m.settings[want]) return false;
    const l = la?.results[policy];
    return !l || !!l.settings[want];
  });
  return ok ? want : "official";
}

/** The observed measure's headline (D-395, D-401): office note, not in the survey, an observed zero, or the count. */
export function observedHeadline(obs: PencilsArea["observed"], yrs: string): string {
  return obs.covered === false && obs.office_note ? obs.office_note : obs.covered === false ? `Not in the Building Permits Survey ${yrs}` : obs.buildings === 0 ? `No building with two to four homes, ${yrs}` : `${formatWhole(obs.buildings)} ${obs.buildings === 1 ? "building" : "buildings"} with two to four homes (${formatWhole(obs.homes)} homes), ${yrs}`;
}
/** "N of M municipalities permitted at least one", or nothing where the area is not in the survey. */
export function observedDetail(obs: PencilsArea["observed"]): string | null {
  return obs.covered === false ? null : `${formatWhole(obs.places_with_any)} of ${formatWhole(obs.places_total)} municipalities permitted at least one.`;
}
/** D-414 (coordinator ruling 4): shown with a picked municipality when the user's levers resolve to a stored run. */
export const MUNI_OFFICIAL_NOTE = "This municipality's funnel and lenses use the bill's official settings: lever settings are stored for the state, counties and districts.";
/** The setting to show: the stored lever run when the area file has it, else the bill's official settings. */
export function settingFor(index: FunnelIndex, runKey: string | null): string {
  if (!runKey) return "official";
  // D-414: the setting key first (a run shown on its detached ADU benchmark has its own key), then a key naming the run
  const keys = Object.keys(index.settings);
  return keys.find((s) => s === runKey) ?? keys.find((s) => index.settings[s]!.lever_run === runKey && !s.endsWith("__detached")) ?? "official";
}

export function funnelView(o: {
  index: FunnelIndex; area: FunnelArea; pIndex: PencilsIndex; pArea: PencilsArea; policy: PolicyId; settingKey: string;
  /** The user changed a lever (an exact stored run, a straight-line estimate or no stored run). */
  changed?: boolean;
  /** Likely permitted from the workspace extract (state, county, districts); the area file's copy otherwise. */
  built?: { q: Q; src: string } | null;
  paths: { funnel: string; pencils: string };
}): FunnelViewPick {
  const bills = Object.keys(o.index.bills) as BillId[];
  const names = bills.map((b) => o.index.bills[b]!.name).join(", ");
  if (o.policy === "current") return { ok: false, message: `Choose a bill in the question bar to see its funnel (${names}).` };
  // coordinator ruling (lane U/F ask 8): fee and parking policies unlock no lots, so they get no funnel
  if ((o.policy === "fees" || o.policy === "fees_documented" || o.policy === "hb2155") && !o.index.bills[o.policy as BillId]) return { ok: false, message: "This policy changes what a home costs to build, not which lots allow homes: it unlocks no lots, so it gets no funnel. Its likely homes are in the results above." };
  const bill = o.policy as BillId;
  const meta = o.index.bills[bill];
  const byBill = o.area.bills[bill];
  if (!meta || !byBill) return { ok: false, message: `The funnel is computed bill by bill. Choose one of ${names} in the question bar to see it for ${o.area.name}.` };
  const key = byBill.settings[o.settingKey] ? o.settingKey : "official";
  const b = byBill.settings[key]!;
  // Paul (2026-11-30): no station area while rail stop data is missing: the reason, no stage figures (never 0)
  if (b.not_available) return { ok: false, message: `${b.not_available}.` };
  const notes: Note[] = [];
  const f = (p: string) => `${o.paths.funnel}#/bills/${bill}/settings/${key}${p}`;
  const say = (text: string, src: string | null = null) => notes.push({ text, src });
  if (key === "official" && (o.changed || o.settingKey !== key)) say("This funnel shows the bill's official settings; your changed settings are in the results above.");
  if (key !== "official") say("Your assumptions: a full model run at your settings (untested combination).");
  if (b.reach === "partly_reached") say(`${meta.name} reaches part of ${o.area.name}; every stage counts only the municipalities it reaches.`, f("/reach"));
  if (b.reach === "uncertain") {
    say("Reach here is a question for counsel. The figures follow the run's reading.", f("/reach"));
    // D-396: the other reading in plain words (the bundle's label keeps its decision codes for the sources view)
    if (b.other_reading) say(`${otherReadingText(b.other_reading.label)}: homes the bill allows, ${headlineOf(b.other_reading.unlocked)}; homes that fit, ${headlineOf(b.other_reading.fits)}.`, `${f("/other_reading")} (${b.other_reading.label} ${b.other_reading.unlocked.source}; ${b.other_reading.fits.source})`);
  }
  if (o.area.split_municipalities) say(`${o.area.split_municipalities} municipalities lie partly in this district; their lots are split by 2020 block housing units.`, `${o.paths.funnel}#/split_municipalities`);
  if (o.area.kind === "municipality" || o.area.kind === "house" || o.area.kind === "senate") say("Steps under Fits use the county's rate (marked county rate); Unlocked is counted municipality by municipality.");
  const notReached = b.reach === "not_reached";
  const NOT_REACHED = `0 homes: ${meta.name} does not reach ${o.area.name}`;
  const hpl = b.homes_per_lot ? (b.homes_per_lot.min === b.homes_per_lot.max ? `${b.homes_per_lot.min} per lot` : `${b.homes_per_lot.min} to ${b.homes_per_lot.max} per lot`) : null;
  const unlocked: StageView = {
    id: "unlocked", ...STAGE_TEXT.unlocked, homes: b.unlocked.homes, observed: false, rows: [], src: `${f("/unlocked")} (${b.unlocked.source})`,
    headline: notReached ? NOT_REACHED : headlineOf(b.unlocked),
    detail: notReached ? null : `${lotsText(b.unlocked.lots)}${hpl ? `; homes ${hpl}` : ""}${grossOf(b.unlocked)}`,
    notes: noteOf(b.unlocked) && !notReached ? [{ text: noteOf(b.unlocked)!, src: `${f("/unlocked")}` }] : [],
  };
  const rows: StepRow[] = STEP_IDS.map((id) => {
    const s = b.fits.steps[id];
    return {
      id, name: STEP_WORDS[id], applies: s.applies, basis: s.applies ? basisText(s) : "", src: `${f(`/fits/steps/${id}`)} (${s.source})`,
      text: s.applies ? `removes ${formatCount(s.removed.p50)} lots (${range(s.removed)}), ${pct(s.share.p50)} of the lots reaching this step (${pct(s.share.p10)} to ${pct(s.share.p90)})`
        : `does not apply to this bill${s.why_not_applied ? `: ${s.why_not_applied}` : ""}`,
    };
  });
  const fits: StageView = {
    id: "fits", ...STAGE_TEXT.fits, homes: b.fits.homes, observed: false, rows, src: `${f("/fits")} (${b.fits.source})`,
    headline: notReached ? NOT_REACHED : headlineOf(b.fits), detail: notReached ? null : `${lotsText(b.fits.lots)}${grossOf(b.fits)}`,
    notes: [{ text: `${ROOM_CHECK}.`, src: `${f("/fits/steps/room")} (${b.fits.steps.room.source})` }],
  };
  const pm = pencilsPassed(o.pIndex) ? o.pArea.modelled?.bills[bill]?.settings[key] ?? null : null;
  const obs = o.pArea.observed;
  const yrs = `${o.pIndex.observed.first_year} to ${o.pIndex.observed.last_year}`;
  const pencils: StageView = pm ? {
    id: "pencils", ...STAGE_TEXT.pencils, homes: pm.homes, observed: false, rows: [], src: `${o.paths.pencils}#/modelled/bills/${bill}/settings/${key} (${pm.source})`,
    headline: notReached ? NOT_REACHED : homesText(pm.homes),
    detail: notReached ? null : `${lotsText(pm.lots)}; ${pct(pm.share.p50)} of the lots that fit (${pct(pm.share.p10)} to ${pct(pm.share.p90)}), at today's costs and rents`,
    notes: [{ text: `Passed its registered test (the builder test, tranche ${o.pIndex.tranche}).`, src: `${o.pIndex.pass_record!.path} (SHA-256 ${o.pIndex.pass_record!.sha256})` }],
  } : {
    id: "pencils", label: OBSERVED_LABEL, plain: OBSERVED_PLAIN, homes: null, observed: true, rows: [], src: `${o.paths.pencils}#/observed (${obs.source})`,
    // D-395: an area with no municipality in the BPS is not an observed zero
    // D-401: a municipality counted only inside a county permit office's total shows the office note, never a zero
    headline: observedHeadline(obs, yrs),
    detail: o.area.kind === "municipality" ? null : observedDetail(obs),
    notes: [{ text: observedWhy(o.pIndex), src: `${o.paths.pencils.replace(/pencils\/.*$/, "pencils/index.json")}#/registration` },
      ...(obs.office_note && obs.covered !== false ? [{ text: `${obs.office_note}.`, src: `${o.paths.pencils}#/observed/office_note` }] : [])],
  };
  const bq: Trio | null = o.built ? { p10: o.built.q[0], p50: o.built.q[1], p90: o.built.q[2] } : b.likely_built.homes;
  const built: StageView = {
    id: "built", ...STAGE_TEXT.built, homes: bq, observed: false, rows: [], src: o.built ? o.built.src : `${f("/likely_built")} (${b.likely_built.source})`,
    headline: notReached ? NOT_REACHED : homesText(bq), detail: null,
    notes: !o.built && b.likely_built.basis === "shared_from_county_by_fits" ? [{ text: BUILT_SHARED, src: `${f("/likely_built/basis")}` }] : [],
  };
  return {
    ok: true,
    view: {
      area: o.area.name, bill: meta.name, setting: key, fixture: o.index.fixture || o.pIndex.fixture, stages: [unlocked, fits, pencils, built], notes,
      sources: [
        `Unlocked, Fits and its steps: bundles/pa/${o.paths.funnel.replace(/^.*funnel_geo/, "funnel_geo")} (run ${o.index.run.run_id}, ${o.index.run.path}, SHA-256 ${o.index.run.sha256}; ${formatWhole(o.index.draws)} draws, seed ${o.index.seed}; ${o.index.decision})`,
        pm ? `Pencils: bundles/pa/${o.paths.pencils.replace(/^.*pencils/, "pencils")}, modelled (${o.pIndex.registration}, tranche ${o.pIndex.tranche}; pass record ${o.pIndex.pass_record!.path}, SHA-256 ${o.pIndex.pass_record!.sha256})`
          : `Pencils stand-in: bundles/pa/${o.paths.pencils.replace(/^.*pencils/, "pencils")}, observed (${o.pIndex.observed.source}); the modelled figures are not read (${o.pIndex.registration}: ${pencilsPassed(o.pIndex) ? "no modelled block for this area and setting" : "not passed"})`,
        `Likely permitted: ${built.src}`,
      ],
    },
  };
}

/** Municipalities to pick in the funnel for the area in scope (its own, or every one at state level), by name. */
export function municipalitiesFor(index: FunnelIndex, geo: Geo): MuniEntry[] {
  const all = index.areas.municipality;
  const pick = geo.kind === "state" || !geo.id ? all
    : geo.kind === "county" ? all.filter((m) => m.county === geo.id)
    : all.filter((m) => m[geo.kind as "house" | "senate"].includes(geo.id!));
  return [...pick].sort((a, b) => a.name.localeCompare(b.name));
}

// ---------------------------------------------------------------- lenses

export type LensId = "rules" | "site" | "market" | "money" | "builder";
export const LENS_NAMES: Record<LensId, string> = { rules: "Rules", site: "Site", market: "Market", money: "Money", builder: "Builder" };
/** Plain readings of a lens or check outcome (keys are the bundle's outcome codes). */
export const OUTCOME_WORDS: Record<string, string> = { green: "clear", yellow: "a partial barrier", red: "a barrier", limited: "limited", not_used: "not used for the colour" };
/** What a lens reads, where its name says more than it tests. */
export const LENS_READS_F5: Partial<Record<LensId, string>> = {
  site: "its land test reads lot room; slope and wetland are not tested for whether a lot can be built on",
  market: "reads demand (absorption, vacancy, homes against households); it has no test of price against cost",
};
export interface LensCheckView { id: string; label: string; value: string; band: string; word: string; outcome: string; used: boolean; reason: string | null; src: string; countyValue: boolean }
export interface LensView { id: LensId; name: string; outcome: string; word: string; basis: string | null; /** the strip text, once: "limited: does not test whether the building pays", never "limited (limited: ...)" */ text: string; reads: string | null; fragile: boolean; checks: LensCheckView[] }
export type LensPick = { ok: true; lenses: LensView[]; bottleneck: string; setting: string; fixture: boolean; sources: string[] } | { ok: false; message: string };

function checkValue(c: LensCheck): string {
  const v = c.value;
  if (v === null) return "";
  if (typeof v === "string") return v;
  const u = /share/.test(c.units) ? pct(v) : Number.isInteger(v) ? formatWhole(v) : v.toFixed(2);
  return /share/.test(c.units) ? `${u} (${c.units})` : `${u} ${c.units}`;
}

export function lensView(o: { area: LensArea; index: LensIndex; policy: PolicyId; settingKey: string; path: string }): LensPick {
  const labels = (Object.keys(o.index.results) as PolicyId[]).map((p) => o.index.results[p]!.label).join(", ");
  if (o.policy === "current") return { ok: false, message: `Choose a policy to see its Five Lenses (${labels}).` };
  const byP = o.area.results[o.policy];
  if (!byP) return { ok: false, message: `The Five Lenses are computed for ${labels}. Choose one of them to see the lenses for ${o.area.name}.` };
  const key = byP.settings[o.settingKey] ? o.settingKey : "official";
  const r = byP.settings[key]!;
  const ptr = `${o.path}#/results/${o.policy}/settings/${key}`;
  const lenses = r.strip.map((s): LensView => {
    const word = OUTCOME_WORDS[s.outcome] ?? s.outcome;
    const basis = s.basis === "full" ? null : s.basis_label ?? (s.basis === "county_value" ? "county value" : "limited");
    return {
    id: s.lens, name: LENS_NAMES[s.lens], outcome: s.outcome, word, basis,
    text: word === "limited" && basis?.startsWith("limited") ? basis : `${word}${basis ? ` (${basis})` : ""}`,
    reads: LENS_READS_F5[s.lens] ?? null, fragile: s.fragile,
    checks: r.checks.map((c, i) => ({ c, i })).filter(({ c }) => c.lens === s.lens).map(({ c, i }) => ({
      id: c.id, label: c.label, value: checkValue(c), band: c.band, word: OUTCOME_WORDS[c.outcome] ?? c.outcome, outcome: c.outcome, used: c.used,
      reason: c.used ? null : c.not_used_reason ?? "", src: `${ptr}/checks/${i} (${c.source})`, countyValue: !!c.county_value,
    })),
  };
  });
  return { ok: true, lenses, bottleneck: r.bottleneck.text, setting: key, fixture: o.index.fixture, sources: [`Five Lenses: bundles/pa/${o.path.replace(/^.*lenses/, "lenses")}, ${o.policy}, ${key} (register ${o.index.register}, package ${o.index.package_version}; Money and Builder basis: ${o.index.money_builder_basis})`] };
}
