/**
 * Charts for the generated documents (Phase I): permits by year (stacked by building type) with the five-year path and
 * its 80% range, and the policy line where there is one.
 *
 * What: chartSvg() draws the chart from the values a document's data table shows (the same anchored figures). In a
 *       document the chart carries no text (class names only, styled by the theme layer), so every number on the page
 *       stays in an anchor; its data table sits beside it. chartImage() draws the same chart as a standalone,
 *       shareable SVG image with its title, axis years, scale and legend written in, coloured from the palette the
 *       caller passes (app/src/theme/chart-palette.json).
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

const W = 720, Hh = 300, ML = 56, MR = 16, MT = 16, MB = 34;

function geometry(s: ChartSpec) {
  const all = [...s.years, ...(s.path?.years ?? []), ...(s.policy?.years ?? [])];
  const y0 = Math.min(...all), y1 = Math.max(...all);
  const tops = s.years.map((_, i) => s.stacks.reduce((a, t) => a + (t.values[i] ?? 0), 0));
  const max = Math.max(1, ...tops, ...(s.path?.q.map((q) => q[2]) ?? []), ...(s.policy?.q.map((q) => q[2]) ?? []));
  const step = (W - ML - MR) / (y1 - y0 + 1);
  const x = (y: number) => ML + (y - y0) * step;
  const y = (v: number) => MT + (Hh - MT - MB) * (1 - v / max);
  return { y0, y1, max, step, x, y };
}

function marks(s: ChartSpec, cls: (k: string) => string): string {
  const g = geometry(s);
  const out: string[] = [];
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
  if (s.path) out.push(band(s.path, cls("band")), line(s.path, cls("median")));
  if (s.policy) out.push(band(s.policy, cls("pband")), line(s.policy, cls("pline")));
  out.push(`<line class="${cls("axis")}" x1="${ML}" y1="${Hh - MB}" x2="${W - MR}" y2="${Hh - MB}"/>`);
  return out.join("");
}

/** The chart inside a document: no text, classes only (the data table beside it has every figure). */
export function chartSvg(s: ChartSpec, label: string): string {
  return `<svg class="doc-chart" viewBox="0 0 ${W} ${Hh}" role="img" aria-label="${label.replace(/"/g, "&quot;")}" preserveAspectRatio="xMidYMid meet">${marks(s, (k) => `c-${k}`)}</svg>`;
}

/** The same chart as a shareable image: title, years, scale and legend written in, colours from the palette. */
export function chartImage(s: ChartSpec, title: string, source: string, p: Palette): string {
  const g = geometry(s);
  const esc = (t: string) => t.replace(/&/g, "&amp;").replace(/</g, "&lt;");
  const css = [
    ...p.types.map((c, k) => `.c-t${k}{fill:${c}}`),
    `.c-band{fill:${p.band}}`, `.c-median{fill:none;stroke:${p.median};stroke-width:2.5}`,
    `.c-pband{fill:${p.policyBand}}`, `.c-pline{fill:none;stroke:${p.policy};stroke-width:2.5}`, `.c-axis{stroke:${p.line}}`,
    `text{${p.text};fill:${p.muted}}`, `.t{${p.title};fill:${p.ink}}`,
  ].join("");
  const ticks = [0, 0.5, 1].map((f) => `<text x="${ML - 6}" y="${(g.y(g.max * f) + 4).toFixed(1)}" text-anchor="end">${formatCount(Math.round(g.max * f))}</text>`).join("");
  const years = [g.y0, Math.round((g.y0 + g.y1) / 2), g.y1].map((yr) => `<text x="${(g.x(yr) + g.step / 2).toFixed(1)}" y="${Hh - MB + 16}" text-anchor="middle">${yr}</text>`).join("");
  const legend = [...s.stacks.map((t, k) => [`c-t${k}`, t.label]), ...(s.path ? [["c-band", "If nothing changes (80% range)"]] : []), ...(s.policy ? [["c-pband", s.policy.label]] : [])]
    .map(([c, l], i) => `<rect class="${c}" x="${ML + i * 170}" y="${Hh + 14}" width="12" height="12"/><text x="${ML + i * 170 + 18}" y="${Hh + 25}">${esc(l!)}</text>`).join("");
  return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 -30 ${W} ${Hh + 80}" width="${W}" height="${Hh + 80}"><style>${css}</style><rect x="0" y="-30" width="${W}" height="${Hh + 80}" fill="${p.page}"/><text class="t" x="${ML}" y="-10">${esc(title)}</text>${marks(s, (k) => `c-${k}`)}${ticks}${years}${legend}<text x="${ML}" y="${Hh + 44}">${esc(source)}</text></svg>`;
}
