/**
 * Charts for the generated documents (Phase I): permits by year (stacked by building type) with the five-year path and
 * its 80% range, and the policy line where there is one.
 *
 * What: chartSvg() draws the chart from the values a document's data table shows (the same anchored figures). In a
 *       document the SVG itself carries no text (class names only, styled by the theme layer), so every number on the
 *       page stays in an anchor: the scale, the years, the unit and the key are HTML laid over and under it by the
 *       document renderer (lib/outputs/doc.ts), placed with chartPlace(), each figure an anchor. The SVG draws the
 *       gridlines at those scale values and a divider between the permits counted and the modelled path.
 *       chartImage() draws the same chart as a standalone, shareable SVG image with its title, scale, years, unit,
 *       divider and key written in (the key wraps onto as many rows as it needs, so no entry leaves the canvas),
 *       coloured from the palette the caller passes (app/src/theme/chart-palette.json).
 * Inputs/outputs: plain values; no I/O.
 */
import { formatCount } from "../stats.ts";

export type Q = [number, number, number];
export interface ChartSpec {
  years: number[];
  /** Permits by type, one array per type (null where not available). */
  stacks: { key: string; label: string; values: (number | null)[] }[];
  path: { years: number[]; q: Q[] } | null;
  policy: { years: number[]; q: Q[]; label: string } | null;
}
export interface Palette { text: string; title: string; types: string[]; band: string; median: string; policy: string; policyBand: string; ink: string; muted: string; line: string; page: string }

export const W = 720, Hh = 300, ML = 56, MR = 16, MT = 16, MB = 34;

function geometry(s: ChartSpec) {
  const all = [...s.years, ...(s.path?.years ?? []), ...(s.policy?.years ?? [])];
  const y0 = Math.min(...all), y1 = Math.max(...all);
  const tops = s.years.map((_, i) => s.stacks.reduce((a, t) => a + (t.values[i] ?? 0), 0));
  const max = Math.max(1, ...tops, ...(s.path?.q.map((q) => q[2]) ?? []), ...(s.policy?.q.map((q) => q[2]) ?? []));
  const step = (W - ML - MR) / (y1 - y0 + 1);
  const x = (y: number) => ML + (y - y0) * step;
  const y = (v: number) => MT + (Hh - MT - MB) * (1 - v / max);
  const lastSeen = s.years.length ? Math.max(...s.years) : null;
  const firstPath = [...(s.path?.years ?? []), ...(s.policy?.years ?? [])];
  const divider = lastSeen !== null && firstPath.length ? (x(lastSeen) + step + x(Math.min(...firstPath))) / 2 : null;
  return { y0, y1, max, step, x, y, divider };
}

/** Where a value and a year sit on the chart, as percentages of its width and height (for labels laid over it). */
export function chartPlace(s: ChartSpec): { max: number; yPct: (v: number) => number; xPct: (year: number) => number; dividerPct: number | null } {
  const g = geometry(s);
  return { max: g.max, yPct: (v) => (100 * g.y(v)) / Hh, xPct: (yr) => (100 * (g.x(yr) + g.step / 2)) / W, dividerPct: g.divider === null ? null : (100 * g.divider) / W };
}

function marks(s: ChartSpec, cls: (k: string) => string, ticks: number[] = []): string {
  const g = geometry(s);
  const out: string[] = [];
  for (const t of ticks) out.push(`<line class="${cls("grid")}" x1="${ML}" y1="${g.y(t).toFixed(1)}" x2="${W - MR}" y2="${g.y(t).toFixed(1)}"/>`);
  s.years.forEach((yr, i) => {
    let base = 0;
    s.stacks.forEach((t, k) => {
      const v = t.values[i];
      if (v === null || v === undefined || v <= 0) return;
      out.push(`<rect class="${cls(`t${k}`)}" x="${(g.x(yr) + 1).toFixed(1)}" y="${g.y(base + v).toFixed(1)}" width="${Math.max(1, g.step - 2).toFixed(1)}" height="${(g.y(base) - g.y(base + v)).toFixed(1)}"/>`);
      base += v;
    });
  });
  const band = (p: { years: number[]; q: Q[] }, c: string) => {
    const mid = (yr: number) => g.x(yr) + g.step / 2;
    const up = p.years.map((yr, i) => `${mid(yr).toFixed(1)},${g.y(p.q[i]![2]).toFixed(1)}`);
    const dn = p.years.map((yr, i) => `${mid(yr).toFixed(1)},${g.y(p.q[i]![0]).toFixed(1)}`).reverse();
    return `<polygon class="${c}" points="${[...up, ...dn].join(" ")}"/>`;
  };
  const line = (p: { years: number[]; q: Q[] }, c: string) => `<polyline class="${c}" points="${p.years.map((yr, i) => `${(g.x(yr) + g.step / 2).toFixed(1)},${g.y(p.q[i]![1]).toFixed(1)}`).join(" ")}"/>`;
  if (s.path) out.push(band(s.path, cls("band")));
  if (s.policy) out.push(band(s.policy, cls("pband")));
  if (s.path) out.push(line(s.path, cls("median")));
  if (s.policy) out.push(line(s.policy, cls("pline")));
  if (g.divider !== null) out.push(`<line class="${cls("divider")}" x1="${g.divider.toFixed(1)}" y1="${MT}" x2="${g.divider.toFixed(1)}" y2="${Hh - MB}"/>`);
  out.push(`<line class="${cls("axis")}" x1="${ML}" y1="${Hh - MB}" x2="${W - MR}" y2="${Hh - MB}"/>`);
  return out.join("");
}

/** The chart inside a document: no text, classes only (the renderer lays the anchored scale, years and key over it). */
export function chartSvg(s: ChartSpec, label: string, ticks: number[] = []): string {
  return `<svg class="doc-chart" viewBox="0 0 ${W} ${Hh}" role="img" aria-label="${label.replace(/"/g, "&quot;")}" preserveAspectRatio="none">${marks(s, (k) => `c-${k}`, ticks)}</svg>`;
}

/** The key of a chart: every series it draws (building types, the current-law median and range, the policy's). */
export function chartKey(s: ChartSpec): { cls: string; label: string; kind: "fill" | "line" }[] {
  return [
    ...s.stacks.map((t, k) => ({ cls: `t${k}`, label: `${t.label}, permits counted`, kind: "fill" as const })),
    ...(s.path ? [{ cls: "median", label: "If nothing changes, median", kind: "line" as const }, { cls: "band", label: "If nothing changes, range", kind: "fill" as const }] : []),
    ...(s.policy ? [{ cls: "pline", label: `${s.policy.label}, median`, kind: "line" as const }, { cls: "pband", label: `${s.policy.label}, range`, kind: "fill" as const }] : []),
  ];
}

/** Text width at a sans-serif size, a generous estimate (wide letters count as more). */
export const textWidth = (t: string, px = 12): number => [...t].reduce((a, ch) => a + (/[MW@%]/.test(ch) ? 0.9 : /[A-Z0-9]/.test(ch) ? 0.68 : /[il.,:;' ]/.test(ch) ? 0.3 : 0.56), 0) * px;
/** Break text into lines no wider than max pixels. */
export function wrap(t: string, max: number, px = 12): string[] {
  const out: string[] = [];
  let cur = "";
  for (const w of t.split(/\s+/)) {
    const next = cur ? `${cur} ${w}` : w;
    if (cur && textWidth(next, px) > max) { out.push(cur); cur = w; } else cur = next;
  }
  if (cur) out.push(cur);
  return out;
}

/** Key entries laid out in rows inside [x0, x1]: each entry's swatch and label, never past the right edge. */
export function keyLayout(items: { label: string }[], x0: number, x1: number, px = 12): { x: number; row: number; width: number; label: string }[] {
  const out: { x: number; row: number; width: number; label: string }[] = [];
  let x = x0, row = 0;
  for (const it of items) {
    const width = 18 + textWidth(it.label, px);
    if (x > x0 && x + width > x1) { x = x0; row++; }
    out.push({ x, row, width, label: it.label });
    x += width + 16;
  }
  return out;
}

/** The same chart as a shareable image: title, scale, years, unit, divider and key written in, colours from the palette. */
export function chartImage(s: ChartSpec, title: string, source: string, p: Palette, warning = ""): string {
  const g = geometry(s);
  const esc = (t: string) => t.replace(/&/g, "&amp;").replace(/</g, "&lt;");
  const css = [
    ...p.types.map((c, k) => `.c-t${k}{fill:${c}}`),
    `.c-band{fill:${p.band}}`, `.c-median{fill:none;stroke:${p.median};stroke-width:2.5;stroke-dasharray:5 3}`,
    `.c-pband{fill:${p.policyBand}}`, `.c-pline{fill:none;stroke:${p.policy};stroke-width:2.5}`, `.c-axis{stroke:${p.line}}`,
    `.c-grid{stroke:${p.line};stroke-dasharray:2 3}`, `.c-divider{stroke:${p.muted};stroke-dasharray:4 3}`,
    `text{${p.text};fill:${p.muted}}`, `.t{${p.title};fill:${p.ink}}`,
  ].join("");
  const tlines = wrap(title, W - ML - MR, 14);
  const warningLines = wrap(warning, W - ML - MR - 18);
  const top = 14 + 18 * tlines.length + 10 + (warningLines.length ? 17 * warningLines.length + 20 : 0);
  const capY = -top + 18 * tlines.length + 16;
  const cap = warningLines.length ? `<rect x="${ML}" y="${capY}" width="${W - ML - MR}" height="${17 * warningLines.length + 8}" fill="${p.policyBand}" fill-opacity="0.54"/>` +
    warningLines.map((l, i) => `<text style="fill:${p.ink}" x="${ML + 8}" y="${capY + 16 + 17 * i}">${esc(l)}</text>`).join("") : "";
  const titleSvg = tlines.map((l, i) => `<text class="t" x="${ML}" y="${-top + 22 + 18 * i}">${esc(l)}</text>`).join("");
  const unit = `<text x="${ML}" y="${MT - 4}">Homes a year</text>`;
  const ticks = [0, 0.5, 1].map((f) => `<text x="${ML - 6}" y="${(g.y(g.max * f) + 4).toFixed(1)}" text-anchor="end">${formatCount(Math.round(g.max * f))}</text>`).join("");
  const grid = [0.5, 1].map((f) => `<line class="c-grid" x1="${ML}" y1="${g.y(g.max * f).toFixed(1)}" x2="${W - MR}" y2="${g.y(g.max * f).toFixed(1)}"/>`).join("");
  const firstPath = s.path?.years[0] ?? s.policy?.years[0] ?? null;
  const yearsShown = [...new Set([g.y0, ...(s.years.length ? [Math.max(...s.years)] : []), ...(firstPath !== null ? [firstPath] : []), g.y1])];
  const years = yearsShown.map((yr) => {
    const anchor = yr === g.y0 ? "start" : yr === g.y1 ? "end" : firstPath !== null && yr >= firstPath ? "start" : "end";
    return `<text x="${(g.x(yr) + g.step / 2).toFixed(1)}" y="${Hh - MB + 16}" text-anchor="${anchor}">${yr}</text>`;
  }).join("");
  const div = g.divider === null ? "" : `<text x="${(g.divider - 4).toFixed(1)}" y="${MT + 12}" text-anchor="end">permits counted</text><text x="${(g.divider + 4).toFixed(1)}" y="${MT + 12}">modelled path</text>`;
  const key = chartKey(s);
  const lay = keyLayout(key, ML, W - MR);
  const rows = lay.length ? lay[lay.length - 1]!.row + 1 : 0;
  const ky = Hh + 4;
  const legend = lay.map((l, i) => {
    const k = key[i]!;
    const yy = ky + 20 * l.row;
    const sw = k.kind === "line" ? `<line class="c-${k.cls}" x1="${l.x}" y1="${yy + 6}" x2="${l.x + 12}" y2="${yy + 6}"/>` : `<rect class="c-${k.cls}" x="${l.x}" y="${yy}" width="12" height="12"/>`;
    return `${sw}<text x="${l.x + 18}" y="${yy + 11}">${esc(l.label)}</text>`;
  }).join("");
  const slines = wrap(source, W - ML - MR);
  const sy = ky + 20 * rows + 14;
  const src = slines.map((l, i) => `<text x="${ML}" y="${sy + 16 * i}">${esc(l)}</text>`).join("");
  const height = top + sy + 16 * (slines.length - 1) + 10;
  return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 ${-top} ${W} ${height}" width="${W}" height="${height}"><style>${css}</style><rect x="0" y="${-top}" width="${W}" height="${height}" fill="${p.page}"/>${titleSvg}${cap}${grid}${marks(s, (k) => `c-${k}`)}${unit}${ticks}${years}${div}${legend}${src}</svg>`;
}
