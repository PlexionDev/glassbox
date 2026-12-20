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
import { parseExhibit } from "../../../lib/economicEvidence.ts";
import { parseEvidence } from "../../../lib/evidence.ts";
import { loadLevers, parseLevers } from "../../../lib/levers.ts";
import { segsText, checkDoc, bodyHtml, docCsvs, docHtml, figuresOf } from "../../../lib/outputs/doc.ts";
import { editionRun, chartImageFor, DOC_KINDS, f5Paths, generate, makeCtx, TRACKED_BILLS, type Bundles, type DocKind, type F5Docs, type OutView } from "../../../lib/outputs/generate.ts";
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
  fiscal: () => "bundles/pa/fiscal.json", pair: () => "bundles/pa/districts/draws.json", ev: () => "bundles/evidence.json", economic: () => "bundles/economic_evidence.json",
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
    const aduMemo = docKind === "memo" && (view.policy === "hb2186" || view.policy === "sb1346");
    Promise.all([pa("workspace.json"), pa("history.json"), pa("answers.json"), r.json("accuracy.json"), loadLevers(pa), pa("bills.json"), pa("places/state/42.json"), pa("fiscal.json"), pa("districts/draws.json"), r.json("display_figures.json").catch(() => null), r.json("evidence.json").then(parseEvidence).catch(() => null),
      aduMemo ? r.json("economic_evidence.json").catch(() => null) : null])
      .then(([ws, hist, ans, acc, lv, bills, stplace, fiscal, pair, figs, ev, exhibit]) => {
        const economic = ev && exhibit ? parseExhibit(exhibit, ev) : null;
        setBase({ ws, hist, ans, acc, lv, bills, stplace, fiscal, pair, figs, ev, economic } as Base);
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
      <a href={`${BASE}outputs/${q({ doc: null })}`} aria-current={!docKind ? "page" : undefined}>All standing pages</a>
    </nav>
  );

  if (wv.state !== "PA") return <main className="out-page">{toolbar}<p className="out-note">Outputs are built for Pennsylvania only: this state's outputs are not available yet.</p></main>;
  if (err) return <main className="out-page">{toolbar}<p role="alert" className="out-note">The outputs page could not load its files: {err}</p></main>;
  if (!docKind) return <StandingIndex toolbar={toolbar} base={base} view={view} />;
  if (!built) return <main className="out-page">{toolbar}<p aria-live="polite" className="out-note">Building the document.</p></main>;
  if ("error" in built) return <main className="out-page">{toolbar}<p role="alert" className="out-note">This document could not be built: {built.error}</p></main>;
  const { d, c, problems, figures } = built;
  const sections = docKind === "report" || docKind === "paper"
    ? d.blocks.flatMap(block => block.b === "h" && block.level === 2 ? [segsText(block.segs)] : []) : [];
  const goToSection = (position: number) => {
    const heading = document.querySelectorAll<HTMLElement>(".out-doc main > h2, .out-doc .doc-methods > h2")[position];
    if (!heading) return;
    heading.tabIndex = -1;
    heading.focus({ preventScroll: true });
    heading.scrollIntoView({ block: "start" });
  };
  if (problems.length) return <main className="out-page">{toolbar}<div role="alert" className="out-note"><p>The number check failed, so the document is not shown:</p><ul>{problems.slice(0, 10).map((p) => <li key={p}>{p}</li>)}</ul></div></main>;
  const run = segsText(editionRun(c)).replace(/^(?:Published run|Stored run|Between runs) /, "");
  const file = ["glassbox", "pa", view.policy, slug(view.geo), view.economy, docKind, c.b.ans.created, run, ...(c.yours ? ["yours"] : [])]
    .join("-").toLowerCase().replace(/[^a-z0-9-]+/g, "-");
  const csvs = docCsvs(d);
  const image = () => chartImageFor(c, palette as Palette);
  return (
    <div className="out-page">
      {toolbar}
      <div className="out-actions" role="group" aria-label="Save and print">
        <button type="button" onClick={() => window.print()}>Print or save as PDF</button>
        {!!sections.length && <details className="out-contents" open={window.matchMedia("(min-width: 940px)").matches}>
          <summary>In this {docKind === "paper" ? "paper" : "report"}</summary>
          <nav aria-label="Document sections">
            {sections.map((title, i) => <button type="button" key={i} onClick={() => goToSection(i)}>
              {title === "Public budgets" ? "Taxes and public costs" : title}
            </button>)}
          </nav>
        </details>}
        <button type="button" onClick={() => save(`${file}.html`, new Blob([docHtml(d, docCss)], { type: "text/html" }))}>Download HTML</button>

        {(docKind === "summary" || docKind === "report") && <>
          <button type="button" onClick={() => save(`${file}-chart.svg`, new Blob([image().svg], { type: "image/svg+xml" }))}>Chart image (SVG)</button>
          <button type="button" onClick={() => savePng(`${file}-chart.png`, image().svg)}>Chart image (PNG)</button>
        </>}
        {csvs.length > 0 && <details className="out-csv" open={!sections.length && window.matchMedia("(min-width: 940px)").matches}>
          <summary>Data tables ({csvs.length} CSV files)</summary>
          {csvs.map((f) => <button key={f.name} type="button" onClick={() => save(`${file}-${f.name}`, new Blob([f.csv], { type: "text/csv" }))}>CSV: {f.name.replace(/\.csv$/, "").replace(/-/g, " ")}</button>)}
        </details>}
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
function StandingIndex({ toolbar, base, view }: { toolbar: ReactElement; base: Base | null; view: OutView }) {
  const [filter, setFilter] = useState("");
  const [limit, setLimit] = useState(15);
  if (!base) return <main className="out-page">{toolbar}<p aria-live="polite" className="out-note">Loading the list of places.</p></main>;
  const areas: { geo: Geo; name: string; kind: string }[] = [
    { geo: { kind: "state", id: null }, name: "Pennsylvania", kind: "State" },
    ...Object.entries(base.ws.counties).map(([id, x]) => ({ geo: { kind: "county", id } as Geo, name: x.name, kind: "County" })).sort((a, b) => a.name.localeCompare(b.name)),
    ...(["house", "senate"] as const).flatMap((ch) => Object.keys(base.ws.districts[ch]).map((id) => ({ geo: { kind: ch, id } as Geo, name: `${ch === "house" ? "House" : "Senate"} District ${Number(id)}`, kind: ch === "house" ? "House district" : "Senate district" }))),
  ];
  const label = (p: PolicyId) => base.ans.choices.find((c) => c.id === p)?.label.replace(/\s*\(.*\)\s*$/, "") ?? p;
  const words = filter.toLowerCase().trim().split(/\s+/);
  const shown = areas.filter((a) => words.every((part) => a.name.toLowerCase().includes(part)));
  const selected = areas.find((a) => a.geo.kind === view.geo.kind && a.geo.id === view.geo.id);
  const query = (doc: DocKind) => {
    const params = new URLSearchParams(window.location.search);
    params.set("doc", doc);
    return "?" + params.toString();
  };
  return (
    <main className="out-page">
      {toolbar}
      <h1 className="out-h1">Reports and downloads</h1>
      <p className="out-selection">
        <strong>{selected?.name ?? "Choose a place below"}</strong>
        <span>{view.policy === "current" ? "Current law" : label(view.policy)} · {view.economy} economy{Object.keys(view.user).length > 0 ? " · Your settings" : ""}</span>
        <a href={BASE + "workspace/" + window.location.search}>Change selection</a>
      </p>
      <nav aria-label="Document formats" className="out-formats">
        {DOC_KINDS.map((d) => <a key={d.id} href={query(d.id)}><b>{d.label}</b><span>{d.plain}</span></a>)}
      </nav>
      <h2 className="out-catalog">Browse Pennsylvania by place</h2>
      <p className="out-note">Standing pages use the published bill settings and a typical economy. Select a bill in the table, then switch document formats in the toolbar.</p>
      <label className="out-filter">Find a place <input type="search" value={filter} onChange={(e) => { setFilter(e.target.value); setLimit(15); }} placeholder="County or district" />
        <span role="status">{Math.min(limit, shown.length)} of {shown.length} places</span>
      </label>
      <div className="out-index-wrap" role="region" aria-label="Reports by area and bill" tabIndex={0}>
        <table className="out-index">
          <thead><tr><th scope="col">Area</th><th scope="col">Kind</th>{TRACKED_BILLS.map((b) => <th key={b} scope="col">{label(b)}</th>)}</tr></thead>
          <tbody>{shown.slice(0,limit).map((a) => (
            <tr key={`${a.geo.kind}:${a.geo.id}`} data-state={a.geo.kind === "state" || undefined}><th scope="row">{a.name}</th><td>{a.kind}</td>
              {TRACKED_BILLS.map((b) => <td key={b}><a aria-label={`Report for ${a.name}, ${label(b)}`} href={`?state=PA&geo=${a.geo.kind === "state" ? "state" : `${a.geo.kind}:${a.geo.id}`}&policy=${b}&doc=report`}>{label(b)}</a></td>)}</tr>
          ))}</tbody>
        </table>
      </div>
      {!shown.length && <p role="status">No place matches this search. Try a county name or a district number.</p>}
      {limit < shown.length && <div className="out-more">
        <button type="button" onClick={() => setLimit(limit + 25)}>Show more places</button>
        <button type="button" onClick={() => setLimit(shown.length)}>Show all places</button>
      </div>}
    </main>
  );
}
