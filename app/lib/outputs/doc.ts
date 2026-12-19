/**
 * Generated documents (docs/GLASSBOX-DASHBOARD-SPEC.md Section 11; Phase I): the document model every output is built
 * in, its HTML and CSV renderers, and the number check that every output passes before it is shown or written.
 *
 * What: a document is headings, paragraphs, lists, tables and charts made of segments. A segment is plain template
 *       text (which may hold no digit), an anchored figure { src, ptr, rule } read by code from a committed bundle at a
 *       JSON Pointer and shown under a rounding rule, or a labelled literal of a listed kind (the 80% interval, a bill
 *       number, a decision reference). The HTML uses the Rules Gate's anchor markup (tools/brief_check.py, R14): every
 *       digit sits in an anchor that names its file and pointer, so R14 re-reads each value and re-applies the rule.
 *       checkDoc() does the same in TypeScript for documents generated in the browser, including your-assumptions
 *       documents (whose in-between figures are a straight line between two stored runs, rule "lerp").
 * Why:  numbers are inserted directly from run outputs by code, never written freehand (Section 11; CLAUDE.md §15).
 * Inputs/outputs: plain values; no I/O.
 */
import { formatCount, formatWhole } from "../stats.ts";
import { LEVER_GROUPS } from "../levers.ts";
import { BANNED_SOURCES } from "./banned.ts";

export type SrcName = string;
export interface N { t: "n"; src: SrcName; ptr: string; rule: Rule; text: string; dp?: number; ptr2?: string; lerp?: number; /** D-537: the stored value of a rounded home count, for data downloads (full precision) */ full?: number }
export interface L { t: "l"; kind: string; text: string }
export type Seg = string | N | L;
export type Rule = "exact" | "int" | "homes" | "sig3" | "dp1" | "dp2" | "pct" | "pct_of" | "str" | "str_plain" | "prefix" | "keynum" | "lerp";

export type Block =
  | { b: "capacity"; figures: N[] }
  | { b: "p"; segs: Seg[]; cls?: string }
  | { b: "h"; level: 2 | 3; segs: Seg[] }
  | { b: "list"; items: Seg[][]; ordered?: boolean }
  | { b: "table"; name: string; caption: Seg[]; head: (string | Seg[])[]; rows: Seg[][][] }
  | { b: "chart"; name: string; caption: Seg[]; svg: string; image: string; table: string; aspect?: string; over?: ChartLabel[]; key?: ChartKeyItem[]; note?: Seg[] }
  | { b: "details"; summary: Seg[]; body: Block[] }
  | { b: "pre"; segs: Seg[] };

/** A label laid over a document chart (a scale value, a year, the unit or the divider), placed in percent of the plot. */
export interface ChartLabel { cls: string; left?: number; right?: number; top: number; segs: Seg[] }
/** One entry of a document chart's key: the series class, a filled or line swatch, and its name. */
export interface ChartKeyItem { cls: string; kind: "fill" | "line"; segs: Seg[] }

export interface Doc {
  kind: string;
  title: Seg[];
  /** File and short names of every source the anchors cite (repository paths). */
  sources: Record<SrcName, string>;
  /** Shown at the top and repeated on every printed page when your assumptions are on. */
  banner: Seg[] | null;
  blocks: Block[];
  /** Group the final method, sources and ledger for pagination. */
  appendixStart?: number;
  /** Print, HTML and CSV use the same verified context as the result. */
  edition?: {
    area: Seg[]; policy: Seg[]; economy: string; period: Seg[]; run: Seg[]; billAsOf: Seg[];
    workspace: string; url: string; runningHead?: string;
  };
}

// ---------------------------------------------------------------- reading values

export function esc(tok: string): string { return tok.replace(/~/g, "~0").replace(/\//g, "~1"); }
export function ptrGet(doc: unknown, ptr: string): unknown {
  if (ptr === "") return doc;
  let x: unknown = doc;
  for (const raw of ptr.slice(1).split("/")) {
    const tok = raw.replace(/~1/g, "/").replace(/~0/g, "~");
    if (Array.isArray(x)) { if (!/^(0|[1-9]\d*)$/.test(tok)) throw new Error(`list index expected at ${ptr}`); x = x[Number(tok)]; }
    else if (x && typeof x === "object") x = (x as Record<string, unknown>)[tok];
    else throw new Error(`cannot descend at ${ptr}`);
    if (x === undefined) throw new Error(`path not found: ${ptr}`);
  }
  return x;
}

/** On-screen and generated text has no en or em dashes (the same two rules as lib/workspace.ts plainText). */
export function plain(s: string): string {
  return s.replace(/(\d)\s*[–—]\s*(\d)/g, "$1 to $2").replace(/\s*[–—]\s*/g, ", ");
}

const sigRound = (v: number, n: number) => { if (v === 0) return 0; const p = Math.floor(Math.log10(Math.abs(v))) - n + 1; const f = 10 ** p; return Math.round(v / f) * f; };
function sigText(v: number, n: number): string {
  const r = sigRound(v, n);
  const p = Math.floor(Math.log10(Math.abs(r || 1))) - n + 1;
  return p >= 0 ? formatWhole(r) : r.toFixed(-p);
}

/** The text a value shows under a rule (the inverse of R14's check). */
export function show(rule: Rule, v: unknown, dp = 0, v2?: unknown, t?: number): string {
  const num = (x: unknown) => { if (typeof x !== "number" || !Number.isFinite(x)) throw new Error(`not a number: ${String(x)}`); return x; };
  switch (rule) {
    case "exact": return Number.isInteger(num(v)) ? formatWhole(v as number) : String(v);
    case "int": return formatWhole(Math.round(num(v)));
    // D-537: a modelled home count, rounded for people (lib/stats.ts roundHomes; R14 rule "homes")
    case "homes": return formatCount(num(v));
    case "sig3": return sigText(num(v), 3);
    case "dp1": return num(v).toFixed(1);
    case "dp2": return num(v).toFixed(2);
    case "pct": return `${(100 * num(v)).toFixed(dp)}%`;
    case "pct_of": return `${(100 * num(v) / num(v2)).toFixed(dp)}%`;
    case "lerp": return formatCount((num(v) + (num(v2) - num(v)) * (t ?? 0)));
    case "str": if (typeof v !== "string") throw new Error("not a string"); return v;
    case "str_plain": if (typeof v !== "string") throw new Error("not a string"); return plain(v);
    case "prefix": if (typeof v !== "string") throw new Error("not a string"); return v.slice(0, 12);
    default: throw new Error(`rule ${rule} needs its own builder`);
  }
}

/** A reader over the named source documents: n() anchors a figure, q() quotes a stored string. */
export class Reader {
  docs: Record<SrcName, unknown>;
  paths: Record<SrcName, string>;
  constructor(docs: Record<SrcName, unknown>, paths: Record<SrcName, string>) { this.docs = docs; this.paths = paths; }
  get(src: SrcName, ptr: string): unknown { const d = this.docs[src]; if (d === undefined) throw new Error(`unknown source ${src}`); return ptrGet(d, ptr); }
  has(src: SrcName, ptr: string): boolean { try { return this.get(src, ptr) !== null; } catch { return false; } }
  n(src: SrcName, ptr: string, rule: Rule = "homes", dp = 0): N {
    const v = this.get(src, ptr);
    return { t: "n", src, ptr, rule, dp, text: show(rule, v, dp), ...(rule === "homes" && typeof v === "number" ? { full: v } : {}) };
  }
  pctOf(src: SrcName, ptr: string, ptr2: string, dp = 1): N {
    return { t: "n", src, ptr, ptr2, rule: "pct_of", dp, text: show("pct_of", this.get(src, ptr), dp, this.get(src, ptr2)) };
  }
  lerp(src: SrcName, ptr: string, ptr2: string, t: number): N {
    return { t: "n", src, ptr, ptr2, lerp: t, rule: "lerp", text: show("lerp", this.get(src, ptr), 0, this.get(src, ptr2), t) };
  }
  /** keynum: the number at the end of the pointer's last token (a district id), shown without leading zeros. */
  key(src: SrcName, ptr: string): N {
    this.get(src, ptr);
    return { t: "n", src, ptr, rule: "keynum", text: keyText(ptr) };
  }
  /** A stored string: plain text when it has no digit, else anchored verbatim (dashes put in words, rule str_plain). */
  q(src: SrcName, ptr: string): Seg {
    const v = this.get(src, ptr);
    if (typeof v !== "string") throw new Error(`not a string at ${src}${ptr}`);
    const p = plain(v);
    return /\d/.test(p) ? { t: "n", src, ptr, rule: "str_plain", text: p } : p;
  }
}

/** R14's keynum: the last number in the pointer's final token, shown as a plain number ("012" shows 12). */
export function keyText(ptr: string): string {
  const tok = ptr.split("/").pop()!.replace(/~1/g, "/").replace(/~0/g, "~");
  const all = tok.match(/-?\d+(?:\.\d+)?/g);
  if (!all) throw new Error(`no number in ${ptr}`);
  return String(Number(all[all.length - 1]));
}
/** A year, shown without a thousands separator (R14 rule exact). */
export function year(r: Reader, src: SrcName, ptr: string): N {
  const v = r.get(src, ptr);
  if (typeof v !== "number" || !Number.isInteger(v)) throw new Error(`not a year at ${src}${ptr}`);
  return { t: "n", src, ptr, rule: "exact", text: String(v) };
}
/** A checksum or timestamp prefix (R14 rule prefix: at least 8 characters). */
export function prefix(r: Reader, src: SrcName, ptr: string, n = 12): N {
  const v = r.get(src, ptr);
  if (typeof v !== "string") throw new Error(`not a string at ${src}${ptr}`);
  return { t: "n", src, ptr, rule: "prefix", text: v.slice(0, n) };
}

export const lit = (kind: string, text: string): L => ({ t: "l", kind, text });

/** Literal kinds the generators use, each a closed list (R14 LITERALS, plus "setting" for browser-only documents). */
export const LITERALS: Record<string, Set<string> | RegExp> = {
  /** Range words (Paul's ruling, 2026-12-11): no document calls a range "80%", so no interval literal is listed. */
  interval: new Set<string>(),
  quantile: new Set(["P10", "P50", "P90"]),
  bill: new Set(["HB 2186", "SB 1346", "HB 2185", "HB 2155"]),
  ref: new Set(["E-191", "D-347", "D-287", "D-276", "D-258", "D-174", "E-181", "D-318", "D-352", "Title 53"]),
  e191: new Set(["freeze-3"]),
  e192: new Set(["10 rural and suburban counties"]),
  /** A lever value the user set (your-assumptions documents only; never in a committed sample). */
  setting: /^[\d.,]+(?: sq ft| mile| homes?|%)?$/,
  /** D-405: a choice lever's own option text that holds a number (e.g. towns of 5,000 or more, HB 2185's tiers), from
   *  the lever list itself (your-assumptions documents only). */
  setting_text: new Set(LEVER_GROUPS.flatMap((g) => (g.control?.kind === "choice" ? g.control.options.map((o) => o.label) : [])).filter((x) => /\d/.test(x))),
};

/** Template text with bill numbers as literals (the template itself holds no other digit). */
export function bills(s: string): Seg[] {
  const out: Seg[] = [];
  for (const part of s.split(/\b((?:HB|SB) \d{4})\b/)) if (part) out.push(/^(?:HB|SB) \d{4}$/.test(part) ? lit("bill", part) : part);
  return out;
}

// ---------------------------------------------------------------- rendering

const H = (s: string) => s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
export function segsHtml(segs: Seg[]): string {
  return segs.map((s) => {
    if (typeof s === "string") return H(s);
    if (s.t === "l") return `<span class="k" data-lit="${H(s.kind)}">${H(s.text)}</span>`;
    const extra = `${s.dp ? ` data-dp="${s.dp}"` : ""}${s.ptr2 !== undefined ? ` data-path2="${H(s.ptr2)}"` : ""}${s.lerp !== undefined ? ` data-t="${s.lerp}"` : ""}`;
    return `<span class="n" data-src="${H(s.src)}" data-path="${H(s.ptr)}" data-rule="${s.rule}"${extra} title="${H(s.src + "#" + s.ptr)}">${H(s.text)}</span>`;
  }).join("");
}
export const segsText = (segs: Seg[]): string => segs.map((s) => (typeof s === "string" ? s : s.text)).join("");

function numericCell(c: Seg[]): boolean {
  return c.some((x) => typeof x !== "string" && x.t === "n" && x.rule !== "str_plain" && x.rule !== "str");
}

function blockHtml(b: Block): string {
  switch (b.b) {
    case "capacity": {
      const labels = ["Allowed by the bill", "Pass the lot area check", "Likely permitted in five years"];
      const max = Math.max(1, ...b.figures.map((f) => f.full ?? 0));
      return `<figure class="doc-capacity"><figcaption>What limits the number of permits?</figcaption>` +
        b.figures.map((f, i) => `<div><span>${labels[i]}</span><i aria-hidden="true"><b style="width:${(100 * (f.full ?? 0) / max).toFixed(3)}%"></b></i><strong>${segsHtml([f])}</strong></div>`).join("") +
        '<p>Median counts of additional homes. A lot area check alone cannot establish construction feasibility.</p></figure>';
    }
    case "p": return `<p${b.cls ? ` class="${b.cls}"` : ""}>${segsHtml(b.segs)}</p>`;
    case "h": return `<h${b.level}>${segsHtml(b.segs)}</h${b.level}>`;
    case "list": { const t = b.ordered ? "ol" : "ul"; return `<${t}>${b.items.map((i) => `<li>${segsHtml(i)}</li>`).join("")}</${t}>`; }
    case "pre": return `<p class="code"><code>${segsHtml(b.segs)}</code></p>`;
    case "table": return `<figure class="tbl" data-table="${H(b.name)}"><figcaption>${segsHtml(b.caption)}</figcaption><div class="tbl-scroll" role="region" tabindex="0" aria-label="${H(segsText(b.caption))}"><table><thead><tr>${b.head.map((h, i) => `<th scope="col"${i && b.rows.some((row) => numericCell(row[i] ?? [])) ? ' class="r"' : ""}>${typeof h === "string" ? H(h) : segsHtml(h)}</th>`).join("")}</tr></thead><tbody>${b.rows.map((r) => `<tr>${r.map((c, i) => `<${i === 0 ? 'th scope="row"' : "td"}${i > 0 && numericCell(c) ? ' class="r"' : ""}>${segsHtml(c)}</${i === 0 ? "th" : "td"}>`).join("")}</tr>`).join("")}</tbody></table></div></figure>`;
    case "chart": {
      const pos = (l: ChartLabel) => [l.left !== undefined ? `left:${l.left.toFixed(1)}%` : "", l.right !== undefined ? `right:${l.right.toFixed(1)}%` : "", `top:${l.top.toFixed(1)}%`].filter(Boolean).join(";");
      const over = (b.over ?? []).map((l) => `<span class="doc-chart-label ${H(l.cls)}" style="${pos(l)}">${segsHtml(l.segs)}</span>`).join("");
      const key = b.key?.length ? `<ul class="doc-chart-key">${b.key.map((k) => `<li><span class="doc-key-sw doc-key-${k.kind} k-${H(k.cls)}" aria-hidden="true"></span>${segsHtml(k.segs)}</li>`).join("")}</ul>` : "";
      const plot = b.over?.length ? `<div class="doc-chart-plot"${b.aspect ? ` style="aspect-ratio:${H(b.aspect)}"` : ""}>${b.svg}${over}</div>` : b.svg;
      return `<figure class="chart" data-chart="${H(b.name)}" data-table="${H(b.table)}"><figcaption>${segsHtml(b.caption)}</figcaption>${plot}${key}${b.note ? `<p class="doc-chart-note">${segsHtml(b.note)}</p>` : ""}</figure>`;
    }
    case "details": return `<details class="more"><summary>${segsHtml(b.summary)}</summary>${b.body.map(blockHtml).join("\n")}</details>`;
  }
}

/** Repeated at the top of every printed page of a your-assumptions document. */
export const YOURS_RUN = "Your assumptions are on: these are not the official figures (an untested combination).";
export function bodyHtml(d: Doc): string {
  const e = d.edition;
  const context = e ? `<div class="doc-mast"><strong>Glassbox Housing</strong><span>${H(e.runningHead ?? "Pennsylvania")} · ${H(e.economy)} economy</span></div>` : "";
  const byline = e ? `<p class="doc-edition">${segsHtml(e.period)} &nbsp; / &nbsp; ${segsHtml(e.run)}.${e.billAsOf.length ? " &nbsp; / &nbsp; Bill text as of " + segsHtml(e.billAsOf) : ""}</p>` : "";
  const links = e ? `<div class="doc-links"><a href="${H(e.workspace)}">Inspect this calculation</a><a href="${H(e.url)}">Open this document online</a></div>` : "";
  const blocks = d.blocks.map(blockHtml);
  const contents = d.appendixStart === undefined ? blocks.join("\n") :
    blocks.slice(0, d.appendixStart).join("\n") + `<section class="doc-methods">${blocks.slice(d.appendixStart).join("\n")}</section>`;
  const main = `<main class="doc doc-${d.kind}">${d.banner ? `<div class="yours-banner" role="note" data-yours="true">${segsHtml(d.banner)}</div>` : ""}<h1>${segsHtml(d.title)}</h1>${byline}
${contents}${links}</main>`;
  if (!e && !d.banner) return main;
  // One print header per page. Retain the custom-assumptions warning independently of the selected format.
  const warning = d.banner ? `<tr><td class="yours-run" aria-hidden="true">${YOURS_RUN}</td></tr>` : "";
  return `<table class="yours-wrap" role="presentation"><thead>${warning}${context ? `<tr><td>${context}</td></tr>` : ""}</thead><tbody><tr><td>${main}</td></tr></tbody></table>`;
}

/** A standalone HTML file (print to PDF from the browser; the stylesheet has the print rules). */
export function docHtml(d: Doc, css: string): string {
  const title = segsText(d.title);
  const sources = JSON.stringify(Object.fromEntries(Object.entries(d.sources).sort(([a], [b]) => a.localeCompare(b))));
  return `<!doctype html>\n<html lang="en">\n<head>\n<meta charset="utf-8">\n<meta name="viewport" content="width=device-width, initial-scale=1">\n<meta name="robots" content="noindex">\n<meta name="glassbox-sources" content="${H(sources)}">\n<title>${H(title)}</title>\n<style>\n${css}\n</style>\n</head>\n<body>\n${bodyHtml(d)}\n</body>\n</html>\n`;
}

// ---------------------------------------------------------------- data downloads

const csvCell = (s: string) => (/[",\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s);
/** Every table in a document (charts carry theirs) as CSV: the cells, with home counts at full precision (D-537), plus each row's sources (file#pointer). */
export function docCsvs(d: Doc): { name: string; csv: string }[] {
  const out: { name: string; csv: string }[] = [];
  const edition = d.edition;
  const notes = d.blocks.flatMap((b) => b.b === "p" && ["doc-status", "result-label", "doc-local", "doc-intro"].includes(b.cls ?? "") ? [segsText(b.segs)] : []).join(" ");
  const fields = edition ? ["selected_area", "policy", "economy", "period", "run", "bill_as_of", "document_url", "measure_and_units", "status_and_limits"] : [];
  // Numeric cells are written without display grouping. Preserve separators in names, legal text and URLs.
  const cell = (segs: Seg[]) => segs.map((s) => {
    if (typeof s === "string") return s;
    if (s.t === "l" || s.rule === "str" || s.rule === "str_plain") return s.text;
    return s.full !== undefined ? String(s.full) : s.text.replace(/,/g, "");
  }).join("");
  const walk = (bs: Block[]) => {
    for (const b of bs) {
      if (b.b === "details") walk(b.body);
      if (b.b !== "table") continue;
      const meta = edition ? [
        segsText(edition.area), segsText(edition.policy), edition.economy, segsText(edition.period), segsText(edition.run), segsText(edition.billAsOf), edition.url, segsText(b.caption), notes,
      ] : [];
      const lines = [[...b.head.map((h) => (typeof h === "string" ? h : segsText(h))), ...fields, "sources"].map(csvCell).join(",")];
      for (const r of b.rows) {
        const srcs = r.flatMap((c) => c.filter((x): x is N => typeof x !== "string" && x.t === "n").map((x) => `${d.sources[x.src]}#${x.ptr}${x.ptr2 ? ` and #${x.ptr2}` : ""}`));
        // D-537: data downloads keep full precision: a rounded home count is written as its stored value
        lines.push([...r.map((c) => csvCell(cell(c))), ...meta.map(csvCell), csvCell([...new Set(srcs)].join("; "))].join(","));
      }
      out.push({ name: `${b.name}.csv`, csv: lines.join("\n") + "\n" });
    }
  };
  walk(d.blocks);
  return out;
}

// ---------------------------------------------------------------- the number and text checks

/**
 * Banned anywhere, even inside another word (CLAUDE.md §18 and R13; the Phase I brief also bans the two R13 topic
 * words and every word containing a banned stem). Read from the Rules Gate's one list, tools/rules/config.yaml
 * banned_copy_patterns (./banned.ts, D-429).
 */
export const BANNED: RegExp[] = BANNED_SOURCES.map((p) => new RegExp(p, "i"));

export function allSegs(d: Doc): Seg[] {
  const out: Seg[] = [...d.title, ...(d.banner ?? [])];
  const e = d.edition;
  if (e) out.push(...e.area, ...e.policy, e.runningHead ?? "", e.economy, ...e.period, ...e.run, ...e.billAsOf);
  const walk = (bs: Block[]) => {
    for (const b of bs) {
      if (b.b === "capacity") out.push(...b.figures);
      else if (b.b === "p" || b.b === "h" || b.b === "pre") out.push(...b.segs);
      else if (b.b === "list") b.items.forEach((i) => out.push(...i));
      else if (b.b === "table") { out.push(...b.caption); b.head.forEach((h) => (typeof h === "string" ? out.push(h) : out.push(...h))); b.rows.forEach((r) => r.forEach((c) => out.push(...c))); }
      else if (b.b === "chart") { out.push(...b.caption); (b.over ?? []).forEach((l) => out.push(...l.segs)); (b.key ?? []).forEach((k) => out.push(...k.segs)); out.push(...(b.note ?? [])); }
      else if (b.b === "details") { out.push(...b.summary); walk(b.body); }
    }
  };
  walk(d.blocks);
  return out;
}

/**
 * Problems with a document (empty = it passes): a digit in template text, an anchor whose value does not show as its
 * text under its rule, an unknown literal, a dash, a banned word, or (your assumptions) a missing banner. The same
 * rules as R14 (tools/brief_check.py), applied to the document before it is rendered.
 */
export function checkDoc(d: Doc, r: Reader, opts: { yours: boolean }): string[] {
  const probs: string[] = [];
  let figures = 0;
  for (const s of allSegs(d)) {
    if (typeof s === "string") { if (/\d/.test(s)) probs.push(`digit outside an anchor: ${JSON.stringify(s.slice(0, 80))}`); continue; }
    if (s.t === "l") {
      const a = LITERALS[s.kind];
      const ok = a instanceof Set ? a.has(s.text) : !!a && a.test(s.text);
      if (!ok || ((s.kind === "setting" || s.kind === "setting_text") && !opts.yours)) probs.push(`literal ${s.text} is not an allowed ${s.kind}`);
      continue;
    }
    figures++;
    if (!(s.src in d.sources)) { probs.push(`anchor cites a source the document does not list: ${s.src}`); continue; }
    try {
      let want: string;
      const v = r.get(s.src, s.ptr);
      if (s.rule === "keynum") want = keyText(s.ptr);
      else if (s.rule === "exact" && typeof v === "number" && Number(s.text.replace(/,/g, "")) === v) want = s.text;
      else if (s.rule === "prefix" && typeof v === "string" && s.text.length >= 8 && v.startsWith(s.text)) want = s.text;
      else want = show(s.rule, r.get(s.src, s.ptr), s.dp ?? 0, s.ptr2 !== undefined ? r.get(s.src, s.ptr2) : undefined, s.lerp);
      if (want !== s.text) probs.push(`${s.src}${s.ptr}: shows ${s.text}, the value reads ${want}`);
      if (s.rule === "lerp" && !opts.yours) probs.push(`${s.src}${s.ptr}: a straight-line estimate in an official document`);
    } catch (e) { probs.push(`${s.src}${s.ptr}: ${(e as Error).message}`); }
  }
  const text = allSegs(d).map((s) => (typeof s === "string" ? s : s.text)).join(" ");
  if (/[–—]/.test(text)) probs.push("an en or em dash in the text");
  for (const w of BANNED) { const m = w.exec(text); if (m) probs.push(`banned word: ${m[0]}`); }
  if (opts.yours && !d.banner) probs.push("your assumptions are on but the document has no banner");
  if (!opts.yours && d.banner) probs.push("a your-assumptions banner on an official document");
  if (figures === 0) probs.push("no anchored figure");
  return probs;
}

/** Every anchored figure, for the trace view and tests. */
export const figuresOf = (d: Doc): N[] => allSegs(d).filter((s): s is N => typeof s !== "string" && s.t === "n");
