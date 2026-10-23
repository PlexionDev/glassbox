/**
 * Starter-bill rendering (LAW-MOTOR-BUILD.md §4d): Word blocks, HTML for the PDF, and the impact appendix.
 *
 * What:   billBlocks()   the bill as Word blocks: header note, title, enacting clause, sections (added text underlined,
 *                        edited text highlighted), §4e checks, reach check, provenance table, adaptations, AI-use line;
 *         billHtml()     the same as HTML for printing, with the §4d header and footer on every page (the header and
 *                        footer rows of a page-wide table, which Chromium repeats on each printed page) and the
 *                        impact appendix;
 *         appendixHtml() the impact appendix from ONE model run: statewide range, the district table read through the
 *                        run-bundle reference (D-205; replaced D-201's interim "district effects not computed"),
 *                        limits, run ID and snapshot date. Every number is an anchor (Rules Gate R14 markup) that names
 *                        its JSON Pointer in the run file, so tools/brief_check.py re-checks it against the run.
 * Why:    Word for counsel; a PDF whose numbers are machine-checked against the run.
 */

import type { Block, Run } from "./docx.ts";
import type { Check, StarterBill } from "./starter.ts";
import { IMPACT_NOT_COMPUTED, lawInputsLine, MODEL_LIMITS, MODEL_PIN, type RunBundleRef } from "./contract.ts";

const NH_ENACTING = "Be it Enacted by the Senate and House of Representatives in General Court convened:";

const h = (s: string) => s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");

export function billBlocks(bill: StarterBill, checks: Check[], impactNote: string): Block[] {
  const B: Block[] = [];
  const p = (runs: Run[] | string, style?: "title" | "heading" | "small" | "center"): void => { B.push({ kind: "p", runs: typeof runs === "string" ? [{ text: runs }] : runs, ...(style ? { style } : {}) }); };
  p(`${bill.jurisdiction.name} starter bill: ${bill.name}`, "title");
  p(`Law snapshot ${bill.snapshot_date}. Glassbox law package ${bill.law_package_version}.`, "small");
  p(lawInputsLine(bill.law_inputs ?? []), "small");
  if (bill.disclaimer) p([{ text: bill.disclaimer, bold: true }]);
  p("AN ACT", "center");
  p(bill.title);
  if (bill.jurisdiction.abbr === "NH") {
    // New Hampshire form: enacting clause, numbered sections; in a paragraph that replaces current law, added words in
    // bold italics and removed words in brackets struck through; all-new matter in regular type.
    p(NH_ENACTING);
    for (const part of bill.parts) {
      p([{ text: `${part.label} `, bold: true }, { text: part.lead }]);
      for (const para of part.paras) p(para.marks && !para.edited
        ? para.marks.map((m): Run => m.mark === "added" ? { text: m.text, bold: true, italic: true } : m.mark === "removed" ? { text: `[${m.text}]`, strike: true } : { text: m.text })
        : [{ text: para.text, highlight: !!para.edited }]);
    }
    p("Added words appear in bold italics; removed words appear in brackets and struck through; all-new matter appears in regular type (New Hampshire convention); highlighted text was edited after generation.", "small");
  } else {
    p("The General Assembly of the Commonwealth of Pennsylvania hereby enacts as follows:");
    for (const part of bill.parts) {
      p([{ text: `${part.label} `, bold: true }, { text: part.lead }]);
      for (const para of part.paras) p([{ text: para.text, underline: para.new && para.text !== "* * *", highlight: !!para.edited }]);
    }
    p("Underlined text is new (Pennsylvania convention for added words); highlighted text was edited after generation.", "small");
  }
  p("Pre-export checks (§4e)", "heading");
  B.push({ kind: "table", head: ["Check", "Result", "Detail"], rows: checks.map((c) => [c.check, c.status, c.detail]) });
  p("Provenance", "heading");
  B.push({ kind: "table", head: ["Provision", "Clause", "Source", "State", "Year", "Enacted", "Preference tier"],
    rows: bill.provenance.map((r) => [r.provision, r.clause, r.source + (r.part ? ` (${r.part})` : ""), r.state, String(r.year), r.enacted ? "yes" : "no", r.tier]) });
  p("Source parts not carried", "heading");
  B.push({ kind: "table", head: ["Source part", "Effect on the permission", "Setting that carries it", "Note"],
    rows: (bill.omitted ?? []).length ? bill.omitted.map((o) => [o.source, o.effect, o.setting ? `${o.setting} (off)` : "none", o.note]) : [["none: every part of the source clauses is carried", "", "", ""]] });
  p("Adaptations and filled settings", "heading");
  const ad = bill.provenance.flatMap((r) => [...r.adaptations.map((a) => [r.provision, a.rule, a.before, a.after]), ...r.fills.map((f) => [r.provision, `setting ${f.key}`, f.before, f.after])]);
  B.push({ kind: "table", head: ["Provision", "Rule or setting", "Before", "After"], rows: ad.length ? ad : [["none", "", "", ""]] });
  p(bill.ai_use, "small");
  p(impactNote, "small");
  return B;
}

function blocksHtml(blocks: Block[]): string {
  return blocks.map((b) => {
    if (b.kind === "table") return `<table><thead><tr>${b.head.map((x) => `<th>${h(x)}</th>`).join("")}</tr></thead><tbody>${b.rows.map((r) => `<tr>${r.map((c) => `<td>${h(c)}</td>`).join("")}</tr>`).join("")}</tbody></table>`;
    const inner = b.runs.map((r) => { let t = h(r.text); if (r.underline) t = `<u>${t}</u>`; if (r.strike) t = `<s>${t}</s>`; if (r.italic) t = `<i>${t}</i>`; if (r.highlight) t = `<mark>${t}</mark>`; if (r.bold) t = `<b>${t}</b>`; return t; }).join("");
    return b.style === "title" ? `<h1>${inner}</h1>` : b.style === "heading" ? `<h2>${inner}</h2>` : `<p class="${b.style ?? ""}">${inner}</p>`;
  }).join("\n");
}

const CSS = `@page{size:Letter;margin:0.9in 0.85in}body{font:11pt/1.45 Georgia,serif;color:#111;background:#fff}h1{font-size:15pt;text-align:center}
h2{font-size:12pt;margin-top:18pt}p.center{text-align:center}p.small{font-size:9pt;color:#444}table{border-collapse:collapse;width:100%;font-size:8pt;margin:6pt 0}
td,th{border:1px solid #999;padding:2pt 4pt;vertical-align:top;text-align:left}table.page{border:0;margin:0;font-size:inherit}table.page>thead td,table.page>tfoot td{border:0;font-size:8pt;color:#333;text-align:center;padding:4pt 0}
table.page>tbody>tr>td{border:0;padding:0}u{text-decoration:underline}mark{background:#ffef8a}.appendix{page-break-before:always}`;

export function billHtml(bill: StarterBill, checks: Check[], impactNote: string, appendixBody: string | null): string {
  const hf = h(bill.header_footer);
  return `<!doctype html><html lang="en"><head><meta charset="utf-8"><title>${h(`${bill.jurisdiction.name} starter bill: ${bill.name}`)}</title><style>${CSS}</style></head><body>
<table class="page"><thead><tr><td class="hf top">${hf}</td></tr></thead><tfoot><tr><td class="hf bottom">${hf}</td></tr></tfoot><tbody><tr><td>
${blocksHtml(billBlocks(bill, checks, impactNote))}
${appendixBody ? `<section class="appendix">${appendixBody}</section>` : `<p>Impact: ${IMPACT_NOT_COMPUTED}.</p>`}
</td></tr></tbody></table>
</body></html>
`;
}

// --------------------------------------------------------------------------- impact appendix (R14 anchors)

const fmtInt = (v: number) => Math.round(v).toLocaleString("en-US");
const get = (o: any, ptr: string) => ptr.split("/").slice(1).reduce((a, k) => (a == null ? undefined : a[k.replace(/~1/g, "/").replace(/~0/g, "~")]), o);
const n = (run: any, ptr: string) => { const v = get(run, ptr); if (typeof v !== "number") throw new Error(`run file: ${ptr} is not a number`); return `<span class="n" data-src="run" data-path="${ptr}" data-rule="int">${fmtInt(v)}</span>`; };
const s = (run: any, ptr: string) => { const v = get(run, ptr); if (typeof v !== "string") throw new Error(`run file: ${ptr} is not a string`); return `<span class="n" data-src="run" data-path="${ptr}" data-rule="str">${h(v)}</span>`; };
const rng = (run: any, base: string) => `${n(run, base + "/p50")} (<span class="k" data-lit="interval">80%</span> range ${n(run, base + "/p10")} to ${n(run, base + "/p90")})`;

const WORDS = ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine"];
/** A lever row's name for the appendix, digit-free ('prohibited regulations item six'). */
export const leverLabel = (p: { id: string }) => p.id.replace(/_/g, " ").replace(/\d/g, (d) => WORDS[Number(d)]!);
/** The benchmark size in a limit is an R14 definition literal; no other digit may appear outside an anchor. */
const digitsAsLiterals = (t: string) => t.replace(/600 sq ft/g, '<span class="k" data-lit="def">600 sq ft</span>');

const x = (run: any, ptr: string) => { const v = get(run, ptr); if (v === undefined) throw new Error(`run file: ${ptr} missing`); return `<span class="n" data-src="run" data-path="${ptr}" data-rule="exact">${h(String(v))}</span>`; };
const dp1 = (run: any, ptr: string) => `<span class="n" data-src="run" data-path="${ptr}" data-rule="dp1">${(get(run, ptr) as number).toFixed(1)}</span>`;

/** The run's years, economy and decisive assumption, each only when the run file holds it (D-201). */
function context(run: any, bill: StarterBill): string {
  const items: string[] = [];
  const fy = get(run, "/forecast_years");
  if (Array.isArray(fy) && fy.length) items.push(`<li>Years: ${x(run, "/forecast_years/0")} to ${x(run, `/forecast_years/${fy.length - 1}`)}.</li>`);
  if (typeof get(run, "/treasury_10y_used/pct") === "number" && typeof get(run, "/conditions/cost_to_value_drift_pct") === "number")
    items.push(`<li>Economy: the <span class="k" data-lit="def">10-year</span> Treasury is held at ${dp1(run, "/treasury_10y_used/pct")}% (its ${x(run, "/treasury_10y_used/year")} average), and construction costs grow at the pace of home values plus ${x(run, "/conditions/cost_to_value_drift_pct")}% a year. The figures compare policies under one economy; they do not forecast the cycle.</li>`);
  const i = bill.bill === "missing_middle" ? 1 : 0;
  const at = get(run, `/scenarios/${i}/decisive_assumption/five_year_total_p50_at`);
  if (at && typeof at === "object" && Object.keys(at).length >= 2 && typeof get(run, `/scenarios/${i}/decisive_assumption/assumption`) === "string") {
    const keys = Object.keys(at).sort((a, b) => Number(a.replace(/^\D+/, "")) - Number(b.replace(/^\D+/, "")));
    const ptr = (k: string) => `/scenarios/${i}/decisive_assumption/five_year_total_p50_at/${k.replace(/~/g, "~0").replace(/\//g, "~1")}`;
    items.push(`<li>Decisive assumption${bill.bill === "adu" ? " (detached ADUs)" : ""}: ${s(run, `/scenarios/${i}/decisive_assumption/assumption`)}. Across its tested values the central estimate moves from ${n(run, ptr(keys[0]!))} to ${n(run, ptr(keys.at(-1)!))}.</li>`);
  }
  return items.length ? `<h2>Years, economy and the decisive assumption</h2>\n<ul>${items.join("\n")}</ul>` : "";
}

/** Local standards the bill leaves in force (not-modeled rows on practices it leaves open): each pushes the estimate high. */
function localStandards(bill: StarterBill): string {
  const left = bill.lever_settings.provisions.filter((p) => p.mapping === "not_modeled" && p.bias === "over" && (p as any).category && (p as any).included !== false);
  return left.length ? `<li>Local standards the bill leaves in force (not modeled; each pushes the estimate high): ${left.map((p) => h(leverLabel(p))).join("; ")}.</li>` : "";
}

/** Headline scenario and the benchmark whose district balance the run reports, per bill kind. */
export const APPENDIX_SCENARIO = { adu: { headline: "/adu_all_types_scenario/increment_vs_baseline/five_year_total", counts: "adu_benchmark", countsLabel: "the detached ADU benchmark" },
  missing_middle: { headline: "/scenarios/1/increment_vs_baseline/five_year_total", counts: "missing_middle_benchmark", countsLabel: "the missing-middle benchmark" } } as const;

/** The appendix page (its own HTML document, checked by R14) and its body (inserted into the bill's PDF). */
const PA_REACH_LIMIT = "The run leaves out Philadelphia and Pittsburgh: the Planning Code's definition does not name first- or second-class cities, so Philadelphia and Pittsburgh are treated as excluded; whether \"home rule municipality\" brings them in is a question for counsel (reach check).";

/** `reachLimit`: the appendix's reach line (the state's template); Pennsylvania's MPC line by default. */
/** D-241: the label every district table carries until a within-county district split passes its test. */
export const DISTRICT_CAVEAT = "District ranges likely understate uncertainty";
/** D-241: the experiment id of the adopted within-county district split ("" = none); the label is lifted only for it. */
export const ADOPTED_DISTRICT_SPLIT: string = "E-181";

/** Rows per chamber in the appendix's district table (largest central increments); every district is in the bundle and the run file. */
export const APPENDIX_DISTRICT_TOP = 10;

/** D-205: the district table, read through the run-bundle reference (its rows name the run-file pointers the anchors use). */
function districtSection(run: any, bundle: RunBundleRef | undefined, bill: StarterBill): string {
  const res = bundle?.results;
  if (!res || res.masked || !res.districts?.length) return "<p>District results: this run file holds no per-district increments (a run made before they were added, or as of a past date).</p>";
  const want = bill.bill === "adu" ? ["adu_all_types", "adu_benchmark"] : ["missing_middle_benchmark"];
  const blk = want.map((w) => res.districts!.find((d) => d.scenario === w)).find(Boolean);
  if (!blk) return "<p>District results: the run's district increments do not include this bill's scenario.</p>";
  const esc = (x: string) => x.replace(/~/g, "~0").replace(/\//g, "~1");
  const table = (ch: "lower" | "upper", label: string) => {
    const rows = blk.rows.filter((r) => r.chamber === ch && r.reached && r.homes_added_five_year).sort((a, b) => b.homes_added_five_year!.p50 - a.homes_added_five_year!.p50 || a.district.localeCompare(b.district)).slice(0, APPENDIX_DISTRICT_TOP);
    const notReached = blk.rows.filter((r) => r.chamber === ch && !r.reached).length;
    const body = rows.map((r) => `<tr><td>${s(run, r.pointer + "/district")}</td><td>${rng(run, `${r.pointer}/homes_added_five_year/${esc(blk.scenario)}/homes_added_five_year`)}</td>`
      + `<td>${r.balance_current_law ? n(run, r.pointer + "/balance_2027_2031/current_law/p50") : "—"}</td><td>${r.balance_with ? n(run, `${r.pointer}/balance_2027_2031/${esc(blk.scenario)}/p50`) : "—"}</td></tr>`).join("\n");
    return `<h3>${label}</h3>\n<table><thead><tr><th>District</th><th>Homes added over five years</th><th>Balance, current law (central)</th><th>Balance, with the bill (central)</th></tr></thead><tbody>\n${body}\n</tbody></table>`
      + (notReached ? "\n<p>Some districts are not reached by the bill (wholly inside a place the run leaves out, or with no lots it reaches): they show 0 homes and are listed in the run file's district checks.</p>" : "");
  };
  // D-241 (Paul 2026-10-21): until a within-county district split passes its test, every district table carries this label.
  const adopted = ADOPTED_DISTRICT_SPLIT !== "" && run?.district_increments?.allocation_uncertainty?.experiment === ADOPTED_DISTRICT_SPLIT;
  const caveat = adopted ? "" : `<p><strong>${DISTRICT_CAVEAT}</strong>: each county's homes are shared out to its districts by population, with no allowance for where in the county they are built, so district ranges are likely too narrow.</p>\n`;
  const e181 = run?.district_increments?.allocation_uncertainty?.experiment === "E-181";
  const how = e181 ? "shared out to its districts by where homes were built in the county in recent years, with a range from how far that rule missed before (in counties with a place the bill does not reach, only the districts outside that place)"
    : "shared out to its districts by population (in counties with a place the bill does not reach, only the population outside that place)";
  return `${caveat}<p>Homes the bill adds in each legislative district over the five years: each county's added homes, draw by draw, ${how}, so each range is the district's own; districts with the largest central figures are shown, and every district is in the run file. Balance: net household growth against new homes plus vacant homes returned to use over the same five years (negative means short of homes).</p>
${table("lower", "State House districts")}
${table("upper", "State Senate districts")}`;
}

/** D-223: the caution beside the headline for this kind of bill (model-limits.json headline_caution), references as literals. */
function headlineCaution(kind: string): string {
  const e = MODEL_LIMITS[kind] as { headline_caution?: string } | string | undefined;
  if (!e || typeof e === "string" || !e.headline_caution) return "";
  return ` <strong>${h(e.headline_caution).replace(/D-\d{3}|E-\d{3}c?/g, (m) => `<span class="k" data-lit="ref">${m}</span>`)}</strong>`;
}

/** D-228 (Paul, C1): the held E-074 alternative estimate for this bill kind and state (model-limits.json), in words. */
function alternativeEstimate(kind: string, fips: string): string {
  const e = MODEL_LIMITS[kind] as { alternative_estimate?: Record<string, string> } | string | undefined;
  const t = e && typeof e !== "string" ? e.alternative_estimate?.[fips] : undefined;
  return t ? ` ${h(t).replace(/D-\d{3}|E-\d{3}c?/g, (m) => `<span class="k" data-lit="ref">${m}</span>`)}` : "";
}

/** D-222: the model's own limits for this kind of bill (model-limits.json), with limit, decision and experiment references as literals. */
function modelLimit(kind: string): string {
  const e = MODEL_LIMITS[kind];
  if (!e || typeof e === "string") return "";
  return `<li>${h(e.text).replace(/limit \d+|D-\d{3}|E-\d{3}c?/g, (m) => `<span class="k" data-lit="ref">${m}</span>`)}</li>`;
}

export function appendixHtml(bill: StarterBill, run: any, runRel: string, reachLimit: string = PA_REACH_LIMIT, notes: string[] = [], bundle?: RunBundleRef): { html: string; body: string } {
  const sc = APPENDIX_SCENARIO[bill.bill];
  if (bill.bill === "missing_middle" && run.scenarios?.[1]?.scenario !== "missing_middle_benchmark") throw new Error("run file: scenarios/1 is not the missing-middle benchmark");
  const title = `Impact appendix: ${bill.name} starter bill (${bill.jurisdiction.name})`;
  const clock = run.approval_clock_scenario?.increment_vs_baseline?.five_year_total
    ? `<li>The deemed-approval clause, reported separately: ${rng(run, "/approval_clock_scenario/increment_vs_baseline/five_year_total")} more homes.</li>` : "";
  const nm = bill.lever_settings.provisions.filter((p) => p.mapping === "not_modeled");
  const body = `<h1>${h(title)}</h1>
<p>One model run through the documented interface (lever-settings document to the model's command line; run file back as a run-bundle reference). Run ${s(run, "/run_id")}, model code ${s(run, "/reproduce/model_code_sha256")}, law snapshot ${s(run, "/law/as_of")}.</p>
<h2>Statewide</h2>
<ul><li>Homes likely to be permitted over five years under current law (baseline): ${rng(run, "/baseline/five_year_total")}.</li>
<li>With the starter bill's provisions, relative to current law: ${rng(run, sc.headline)} more homes.${headlineCaution(bill.bill)}${alternativeEstimate(bill.bill, bill.jurisdiction.state_fips)}</li>${clock}</ul>
<p>Confidence: the <span class="k" data-lit="interval">80%</span> range is the statement of confidence; the middle value is not a point forecast.</p>
${context(run, bill)}
<h2>Districts</h2>
${districtSection(run, bundle, bill)}
<h2>Limits</h2>
<ul><li>${run?.district_increments?.allocation_uncertainty?.experiment === "E-181" ? "District figures are county figures shared out by where homes were built before, not by where eligible lots or transit stops are" : "District figures are county figures shared out by population, not placed where lots or transit are"}; district medians do not add to the state median, though each draw does.</li>
<li>${h(reachLimit).replace(/D-\d{3}|§ 107/g, (m) => `<span class="k" data-lit="ref">${m}</span>`)}</li>${notes.map((x) => `\n<li>${h(x).replace(/D-\d{3}/g, (m) => `<span class="k" data-lit="ref">${m}</span>`)}</li>`).join("")}
${localStandards(bill)}
${modelLimit(bill.bill)}
<li>Fiscal effects (local tax revenue, service and infrastructure costs) are not estimated.</li>
<li>Supply alone is not an affordability policy: the figures count homes likely to be permitted, not who can afford them.</li>
<li>Provisions not modeled, each with the direction of the bias it leaves and its limit${nm.length ? ":" : ": none."}${nm.length ? `<ul>${nm.map((p) => `<li>${h(leverLabel(p))}${(p as any).included === false ? " (left out of this bill)" : ""}: bias ${p.bias}. ${digitsAsLiterals(h(p.reason ?? ""))}</li>`).join("")}</ul>` : ""}</li>
${run.reproduce?.model_code_sha256 !== MODEL_PIN.model_code_sha256 ? "<li>The run's model code differs from the model version this law package was tested against.</li>" : ""}
<li>${h(bill.edited ? "Impact figures reflect the provisions as generated; edited language has not been re-analyzed." : "The figures reflect the provisions as generated.")}</li></ul>
<p>Reproduce: ${s(run, "/reproduce/command")}</p>`;
  const html = `<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="glassbox-sources" content='${JSON.stringify({ run: runRel })}'><meta name="glassbox-law-inputs" content='${h(JSON.stringify(bill.law_inputs ?? []))}'><title>${h(title)}</title></head><body>
${body}
</body></html>
`;
  return { html, body };
}
