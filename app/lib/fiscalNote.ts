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
 *       public budgets file (fiscal.json through lib/fiscal.ts fiscalView, the default reading, statewide). Anything the
 *       model does not publish for the bill reads "not worked out" with the reason. noteText and noteHtml render the
 *       same document as plain text and as a Word-readable page (light, no script).
 * Inputs/outputs: plain values; no I/O.
 */
import { RANGE_CHANCE } from "./knownFacts.ts";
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
}
export interface NoteTable { caption: string; cols: string[]; rows: string[][] }
export interface NoteSection { head: string; paras: string[]; list?: string[] }
export interface NoteDoc { heading: string; byline: string; idLine: [string, string][]; status: string | null; table: NoteTable | null; sections: NoteSection[]; prepared: string[]; date: string; footer: string }

export const NOTE_HEADING = "HOUSING IMPACT NOTE";
export const NOTE_BYLINE = "Laid out as a Pennsylvania fiscal note. Prepared by Glassbox, an open model of housing legislation; not prepared by a committee of the General Assembly.";
export const NOTE_FOOTER = `Every figure is a range from the model's simulated futures under the stated assumptions; actual results may differ. Each figure traces to the run named above.`;

const homesWords = (n: number) => roundHomes(n).toLocaleString("en-US");
const cellWords = (c: Cell): string => ("text" in c ? c.text : `${dollars(c.fig.q[1])} (${dollars(c.fig.q[0])} to ${dollars(c.fig.q[2])})`);
const billWord = (number: string) => (/^SB/.test(number) ? "SENATE BILL NO." : "HOUSE BILL NO.");
const lastName = (s: string) => (s.replace(/\s*\(.*$/, "").trim().split(/\s+/).pop() ?? s);

export function buildNote(x: NoteInput): NoteDoc {
  const b = x.bill;
  const f = x.fiscal.ok ? x.fiscal : null;
  const def = f?.readings.find((r) => r.isDefault) ?? null;
  const table: NoteTable | null = def ? {
    caption: `Public revenue and costs a year once the added homes are lived in, statewide, by level of government (${def.label.toLowerCase()}, the default reading): median, then the range ${RANGE_CHANCE}`,
    cols: ["Level of government", "Revenue a year", "Costs a year", "Net for this level"],
    rows: def.rows.map((r) => [r.label, cellWords(r.revenue), cellWords(r.costs), cellWords(r.net)]),
  } : null;
  const analysis: string[] = [];
  if (x.homes) {
    if (x.homes.label) analysis.push(x.homes.label);
    analysis.push(`${x.homes.scenario ? "Shown as a scenario, not a headline result. " : ""}${x.homes.measure}: about ${homesWords(x.homes.q[1])} added homes statewide over five years (between ${homesWords(x.homes.q[0])} and ${homesWords(x.homes.q[2])} ${RANGE_CHANCE}), typical economy, relative to current law.`);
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
  if (f) sources.push("Public revenue and costs: the public budgets file of the same run (fiscal.json), default reading, statewide.");
  return {
    heading: NOTE_HEADING, byline: NOTE_BYLINE,
    idLine: [[billWord(b.number), b.number.replace(/^\D+\s*/, "")], ["PRINTER'S NO.", String(b.printers_number)], ["PRIME SPONSOR:", lastName(b.sponsor)]],
    status: b.outcome ? `${b.number} ${b.outcome}.` : null,
    table,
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

/** Plain text, one section after another, ready to paste. */
export function noteText(d: NoteDoc): string {
  const out: string[] = [d.heading, d.byline, "", d.idLine.map(([k, v]) => `${k} ${v}`).join("    ")];
  if (d.status) out.push(d.status);
  if (d.table) {
    out.push("", d.table.caption);
    out.push(d.table.cols.join(" | "));
    for (const r of d.table.rows) out.push(r.join(" | "));
  }
  for (const s of d.sections) {
    out.push("", s.head, ...s.paras);
    if (s.list) out.push(...s.list.map((l) => `  ${l}`));
  }
  out.push("", `PREPARED BY: ${d.prepared.join(", ")}`, `DATE: ${d.date}`, "", d.footer);
  return out.join("\n") + "\n";
}

const esc = (s: string) => s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
/** A Word-readable page (save as .doc): black on white, the note's sections in order, no script. */
export function noteHtml(d: NoteDoc): string {
  const css = "body{font-family:'Times New Roman',serif;font-size:12pt;color:#000;background:#fff;margin:1in}h1{font-size:13pt;text-align:center;margin:0}h2{font-size:12pt;margin:14pt 0 2pt}p{margin:0 0 6pt}.by{text-align:center;font-size:10pt;margin:2pt 0 10pt}.id{display:flex;justify-content:space-between;font-weight:bold}table{border-collapse:collapse;width:100%;font-size:10.5pt;margin:6pt 0}th,td{border:1px solid #000;padding:3pt 5pt;text-align:left;vertical-align:top}caption{text-align:left;font-size:10.5pt;margin-bottom:3pt}.foot{font-size:10pt;margin-top:14pt}";
  const id = `<p class="id">${d.idLine.map(([k, v]) => `<span>${esc(k)} ${esc(v)}</span>`).join(" &nbsp; ")}</p>`;
  const table = d.table ? `<table><caption>${esc(d.table.caption)}</caption><thead><tr>${d.table.cols.map((c) => `<th>${esc(c)}</th>`).join("")}</tr></thead><tbody>${d.table.rows.map((r) => `<tr>${r.map((c, i) => (i === 0 ? `<th>${esc(c)}</th>` : `<td>${esc(c)}</td>`)).join("")}</tr>`).join("")}</tbody></table>` : "";
  const secs = d.sections.map((s) => `<h2>${esc(s.head)}</h2>${s.paras.map((p) => `<p>${esc(p)}</p>`).join("")}${s.list ? `<ul>${s.list.map((l) => `<li>${esc(l)}</li>`).join("")}</ul>` : ""}`).join("");
  return `<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><title>${esc(`${d.heading}: ${d.idLine[0]![0]} ${d.idLine[0]![1]}`)}</title><style>${css}</style></head><body><h1>${esc(d.heading)}</h1><p class="by">${esc(d.byline)}</p>${id}${d.status ? `<p>${esc(d.status)}</p>` : ""}${table}${secs}<h2>PREPARED BY:</h2><p>${esc(d.prepared.join(", "))}</p><h2>DATE:</h2><p>${esc(d.date)}</p><p class="foot">${esc(d.footer)}</p></body></html>\n`;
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
    bill,
    homes: five && choice ? { q: [five.p10, five.p50, five.p90], label: label?.text ?? null, scenario: label?.kind === "demoted", measure: choice.measure } : null,
    run: ref ? { run_id: ref.run_id, command: ref.command, model_code_sha256: ref.model_code_sha256, data_date: dates.at(-1)?.slice(0, 10) ?? "" } : null,
    fiscal: fiscalView(fiscal, policy, { kind: "state", id: null }, answers.state),
    // HB 2155 reads the parking benchmark's run: said first, as the public budgets panel says it
    cautions: [...(fiscal ? [scenarioFor(fiscal, policy)?.note].filter((x): x is string => !!x) : []), ...(fiscal?.cautions ?? []).slice(0, 3)],
  };
}
