/**
 * An editable, self-contained Office Open XML note. Only small XML parts are
 * stored, with no external templates, macros, remote images or typeface files.
 * Numeric inputs come exclusively from buildNote. No model calculations here.
 */
import { BUDGET_QUESTION, NET_MEDIAN_NOTE, RESIDENT_ASSUMPTION, type NoteDoc, type NoteTable } from "./fiscalNote.ts";
import { NOTE_STYLE as color } from "../src/theme/note-docx.ts";

export const NOTE_DOCX_TYPE = "application/vnd.openxmlformats-officedocument.wordprocessingml.document";

// ZIP method 0 (stored). Fixed timestamps make repeat downloads identical.
function archive(parts: Record<string, string>): ArrayBuffer {
  const encoder = new TextEncoder();
  const files = Object.entries(parts).map(([key, text]) => {
    const name = encoder.encode(key);
    const data = encoder.encode(text);
    let crc = -1;
    for (const byte of data) {
      crc ^= byte;
      for (let i = 0; i < 8; i++) crc = (crc >>> 1) ^ ((crc & 1) ? 0xedb88320 : 0);
    }
    return { name, data, crc: ~crc, offset: 0 };
  });
  const buffer = new ArrayBuffer(files.reduce((size, f) => size + 76 + 2 * f.name.length + f.data.length, 22));
  const view = new DataView(buffer);
  let position = 0;
  const u16 = (v: number) => { view.setUint16(position, v, true); position += 2; };
  const u32 = (v: number) => { view.setUint32(position, v, true); position += 4; };
  const write = (a: Uint8Array) => { new Uint8Array(buffer, position, a.length).set(a); position += a.length; };
  for (const central of [false, true]) {
    const directory = position;
    for (const f of files) {
      if (!central) f.offset = position;
      u32(central ? 0x02014b50 : 0x04034b50);
      if (central) u16(20);
      u16(20); u16(0x800); u16(0); u16(0); u16(33);
      u32(f.crc); u32(f.data.length); u32(f.data.length); u16(f.name.length); u16(0);
      if (central) { u16(0); u16(0); u16(0); u32(0); u32(f.offset); }
      write(f.name);
      if (!central) write(f.data);
    }
    if (central) {
      const size = position - directory;
      u32(0x06054b50); u16(0); u16(0); u16(files.length); u16(files.length); u32(size); u32(directory); u16(0);
    }
  }
  return buffer;
}

const xml = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>';
const word = "http://schemas.openxmlformats.org/wordprocessingml/2006/main";
const org = "http://schemas.openxmlformats.org/officeDocument/2006/relationships";
const pkg = "http://schemas.openxmlformats.org/package/2006";
const namespaces = `xmlns:w="${word}" xmlns:r="${org}"`;
const esc = (s: string) => s.replace(/[^\u0009\u000a\u000d\u0020-\ud7ff\ue000-\ufffd\u{10000}-\u{10ffff}]/gu, "")
  .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");

interface Format {
  size?: number; bold?: boolean; ink?: string; typeface?: string;
  before?: number; after?: number; next?: boolean; page?: boolean; fill?: string; outline?: number;
  line?: "top" | "bottom"; right?: boolean; link?: string;
}
function paragraph(value: string, f: Format = {}, field = ""): string {
  const typeface = f.typeface ?? color.bodyFont;
  const run = `<w:r><w:rPr><w:rFonts w:ascii="${typeface}" w:hAnsi="${typeface}"/>${f.bold ? "<w:b/>" : ""}<w:color w:val="${f.ink ?? color.body}"/><w:sz w:val="${f.size ?? 22}"/>${f.link ? '<w:u w:val="single"/>' : ""}</w:rPr><w:t xml:space="preserve">${esc(value)}</w:t></w:r>`;
  const content = f.link ? `<w:hyperlink r:id="${f.link}">${run}</w:hyperlink>` : run;
  const border = f.line ? `<w:pBdr><w:${f.line} w:val="single" w:sz="9" w:space="4" w:color="${color.teal}"/></w:pBdr>` : "";
  return `<w:p><w:pPr>${f.next ? "<w:keepNext/>" : ""}<w:keepLines/>${f.page ? "<w:pageBreakBefore/>" : ""}${border}${f.fill ? `<w:shd w:val="clear" w:fill="${f.fill}"/>` : ""}<w:spacing w:before="${f.before ?? 0}" w:after="${f.after ?? 92}" w:line="252" w:lineRule="auto"/>${f.right ? '<w:jc w:val="right"/>' : ""}${f.outline !== undefined ? `<w:outlineLvl w:val="${f.outline}"/>` : ""}</w:pPr>${content}${field}</w:p>`;
}

const minor = (s: string, page = false) => paragraph(s, { size: 20, before: page ? 0 : 118, after: 72, ink: color.teal, bold: true, next: true, page, outline: 1 });
const title = (s: string) => paragraph(s, { typeface: color.titleFont, size: 38, bold: true, ink: color.ink, next: true, outline: 0 });
const small = (s: string) => paragraph(s, { size: 20, ink: color.muted });

function table(t: NoteTable): string {
  const widths = t.cols.length === 4 ? [2500, 2590, 2590, 2590] : [3010, 3630, 3630];
  const edges = ["top", "bottom", "insideH"].map((key) => `<w:${key} w:val="single" w:sz="6" w:color="${color.rule}"/>`).join("");
  const margins = ["top", "left", "bottom", "right"].map((key) => `<w:${key} w:w="75" w:type="dxa"/>`).join("");
  const rows = [t.cols, ...t.rows].map((row, i) => {
    const cells = row.map((value, col) => {
      const fill = !i ? color.teal : i % 2 ? color.paper : color.wash;
      const main = !i ? color.paper : col === row.length - 1 ? color.plum : color.ink;
      const cut = col && i ? value.indexOf(" (") : -1;
      const lead = paragraph(cut < 0 ? value : value.slice(0, cut), { size: i ? 21 : 20, ink: main, right: !!col, bold: true, after: 0 });
      const tail = cut < 0 ? "" : paragraph(value.slice(cut + 1), { size: 19, ink: color.muted, right: true, after: 0 });
      return `<w:tc><w:tcPr><w:tcW w:w="${widths[col]}" w:type="dxa"/><w:shd w:val="clear" w:fill="${fill}"/></w:tcPr>${lead}${tail}</w:tc>`;
    }).join("");
    return `<w:tr><w:trPr><w:cantSplit/>${i === 0 ? "<w:tblHeader/>" : ""}</w:trPr>${cells}</w:tr>`;
  }).join("");
  return paragraph(t.caption, { next: true, size: 20 }) +
    `<w:tbl><w:tblPr><w:tblW w:w="10270" w:type="dxa"/><w:tblBorders>${edges}</w:tblBorders><w:tblLayout w:type="fixed"/><w:tblCellMar>${margins}</w:tblCellMar><w:tblCaption w:val="${esc(t.caption)}"/></w:tblPr><w:tblGrid>${widths.map((w) => `<w:gridCol w:w="${w}"/>`).join("")}</w:tblGrid>${rows}</w:tbl>`;
}

const rel = (id: string, type: string, target: string) =>
  `<Relationship Id="${id}" Type="${org}/${type}" Target="${esc(target)}"${type === "hyperlink" ? ' TargetMode="External"' : ""}/>`;
const relationships = (...entries: string[]) => `${xml}<Relationships xmlns="${pkg}/relationships">${entries.join("")}</Relationships>`;

/** A small, editable DOCX with native tables, headings, source links and page fields. */
export function noteDocx(d: NoteDoc): ArrayBuffer {
  const identity = d.idLine.map(([k, v]) => `${k} ${v}`).join("     /     ");
  const sourceLinks: string[] = [];
  const summary = d.sections.find((s) => s.head === "SUMMARY:");
  const analysis = d.sections.find((s) => s.head === "ANALYSIS:");
  const budget = d.sections.find((s) => s.head === "FISCAL IMPACT:");
  const sources = d.sections.find((s) => s.head === "ASSUMPTIONS AND SOURCES:");
  const body = [
    paragraph(d.heading + "     /     PENNSYLVANIA     /     STATEWIDE", { line: "bottom", ink: color.teal, bold: true, size: 20, after: 220 }),
    paragraph(identity, { size: 20, ink: color.plum, bold: true }),
    title(summary?.paras.join(" ") || d.heading),
    ...(d.status ? [paragraph(d.status, { ink: color.warning, bold: true })] : []),
    small(d.byline),
    minor(["ANALYSIS", d.period, "Typical economy"].filter(Boolean).join("    /    ")),
  ];
  const details = analysis?.paras ?? [];
  for (const line of details.slice(0, -1)) {
    body.push(line === d.warning ? paragraph(line, { ink: color.warning, size: 21, fill: color.cream, bold: true }) :
      paragraph(line, { ink: color.ink, bold: /additional homes/.test(line) }));
  }
  body.push(minor("FISCAL IMPACT    /    Yearly amounts"));
  if (d.table) body.push(table(d.table), paragraph(NET_MEDIAN_NOTE, { size: 20, before: 130, ink: color.muted }));
  else for (const line of budget?.paras ?? []) body.push(paragraph(line));

  if (d.table) {
    body.push(minor("PUBLIC BUDGETS    /    PENNSYLVANIA", true));
    if (d.sensitivity) {
      body.push(title("Who would be new to the county?"), paragraph(RESIDENT_ASSUMPTION), table(d.sensitivity),
        minor("ASK THE BUDGET OFFICE"), paragraph(BUDGET_QUESTION, { bold: true, ink: color.plum }));
    }
    body.push(minor("SCOPE AND LIMITS"));
    // The four annual paragraphs duplicate the table cells. Keep the unique
    // Commonwealth explanation, all one-time amounts and all remaining limits.
    for (const line of budget?.paras ?? []) {
      if (!d.table.rows.slice(1).some(([name]) => line.startsWith(`${name}: revenue `))) body.push(small(line));
    }
  }
  body.push(minor("ASSUMPTIONS AND SOURCES"));
  for (const s of sources?.paras ?? []) {
    if (s.startsWith("Reproduce: ")) body.push(paragraph(s, { size: 19, typeface: color.monoFont, ink: color.muted }));
    else if (d.billPage && s.includes(d.billPage) && /^https:\/\/(www\.)?palegis\.us\//.test(d.billPage)) {
      sourceLinks.push(rel("bill", "hyperlink", d.billPage));
      body.push(paragraph(s, { link: "bill", size: 20, ink: color.teal }));
    } else body.push(small(s));
  }
  if (d.policy && /^[a-z0-9]+$/i.test(d.policy)) {
    sourceLinks.push(rel("report", "hyperlink", `https://glassbox.org/outputs/?state=PA&geo=state&policy=${d.policy}&economy=typical&doc=report`));
    body.push(paragraph("Open the statewide report and source tables", { link: "report", size: 21, ink: color.teal }));
  }
  if (analysis) {
    body.push(minor("BILL TEXT    /    SCOPE OF THE ESTIMATE", !!d.table), title("Which clauses affect the estimate?"));
    if (details.length) body.push(paragraph(details.at(-1)!));
    if (d.counsel?.length) {
      body.push(minor("FOR LEGISLATIVE COUNSEL"));
      for (const issue of d.counsel) body.push(paragraph(issue, { ink: color.plum }));
    }
    if (analysis.list?.length) {
      body.push(minor("CLAUSES OUTSIDE THE MODEL"));
      for (const line of analysis.list) body.push(paragraph("•  " + line.replace(/^Not modelled: /, ""), { size: 21, after: 70 }));
    }
  }
  body.push(paragraph(`PREPARED BY    /    ${d.prepared.join("    /    ")}`, { size: 19, before: 160, ink: color.teal, bold: true, next: true }),
    small(`DATE    /    ${d.date}     ${d.footer}`));
  const section = '<w:sectPr><w:footerReference w:type="default" r:id="footer"/><w:pgSz w:w="12240" w:h="15840"/><w:pgMar w:top="900" w:right="985" w:bottom="1080" w:left="985" w:header="480" w:footer="525" w:gutter="0"/></w:sectPr>';
  const footer = paragraph(`Glassbox Housing    /    Pennsylvania    /    ${d.idLine[0]?.join(" ") ?? ""}    /    ${d.prepared.at(-1) ?? ""}    /    `, { size: 18, ink: color.muted, line: "top", after: 0 }, '<w:fldSimple w:instr="PAGE"/>');
  return archive({
    "[Content_Types].xml": `${xml}<Types xmlns="${pkg}/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/word/document.xml" ContentType="${NOTE_DOCX_TYPE}.main+xml"/><Override PartName="/word/footer1.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.footer+xml"/></Types>`,
    "_rels/.rels": relationships(rel("doc", "officeDocument", "word/document.xml")),
    "word/_rels/document.xml.rels": relationships(rel("footer", "footer", "footer1.xml"), ...sourceLinks),
    "word/footer1.xml": `${xml}<w:ftr ${namespaces}>${footer}</w:ftr>`,
    "word/document.xml": `${xml}<w:document ${namespaces}><w:body>${body.join("")}${section}</w:body></w:document>`,
  });
}
