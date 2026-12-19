/**
 * The outputs page (/outputs/, docs/GLASSBOX-DASHBOARD-SPEC.md Section 11; Phase I): the district report, briefing
 * memo, plain-language summary, research paper, draft legislation and data downloads for the area, policy, economy and
 * lever settings in the address (the workspace's own query string), generated in the browser by app/lib/outputs from the
 * site's committed bundles. Without a document in the address it is the standing index: every Pennsylvania county,
 * House and Senate district and the state, with each tracked bill.
 *
 * Print to PDF from the browser (the toolbar is hidden in print; theme/outputs-doc.css has the print rules). Every
 * document passes the number check (checkDoc) before it is shown; a failure is shown instead of the document. Your
 * assumptions: the banner sits at the top and repeats on every printed page. Downloads: the HTML file, a CSV for every
 * table and chart, and the chart as a shareable SVG or PNG image.
 */
import { useEffect, useMemo, useState, type ReactElement } from "react";
import type { Economy } from "../../../lib/answers.ts";
import { fetchReader } from "../../../lib/loader.ts";
import { scenarioFor } from "../../../lib/fiscal.ts";
import { parseEvidence } from "../../../lib/evidence.ts";
import { loadLevers, parseLevers } from "../../../lib/levers.ts";
import { checkDoc, bodyHtml, docCsvs, docHtml, figuresOf } from "../../../lib/outputs/doc.ts";
import { chartImageFor, DOC_KINDS, f5Paths, generate, makeCtx, TRACKED_BILLS, type Bundles, type DocKind, type F5Docs, type OutView } from "../../../lib/outputs/generate.ts";
import type { Palette } from "../../../lib/outputs/chart.ts";
import { parseView, type Geo, type PolicyId } from "../../../lib/workspace.ts";
import { FigureSources } from "../Provenance.tsx";
import docCss from "../../theme/outputs-doc.css?raw";
import palette from "../../theme/chart-palette.json";
import lit from "../../../../knowledge/econ-style/sources.json";
import traps from "../../../../knowledge/traps/catalog.json";

const BASE = import.meta.env.BASE_URL;
type Base = Omit<Bundles, "place" | "lit" | "traps">;

function save(name: string, data: Blob) {
  const url = URL.createObjectURL(data);
  const a = document.createElement("a");
  a.href = url; a.download = name; a.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
function savePng(name: string, svg: string) {
  const img = new Image();
  const url = URL.createObjectURL(new Blob([svg], { type: "image/svg+xml" }));
  img.onload = () => {
    const c = document.createElement("canvas");
    c.width = img.width * 2; c.height = img.height * 2;
    const g = c.getContext("2d")!;
    g.scale(2, 2); g.drawImage(img, 0, 0);
    URL.revokeObjectURL(url);
    c.toBlob((b) => b && save(name, b), "image/png");
  };
  img.src = url;
}
/** The committed bundle each of the document's sources names (lib/outputs PlainReader), for its sources view. */
const SRC_FILES: Record<string, (g: Geo) => string> = {
  ws: () => "bundles/pa/workspace.json", hist: () => "bundles/pa/history.json", ans: () => "bundles/pa/answers.json", acc: () => "bundles/accuracy.json",
  lv: () => "bundles/pa/levers.json", bills: () => "bundles/pa/bills.json", place: (g) => `bundles/pa/${placeFile(g)}`, stplace: () => "bundles/pa/places/state/42.json",
  fiscal: () => "bundles/pa/fiscal.json", pair: () => "bundles/pa/districts/draws.json", ev: () => "bundles/evidence.json",
};
/** One line per bundle the document reads, at the first figure it reads there (the run behind it follows from the bundle's keys). */
function docSourceLines(figs: { src: string; ptr: string }[], g: Geo): string[] {
  const seen = new Map<string, string>();
  for (const f of figs) { const file = SRC_FILES[f.src]?.(g); if (file && !seen.has(file)) seen.set(file, `${file}#${f.ptr}`); }
  return [...seen.values()];
}
const placeFile = (g: Geo) => `places/${g.kind === "state" || !g.id ? "state/42" : `${g.kind}/${g.id}`}.json`;
const slug = (g: Geo) => (g.kind === "state" ? "state" : `${g.kind}-${g.id}`);

export function OutputsPage() {
  const search = window.location.search;
  const params = new URLSearchParams(search);
  const docKind = (DOC_KINDS.some((d) => d.id === params.get("doc")) ? params.get("doc") : null) as DocKind | null;
  const wv = parseView(search, 2031);
  const view: OutView = { geo: wv.geo, policy: wv.policy, economy: wv.economy as Economy, user: parseLevers(search) };
  const [base, setBase] = useState<Base | null>(null);
  const [place, setPlace] = useState<unknown>(null);
  const [err, setErr] = useState<string | null>(null);
  const [f5, setF5] = useState<F5Docs | null | undefined>(undefined);
  // D-402: a district's public budgets come from the scenario's district file
  const [fd, setFd] = useState<Record<string, unknown> | null | undefined>(view.geo.kind === "house" || view.geo.kind === "senate" ? undefined : null);
  useEffect(() => {
    const r = fetchReader(`${BASE}bundles`);
    const pa = (f: string) => r.json(`pa/${f}`);
    Promise.all([pa("workspace.json"), pa("history.json"), pa("answers.json"), r.json("accuracy.json"), loadLevers(pa), pa("bills.json"), pa("places/state/42.json"), pa("fiscal.json"), pa("districts/draws.json"), r.json("display_figures.json").catch(() => null), r.json("evidence.json").then(parseEvidence).catch(() => null)])
      .then(([ws, hist, ans, acc, lv, bills, stplace, fiscal, pair, figs, ev]) => {
        setBase({ ws, hist, ans, acc, lv, bills, stplace, fiscal, pair, figs, ev } as Base);
        const key = view.geo.kind === "house" || view.geo.kind === "senate" ? scenarioFor(fiscal as never, view.policy)?.key : null;
        if (key) pa(`fiscal_districts/${key}.json`).then((x) => setFd({ [key]: x })).catch(() => setFd(null)); else setFd(null);
      }).catch((e: unknown) => setErr(String(e)));
    pa(placeFile(view.geo)).then(setPlace).catch((e: unknown) => setErr(String(e)));
    // D-392: the freeze-5 funnel files for the area, when they are in the build (absent: the legacy funnel lines)
    const fp = f5Paths(view.geo);
    const rel = (x: string) => x.replace(/^app\/public\/bundles\//, "");
    Promise.all([fp.fi, fp.fa, fp.pi, fp.pa, fp.la!, fp.li!].map((x) => r.json(rel(x)).catch(() => null)))
      .then(([fi, fa, pi, pa, la, li]) => {
        const lens = !!(la && li);
        setF5(fi && fa && pi && pa ? { fi, fa, pi, pa, la: lens ? la : null, li: lens ? li : null, paths: lens ? { fi: fp.fi, fa: fp.fa, pi: fp.pi, pa: fp.pa, la: fp.la } : { fi: fp.fi, fa: fp.fa, pi: fp.pi, pa: fp.pa } } as F5Docs : null);
      });
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  const built = useMemo(() => {
    if (!base || !place || !docKind || wv.state !== "PA" || f5 === undefined || fd === undefined) return null;
    const b: Bundles = { ...base, place, lit: lit as Bundles["lit"], traps: traps as Bundles["traps"], ...(f5 ? { f5 } : {}), ...(fd ? { fiscalDistricts: fd } : {}) };
    try {
      const c = makeCtx(b, view);
      const d = generate(c, docKind);
      const problems = checkDoc(d, c.r, { yours: c.yours });
      return { d, c, problems, figures: figuresOf(d).length };
    } catch (e) { return { error: String(e) } as const; }
  }, [base, place, docKind, f5, fd]); // eslint-disable-line react-hooks/exhaustive-deps

  const q = (over: Record<string, string | null>) => {
    const p = new URLSearchParams(search);
    for (const [k, v] of Object.entries(over)) { if (v === null) p.delete(k); else p.set(k, v); }
    return `?${p.toString()}`;
  };
  const toolbar = (
    <nav className="out-toolbar" aria-label="Outputs">
      <a href={`${BASE}workspace/${q({ doc: null })}`}>Back to the workspace</a>
      <span className="out-sep" aria-hidden="true" />
      {DOC_KINDS.map((d) => <a key={d.id} href={q({ doc: d.id })} aria-current={d.id === docKind ? "page" : undefined}>{d.label}</a>)}
      <a href={`${BASE}outputs/`} aria-current={!docKind ? "page" : undefined}>All standing pages</a>
    </nav>
  );

  if (wv.state !== "PA") return <main className="out-page">{toolbar}<p className="out-note">Outputs are built for Pennsylvania only: this state's outputs are not available yet.</p></main>;
  if (err) return <main className="out-page">{toolbar}<p role="alert" className="out-note">The outputs page could not load its files: {err}</p></main>;
  if (!docKind) return <StandingIndex toolbar={toolbar} base={base} />;
  if (!built) return <main className="out-page">{toolbar}<p aria-live="polite" className="out-note">Building the document.</p></main>;
  if ("error" in built) return <main className="out-page">{toolbar}<p role="alert" className="out-note">This document could not be built: {built.error}</p></main>;
  const { d, c, problems, figures } = built;
  if (problems.length) return <main className="out-page">{toolbar}<div role="alert" className="out-note"><p>The number check failed, so the document is not shown:</p><ul>{problems.slice(0, 10).map((p) => <li key={p}>{p}</li>)}</ul></div></main>;
  const file = `glassbox-pa-${view.policy}-${slug(view.geo)}-${docKind}${c.yours ? "-yours" : ""}`;
  const csvs = docCsvs(d);
  const image = chartImageFor(c, palette as Palette);
  return (
    <div className="out-page">
      {toolbar}
      <div className="out-actions" role="group" aria-label="Save and print">
        <button type="button" onClick={() => window.print()}>Print or save as PDF</button>
        <button type="button" onClick={() => save(`${file}.html`, new Blob([docHtml(d, docCss)], { type: "text/html" }))}>Download HTML</button>
        {csvs.map((f) => <button key={f.name} type="button" onClick={() => save(`${file}-${f.name}`, new Blob([f.csv], { type: "text/csv" }))}>CSV: {f.name.replace(/\.csv$/, "").replace(/-/g, " ")}</button>)}
        {(docKind === "summary" || docKind === "report") && <>
          <button type="button" onClick={() => save(`${file}-chart.svg`, new Blob([image.svg], { type: "image/svg+xml" }))}>Chart image (SVG)</button>
          <button type="button" onClick={() => savePng(`${file}-chart.png`, image.svg)}>Chart image (PNG)</button>
        </>}
        <span className="out-note" data-number-check="pass">Number check passed: {figures} figures, each read from its file and position (hover a number for it in the downloaded HTML).</span>
      </div>
      <div className="out-doc" dangerouslySetInnerHTML={{ __html: bodyHtml(d) }} />
      <FigureSources label="Show sources for this document" meta={{
        id: "document", topic: view.policy === "current" ? "baseline" : "bills",
        title: `${DOC_KINDS.find((k) => k.id === docKind)?.label ?? "Document"}: Pennsylvania, ${slug(view.geo).replace(/-/g, " ")}, ${view.policy === "current" ? "current law" : view.policy.toUpperCase().replace(/^(HB|SB)(\d+)$/, "$1 $2")}`,
        figure: `${DOC_KINDS.find((k) => k.id === docKind)?.label ?? "Document"} for this area: ${figures} figures, each read from a committed record`,
        what: "medians and ranges over five years, relative to current law, each checked against its record before the document is shown",
        lines: docSourceLines(figuresOf(d), view.geo),
        runIds: [view.policy, "current"].map((k) => (base?.ws as { runs?: Record<string, { run_id: string }> } | undefined)?.runs?.[k]?.run_id).filter((x): x is string => !!x),
      }} />
    </div>
  );
}

/** Every Pennsylvania area with each tracked bill: a standing page per area and bill. */
function StandingIndex({ toolbar, base }: { toolbar: ReactElement; base: Base | null }) {
  const [filter, setFilter] = useState("");
  if (!base) return <main className="out-page">{toolbar}<p aria-live="polite" className="out-note">Loading the list of places.</p></main>;
  const areas: { geo: Geo; name: string; kind: string }[] = [
    { geo: { kind: "state", id: null }, name: "Pennsylvania", kind: "State" },
    ...Object.entries(base.ws.counties).map(([id, x]) => ({ geo: { kind: "county", id } as Geo, name: x.name, kind: "County" })).sort((a, b) => a.name.localeCompare(b.name)),
    ...(["house", "senate"] as const).flatMap((ch) => Object.keys(base.ws.districts[ch]).map((id) => ({ geo: { kind: ch, id } as Geo, name: `${ch === "house" ? "House" : "Senate"} District ${Number(id)}`, kind: ch === "house" ? "House district" : "Senate district" }))),
  ];
  const label = (p: PolicyId) => base.ans.choices.find((c) => c.id === p)?.label.replace(/\s*\(.*\)\s*$/, "") ?? p;
  const shown = areas.filter((a) => a.name.toLowerCase().includes(filter.toLowerCase()));
  return (
    <main className="out-page">
      {toolbar}
      <h1 className="out-h1">Standing pages: every Pennsylvania area, each tracked bill</h1>
      <p className="out-note">A district report for each county, House district, Senate district and the state, under each bill in the library, from the current published runs. Open one, then switch to the memo, summary, paper, draft bill or data downloads in the bar above.</p>
      <label className="out-filter">Find a place <input type="search" value={filter} onChange={(e) => setFilter(e.target.value)} placeholder="County or district" /></label>
      <div className="out-index-wrap" role="region" aria-label="Reports by area and bill" tabIndex={0}>
        <table className="out-index">
          <thead><tr><th scope="col">Area</th><th scope="col">Kind</th>{TRACKED_BILLS.map((b) => <th key={b} scope="col">{label(b)}</th>)}</tr></thead>
          <tbody>{shown.map((a) => (
            <tr key={`${a.geo.kind}:${a.geo.id}`} data-state={a.geo.kind === "state" || undefined}><th scope="row">{a.name}</th><td>{a.kind}</td>
              {TRACKED_BILLS.map((b) => <td key={b}><a aria-label={`Report for ${a.name}, ${label(b)}`} href={`?state=PA&geo=${a.geo.kind === "state" ? "state" : `${a.geo.kind}:${a.geo.id}`}&policy=${b}&doc=report`}>Report</a></td>)}</tr>
          ))}</tbody>
        </table>
      </div>
    </main>
  );
}
