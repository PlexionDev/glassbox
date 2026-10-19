/**
 * New Hampshire starter bills (LAW-MOTOR-BUILD.md §4; L7; D-197), in New Hampshire's bill form.
 *
 * What:   buildNHStarterBill(kind, settings, snaps) assembles an ADU or missing-middle starter bill from the clause
 *         library by the §4b preference order (chooseClause, shared with Pennsylvania), in the form the snapshot's
 *         drafting conventions record: 'AN ACT relative to ...', the enacting clause, numbered sections with short
 *         headings, one amending line each ('Amend RSA 674:72, IV to read as follows:', 'Amend RSA 674:72 by inserting
 *         after paragraph XII the following new paragraph:', 'Amend RSA 674 by inserting after section 84 the
 *         following new subdivision:'), and an effective-date section (RSA 14:9-a). A paragraph that replaces current
 *         law keeps the current words it keeps, shows the words it removes in brackets (struck) and the words it adds
 *         (bold italics); all-new matter is regular type. Adaptations are the listed, deterministic rules only, each
 *         recorded with its before and after text.
 *         checkNHStarterBill() runs the §4e checks against the New Hampshire snapshot; leverSettingsNH() maps each
 *         provision to the model's inputs or marks it not modeled with its bias.
 * Why:    The same starter-bill contract as Pennsylvania's (L4) for a second state. No AI: template fill only.
 * Inputs: law snapshots (New Hampshire first), data/nh_starter.json, settings. Output: a StarterBill.
 */

import { readFileSync } from "node:fs";
import { checkLeverSettings, MODEL_PIN, PACKAGE_VERSION, type LeverSettings } from "./contract.ts";
import { textFailures } from "../tools/rules.ts";
import { AI_USE, applyXrefs, chooseClause, cleanExtraction, excerpt, fill, HEADER_FOOTER, items, omittedCheck, omittedRow, partLabel, RANGES, rule, sourcePartsGaps, sourceText, tierLabel, transplantCheck, transplantsOf, typesHeading, typesSlot, typesTitle,
  type Adaptation, type Check, type Fill, type Kind, type Omitted, type Para, type Part, type ProvRow, type Snap, type StarterBill } from "./starter.ts";

export const NH_TEMPLATES = JSON.parse(readFileSync(new URL("../data/nh_starter.json", import.meta.url), "utf8"));
const norm = (s: string) => s.replace(/\s+/g, " ").trim();
const esc = (s: string) => s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
const ROMAN = ["", "I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X", "XI", "XII", "XIII", "XIV", "XV", "XVI", "XVII", "XVIII", "XIX", "XX"];

/** A section's text in the snapshot (RSA), or undefined. */
function section(home: Snap, sec: string): any {
  return (home.records["statute_section"] ?? []).find((s) => s.code === "RSA" && s.section === sec);
}

/** One roman paragraph of a section's current text ('IV. ...' up to the next roman paragraph), verbatim. */
export function paragraphOf(sectionText: string, label: string): string | null {
  const lines = sectionText.split("\n");
  const i = lines.findIndex((l) => l.startsWith(`${label}. `));
  if (i < 0) return null;
  const j = lines.findIndex((l, k) => k > i && /^[IVXL]+(-[a-z])?\. /.test(l));
  return norm(lines.slice(i, j < 0 ? lines.length : j).join(" "));
}

/** Lettered items '(a) ...; (b) ...; or (i) ....' of a clause: keep those whose setting is on, reletter (a), (b), ...,
 *  rejoin with '; ' and '; or' before the last, and point a reference to an item's old place at its new one. */
function letterItems(text: string, keep: Record<string, string>, settings: Record<string, any>, log: Adaptation[], refFrom: string, dropped: { l: string; setting: string | null }[] = []): string {
  const ms = [...text.matchAll(/(?:(?<=:\s)|(?<=;\s)|(?<=;\sor\s))\(([a-z])\)\s/g)];
  if (ms.length < 2) throw new Error("the clause has no lettered items to keep");
  const head = text.slice(0, ms[0]!.index);
  const its = ms.map((m, i) => ({ l: m[1]!, body: text.slice(m.index! + m[0].length, i + 1 < ms.length ? ms[i + 1]!.index : text.length).trim() }));
  const kept = its.filter((it) => keep[it.l] && settings[keep[it.l]!]);
  for (const it of its) if (!kept.includes(it)) dropped.push({ l: it.l, setting: keep[it.l] ?? null });
  if (!kept.length) return "";
  const strip = (b: string) => b.replace(/(;\s*or|;\s*and|;)$/, "").trim();
  const out = kept.map((it, i) => {
    const to = String.fromCharCode(97 + i);
    let b = strip(it.body);
    // A sentence inside the item that names the item by its old place ('This subsection (2)(i)').
    b = rule(b, "reference_to_new_place", new RegExp(`This subsection ${esc(refFrom)}\\(${it.l}\\)`, "g"), `This subparagraph (${to})`, log);
    const sep = i === kept.length - 1 ? (/\.$/.test(b) ? "" : ".") : i === kept.length - 2 ? "; or" : ";";
    return `(${to}) ${b}${sep}`;
  });
  const after = `${head}${out.join(" ")}`.trim();
  log.push({ rule: "lettered_items_kept_and_relettered", before: text, after });
  return after;
}

/** '"Term." Body.' (Title 53 form) as New Hampshire's '"Term" means body.' (RSA 674:71 form). */
function nhDefinitions(clauseText: string, terms: string[], log: Adaptation[]): string[] {
  return terms.map((term) => {
    const m = new RegExp(`"${esc(term)}\\."\\s(.+?)(?=\\s"[A-Z][^"]{1,40}\\."\\s|\\s\\* \\* \\*|$)`).exec(clauseText);
    if (!m) throw new Error(`definition of "${term}" not found in the clause`);
    const after = `"${term}" means ${m[1]!.replace(/^(A|An|The) /, (w) => w.toLowerCase())}`;
    log.push({ rule: "nh_definition_form", before: m[0], after });
    return after;
  });
}

/** A part's lettered subsection '(a) Heading.--Text' as a New Hampshire paragraph 'I. Text'. */
function nhParagraph(text: string, n: number, log: Adaptation[]): string {
  return rule(text, "nh_paragraph_form", /^\([a-z]\)\s(?:[A-Z][^.]{0,60}\.--)?/, `${ROMAN[n]}. `, log);
}

/** Numbered items directly under a paragraph as New Hampshire subparagraphs ('(1)' -> '(a)'). */
function nhSubparagraphs(text: string, log: Adaptation[]): string {
  return rule(text, "nh_subparagraph_letters", /(?:(?<=:\s)|(?<=;\s)|(?<=;\sor\s)|(?<=\.\s))\((\d)\)\s/g, (_m: string, d: string) => `(${String.fromCharCode(96 + Number(d))}) `, log);
}

export function defaultSettingsNH(kind: Kind): Record<string, number | boolean> {
  return { ...NH_TEMPLATES.bills[kind].defaults };
}

export function buildNHStarterBill(kind: Kind, settingsIn: Partial<Record<string, number | boolean>>, snaps: Snap[], templates: any = NH_TEMPLATES): StarterBill {
  const home = snaps[0]!;
  if (home.jurisdiction.abbr !== "NH") throw new Error("buildNHStarterBill needs the New Hampshire snapshot first");
  const t = templates.bills[kind];
  if (!t) throw new Error(`unknown bill kind ${kind}`);
  const settings = { ...t.defaults, ...settingsIn } as Record<string, any>;
  for (const k of Object.keys(settingsIn)) if (!(k in t.defaults)) throw new Error(`unknown setting ${k}`);
  for (const [k, v] of Object.entries(settings)) {
    const d = t.defaults[k];
    if (typeof d === "boolean" ? typeof v !== "boolean" : !Number.isInteger(v)) throw new Error(`setting ${k} must be ${typeof d === "boolean" ? "true or false" : "a whole number"}`);
    const [lo, hi] = RANGES[k] ?? [0, 0];
    if (typeof v === "number" && (v < lo || v > hi)) throw new Error(`setting ${k} must be between ${lo} and ${hi}`);
  }
  const fmt = (s: string) => s.replace("{types_heading}", typesHeading(settings.max_units)).replace("{types_title}", typesTitle(settings.max_units));
  const all = t.sections.flatMap((x: any) => x.provision ? [x.provision] : (x.new_sections ?? []).flatMap((n: any) => n.provisions));
  const gaps = sourcePartsGaps(all, t.not_carried ?? [], snaps, home.jurisdiction.abbr);
  if (gaps.length) throw new Error(`source parts: ${gaps.join("; ")}`);
  const parts: Part[] = [];
  const prov: ProvRow[] = [];
  const omitted: Omitted[] = [];
  const row = (p: any, clause: any, tier: number, log: Adaptation[], fills: Fill[], part?: string, extract?: string) => prov.push({ provision: p.id, clause: clause.id, source: clause.source,
    ...(clause.source_version ? { source_version: clause.source_version } : {}), state: clause.jurisdiction, year: clause.year, enacted: clause.enacted, ...tierLabel(tier, clause, templates.act, "other state, introduced bill"),
    ...(part ? { part } : {}), adaptations: log, fills, ...(extract ? { source_extract: extract } : {}) });
  // Where each carried part lands (paragraphs of the new sections, in order), for references re-pointed at their new place.
  const places = new Map<string, { section: string; label: string }>();
  for (const sec of t.sections) for (const ns of sec.new_sections ?? []) {
    let k = 0;
    for (const p of ns.provisions) if (!(p.include_if && !settings[p.include_if]) && !p.definitions) { k += 1; if (p.part) places.set(`${chooseClause(p.match, snaps, home.jurisdiction.abbr).clause.id}|${p.part}`, { section: ns.section, label: ROMAN[k]! }); }
  }
  const fmtPlace = (pl: { section: string; label: string }, same: boolean) => same ? `paragraph ${pl.label}` : `RSA ${pl.section}, ${pl.label}`;
  let n = 0;
  for (const sec of t.sections) {
    if (sec.include_if && !settings[sec.include_if]) { if (sec.provision) omitted.push(omittedRow({ effect: "expands", ...sec.provision }, chooseClause(sec.provision.match, snaps, home.jurisdiction.abbr).clause, "", sec.include_if)); continue; }
    const paras: Para[] = [];
    let lead: string;
    if (sec.kind === "amend_paragraph" || sec.kind === "insert_paragraph") {
      const p = sec.provision;
      const { clause, tier } = chooseClause(p.match, snaps, home.jurisdiction.abbr);
      const log: Adaptation[] = []; const fills: Fill[] = [];
      let text = cleanExtraction(clause.text, log, sourceText(snaps, clause));
      const current = section(home, sec.target);
      if (!current) throw new Error(`RSA ${sec.target} is not in the snapshot`);
      if (sec.kind === "amend_paragraph") {
        const old = paragraphOf(current.text, sec.paragraph);
        if (!old) throw new Error(`RSA ${sec.target}, ${sec.paragraph} is not in the snapshot`);
        const body = old.replace(new RegExp(`^${sec.paragraph}\\. `), "");
        let marks: Para["marks"];
        if (p.drop_sentences) {
          // The clause is the current paragraph itself: keep its sentences, remove those on the dropped subject.
          if (norm(text.replace(new RegExp(`^${sec.paragraph}\\. `), "")) !== norm(body)) throw new Error(`${p.id}: the clause is not the current text of RSA ${sec.target}, ${sec.paragraph}`);
          const sents = body.split(/(?<![A-Z]\.[A-Z]\.)(?<=\.)\s+(?=[A-Z])/);  // not after an abbreviation such as 'U.S.'
          if (!sents.some((x) => new RegExp(p.drop_sentences, "i").test(x))) throw new Error(`${p.id}: no sentence of RSA ${sec.target}, ${sec.paragraph} is on '${p.drop_sentences}'`);
          const drop = new RegExp(p.drop_sentences, "i");
          marks = sents.map((x, i) => ({ text: (i ? " " : "") + x, mark: drop.test(x) ? "removed" as const : "kept" as const }));
          text = norm(sents.filter((x) => !drop.test(x)).join(" "));
          log.push({ rule: "sentences_removed_from_current_paragraph", before: body, after: text });
        } else {
          const m = new RegExp(p.from).exec(text);
          if (!m) throw new Error(`${p.id}: opening not found in the clause`);
          const before = text;
          text = text.slice(m.index + m[0].length);
          log.push({ rule: "source_amending_line_and_label_removed", before, after: text });
          marks = [{ text: body, mark: "removed" }, { text: " " + text, mark: "added" }];
        }
        paras.push({ text: `${sec.paragraph}. ${text}`, clause: clause.id, provision: p.id, new: true, marks: [{ text: `${sec.paragraph}. `, mark: "kept" }, ...marks!] });
        lead = `${sec.heading} Amend RSA ${sec.target}, ${sec.paragraph} to read as follows:`;
      } else {
        if (!paragraphOf(current.text, sec.after) || paragraphOf(current.text, sec.paragraph)) throw new Error(`RSA ${sec.target}: paragraph ${sec.after} missing or ${sec.paragraph} already present`);
        const before = text;
        text = text.replace(new RegExp(`^${esc(p.label)}\\s`), `${sec.paragraph}. `);
        log.push({ rule: "nh_paragraph_label", before: before.slice(0, 40), after: text.slice(0, 40) });
        const dropped: { l: string; setting: string | null }[] = [];
        text = letterItems(text, p.letter_items, settings, log, p.label, dropped);
        // Items of a 'may not' list left out widen what towns may still require: logged as parts that expand.
        for (const d of dropped) omitted.push({ ...omittedRow({ effect: "expands", note: "an item of the source's list of prohibited requirements" }, clause, `${p.label}(${d.l})`, d.setting), provision: `${p.id}_item_${d.l}`, source: `${partLabel(clause, "")}(${d.l})` });
        if (!text) continue;
        paras.push({ text, clause: clause.id, provision: p.id, new: true });
        lead = `${sec.heading} Amend RSA ${sec.target} by inserting after paragraph ${sec.after} the following new paragraph:`;
      }
      row(p, clause, tier, log, fills, undefined, norm(clause.text));
      n += 1;
      parts.push({ id: sec.id, label: `${n}`, lead, paras, target: `RSA ${sec.target}`, kind: "amend" });
      continue;
    }
    // A new subdivision of new sections (all-new matter, regular type).
    const head = fmt(sec.subdivision);
    paras.push({ text: head, clause: null, new: true });
    const added: string[] = [];
    for (const ns of sec.new_sections) {
      const nsParas: Para[] = [];
      let k = 0;
      for (const p of ns.provisions) {
        if (p.include_if && !settings[p.include_if]) { omitted.push(omittedRow(p, chooseClause(p.match, snaps, home.jurisdiction.abbr).clause, p.part ?? "", p.include_if)); continue; }
        const { clause, tier } = chooseClause(p.match, snaps, home.jurisdiction.abbr);
        for (const [n, spec] of Object.entries((p.items ?? {}) as Record<string, any>)) if (spec.include_if && !settings[spec.include_if]) omitted.push({ ...omittedRow(p, clause, `${p.part}(${n})`, spec.include_if), provision: `${p.id}_item_${n}` });
        const log: Adaptation[] = []; const fills: Fill[] = [];
        let text = norm(clause.text);
        let extract = "";
        if (p.definitions) {
          const terms = (p.definitions as string[]).filter((term) => (!p.max_units_terms?.[term] || p.max_units_terms[term] <= settings.max_units)
            && (!p.definitions_if?.[term] || settings[p.definitions_if[term]]));
          extract = terms.map((term) => new RegExp(`"${esc(term)}\\."\\s(.+?)(?=\\s"[A-Z][^"]{1,40}\\."\\s|$)`).exec(text)?.[0] ?? "").join(" ");
          for (let d of nhDefinitions(cleanExtraction(text, log, sourceText(snaps, clause)), terms, log)) {
            d = typesSlot(applyXrefs(d, (p.xrefs ?? []).filter((x: any) => d.includes(x.find)), clause, snaps, home.jurisdiction.abbr, (c, x) => places.get(`${c}|${x}`), ns.section, fmtPlace, log), settings.max_units, fills);
            k += 1; nsParas.push({ text: `${ROMAN[k]}. ${d}`, clause: clause.id, provision: p.id, new: true });
          }
        } else {
          extract = excerpt(text, p.part);
          text = cleanExtraction(extract, log, sourceText(snaps, clause));
          if (p.types_slot) text = typesSlot(text, settings.max_units, fills);
          if (p.types_items) text = items(text, {}, (x) => x <= settings.max_units - 1, settings, fills, log);
          if (p.items) text = items(text, p.items, () => true, settings, fills, log);
          text = applyXrefs(text, p.xrefs, clause, snaps, home.jurisdiction.abbr, (c, x) => places.get(`${c}|${x}`), ns.section, fmtPlace, log);
          text = rule(text, "reference_to_new_section", /\bthis chapter\b/g, "this section", log);
          text = fill(text, p.slots, settings, fills);
          k += 1;
          text = nhSubparagraphs(norm(nhParagraph(text, k, log)), log);
          nsParas.push({ text, clause: clause.id, provision: p.id, new: true });
        }
        row(p, clause, tier, log, fills, p.part, extract);
      }
      paras.push({ text: `${ns.section} ${fmt(ns.heading)}${ns.intro ? ` ${ns.intro}` : ""}`, clause: null, new: true }, ...nsParas);
      added.push(ns.section);
    }
    n += 1;
    parts.push({ id: sec.id, label: `${n}`, lead: `${fmt(sec.heading)} Amend RSA ${sec.target} by inserting after section ${sec.after} the following new subdivision:`,
      paras, target: `RSA ${added.join(", ")}`, kind: "add" });
  }
  n += 1;
  parts.push({ id: "effective", label: `${n}`, kind: "effective", target: "", lead: `Effective Date. This act shall take effect ${settings.effective_days} days after its passage.`, paras: [] });
  const bill: StarterBill = { schema_version: 1, kind: "glassbox.starter_bill", law_package_version: PACKAGE_VERSION, bill: kind, name: t.name, jurisdiction: home.jurisdiction,
    snapshot_date: home.snapshot_date, settings, title: fmt(t.title), parts, provenance: prov,
    lever_settings: leverSettingsNH(kind, settings, home, prov.map((r) => r.provision)), ai_use: AI_USE, edited: false, header_footer: HEADER_FOOTER,
    omitted: [...omitted, ...(t.not_carried ?? []).map((nc: any) => omittedRow(nc, chooseClause(nc.match, snaps, home.jurisdiction.abbr).clause, nc.part, null))] };
  bill.transplants = transplantsOf(t, templates.act, prov, bill, snaps, home.jurisdiction.abbr, /^(?:[IVXL]+\. )?"([^"]+)" means/g);
  return bill;
}

// --------------------------------------------------------------------------- settings -> lever-settings (§4c)

type M = { lever: string; mapping: LeverSettings["provisions"][number]["mapping"]; bias?: "over" | "under" | "unknown"; text: string };

function provisionMapNH(kind: Kind, id: string, s: Record<string, any>): M {
  const nm = (lever: string, bias: M["bias"], text: string): M => ({ lever, mapping: "not_modeled", bias, text });
  if (kind === "adu") {
    const both = s.include_no_added_parking && s.include_owner_occupancy_ban;
    const m: Record<string, M> = {
      no_added_parking: both ? { lever: "parking_minimums", mapping: "structural", text: "New Hampshire's ADU run reports the benchmark beyond current law, which removes towns' option to require one added space (nh_adu_parking_required_share, D-052)." }
        : nm("parking_minimums", "over", "The run removes both current-law options (parking and owner occupancy); with only one closed it overstates."),
      owner_occupancy_ban: both ? { lever: "adu_by_right", mapping: "structural", text: "The ADU run beyond current law removes towns' option to require owner occupancy (nh_adu_owner_occupancy_share, D-052)." }
        : nm("adu_by_right", "over", "The run removes both current-law options (parking and owner occupancy); with only one closed it overstates."),
      local_limits: nm("impact_fees", "under", "Limits on impact fees and recorded covenants are not model inputs; the ADU cost is all-in, so lower fees are not credited."),
      adu_types: { lever: "adu_by_right", mapping: "option", text: "Attached and detached ADUs and conversions (RSA 674:71-72): the run is headlined on all ADU types (--adu-headline all_types, D-175)." },
      nh_reach: { lever: "adu_by_right", mapping: "structural", text: "The planning and zoning title reaches every municipality: no place is excluded from the run." },
    };
    return m[id] ?? nm("adu_by_right", "unknown", "No mapping recorded.");
  }
  const m: Record<string, M> = {
    definitions: { lever: "missing_middle", mapping: "structural", text: "Building types counted by the missing-middle run." },
    by_right_use: { lever: "missing_middle", mapping: "set", text: `Up to ${s.max_units} homes per building where single-family homes are allowed: --set middle_max_units=${s.max_units}.` },
    population_thresholds: nm("missing_middle", "over", "Population and density thresholds need town-level inputs the model does not have; small towns are overstated."),
    prohibited_regulations: s.include_no_parking_minimums ? { lever: "parking_minimums", mapping: "option", text: "No parking minimums for these buildings: --middle-parking market; the other limits are not model inputs." }
      : nm("missing_middle", "unknown", "Limits on local regulation are not model inputs."),
    decision_deadline: nm("permit_shot_clocks", "unknown", "No approval-clock variant covers middle housing."),
    nh_reach: { lever: "missing_middle", mapping: "structural", text: "The planning and zoning title reaches every municipality: no place is excluded from the run." },
  };
  return m[id] ?? nm("missing_middle", "unknown", "No mapping recorded.");
}

export function leverSettingsNH(kind: Kind, s: Record<string, any>, home: Snap, ids: string[]): LeverSettings {
  const set: { id: string; value: number }[] = [];
  const options: Record<string, string> = {};
  if (kind === "adu") options["adu-headline"] = "all_types";
  else { set.push({ id: "middle_max_units", value: s.max_units }); if (s.include_no_parking_minimums) options["middle-parking"] = "market"; }
  const P = [...ids, ...(kind === "adu" ? ["adu_types"] : []), "nh_reach"].map((id) => {
    const m = provisionMapNH(kind, id, s);
    return { id, lever: m.lever, mapping: m.mapping, ...(m.mapping === "not_modeled" ? { bias: m.bias!, reason: m.text } : { description: m.text }) };
  });
  return { schema_version: 1, kind: "glassbox.lever_settings", law_package_version: PACKAGE_VERSION,
    jurisdiction: { state_fips: home.jurisdiction.state_fips, name: home.jurisdiction.name },
    source: { kind: "manual", snapshot_date: home.snapshot_date }, provisions: P, model_inputs: { set, options },
    model_pin: { model_code_sha256: MODEL_PIN.model_code_sha256, integration_commit: MODEL_PIN.integration_commit } };
}

// --------------------------------------------------------------------------- §4e checks

export function checkNHStarterBill(bill: StarterBill, home: Snap): Check[] {
  const out: Check[] = [];
  const bad: string[] = [];
  for (const p of bill.parts.filter((x) => x.kind !== "effective")) {
    const secs = p.target.replace(/^RSA /, "").split(", ");
    if (p.kind === "amend") {
      const cur = section(home, secs[0]!);
      if (!cur) { bad.push(`${p.target} (not in the snapshot)`); continue; }
      const para = /RSA \S+, ([IVXL]+) to read/.exec(p.lead)?.[1];
      const after = /after paragraph ([IVXL]+)/.exec(p.lead)?.[1];
      const newPara = /^([IVXL]+)\. /.exec(p.paras[0]?.text ?? "")?.[1];
      if (para && !paragraphOf(cur.text, para)) bad.push(`${p.target}, ${para} (not in the snapshot)`);
      const marks = p.paras[0]?.marks;
      if (para && paragraphOf(cur.text, para) && !p.paras[0]?.edited) {
        // The kept and removed words rebuild the current paragraph exactly, and something changes.
        const rebuilt = (marks ?? []).filter((m) => m.mark !== "added").map((m) => m.text).join("");
        if (!marks || rebuilt.replace(/\s+/g, " ").trim() !== paragraphOf(cur.text, para)) bad.push(`${p.target}, ${para} (the marked text does not rebuild current law)`);
        else if (!marks.some((m) => m.mark !== "kept")) bad.push(`${p.target}, ${para} (amended to read as it does now)`);
      }
      if (after && (!paragraphOf(cur.text, after) || (newPara && paragraphOf(cur.text, newPara)))) bad.push(`${p.target}: paragraph ${after} missing or ${newPara} already present`);
    } else {
      for (const s of secs) if (section(home, s)) bad.push(`RSA ${s} (added, but already in the snapshot)`);
      const after = /after section (\S+)/.exec(p.lead)?.[1];
      const chapter = secs[0]!.split(":")[0];
      if (after && !section(home, `${chapter}:${after}`)) bad.push(`RSA ${chapter}:${after} (not in the snapshot)`);
    }
  }
  out.push({ check: "cited sections exist in the snapshot", status: bad.length ? "fail" : "pass",
    detail: bad.length ? bad.join(", ") : `amends ${bill.parts.filter((p) => p.kind === "amend").map((p) => `${p.target}${/, ([IVXL]+) to read/.exec(p.lead)?.[1] ? `, ${/, ([IVXL]+) to read/.exec(p.lead)![1]}` : ""}`).join("; ") || "none"} (in the ${home.snapshot_date} snapshot); adds ${bill.parts.filter((p) => p.kind === "add").map((p) => p.target).join("; ") || "none"} (not in it)` });
  const defs = bill.parts.flatMap((p) => p.paras).flatMap((p) => [...p.text.matchAll(/"([^"]{2,60})" means\s/g)].map((m) => m[1]!));
  const dup = defs.filter((d, i) => defs.indexOf(d) !== i);
  const existing = defs.filter((d) => (home.records["statute_section"] ?? []).some((s) => s.code === "RSA" && s.chapter === "674" && new RegExp(`"${esc(d)}" means`, "i").test(s.text)));
  const body = bill.parts.flatMap((p) => p.paras).filter((p) => !/^[IVXL]+\. "[^"]+" means/.test(p.text)).map((p) => p.text).join(" ").toLowerCase();
  const defParas = bill.parts.flatMap((p) => p.paras).map((p) => p.text).filter((t) => /^[IVXL]+\. "[^"]+" means/.test(t));
  const unused = defs.filter((d) => !body.includes(d.toLowerCase()) && !defParas.some((t) => !t.includes(`"${d}" means`) && t.toLowerCase().includes(d.toLowerCase())));
  out.push({ check: "defined terms defined once and used", status: dup.length || existing.length ? "fail" : unused.length ? "flag" : "pass",
    detail: `${defs.length} terms` + (dup.length ? `; defined twice: ${dup.join(", ")}` : "") + (existing.length ? `; already defined in RSA 674: ${existing.join(", ")}` : "")
      + (unused.length ? `; defined but not used in the operative text: ${unused.join(", ")}` : "") });
  const eff = bill.parts.find((p) => p.kind === "effective");
  const rules = home.records["drafting_rule"] ?? [];
  const sev = rules.find((r) => r.rule_type === "severability" && r.status === "present" && r.observed_absent);
  const hasSev = /severab/i.test(bill.parts.map((p) => p.lead + p.paras.map((x) => x.text).join(" ")).join(" "));
  out.push({ check: "effective date present; severability per convention", status: eff && sev && !hasSev ? "pass" : "fail",
    detail: `${eff?.lead ?? "no effective-date section"} Severability: ${sev ? `no clause, by convention ${sev.id} (observed in ${sev.observed_in.length} enacted bills)` : "no convention recorded"}.` });
  out.push(omittedCheck(bill));
  out.push(transplantCheck(bill, home, "RSA", (to) => `"${to}"`));
  const lv = checkLeverSettings(bill.lever_settings);
  const mapped = new Set(bill.lever_settings.provisions.map((p) => p.id));
  for (const r of bill.provenance) if (!mapped.has(r.provision)) lv.push(`provision ${r.provision} has no lever mapping`);
  const nm = bill.lever_settings.provisions.filter((p) => p.mapping === "not_modeled");
  out.push({ check: "each provision maps to a lever or is not modeled with a bias", status: lv.length ? "fail" : "pass",
    detail: lv.length ? lv.join("; ") : `${bill.lever_settings.provisions.length} provisions; not modeled: ${nm.map((p) => `${p.id} (bias ${p.bias})`).join(", ") || "none"}` });
  const reach = (home.records["reach"] ?? []).filter((r) => r.statute === NH_TEMPLATES.act.reach_statute);
  const excl = reach.filter((r) => r.covered !== "y");
  const none = reach.find((r) => r.no_excluded_class);
  out.push({ check: "reach check run", status: !reach.length ? "fail" : excl.length ? "flag" : "pass",
    detail: `An amendment of the planning and zoning title reaches ${reach.filter((r) => r.covered === "y").map((r) => r.local_government_class).join("; ")}.`
      + (excl.length ? ` Not reached: ${excl.map((r) => r.local_government_class).join("; ")}.` : ` ${none?.no_excluded_class ?? "No class excluded."}`) });
  const gen = [bill.title, ...bill.parts.flatMap((p) => [p.lead, ...p.paras.filter((x) => x.clause === null || x.edited).map((x) => x.text)]), bill.ai_use, HEADER_FOOTER, bill.disclaimer ?? ""].join("\n");
  const words = textFailures(gen, "generated text", true);
  out.push({ check: "banned words and neutrality (generated wording)", status: words.length ? "fail" : "pass", detail: words.length ? words.join("; ") : "none found" });
  out.push({ check: "number validator (appendix numbers match the run bundle)", status: "pending", detail: "runs at PDF export (Rules Gate R14 validator, tools/brief_check.py)" });
  return out;
}
