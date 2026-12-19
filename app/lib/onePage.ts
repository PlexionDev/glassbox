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

import { locator, type Locator, type Outline, type Marker } from "./briefLocator.ts";
import { makeQr, capacity, QR_MAX_VERSION } from "./town/qr.ts";
import { formatCount } from "./stats.ts";
import type { Economy, Quant } from "./answers.ts";
import { PRINT_COLORS } from "../src/theme/print-colors.ts";

export type BlockKind = "kicker" | "title" | "status" | "label" | "figure" | "range" | "text" | "heading" | "q" | "a" | "small" | "footer";
export interface PageBlock { kind: BlockKind; text: string }
export interface OnePage {
  title: string;
  blocks: PageBlock[];
  brief?: {
    type: "result" | "hearing" | "image";
    economy: Economy;
    values: Quant | null;
    demoted: boolean;
    link: string | null;
    outline?: Outline;
    marker?: Marker;
  };
}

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
export const PAGE = { width: 612, height: 792, margin: 40 } as const;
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
export interface Laid { lines: Line[]; scale: number; height: number; rects?: Rect[]; links?: Target[]; map?: Locator }
type Box = { width: number; height: number; margin: number };
interface Rect { x: number; y: number; w: number; h: number; color: string }
interface Target { x: number; y: number; w: number; h: number; url: string }

/** The same vector marks, text and reading order in both formats. Only the sizes differ.
 * A PNG has a flexible height so its type can be larger, even with a long law note. */
function briefLayout(page: OnePage, box: Box, scale: number): Laid {
  const info = page.brief!;
  const C = PRINT_COLORS;
  const lines: Line[] = [], rects: Rect[] = [], links: Target[] = [];
  const x = box.margin, right = box.width - x, width = right - x;
  const image = info.type === "image";
  const val = info.values;
  const rect = (x: number, y: number, w: number, h: number, color: string) => rects.push({ x, y, w, h, color });
  const label = (txt: string, x: number, y: number, size: number, bold: boolean, color: string) => {
    lines.push({ text: pdfSafe(txt), x, y, size, bold, color });
  };
  const pad = 12 * scale;
  let y = x;
  function prose(s: string, pt: number, bold: boolean, color: string, left = x, w = width, leading = 1.29) {
    const size = pt * scale;
    for (const text of wrap(pdfSafe(s), size, bold, w)) {
      label(text, left, y + size, size, bold, color);
      y += size * leading;
    }
  }
  const gap = (h: number) => { y += h * scale; };
  const rule = () => rect(x, y, width, 0.8, C.border);
  // A thin three-color rule is the same on the front sheet and the hearing brief.
  const top = page.blocks.find(b => b.kind === "kicker");
  const condition = info.economy.toUpperCase() + " ECONOMY";
  const metaSize = 9.3 * scale;
  const metaWidth = textWidth(condition, metaSize, true);
  label(condition, right - metaWidth, y + metaSize, metaSize, true, C.muted);
  if (top) prose(top.text, 9.6, true, C.accent, x, width - metaWidth - pad);
  gap(10);
  rule();
  rect(x, y - 1, 48, 3, C.accent);
  rect(x + 48, y - 1, 19, 3, C.amber);
  rect(x + 67, y - 1, 25, 3, C.figure);
  gap(12);
  const all = (kind: BlockKind) => page.blocks.filter(b => b.kind === kind);
  const mapW = 110 * scale, mapH = 51 * scale;
  const map = info.outline ? locator(info.outline, info.marker, right - mapW - 4, y, mapW, mapH) : null;
  const titleW = map ? width - mapW - 2 * pad : width;
  const startTitle = y;
  for (const b of all("title")) {
    // Keep short bill titles together. A long reform name wraps at normal size.
    const fit = titleW / textWidth(pdfSafe(b.text), scale, true);
    prose(b.text, fit >= 18 ? Math.min(22, fit - .05) : 22, true, C.ink, x, titleW, 1.13);
  }
  for (const b of all("status")) {
    gap(5);
    prose(b.text, 10.8, false, C.muted, x, titleW);
  }
  if (map) y = Math.max(y, startTitle + mapH);
  for (const b of all("label")) {
    gap(13);
    const start = y;
    gap(9);
    prose(b.text, 10.6, true, C.status, x + pad, width - 2 * pad);
    gap(9);
    rect(x, start, width, y - start, C.warning);
    rect(x, start, 3, y - start, C.amber);
  }
  const notes = all("small");
  if (notes[0]?.text.startsWith("Track record")) {
    gap(7);
    prose(notes.shift()!.text, 9.8, false, C.muted);
  }
  const primary = all("figure")[0];
  if (primary) {
    gap(15);
    // No synthetic probability curve. The marker is placed at the published median
    // on a linear scale between the published endpoints. A zero-width range has no bar.
    if (val && formatCount(val.p10) !== formatCount(val.p90) && val.p90 > val.p10 && val.p10 <= val.p50 && val.p50 <= val.p90) {
      const big = formatCount(val.p50);
      const visible = primary.text.indexOf(big);
      const prefix = primary.text.slice(0, visible);
      const start = y;
      const chartW = width * .40, left = right - chartW;
      const colW = left - x - pad;
      // Only split out the existing number, never derive one from the interval.
      if (visible >= 0) {
        if (prefix.trim()) prose(prefix.trim(), 10.3, true, C.muted, x, colW);
        const pt = Math.min(info.demoted ? 19 : 31, colW / textWidth(big, scale, true));
        prose(big, pt, true, C.ink, x, colW, 1.1);
        gap(3);
        prose(primary.text.slice(visible + big.length).trim(), 11.2, true, C.ink, x, colW);
      } else prose(primary.text, 13, true, C.ink, x, colW);
      const cy = start + (y - start) / 2;
      const ratio = (val.p50 - val.p10) / (val.p90 - val.p10);
      const mx = left + chartW * ratio;
      rect(left, cy - 2.7, chartW, 5.4, C.rail);
      for (const at of [left, right]) rect(at - .8, cy - 5, 1.6, 10, C.accent);
      rect(mx - 1.2, cy - 9, 2.4, 18, C.figure);
      rect(mx - 3.5, cy - 3.5, 7, 7, C.figure);
      const cap = "Middle estimate";
      const size = 10 * scale;
      const middleW = textWidth(cap, size, true);
      label(cap, Math.min(right - middleW, Math.max(left, mx - middleW / 2)), cy - 13, size, true, C.figure);
      const low = formatCount(val.p10), high = formatCount(val.p90);
      label(low, left, cy + 6 + size, size, true, C.accent);
      label(high, right - textWidth(high, size, true), cy + 6 + size, size, true, C.accent);
      y = Math.max(y, cy + 10 + size);
    } else prose(primary.text, 13, true, C.ink);
  }
  for (const b of all("range")) {
    gap(6);
    prose(b.text, 11.4, false, C.ink);
  }
  const comparison = all("text");
  if (comparison.length) {
    gap(11);
    const start = y;
    gap(9);
    comparison.forEach((b, i) => {
      if (i) gap(4);
      prose(b.text, i ? 10.2 : 10.9, false, C.ink, x + pad, width - pad * 2);
    });
    gap(9);
    rect(x, start, width, y - start, C.tint);
  }
  // In a hearing the allocation caveat belongs alongside the local estimate.
  const limit = notes.pop();
  for (const note of notes) {
    gap(7);
    prose(note.text, 10.1, false, C.muted);
  }
  for (const b of page.blocks) {
    if (b.kind === "heading") {
      gap(14);
      rule();
      gap(10);
      prose(b.text, 13.6, true, C.accent);
    }
    if (b.kind === "q") { gap(7); prose(b.text, 11.3, true, C.ink); }
    if (b.kind === "a") { gap(2); prose(b.text, 10.6, false, C.ink); }
  }
  if (limit) {
    gap(11);
    if (info.type === "result") {
      rule();
      gap(9);
      prose("How to read this result", 12.4, true, C.accent);
      gap(3);
    }
    prose(limit.text, 9.9, false, C.muted);
  }
  gap(13);
  const start = y;
  const firstFooterLine = lines.length;
  const footer = all("footer");
  const url = info.link;
  const qr = url && new TextEncoder().encode(url).length <= capacity(QR_MAX_VERSION) ? makeQr(url) : null;
  const qrSide = qr ? (image ? 84 : 67) : 0;
  const column = width - (qr ? qrSide + pad : 0);
  for (const f of footer) {
    if (f.text === url) {
      const size = Math.min(9.5 * scale, column / textWidth(url, 1, true));
      if (size >= 8) {
        label(url, x, y + size, size, true, C.accent);
        y += size * 1.25;
      } else prose("View the selected scenario", 9.5, true, C.accent, x, column);
    } else prose(f.text, 9.3, false, C.muted, x, column);
    gap(3);
  }
  const footerH = Math.max(y - start, qrSide);
  const topY = image ? start : Math.max(start, box.height - box.margin - footerH);
  y = topY - 6;
  rule();
  for (const l of lines.slice(firstFooterLine)) l.y += topY - start;
  if (url) {
    const last = lines.at(-1)!;
    const linkWidth = textWidth(last.text, last.size, last.bold);
    rect(x, last.y + 2, linkWidth, .6, C.accent);
    links.push({ x, y: last.y - last.size - 2, w: linkWidth, h: last.size + 6, url });
  }
  if (qr && url) {
    const step = qrSide / (qr.size + 8);
    const qx = right - qrSide;
    for (let i = 0; i < qr.size; ++i) {
      for (let j = 0; j < qr.size; ++j) {
        if (!qr.modules[i]![j]) continue;
        let end = j + 1;
        while (end < qr.size && qr.modules[i]![end]) ++end;
        rect(qx + (j + 4) * step, topY + (i + 4) * step, step * (end - j), step, C.ink);
        j = end - 1;
      }
    }
    links.push({ x: qx, y: topY, w: qrSide, h: qrSide, url });
  }
  return { lines, scale, height: topY + footerH + box.margin, rects, links, map: map ?? undefined };
}


/**
 * Use the largest type that keeps the brief on one page. For images, expand the canvas
 * to fit the contents. For exceptionally long or legacy pages try a text-only layout.
 * Each y coordinate is measured from the top of the page to the text baseline.
 */
export function layout(page: OnePage, box: { width: number; height: number; margin: number } = PAGE): Laid {
  if (page.brief) {
    const image = page.brief.type === "image";
    const max = image ? 135 : page.brief.type === "result" ? 118 : 100;
    // The text card uses the map's short unit. Standalone PDFs and images spell it
    // out next to every estimate, including when the fallback text layout is used.
    page = { ...page, blocks: page.blocks.map(b => b.kind === "figure" || b.kind === "text"
      ? { ...b, text: b.text.replace(/\badded homes\b/g, "additional homes permitted") } : b) };
    for (let step = max; step >= 70; step -= 2) {
      const trial = briefLayout(page, box, step / 100);
      if (image || trial.height <= box.height + 1e-6) return trial;
    }
  }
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
  for (const r of laid.rects ?? []) {
    ops.push(`${pdfColour(r.color)} rg ${r.x.toFixed(3)} ${(PAGE.height - r.y - r.h).toFixed(3)} ${r.w.toFixed(3)} ${r.h.toFixed(3)} re f`);
  }
  if (laid.map) {
    const C = PRINT_COLORS;
    ops.push(`${pdfColour(C.rail)} rg ${pdfColour(C.accent)} RG 0.58 w 1 j`);
    for (const ring of laid.map.rings) {
      ring.forEach(([x, y], i) => ops.push(`${x.toFixed(2)} ${(PAGE.height - y).toFixed(2)} ${i === 0 ? "m" : "l"}`));
      ops.push("h");
    }
    ops.push("B*");
    if (laid.map.dot) {
      const [x, y] = laid.map.dot;
      ops.push(`${pdfColour(C.figure)} rg ${pdfColour(C.ground)} RG 1.4 w ${x - 3.8} ${PAGE.height - y - 3.8} 7.6 7.6 re B`);
    }
  }
  const annotations = (laid.links ?? []).map((r) => {
    const bounds = [r.x, PAGE.height - r.y - r.h, r.x + r.w, PAGE.height - r.y].map(v => v.toFixed(2)).join(" ");
    return `<< /Type /Annot /Subtype /Link /Rect [${bounds}] /Border [0 0 0] /A << /S /URI /URI ${pdfStr(r.url)} >> >>`;
  });
  for (const l of laid.lines) {
    ops.push(`BT /${l.bold ? "F2" : "F1"} ${l.size.toFixed(2)} Tf ${pdfColour(l.color)} rg ${l.x.toFixed(2)} ${(PAGE.height - l.y).toFixed(2)} Td ${pdfStr(l.text)} Tj ET`);
  }
  const content = ops.join("\n");
  const d = date.toISOString().replace(/[-:T]/g, "").slice(0, 14);
  const objs = [
    "<< /Type /Catalog /Pages 2 0 R >>",
    "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
    `<< /Type /Page /Parent 2 0 R /MediaBox [0 0 ${PAGE.width} ${PAGE.height}] /Resources << /Font << /F1 4 0 R /F2 5 0 R >> >> /Contents 6 0 R /Annots [${annotations.join(" ")}] >>`,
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
  fillText(text: string, x: number, y: number, maxWidth?: number): void;
}

/** The size in pixels of the PNG for a page: a share card is cut to its content, a full page keeps the Letter shape. */
export function pngSize(page: OnePage, pxPerPt = 2, full = false): { width: number; height: number; laid: Laid } {
  const laid = layout(page);
  return { width: Math.round(PAGE.width * pxPerPt), height: Math.round((Math.max(laid.height, full ? PAGE.height : 240)) * pxPerPt), laid };
}

/** Paint the same geometry, marker, QR modules and text as the PDF onto the local canvas. */
export function paint(ctx: Paintable, page: OnePage, pxPerPt = 2, full = false): { width: number; height: number } {
  const { width, height, laid } = pngSize(page, pxPerPt, full);
  ctx.fillStyle = PRINT_COLORS.ground;
  ctx.fillRect(0, 0, width, height);
  if (laid.rects) {
    for (const r of laid.rects) {
      ctx.fillStyle = r.color;
      const sx = Math.round(r.x * pxPerPt), sy = Math.round(r.y * pxPerPt);
      ctx.fillRect(sx, sy, Math.max(1, Math.round((r.x + r.w) * pxPerPt) - sx), Math.max(1, Math.round((r.y + r.h) * pxPerPt) - sy));
    }
  } else {
    ctx.fillStyle = PRINT_COLORS.accent;
    ctx.fillRect(0, 0, width, Math.round(6 * pxPerPt));
  }
  if (laid.map && "beginPath" in ctx) {
    const path = ctx as CanvasRenderingContext2D;
    path.beginPath();
    for (const ring of laid.map.rings) {
      ring.forEach(([x, y], i) => i === 0 ? path.moveTo(x * pxPerPt, y * pxPerPt) : path.lineTo(x * pxPerPt, y * pxPerPt));
      path.closePath();
    }
    path.fillStyle = PRINT_COLORS.rail;
    path.fill("evenodd");
    path.strokeStyle = PRINT_COLORS.accent;
    path.lineWidth = .58 * pxPerPt;
    path.lineJoin = "round";
    path.stroke();
    if (laid.map.dot) {
      const [x, y] = laid.map.dot;
      path.fillStyle = PRINT_COLORS.ground;
      path.fillRect((x-4.5) * pxPerPt, (y-4.5) * pxPerPt, 9*pxPerPt, 9*pxPerPt);
      path.fillStyle = PRINT_COLORS.figure;
      path.fillRect((x-3.1) * pxPerPt, (y-3.1) * pxPerPt, 6.2*pxPerPt, 6.2*pxPerPt);
    }
  }
  ctx.textBaseline = "alphabetic";
  for (const l of laid.lines) {
    ctx.font = `${l.bold ? "bold " : ""}${(l.size * pxPerPt).toFixed(1)}px Helvetica, Arial, sans-serif`;
    ctx.fillStyle = l.color;
    ctx.fillText(l.text, l.x * pxPerPt, l.y * pxPerPt, textWidth(l.text, l.size, l.bold) * pxPerPt);
  }
  return { width, height };
}
