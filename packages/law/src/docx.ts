/**
 * Minimal Word (.docx) writer for starter bills (LAW-MOTOR-BUILD.md §4d). No dependency: WordprocessingML parts in a
 * stored (uncompressed) zip with fixed timestamps, so the same bill gives the same bytes.
 *
 * What:   docx(blocks, headerFooter) -> Buffer. Blocks are paragraphs (runs: text, underline, highlight, bold) and
 *         tables. The header and footer text is set on every page (one default header and footer part).
 * Why:    An editable file for legal teams; underlining marks added text, the Pennsylvania convention.
 */

import { crc32 } from "node:zlib";

export interface Run { text: string; underline?: boolean; highlight?: boolean; bold?: boolean; italic?: boolean; strike?: boolean }
export type Block = { kind: "p"; runs: Run[]; style?: "title" | "heading" | "small" | "center" } | { kind: "table"; head: string[]; rows: string[][] };

const x = (s: string) => s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");

function run(r: Run, size?: number): string {
  const pr = [r.bold ? "<w:b/>" : "", r.italic ? "<w:i/>" : "", r.strike ? "<w:strike/>" : "", r.underline ? '<w:u w:val="single"/>' : "", r.highlight ? '<w:highlight w:val="yellow"/>' : "",
    size ? `<w:sz w:val="${size}"/>` : ""].join("");
  return `<w:r>${pr ? `<w:rPr>${pr}</w:rPr>` : ""}<w:t xml:space="preserve">${x(r.text)}</w:t></w:r>`;
}

function para(b: Extract<Block, { kind: "p" }>): string {
  const size = b.style === "title" ? 26 : b.style === "heading" ? 24 : b.style === "small" ? 18 : undefined;
  const jc = b.style === "title" || b.style === "center" ? '<w:jc w:val="center"/>' : "";
  return `<w:p>${jc ? `<w:pPr>${jc}</w:pPr>` : ""}${b.runs.map((r) => run(r, size)).join("")}</w:p>`;
}

function table(b: Extract<Block, { kind: "table" }>): string {
  const cell = (t: string, bold = false) => `<w:tc><w:tcPr><w:tcW w:w="0" w:type="auto"/></w:tcPr><w:p>${run({ text: t, bold }, 16)}</w:p></w:tc>`;
  const borders = ["top", "left", "bottom", "right", "insideH", "insideV"].map((e) => `<w:${e} w:val="single" w:sz="4" w:space="0" w:color="999999"/>`).join("");
  const grid = `<w:tblGrid>${b.head.map(() => `<w:gridCol w:w="${Math.floor(9360 / b.head.length)}"/>`).join("")}</w:tblGrid>`;
  return `<w:tbl><w:tblPr><w:tblW w:w="5000" w:type="pct"/><w:tblBorders>${borders}</w:tblBorders></w:tblPr>${grid}`
    + `<w:tr>${b.head.map((h) => cell(h, true)).join("")}</w:tr>${b.rows.map((r) => `<w:tr>${r.map((c) => cell(c)).join("")}</w:tr>`).join("")}</w:tbl><w:p/>`;
}

const NS = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"';

function parts(blocks: Block[], hf: string): [string, string][] {
  const body = blocks.map((b) => (b.kind === "p" ? para(b) : table(b))).join("");
  const sect = '<w:sectPr><w:headerReference w:type="default" r:id="rIdH"/><w:footerReference w:type="default" r:id="rIdF"/>'
    + '<w:pgSz w:w="12240" w:h="15840"/><w:pgMar w:top="1440" w:right="1440" w:bottom="1440" w:left="1440" w:header="540" w:footer="540" w:gutter="0"/></w:sectPr>';
  const hfp = (tag: string) => `<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:${tag} ${NS}><w:p><w:pPr><w:jc w:val="center"/></w:pPr>${run({ text: hf }, 16)}</w:p></w:${tag}>`;
  return [
    ["[Content_Types].xml", '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
      + '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/>'
      + '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
      + '<Override PartName="/word/header1.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.header+xml"/>'
      + '<Override PartName="/word/footer1.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.footer+xml"/></Types>'],
    ["_rels/.rels", '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
      + '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/></Relationships>'],
    ["word/_rels/document.xml.rels", '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
      + '<Relationship Id="rIdH" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/header" Target="header1.xml"/>'
      + '<Relationship Id="rIdF" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/footer" Target="footer1.xml"/></Relationships>'],
    ["word/document.xml", `<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:document ${NS}><w:body>${body}${sect}</w:body></w:document>`],
    ["word/header1.xml", hfp("hdr")],
    ["word/footer1.xml", hfp("ftr")],
  ];
}

/** A stored zip (method 0) with a fixed DOS date (1980-01-01), entries in the given order: byte-stable. */
export function zip(files: [string, string][]): Buffer {
  const local: Buffer[] = []; const central: Buffer[] = []; let offset = 0;
  for (const [name, text] of files) {
    const data = Buffer.from(text, "utf8"); const fname = Buffer.from(name, "utf8"); const crc = crc32(data) >>> 0;
    const h = Buffer.alloc(30); h.writeUInt32LE(0x04034b50, 0); h.writeUInt16LE(20, 4); h.writeUInt16LE(0x0800, 6); h.writeUInt16LE(0, 8);
    h.writeUInt16LE(0, 10); h.writeUInt16LE(0x21, 12); h.writeUInt32LE(crc, 14); h.writeUInt32LE(data.length, 18); h.writeUInt32LE(data.length, 22);
    h.writeUInt16LE(fname.length, 26); h.writeUInt16LE(0, 28);
    local.push(h, fname, data);
    const c = Buffer.alloc(46); c.writeUInt32LE(0x02014b50, 0); c.writeUInt16LE(20, 4); c.writeUInt16LE(20, 6); c.writeUInt16LE(0x0800, 8); c.writeUInt16LE(0, 10);
    c.writeUInt16LE(0, 12); c.writeUInt16LE(0x21, 14); c.writeUInt32LE(crc, 16); c.writeUInt32LE(data.length, 20); c.writeUInt32LE(data.length, 24);
    c.writeUInt16LE(fname.length, 28); c.writeUInt32LE(offset, 42);
    central.push(c, fname);
    offset += 30 + fname.length + data.length;
  }
  const cd = Buffer.concat(central);
  const end = Buffer.alloc(22); end.writeUInt32LE(0x06054b50, 0); end.writeUInt16LE(files.length, 8); end.writeUInt16LE(files.length, 10);
  end.writeUInt32LE(cd.length, 12); end.writeUInt32LE(offset, 16);
  return Buffer.concat([...local, cd, end]);
}

export function docx(blocks: Block[], headerFooter: string): Buffer {
  return zip(parts(blocks, headerFooter));
}
