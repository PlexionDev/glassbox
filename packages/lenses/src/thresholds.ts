/**
 * Threshold register (LENSES-MOTOR-BUILD.md §2, step V2): thresholds.yaml, its checks and the readable copy for Paul.
 *
 * What:   loadRegister() reads thresholds.yaml; registerErrors() checks every entry (formula, inputs that resolve to a
 *         field of a documented input schema, green / yellow / red thresholds consistent with their direction and
 *         inside their plausible range, a source of a known type with a citation and how it was verified, an evidence
 *         grade, the review state, and the turbocharger basis); registerMarkdown() renders docs/LENSES-THRESHOLDS.md.
 * Why:    Every flag must trace to its inputs, threshold and source (§5); builder and lender thresholds set by
 *         judgment wait for Paul's review before any lens is built (§8, V2).
 * Inputs: the parsed register and this package's input schemas. No lens is computed here.
 */

import { readFileSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { parseYaml } from "./yaml.ts";
import type { Schema } from "./jsonschema.ts";

const PKG = resolve(dirname(fileURLToPath(import.meta.url)), "..");
export const REGISTER_PATH = join(PKG, "thresholds.yaml");

export type Color = "green" | "yellow" | "red";
export interface Source { type: string; citation: string; verification: string; guide_checks?: string[] }
/** A threshold or parameter that must equal a model assumption (value × scale) or a lens parameter. */
export interface Tie { boundary?: "green" | "red"; file?: string; id?: string; scale?: number; parameter?: string }
export interface Rule { kind: "numeric" | "categorical" | "not_colored" | "not_assessed"; direction?: "higher_is_better" | "lower_is_better"; green?: number | string[]; red?: number | string[]; yellow?: string[] }
export interface Check {
  id: string; label: string; applies_to: string[]; level: "county" | "result"; inputs: string[]; formula: string; units: string;
  rule: Rule; bands: Record<Color, string>; source: Source; evidence_grade: string;
  plausible_range: { green?: [number, number]; red?: [number, number]; alternative?: string }; review: string;
  basis: { needs_turbo: boolean; interim_input: string | null; no_input: string | null; interim_view?: "likely_understated" };
  published_in?: ("full_run" | "state_extract")[]; ties?: Tie[]; required_from_turbo?: string;
  /** Known biases, disclosed beside the check in the full brief (D-246). */
  disclosure?: string;
  /** A not-assessed check whose measure is still shown as an uncolored diagnostic (D-246). */
  diagnostic?: boolean;
}
export interface Lens { id: string; name: string; order: number; question: string; checks: Check[] }
export interface Parameter { id: string; label: string; value: number; plausible_range: [number, number]; source: Source; evidence_grade: string; review: string; ties?: Tie[] }
export interface Register {
  version: string; decision: string; status: string; as_of: string; inputs: Record<string, string>; pointers: string;
  source_types: Record<string, string>; evidence_grades: Record<string, string>; review_states: Record<string, string>;
  colors: string; masked_view: string; ruling?: string; rollup: { rule: string; inputs: string[]; inputs_note: string; source: Source; alternatives: string; review: string; mixed_marker: { red_share_at_least: number }; mixed_note: string };
  parameters: Parameter[]; lenses: Lens[];
  lens_rules?: { decision: string; as_of: string; rules: { id: string; label: string; rule: string; review: string }[] };
}

export const LENS_ORDER = ["rules", "site", "market", "money", "builder"];
export const RESULT_KINDS = ["state", "county", "district", "bill", "scenario", "lever"];
const SOURCE_TYPES = ["published_standard", "lending_convention", "literature", "model_assumption", "judgment"];
const GRADES = ["sourced", "derived", "judgment"];
const REVIEWS = ["signed_off", "proposed"];
/** Lenses whose judgment thresholds are builder or lender calls Paul reviews (V2). */
export const PAUL_LENSES = ["money", "builder"];
const PRODUCTS = ["adu", "middle", "midrise"];

export function loadRegister(path = REGISTER_PATH): Register {
  return parseYaml(readFileSync(path, "utf8")) as Register;
}

function deref(root: Schema, s: Schema): Schema {
  for (let i = 0; i < 20 && typeof s["$ref"] === "string"; i++) {
    const m = /^#\/\$defs\/([A-Za-z0-9_-]+)$/.exec(s["$ref"] as string);
    const t = m ? (root["$defs"] as Record<string, Schema> | undefined)?.[m[1]!] : undefined;
    if (!t) throw new Error(`unknown $ref ${String(s["$ref"])}`);
    s = t;
  }
  return s;
}

/** Whether a pointer path resolves to a declared field of the schema ("*" = array items; "[x]" = a key the result supplies). */
export function resolves(root: Schema, path: string[], node: Schema = root): boolean {
  const s = deref(root, node);
  if (!path.length) return true;
  // anyOf: the field resolves through one alternative, or through the node's own properties (anyOf used only for "required" sets).
  if (Array.isArray(s["anyOf"])) {
    const { anyOf, ...own } = s;
    return (anyOf as Schema[]).some((alt) => resolves(root, path, alt)) || (Object.keys(own).some((k) => k === "properties" || k === "items" || k === "additionalProperties") && resolves(root, path, own));
  }
  const [seg, ...rest] = path as [string, ...string[]];
  const props = s["properties"] as Record<string, Schema> | undefined;
  const extra = s["additionalProperties"];
  if (seg === "*") return !!s["items"] && typeof s["items"] === "object" && resolves(root, rest, s["items"] as Schema);
  if (seg === "[product]") return PRODUCTS.every((p) => !!props?.[p] && resolves(root, rest, props[p]!));
  if (/^\[\w+\]$/.test(seg)) return !!extra && typeof extra === "object" && resolves(root, rest, extra as Schema);
  if (props && Object.hasOwn(props, seg)) return resolves(root, rest, props[seg]!);
  if (extra && typeof extra === "object") return resolves(root, rest, extra as Schema);
  // A field typed only as an object (free-form, e.g. a year-keyed table) may be indexed by any key.
  return !props && extra === undefined && JSON.stringify(s["type"] ?? "").includes("object") && rest.length === 0;
}

/** Whether a pointer path is present in a real document ("*" = some element; "[product]" = each of adu, middle,
 *  midrise; another "[x]" = some key). Used to record which published files carry a check's inputs. */
export function present(doc: unknown, path: string[]): boolean {
  if (!path.length) return doc !== undefined;
  const [seg, ...rest] = path as [string, ...string[]];
  if (seg === "*") return Array.isArray(doc) && doc.some((x) => present(x, rest));
  if (!doc || typeof doc !== "object" || Array.isArray(doc)) return false;
  const o = doc as Record<string, unknown>;
  if (seg === "[product]") return PRODUCTS.every((p) => present(o[p], rest));
  if (/^\[\w+\]$/.test(seg)) return Object.values(o).some((v) => present(v, rest));
  return Object.hasOwn(o, seg) && present(o[seg], rest);
}

const INPUT_DOCS: Record<string, string | null> = { run: "run", law_reach: "lawReach", law_loopholes: "lawLoopholes", law_durability: "lawDurability", market_stock: "marketStock", lever_library: null, turbo: null };

/** Every problem with the register; empty = complete and consistent. */
export function registerErrors(reg: Register, schemas: Record<string, Schema>): string[] {
  const out: string[] = [];
  const req = (cond: unknown, msg: string) => { if (!cond) out.push(msg); };
  for (const k of ["version", "decision", "status", "as_of", "inputs", "source_types", "evidence_grades", "review_states", "masked_view", "rollup", "parameters", "lenses"] as const)
    req(reg[k] !== undefined && reg[k] !== null, `register: missing ${k}`);
  const source = (s: Source | undefined, where: string, grade: string) => {
    req(s && SOURCE_TYPES.includes(s.type), `${where}: source type must be one of ${SOURCE_TYPES.join(", ")}`);
    req(s && typeof s.citation === "string" && s.citation.trim().length > 3, `${where}: source has no citation`);
    req(s && typeof s.verification === "string" && s.verification.trim().length > 3, `${where}: source has no verification note`);
    if (s?.type === "literature") req(/\(\d{4}\)/.test(s.citation) && /\d+(\(\d+\))?:\s?\d+/.test(s.citation), `${where}: literature citation needs authors, year, title, journal, volume and pages`);
    if (s?.type === "judgment") req(grade === "judgment", `${where}: a judgment source has evidence grade judgment`);
    req(GRADES.includes(grade), `${where}: evidence grade must be one of ${GRADES.join(", ")}`);
    if (s?.type === "lending_convention") {
      req(/https:\/\/\S+/.test(s.citation) && /\(read \d{4}-\d{2}-\d{2}/.test(s.citation), `${where}: a lending-guide citation gives the guide's URL and the date it was read`);
      req(Array.isArray(s.guide_checks) && s.guide_checks.length > 0, `${where}: a lending-guide citation names its entries in validation/citation_checks.json`);
    }
  };
  const checkInputs = (inputs: string[], w: string) => {
    for (const inp of inputs) {
      const m = /^([a-z_]+):(.*)$/.exec(inp);
      const doc = m?.[1] ?? "";
      req(m && Object.hasOwn(INPUT_DOCS, doc), `${w}: input ${inp} names no documented input`);
      if (doc === "turbo") req(m![2] === "(not adopted)", `${w}: the turbocharger has no schema yet; write turbo:(not adopted)`);
      const schemaKey = INPUT_DOCS[doc];
      if (schemaKey && schemas[schemaKey]) req(resolves(schemas[schemaKey]!, m![2]!.split("/").filter(Boolean)), `${w}: input ${inp} is not a field of ${doc}'s schema`);
    }
  };
  const ids = new Set<string>();
  for (const p of reg.parameters ?? []) {
    const w = `parameter ${p.id}`;
    req(!ids.has(p.id), `${w}: duplicate id`); ids.add(p.id);
    req(typeof p.value === "number" && Array.isArray(p.plausible_range) && p.plausible_range[0]! <= p.value && p.value <= p.plausible_range[1]!, `${w}: value outside its plausible range`);
    source(p.source, w, p.evidence_grade);
    req(REVIEWS.includes(p.review), `${w}: review must be one of ${REVIEWS.join(", ")}`);
  }
  source(reg.rollup?.source, "rollup", "judgment");
  req(Array.isArray(reg.rollup?.inputs) && reg.rollup.inputs.length > 0, "rollup: no inputs");
  checkInputs(reg.rollup?.inputs ?? [], "rollup");
  req(REVIEWS.includes(reg.rollup?.review), "rollup: review state");
  req(typeof reg.rollup?.mixed_marker?.red_share_at_least === "number" && reg.rollup.mixed_marker.red_share_at_least > 0 && reg.rollup.mixed_marker.red_share_at_least < 1, "rollup: mixed_marker.red_share_at_least");
  req(JSON.stringify((reg.lenses ?? []).map((l) => l.id)) === JSON.stringify(LENS_ORDER), `lenses must be ${LENS_ORDER.join(", ")} in that order`);
  for (const lens of reg.lenses ?? []) {
    req(typeof lens.question === "string" && lens.question.endsWith("?"), `lens ${lens.id}: question`);
    req(Array.isArray(lens.checks) && lens.checks.length > 0, `lens ${lens.id}: no checks`);
    for (const c of lens.checks ?? []) {
      const w = `check ${c.id}`;
      req(c.id?.startsWith(`${lens.id}.`), `${w}: id must start with "${lens.id}."`);
      req(!ids.has(c.id), `${w}: duplicate id`); ids.add(c.id);
      for (const k of ["label", "formula", "units"] as const) req(typeof c[k] === "string" && c[k].trim() !== "", `${w}: missing ${k}`);
      req(Array.isArray(c.applies_to) && c.applies_to.length && c.applies_to.every((k) => RESULT_KINDS.includes(k)), `${w}: applies_to must list result kinds (${RESULT_KINDS.join(", ")})`);
      req(["county", "result"].includes(c.level), `${w}: level must be county or result`);
      req(Array.isArray(c.inputs) && c.inputs.length > 0, `${w}: no inputs`);
      checkInputs(c.inputs ?? [], w);
      const runInputs = (c.inputs ?? []).some((i) => i.startsWith("run:"));
      req(!runInputs || (Array.isArray(c.published_in) && c.published_in.includes("full_run") && c.published_in.every((x) => x === "full_run" || x === "state_extract")),
        `${w}: a check with run inputs says which published run files carry them (published_in: [full_run] or [full_run, state_extract])`);
      req(runInputs || c.published_in === undefined, `${w}: published_in is for run inputs only`);
      for (const t of c.ties ?? []) req((t.boundary === "green" || t.boundary === "red") && c.rule?.kind === "numeric", `${w}: a tie names the green or red boundary of a numeric rule`);
      for (const t of (c.ties ?? []).filter((x) => x.parameter)) {
        const par = (reg.parameters ?? []).find((x) => x.id === t.parameter);
        req(par && par.value === (c.rule as Rule)[t.boundary!], `${w}: its ${t.boundary} boundary must equal parameter ${t.parameter}`);
      }
      const r = c.rule ?? ({} as Rule);
      req(["numeric", "categorical", "not_colored", "not_assessed"].includes(r.kind), `${w}: rule kind`);
      for (const b of ["green", "yellow", "red"] as const) req(typeof c.bands?.[b] === "string" && c.bands[b].trim() !== "", `${w}: band ${b} has no text`);
      if (r.kind === "numeric") {
        const g = r.green as number, red = r.red as number;
        req(typeof g === "number" && typeof red === "number", `${w}: numeric rule needs green and red boundaries`);
        req(r.direction === "higher_is_better" ? g > red : r.direction === "lower_is_better" ? g < red : false, `${w}: green must be on the better side of red for its direction`);
        const pr = c.plausible_range ?? {};
        req(Array.isArray(pr.green) && pr.green[0] <= g && g <= pr.green[1], `${w}: green boundary outside its plausible range`);
        req(Array.isArray(pr.red) && pr.red[0] <= red && red <= pr.red[1], `${w}: red boundary outside its plausible range`);
      } else if (r.kind === "categorical") {
        const all = [r.green, r.yellow, r.red].map((x) => (Array.isArray(x) ? x : null));
        req(all.every((x) => x !== null), `${w}: categorical rule needs green, yellow and red lists`);
        const flat = all.flatMap((x) => x ?? []);
        req(new Set(flat).size === flat.length && flat.length > 0, `${w}: categorical values must be listed once`);
        req(typeof c.plausible_range?.alternative === "string", `${w}: categorical rule needs an alternative mapping for sensitivity`);
      } else req(typeof c.plausible_range?.alternative === "string", `${w}: needs a plausible_range alternative`);
      source(c.source, w, c.evidence_grade);
      req(REVIEWS.includes(c.review), `${w}: review must be one of ${REVIEWS.join(", ")}`);
      if (PAUL_LENSES.includes(lens.id) && c.evidence_grade === "judgment" && r.kind !== "not_colored") req(c.review === "signed_off", `${w}: a builder or lender threshold set by judgment carries Paul's sign-off (reviewer's approval of a judgment value)`);
      if (c.basis?.interim_view !== undefined) req(c.basis.interim_view === "likely_understated" && c.basis.needs_turbo && !!c.basis.interim_input && r.kind === "numeric", `${w}: interim_view likely_understated is for a numeric check on an interim input`);
      if (c.required_from_turbo !== undefined) req(c.basis?.needs_turbo && r.kind === "not_assessed", `${w}: required_from_turbo is for a check not assessed until the turbocharger`);
      const b = c.basis;
      req(b && typeof b.needs_turbo === "boolean", `${w}: basis.needs_turbo`);
      const turboInput = (c.inputs ?? []).some((i) => i.startsWith("turbo:"));
      req(!b || b.needs_turbo === turboInput, `${w}: needs_turbo must match a turbo:(not adopted) input`);
      if (b?.needs_turbo) req(b.interim_input || b.no_input, `${w}: needs the turbocharger but says nothing about what it uses meanwhile`);
    }
  }
  return out;
}

const md = (s: string) => s.replace(/\s+/g, " ").trim().replace(/\|/g, "\\|");
const fmt = (n: number | undefined) => (n === undefined ? "" : String(n));
const REVIEW_TEXT: Record<string, string> = { signed_off: "signed off by Paul (2026-10-20): a reviewer's approval of a judgment value, not expert confirmation", proposed: "proposed" };

/** Shares and probabilities are shown as percentages for the reader; the YAML keeps decimals. */
const isShare = (c: Check) => /^(share|probability)/.test(c.units);
const val = (c: Check, n: number) => (isShare(c) ? `${+(n * 100).toFixed(1)}%` : String(n));

function thresholdText(c: Check): string {
  const r = c.rule;
  if (r.kind === "numeric") return `${r.direction === "higher_is_better" ? "higher is better" : "lower is better"}; green ${r.direction === "higher_is_better" ? "≥" : "≤"} ${val(c, r.green as number)}, red ${r.direction === "higher_is_better" ? "<" : ">"} ${val(c, r.red as number)}${isShare(c) ? "" : ` ${md(c.units)}`}`;
  if (r.kind === "categorical") return `green: ${(r.green as string[]).join(", ") || "none"}; yellow: ${(r.yellow ?? []).join(", ") || "none"}; red: ${(r.red as string[]).join(", ") || "none"}`;
  return r.kind === "not_colored" ? "not colored (context only)" : "not assessed (no published input yet)";
}

function rangeText(c: Check): string {
  const p = c.plausible_range;
  if (p.green && p.red) return `green ${val(c, p.green[0])}–${val(c, p.green[1])}; red ${val(c, p.red[0])}–${val(c, p.red[1])}`;
  return md(p.alternative ?? "");
}

/** docs/LENSES-THRESHOLDS.md, generated from the register (a test compares the committed copy). */
export function registerMarkdown(reg: Register): string {
  const L: string[] = [];
  const all = reg.lenses.flatMap((l) => l.checks.map((c) => ({ lens: l, c })));
  const signed = all.filter((x) => x.c.review === "signed_off");
  const signedParams = reg.parameters.filter((p) => p.review === "signed_off");
  L.push("# Five Lenses threshold register", "");
  L.push(`*Generated from packages/lenses/thresholds.yaml (${reg.version}, ${reg.decision}, as of ${reg.as_of}) by \`node packages/lenses/src/cli.ts thresholds-md\`; edit the YAML, not this page. Status: ${reg.status}. The lenses are computed from this register (packages/lenses/src/lenses.ts, LENSES-MOTOR-BUILD.md step V3).*`, "");
  L.push("Each check the five lenses compute (Rules, Site, Market, Money, Builder) is listed with its formula over named published fields, its green / yellow / red thresholds, the source of each threshold, its evidence grade, and the plausible range the sensitivity report will move it across. A threshold changes only through a logged decision with its source, never to make a case look better.", "");
  if (reg.ruling) L.push("## Paul's ruling", "", md(reg.ruling), "");
  if (reg.lens_rules) {
    L.push(`## Lens rules (approved, ${reg.lens_rules.decision}, ${reg.lens_rules.as_of})`, "");
    for (const r of reg.lens_rules.rules) L.push(`- **${md(r.label)}** (\`${r.id}\`, ${r.review}): ${md(r.rule)}`);
    L.push("");
  }
  L.push("## Signed-off judgment values", "");
  L.push(`${signed.length} thresholds, ${signedParams.length} parameters and the roll-up rule are judgment values that Paul signed off on 2026-10-20: a reviewer's approval, not expert confirmation. Where a lender or agency guide bears on a value, the guide is cited and was checked on its own page.`, "");
  L.push("| Check | Threshold | What it means | Plausible range | Source |", "| --- | --- | --- | --- | --- |");
  const means = (c: Check) => c.rule.kind === "not_assessed" ? `Not assessed yet. ${md(c.basis.no_input ?? "")}` : `green: ${md(c.bands.green)} yellow: ${md(c.bands.yellow)} red: ${md(c.bands.red)}${c.basis.interim_view ? " Until the turbocharger: shown as \"interim, likely understated\", with no color." : ""}`;
  for (const { lens, c } of signed) L.push(`| ${lens.name}: ${md(c.label)} (\`${c.id}\`) | ${thresholdText(c)} | ${means(c)} | ${rangeText(c)} | ${md(c.source.citation)} |`);
  for (const p of signedParams) L.push(`| Parameter: ${md(p.label)} (\`${p.id}\`) | ${p.value} | Used in the formulas, not a color line. | ${p.plausible_range[0]}–${p.plausible_range[1]} | ${md(p.source.citation)} |`);
  if (reg.rollup.review === "signed_off") L.push(`| Roll-up of county checks to a state, district or bill | ${md(reg.rollup.rule)} ${md(reg.rollup.mixed_note)} | How a state or district result gets one color from its counties. | ${md(reg.rollup.alternatives)} | ${md(reg.rollup.source.citation)} |`);
  L.push("");
  L.push("## How to read it", "");
  L.push(`- **Colors.** ${md(reg.colors)}`);
  L.push(`- **No-inspection states.** ${md(reg.masked_view)}`);
  L.push(`- **Inputs.** ${md(reg.pointers)}`);
  for (const [k, v] of Object.entries(reg.inputs).filter(([k]) => k !== "published_in")) L.push(`  - \`${k}\`: ${md(v)}`);
  L.push(`- **Source types.** ${Object.entries(reg.source_types).map(([k, v]) => `\`${k}\`: ${md(v)}`).join(" ")}`);
  L.push(`- **Evidence grades.** ${Object.entries(reg.evidence_grades).map(([k, v]) => `\`${k}\`: ${md(v)}`).join(" ")}`);
  L.push(`- **Run files.** ${md(reg.inputs["published_in"] ?? "")}`);
  L.push(`- **Interim basis.** A check marked "needs the turbocharger" uses the interim input named in its row until the developer-choice layer is adopted (V9), and says so on every result. Where the register says the interim input runs low (debt coverage, loan against value, builder margin), the result is shown as "interim, likely understated" with its value and no color (ruling 1).`, "");
  const needTurbo = all.filter((x) => x.c.basis.needs_turbo);
  L.push("## Checks that need the turbocharger", "");
  L.push("| Check | Meanwhile | Shown as |", "| --- | --- | --- |");
  for (const { lens, c } of needTurbo) L.push(`| ${lens.name}: ${md(c.label)} (\`${c.id}\`) | ${md(c.basis.interim_input ?? c.basis.no_input ?? "")} | ${c.basis.interim_view ? "interim, likely understated (no color)" : c.rule.kind === "not_assessed" ? `not assessed${c.required_from_turbo ? `; required from the turbocharger ${md(c.required_from_turbo)}` : ""}` : "interim basis (colored)"} |`);
  L.push("");
  for (const lens of reg.lenses) {
    L.push(`## ${lens.order}. ${lens.name}: ${lens.question}`, "");
    for (const c of lens.checks) {
      L.push(`### ${md(c.label)} (\`${c.id}\`)`, "");
      L.push(`- **Review:** ${REVIEW_TEXT[c.review] ?? c.review}`);
      L.push(`- **Applies to:** ${c.applies_to.join(", ")} (${c.level === "county" ? "computed per county, rolled up" : "computed for the result"})`);
      L.push(`- **Formula:** ${md(c.formula)}`);
      L.push(`- **Inputs:** ${c.inputs.map((i) => `\`${i}\``).join(", ")}`);
      L.push(`- **Thresholds:** ${thresholdText(c)}`);
      L.push(`  - green: ${md(c.bands.green)}`, `  - yellow: ${md(c.bands.yellow)}`, `  - red: ${md(c.bands.red)}`);
      L.push(`- **Source (${c.source.type.replace(/_/g, " ")}):** ${md(c.source.citation)} *Verification:* ${md(c.source.verification)}`);
      L.push(`- **Evidence grade:** ${c.evidence_grade}`);
      L.push(`- **Plausible range:** ${rangeText(c)}`);
      if (c.published_in) L.push(`- **Carried by:** ${c.published_in.includes("state_extract") ? "full run files and the state extracts (docs/generated/runs/pa.json, nh.json)" : "full run files only (not the docs/generated/runs extracts)"}`);
      if (c.source.guide_checks) L.push(`- **Guide check:** ${c.source.guide_checks.map((g) => `\`${g}\``).join(", ")} in validation/citation_checks.json`);
      if (c.required_from_turbo) L.push(`- **Required from the turbocharger:** ${md(c.required_from_turbo)}`);
      if (c.disclosure) L.push(`- **Known biases:** ${md(c.disclosure)}`);
      for (const t of c.ties ?? []) L.push(`- **Tied to:** the ${t.boundary} line equals ${t.parameter ? `parameter \`${t.parameter}\`` : `the model's \`${t.id}\` (${t.file}${t.scale && t.scale !== 1 ? `, × ${t.scale}` : ""})`}; a test fails if they differ`);
      L.push(`- **Turbocharger:** ${c.basis.needs_turbo ? `needed; meanwhile ${md(c.basis.interim_input ?? "not assessed")}${c.basis.interim_view ? ' (shown as "interim, likely understated", no color)' : ""}` : "not needed"}${c.basis.no_input ? `. No input: ${md(c.basis.no_input)}` : ""}`, "");
    }
  }
  L.push("## Parameters", "");
  L.push("Values the formulas need that are not thresholds. Where the model already has the value, the lens uses the same assumption so the two agree.", "");
  L.push("| Parameter | Value | Plausible range | Source | Grade | Review |", "| --- | --- | --- | --- | --- | --- |");
  for (const p of reg.parameters) L.push(`| ${md(p.label)} (\`${p.id}\`) | ${p.value}${(p.ties ?? []).map((t) => ` (= the model's \`${t.id}\`${t.scale && t.scale !== 1 ? ` × ${t.scale}` : ""})`).join("")} | ${p.plausible_range[0]}–${p.plausible_range[1]} | ${md(p.source.citation)} *Verification:* ${md(p.source.verification)} | ${p.evidence_grade} | ${REVIEW_TEXT[p.review] ?? p.review} |`);
  L.push("");
  L.push("## Roll-up", "");
  L.push(`${md(reg.rollup.rule)} ${md(reg.rollup.inputs_note)} Inputs: ${reg.rollup.inputs.map((i) => `\`${i}\``).join(", ")}. ${md(reg.rollup.mixed_note)} Alternatives for the sensitivity report: ${md(reg.rollup.alternatives)} Review: ${REVIEW_TEXT[reg.rollup.review] ?? reg.rollup.review}.`, "");
  return L.join("\n");
}
