/**
 * One printable page, as a PDF and as a PNG, from the same laid-out lines (lane f7/handon: the share card and the
 * printed hearing brief a member can send on without editing).
 *
 * What: a page is a list of blocks (kicker, title, status, label, figure, range, text, heading, question, answer,
 *       small, footer), each plain text. layout() wraps every block to the page width with the Helvetica metrics of
 *       the PDF's standard fonts (Arial on screen has the same widths), shrinking the type in small steps until the
 *       whole page fits, so the PDF is always exactly one page. pdfBytes() writes the lines as a one-page US Letter
 *       PDF (standard Helvetica fonts, WinAnsi text, no embedded fonts, uncompressed so the text can be read back by
 *       tests); paint() draws the same lines on a 2D canvas for the PNG. No number is made here: every figure comes in
 *       the block text, built by lib/handOn.ts from the committed bundles.
 * Inputs/outputs: plain values; pdfBytes() returns bytes; paint() draws on the context it is given. No I/O.
 */

import { PRINT_COLORS } from "../src/theme/print-colors.ts";

export type BlockKind = "kicker" | "title" | "status" | "label" | "figure" | "range" | "text" | "heading" | "q" | "a" | "small" | "footer";
export interface PageBlock { kind: BlockKind; text: string }
export interface OnePage { title: string; blocks: PageBlock[] }

/** Type size (points), weight, colour and the space above each kind of block. */
const STYLE: Record<BlockKind, { size: number; bold: boolean; color: string; before: number }> = {
  kicker: { size: 10, bold: true, color: PRINT_COLORS.muted, before: 0 },
  title: { size: 20, bold: true, color: PRINT_COLORS.ink, before: 6 },
  status: { size: 11, bold: false, color: PRINT_COLORS.status, before: 6 },
  label: { size: 11.5, bold: true, color: PRINT_COLORS.status, before: 10 },
  figure: { size: 17, bold: true, color: PRINT_COLORS.figure, before: 10 },
  range: { size: 13, bold: false, color: PRINT_COLORS.ink, before: 4 },
  text: { size: 11.5, bold: false, color: PRINT_COLORS.ink, before: 8 },
  heading: { size: 13, bold: true, color: PRINT_COLORS.ink, before: 14 },
  q: { size: 11.5, bold: true, color: PRINT_COLORS.ink, before: 8 },
  a: { size: 11.5, bold: false, color: PRINT_COLORS.ink, before: 2 },
  small: { size: 9.5, bold: false, color: PRINT_COLORS.muted, before: 8 },
  footer: { size: 8.5, bold: false, color: PRINT_COLORS.muted, before: 4 },
};
export const PAGE = { width: 612, height: 792, margin: 54 } as const;
const LEAD = 1.28;

// Helvetica and Helvetica-Bold advance widths (1/1000 em) for ASCII 32 to 126, from the standard Adobe metrics.
const W_REG = [278, 278, 355, 556, 556, 889, 667, 191, 333, 333, 389, 584, 278, 333, 278, 278, 556, 556, 556, 556, 556, 556, 556, 556, 556, 556, 278, 278, 584, 584, 584, 556,
  1015, 667, 667, 722, 722, 667, 611, 778, 722, 278, 500, 667, 556, 833, 722, 778, 667, 778, 722, 667, 611, 722, 667, 944, 667, 667, 611, 278, 278, 278, 469, 556,
  333, 556, 556, 500, 556, 556, 278, 556, 556, 222, 222, 500, 222, 833, 556, 556, 556, 556, 333, 500, 278, 556, 500, 722, 500, 500, 500, 334, 260, 334, 584];
const W_BOLD = [278, 333, 474, 556, 556, 889, 722, 238, 333, 333, 389, 584, 278, 333, 278, 278, 556, 556, 556, 556, 556, 556, 556, 556, 556, 556, 333, 333, 584, 584, 584, 611,
  975, 722, 722, 722, 722, 667, 611, 778, 722, 278, 556, 722, 611, 833, 722, 778, 667, 778, 722, 667, 611, 722, 667, 944, 667, 667, 611, 333, 278, 333, 584, 556,
  333, 556, 611, 556, 611, 556, 333, 611, 611, 278, 278, 556, 278, 889, 611, 611, 611, 611, 389, 556, 333, 611, 556, 778, 556, 556, 500, 389, 280, 389, 584];

/** Text the standard PDF fonts can show (WinAnsi): curly quotes and other marks become their plain forms. */
export function pdfSafe(s: string): string {
  return s.replace(/[‘’′]/g, "'").replace(/[“”″]/g, '"').replace(/…/g, "...")
    .replace(/\s*[–—]\s*/g, ", ").replace(/[   ]/g, " ").replace(/−/g, "-")
    .replace(/[^\x20-\x7e¡-ÿ]/g, "?");
}

export function textWidth(s: string, size: number, bold: boolean): number {
  const t = bold ? W_BOLD : W_REG;
  let w = 0;
  for (const ch of s) { const c = ch.charCodeAt(0); w += c >= 32 && c <= 126 ? t[c - 32]! : c === 0xb7 ? 278 : 556; }
  return (w * size) / 1000;
}

/** Words to lines no wider than `width` (a word longer than the line stands alone). */
export function wrap(s: string, size: number, bold: boolean, width: number): string[] {
  const out: string[] = [];
  let line = "";
  for (const word of s.split(/\s+/).filter(Boolean)) {
    const next = line ? `${line} ${word}` : word;
    if (line && textWidth(next, size, bold) > width) { out.push(line); line = word; } else line = next;
  }
  if (line) out.push(line);
  return out;
}

export interface Line { text: string; x: number; y: number; size: number; bold: boolean; color: string }
export interface Laid { lines: Line[]; scale: number; height: number }

/**
 * The page's lines, top to bottom, at the largest type scale (1, then down in 5% steps to 0.6) at which everything fits
 * on one page. y is measured from the top of the page to the text baseline. Throws when even the smallest scale overflows.
 */
export function layout(page: OnePage, box: { width: number; height: number; margin: number } = PAGE): Laid {
  const width = box.width - 2 * box.margin;
  for (let scale = 1; scale >= 0.6 - 1e-9; scale -= 0.05) {
    const lines: Line[] = [];
    let y = box.margin;
    page.blocks.forEach((b, i) => {
      const st = STYLE[b.kind];
      const size = st.size * scale;
      y += i ? st.before * scale : 0;
      for (const t of wrap(pdfSafe(b.text), size, st.bold, width)) {
        y += size * LEAD;
        lines.push({ text: t, x: box.margin, y: y - size * (LEAD - 1), size, bold: st.bold, color: st.color });
      }
    });
    if (y <= box.height - box.margin) return { lines, scale: Math.round(scale * 100) / 100, height: y + box.margin };
  }
  throw new Error(`"${page.title}" does not fit on one page`);
}

// ---------------------------------------------------------------- PDF

const pdfStr = (s: string) => `(${s.replace(/\\/g, "\\\\").replace(/\(/g, "\\(").replace(/\)/g, "\\)")})`;
const pdfColour = (hex: string) => [1, 3, 5].map((i) => (parseInt(hex.slice(i, i + 2), 16) / 255).toFixed(3)).join(" ");

/** The page as a one-page PDF (US Letter). `date` is the creation date written in the document information. */
export function pdfBytes(page: OnePage, date: Date = new Date()): Uint8Array {
  const laid = layout(page);
  const ops: string[] = [];
  for (const l of laid.lines) {
    ops.push(`BT /${l.bold ? "F2" : "F1"} ${l.size.toFixed(2)} Tf ${pdfColour(l.color)} rg ${l.x.toFixed(2)} ${(PAGE.height - l.y).toFixed(2)} Td ${pdfStr(l.text)} Tj ET`);
  }
  const content = ops.join("\n");
  const d = date.toISOString().replace(/[-:T]/g, "").slice(0, 14);
  const objs = [
    "<< /Type /Catalog /Pages 2 0 R >>",
    "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
    `<< /Type /Page /Parent 2 0 R /MediaBox [0 0 ${PAGE.width} ${PAGE.height}] /Resources << /Font << /F1 4 0 R /F2 5 0 R >> >> /Contents 6 0 R >>`,
    "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>",
    "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>",
    `<< /Length ${content.length} >>\nstream\n${content}\nendstream`,
    `<< /Title ${pdfStr(pdfSafe(page.title))} /Producer (Glassbox Housing) /CreationDate (D:${d}) >>`,
  ];
  let out = "%PDF-1.4\n%\xe2\xe3\xcf\xd3\n";
  const offsets: number[] = [];
  objs.forEach((o, i) => { offsets.push(out.length); out += `${i + 1} 0 obj\n${o}\nendobj\n`; });
  const xref = out.length;
  out += `xref\n0 ${objs.length + 1}\n0000000000 65535 f \n${offsets.map((o) => `${String(o).padStart(10, "0")} 00000 n \n`).join("")}`;
  out += `trailer\n<< /Size ${objs.length + 1} /Root 1 0 R /Info 7 0 R >>\nstartxref\n${xref}\n%%EOF\n`;
  const bytes = new Uint8Array(out.length);
  for (let i = 0; i < out.length; i++) bytes[i] = out.charCodeAt(i) & 0xff;
  return bytes;
}

/** The text a PDF made by pdfBytes() shows, line by line (for tests and the number check). */
export function pdfText(bytes: Uint8Array): string[] {
  let s = "";
  for (const b of bytes) s += String.fromCharCode(b);
  return [...s.matchAll(/\((.*?)(?<!\\)\) Tj/g)].map((m) => m[1]!.replace(/\\([\\()])/g, "$1"));
}

// ---------------------------------------------------------------- PNG

/** The drawing calls paint() uses (a CanvasRenderingContext2D has them all). */
export interface Paintable {
  fillStyle: unknown; "font": string; textBaseline: string;
  fillRect(x: number, y: number, w: number, h: number): void;
  fillText(text: string, x: number, y: number): void;
}

/** The size in pixels of the PNG for a page: a share card is cut to its content, a full page keeps the Letter shape. */
export function pngSize(page: OnePage, pxPerPt = 2, full = false): { width: number; height: number; laid: Laid } {
  const laid = layout(page);
  return { width: Math.round(PAGE.width * pxPerPt), height: Math.round((full ? PAGE.height : Math.max(laid.height, 240)) * pxPerPt), laid };
}

/** Draws the page's lines on a white ground with a thin accent bar at the top (light theme). */
export function paint(ctx: Paintable, page: OnePage, pxPerPt = 2, full = false): { width: number; height: number } {
  const { width, height, laid } = pngSize(page, pxPerPt, full);
  ctx.fillStyle = PRINT_COLORS.ground;
  ctx.fillRect(0, 0, width, height);
  ctx.fillStyle = PRINT_COLORS.accent;
  ctx.fillRect(0, 0, width, Math.round(6 * pxPerPt));
  ctx.textBaseline = "alphabetic";
  for (const l of laid.lines) {
    ctx.font = `${l.bold ? "bold " : ""}${(l.size * pxPerPt).toFixed(1)}px Helvetica, Arial, sans-serif`;
    ctx.fillStyle = l.color;
    ctx.fillText(l.text, l.x * pxPerPt, l.y * pxPerPt);
  }
  return { width, height };
}
