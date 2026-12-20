/**
 * A housing impact note for a Pennsylvania bill, laid out the way Pennsylvania fiscal notes are: a heading, the bill
 * number, printer's number and prime sponsor on one line, a table of amounts, then SUMMARY, ANALYSIS and FISCAL IMPACT,
 * a PREPARED BY line and a DATE line, and a closing caution. The layout follows the House Appropriations Committee's
 * notes published on palegis.us (read through pipeline/source_access.py; app/public/bundles/pa/fiscal_notes.json
 * records the notes read and their checksums). It says plainly that Glassbox prepared it, not a committee.
 *
 * What: buildNote carries only figures the model publishes, each with its label and range: added homes over five years
 *       statewide from the bill's published run (answers.json, typical economy), with the result's label first (ADU
 *       "likely high", or a scenario's plain label), and public revenue and costs by level of government from the
 *       public budgets file (fiscal.json through lib/fiscal.ts fiscalView, both readings, statewide). Anything the
 *       model does not publish for the bill reads "not worked out" with the reason. noteText and noteHtml render plain text and HTML.
 *       noteDocx.ts writes the editable Word document from these same fields.
 * Inputs/outputs: plain values; no I/O.
 */
import { RANGE_CHANCE } from "./knownFacts.ts";
import { FISCAL_NOTE_CSS } from "../src/theme/print-styles.ts";
import { dollars, fiscalView, scenarioFor, type Cell, type FiscalBundle, type FiscalPick } from "./fiscal.ts";
import type { AnswersFile } from "./answers.ts";
import { resultLabel, type LockedAdu } from "./resultLabels.ts";
import { longDate, roundHomes } from "./amend.ts";
import type { Q } from "./levers.ts";

export interface NoteBill {
  policy: string; number: string; chamber: string; printers_number: number; sponsor: string; title: string;
  outcome: string | null; status_as_of: string; page: string;
  clauses: { total: number; modelled: string[]; not_modelled: string[]; flagged: string[] };
}
export interface NotesFile {
  about: string;
  /** The published notes whose layout this follows: each read through the guard, with its checksum. */
  layout_basis: { url: string; what: string; sha256: string; read: string }[];
  bills: Record<string, NoteBill>;
}
export interface NoteInput {
  bill: NoteBill;
  /** The bill's published five-year figure (typical economy), its label and the run behind it; null when none. */
  homes: { q: Q; label: string | null; scenario: boolean; measure: string } | null;
  run: { run_id: string; command: string; model_code_sha256: string; data_date: string } | null;
  fiscal: FiscalPick;
  cautions: string[];
  years?: number[];
}
export interface NoteTable { caption: string; cols: string[]; rows: string[][] }
export interface NoteSection { head: string; paras: string[]; list?: string[] }
export interface NoteDoc { heading: string; byline: string; idLine: [string, string][]; status: string | null; table: NoteTable | null; sections: NoteSection[]; prepared: string[]; date: string; footer: string;
  /** The two stored local-net readings, never a subtraction of separate medians. */
  sensitivity?: NoteTable; counsel?: string[]; period?: string;
  policy?: string; billPage?: string; warning?: string;
}

export const NOTE_HEADING = "HOUSING IMPACT NOTE";
export const NOTE_BYLINE = "Laid out as a Pennsylvania fiscal note. Prepared by Glassbox, an open model of housing legislation; not prepared by a committee of the General Assembly.";
export const NOTE_FOOTER = `Every figure is a range from the model's simulated futures under the stated assumptions; actual results may differ. Each figure traces to the run named above.`;

const homesWords = (n: number) => roundHomes(n).toLocaleString("en-US");
const cellWords = (c: Cell): string => ("text" in c ? c.text : `${dollars(c.fig.q[1])} (${dollars(c.fig.q[0])} to ${dollars(c.fig.q[2])})`);
const billWord = (number: string) => (/^SB/.test(number) ? "SENATE BILL NO." : "HOUSE BILL NO.");
const lastName = (s: string) => (s.replace(/\s*\(.*$/, "").trim().split(/\s+/).pop() ?? s);

// bills/definitions/hb2186.json, attached_or_detached.model.gap. The quoted line is
// the clause summary, not statutory text. Other bills can have the same summary.
function counselLine(b: NoteBill, line: string): string {
  if (b.policy !== "hb2186" || line !== "Attached, within the house, or detached on the same lot.") return line;
  return `Does a junior ADU that shares a bathroom with the house meet the bill's requirement for complete independent living facilities? The model includes junior ADUs, so the estimate could be high if these units do not qualify. The clause summary reads “${line}”`;
}

export function buildNote(x: NoteInput): NoteDoc {
  const b = x.bill;
  const f = x.fiscal.ok ? x.fiscal : null;
  const def = f?.readings.find((r) => r.isDefault) ?? null;
  const table: NoteTable | null = def ? {
    caption: `Public revenue and costs a year once the added homes are lived in, statewide, by level of government (${def.label.toLowerCase()}, the default reading): median, then the range ${RANGE_CHANCE}`,
    cols: ["Level of government", "Revenue a year", "Costs a year", "Net for this level"],
    rows: def.rows.map((r) => [r.label, cellWords(r.revenue), cellWords(r.costs), cellWords(r.net)]),
  } : null;
  const gross = f?.readings.find((r) => r.id === "gross");
  const sensitivity: NoteTable | undefined = def?.id === "net_new" && gross ? {
    caption: `Annual net by level of government across Pennsylvania after occupancy. Median and range ${RANGE_CHANCE}.`,
    cols: ["Local governments", def.label, gross.label],
    rows: def.rows.filter((r) => r.level !== "state").map((r) => {
      const other = gross.rows.find((item) => item.level === r.level);
      return [r.label, cellWords(r.net), other ? cellWords(other.net) : "not worked out"];
    }),
  } : undefined;
  const analysis: string[] = [];
  if (x.homes) {
    if (x.homes.label) analysis.push(x.homes.label);
    const allTypes = b.policy === "hb2186" || b.policy === "sb1346";
    analysis.push(`${x.homes.scenario ? "Shown as a scenario, not a headline result. " : ""}In a typical economy, Glassbox estimates permits for about ${homesWords(x.homes.q[1])} added homes statewide over five years (between ${homesWords(x.homes.q[0])} and ${homesWords(x.homes.q[2])} ${RANGE_CHANCE}), relative to current law.`);
    if (allTypes) analysis.push("This estimate includes garage and interior conversions and junior ADUs. The Census new construction series used for current law excludes them.");
    else analysis.push(x.homes.measure + ".");
  } else analysis.push("Added homes: not worked out for this bill.");
  analysis.push(`Of the bill's ${b.clauses.total} clauses, ${b.clauses.modelled.length} set or match what the model runs, ${b.clauses.flagged.length} ${b.clauses.flagged.length === 1 ? "is" : "are"} flagged for counsel, and ${b.clauses.not_modelled.length} ${b.clauses.not_modelled.length === 1 ? "is" : "are"} not modelled (listed below; they add no figure).`);
  const fiscal: string[] = [];
  if (f && def) {
    const st = def.rows.find((r) => r.level === "state");
    fiscal.push(`Commonwealth funds: the model counts state revenue only, ${st ? cellWords(st.revenue) : "not worked out"} a year once the homes are lived in. State costs are not counted, so no net is shown for the Commonwealth.`);
    for (const r of def.rows.filter((r) => r.level !== "state")) fiscal.push(`${r.label}: revenue ${cellWords(r.revenue)}, costs ${cellWords(r.costs)}, net ${cellWords(r.net)} a year.`);
    const one = f.oneTime.filter((o) => !("text" in o.cell));
    if (one.length) fiscal.push(`One-time amounts over the five years: ${one.map((o) => `${o.label.toLowerCase()} ${cellWords(o.cell)}`).join("; ")}.`);
    fiscal.push(...x.cautions);
  } else fiscal.push(`Public revenue and costs: ${x.fiscal.ok ? "not worked out" : x.fiscal.why}.`);
  const sources: string[] = [];
  if (x.run) {
    sources.push(`Run ${x.run.run_id}, model code ${x.run.model_code_sha256}, data as of ${longDate(x.run.data_date)}.`);
    sources.push(`Reproduce: ${x.run.command}`);
  }
  sources.push(`Bill text and status: ${b.page}${b.status_as_of ? ` (status read ${longDate(b.status_as_of)})` : ""}.`);
  if (f) sources.push(`Public revenue and costs: the public budgets file of the same run (fiscal.json), ${sensitivity ? "both readings" : "default reading"}, statewide.`);
  return {
    heading: NOTE_HEADING, byline: NOTE_BYLINE,
    idLine: [[billWord(b.number), b.number.replace(/^\D+\s*/, "")], ["PRINTER'S NO.", String(b.printers_number)], ["PRIME SPONSOR:", lastName(b.sponsor)]],
    status: b.outcome ? `${b.number} ${b.outcome}.` : null,
    table, sensitivity, counsel: b.clauses.flagged.map((line) => counselLine(b, line)), policy: b.policy, billPage: b.page, warning: x.homes?.label ?? undefined,
    period: x.years?.length ? `${x.years[0]} to ${x.years.at(-1)}` : undefined,
    sections: [
      { head: "SUMMARY:", paras: [b.title] },
      { head: "ANALYSIS:", paras: analysis, list: b.clauses.not_modelled.length ? b.clauses.not_modelled.map((c) => `Not modelled: ${c}`) : undefined },
      { head: "FISCAL IMPACT:", paras: fiscal },
      { head: "ASSUMPTIONS AND SOURCES:", paras: sources },
    ],
    prepared: ["Glassbox, an open model of housing legislation", x.run ? `Run ${x.run.run_id}` : "No published run"],
    date: x.run ? longDate(x.run.data_date) : "",
    footer: NOTE_FOOTER,
  };
}

export const NET_MEDIAN_NOTE = "Glassbox subtracts costs from revenue in each simulation, then takes the median. Subtracting the two medians shown can give a different net.";
export const RESIDENT_ASSUMPTION = "The default counts costs for the share of residents assumed to be new to the county. Counting every occupant as new puts an upper bound on service costs. The model leaves out major capital costs. The dollar ranges have not been tested against a past reform.";
export const BUDGET_QUESTION = "How many households would move within the same county, and which towns or schools would need extra capacity?";

/** Plain text, one section after another, ready to paste. */
export function noteText(d: NoteDoc): string {
  const out: string[] = [d.heading, d.byline, "", d.idLine.map(([k, v]) => `${k} ${v}`).join("    ")];
  if (d.status) out.push(d.status);
  if (d.period) out.push(`Pennsylvania, statewide, ${d.period}, typical economy`);
  for (const s of d.sections) {
    out.push("", s.head);
    if (s.head === "FISCAL IMPACT:") {
      for (const table of [d.table, d.sensitivity]) {
        if (!table) continue;
        out.push("", table.caption, table.cols.join(" | "));
        for (const r of table.rows) out.push(r.join(" | "));
        if (table === d.table) out.push("", NET_MEDIAN_NOTE);
      }
      if (d.sensitivity) out.push("", RESIDENT_ASSUMPTION, BUDGET_QUESTION);
    }
    out.push(...s.paras);
    if (s.head === "ANALYSIS:" && d.counsel?.length) out.push(...d.counsel.map((line) => `For counsel: ${line}`));
    if (s.list) out.push(...s.list.map((l) => `  ${l}`));
  }
  out.push("", `PREPARED BY: ${d.prepared.join(", ")}`, `DATE: ${d.date}`, "", d.footer);
  return out.join("\n") + "\n";
}

const esc = (s: string) => s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
/** Standalone HTML compatibility renderer. The .docx download is built separately. */
export function noteHtml(d: NoteDoc): string {
  const id = `<p class="id">${d.idLine.map(([k, v]) => `<span>${esc(k)} ${esc(v)}</span>`).join(" &nbsp; ")}</p>`;
  const table = (tab: NoteTable | undefined | null) => {
    if (!tab) return "";
    const head = tab.cols.map((c) => `<th scope="col">${esc(c)}</th>`).join("");
    const rows = tab.rows.map((r) => `<tr>${r.map((c, i) =>
      i === 0 ? `<th scope="row">${esc(c)}</th>` : `<td>${esc(c)}</td>`).join("")}</tr>`).join("");
    return `<table><caption>${esc(tab.caption)}</caption><thead><tr>${head}</tr></thead><tbody>${rows}</tbody></table>`;
  };
  const secs = d.sections.map((s) => {
    const budget = s.head === "FISCAL IMPACT:" ? table(d.table) + (d.table ? `<p>${esc(NET_MEDIAN_NOTE)}</p>` : "") + table(d.sensitivity) +
      (d.sensitivity ? `<p>${esc(RESIDENT_ASSUMPTION)}</p><p>${esc(BUDGET_QUESTION)}</p>` : "") : "";
    const review = s.head === "ANALYSIS:" ? d.counsel?.map((line) => `<p>For counsel: ${esc(line)}</p>`).join("") ?? "" : "";
    const list = s.list ? `<ul>${s.list.map((l) => `<li>${esc(l)}</li>`).join("")}</ul>` : "";
    return `<h2>${esc(s.head)}</h2>${budget}${s.paras.map((p) => `<p>${esc(p)}</p>`).join("")}${review}${list}`;
  }).join("");
  return `<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><title>${esc(`${d.heading}: ${d.idLine[0]![0]} ${d.idLine[0]![1]}`)}</title><style>${FISCAL_NOTE_CSS}</style></head><body><h1>${esc(d.heading)}</h1><p class="by">${esc(d.byline)}</p>${id}${d.status ? `<p>${esc(d.status)}</p>` : ""}${d.period ? `<p>Pennsylvania, statewide, ${esc(d.period)}, typical economy</p>` : ""}${secs}<h2>PREPARED BY:</h2><p>${esc(d.prepared.join(", "))}</p><h2>DATE:</h2><p>${esc(d.date)}</p><p class="foot">${esc(d.footer)}</p></body></html>\n`;
}

/** The note's inputs from the committed bundles: the bill's published answer and run, and its public budgets, statewide. */
export function noteInput(notes: NotesFile, answers: AnswersFile, fiscal: FiscalBundle | null, policy: string, adu: LockedAdu | null): NoteInput | null {
  const bill = notes.bills[policy];
  if (!bill) return null;
  const choice = answers.choices.find((c) => c.id === policy) ?? null;
  const five = choice?.conditions.typical?.five_year ?? null;
  const ref = choice ? answers.runs[choice.run] ?? null : null;
  const dates = (ref?.data_versions ?? []).map((d) => d.fetched_at).filter((x): x is string => !!x).sort();
  const label = choice ? resultLabel(choice, adu) : null;
  return {
    bill, years: answers.forecast_years,
    homes: five && choice ? { q: [five.p10, five.p50, five.p90], label: label?.text ?? null, scenario: label?.kind === "demoted", measure: choice.measure } : null,
    run: ref ? { run_id: ref.run_id, command: ref.command, model_code_sha256: ref.model_code_sha256, data_date: dates.at(-1)?.slice(0, 10) ?? "" } : null,
    fiscal: fiscalView(fiscal, policy, { kind: "state", id: null }, answers.state),
    // HB 2155 reads the parking benchmark's run: said first, as the public budgets panel says it
    cautions: [...(fiscal ? [scenarioFor(fiscal, policy)?.note].filter((x): x is string => !!x) : []), ...(fiscal?.cautions ?? []).slice(0, 3)],
  };
}
