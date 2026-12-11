/**
 * Sources behind a toggle (Phase F staffer readability): each panel has its own "Show sources" button; the question bar
 * has one for all panels. Hidden is not removed: every figure also carries its exact source on hover (its title).
 * D-443: the panel's sources open as the shared readable view (components/Provenance.tsx): the figure in plain words,
 * each input with its publisher, dataset, table, vintage and retrieval date, the method with a link to the Overview,
 * the run, then "Reproduce this", "Cite this" and "Raw data". The source lines themselves are read for their files,
 * JSON Pointers and run IDs (lib/provenance.ts); the paths and pointers are shown only under "Reproduce this".
 * The address #src-<panel> opens a panel's sources (the stable link the citation gives).
 */
import { createContext, useContext, useEffect, useId, useMemo, useState, type ReactNode } from "react";
import type { MethodTopic } from "../../../lib/provenance.ts";
import type { AssumptionRow, MathStep } from "../../../lib/answers.ts";
import { namedCodes } from "../../../lib/plain.ts";
import { openedAt, ProvenanceFor, type FigureMeta } from "../Provenance.tsx";

export const SourcesContext = createContext<{ all: boolean; setAll: (v: boolean) => void }>({ all: false, setAll: () => {} });

export function GlobalSourcesToggle() {
  const { all, setAll } = useContext(SourcesContext);
  return <button type="button" className="ws-share ws-src-all" aria-pressed={all} data-sources-toggle="all" onClick={() => setAll(!all)}>{all ? "Hide all sources" : "Show all sources"}</button>;
}

/** What each panel's sources describe when the panel does not say: its plain title, what the figures are, and the method. */
export const PANELS: Record<string, { title: string; what: string; topic: MethodTopic }> = {
  answer: { title: "The answer", what: "median and 80% range of homes likely permitted over five years, relative to current law", topic: "reform" },
  timeline: { title: "Permits by year", what: "homes authorized by building permits each year, with the run's yearly path ahead", topic: "history" },
  five: { title: "Five-year results", what: "median and 80% range over five years, relative to current law", topic: "reform" },
  policy: { title: "Policy options", what: "added homes under the bill's lever settings, median and 80% range over five years", topic: "levers" },
  levers: { title: "Policy lever results", what: "added homes under each lever setting, median and 80% range over five years, relative to current law", topic: "levers" },
  map: { title: "Map shading", what: "each area's median over five years, shaded in fixed classes", topic: "reform" },
  funnel: { title: "From homes allowed to homes likely permitted", what: "each stage's median and 80% range over five years", topic: "funnel" },
  "funnel-f5": { title: "From homes allowed to homes likely permitted", what: "each stage's median and 80% range over five years", topic: "funnel" },
  outputs: { title: "Figures for download", what: "the area's stored medians and 80% ranges, with their sources", topic: "reform" },
  results: { title: "How well the method has done", what: "tests registered before scoring and scored once", topic: "validation" },
  ranked: { title: "Areas ranked", what: "each area's median added homes over five years", topic: "reform" },
  fiscal: { title: "Public budgets", what: "yearly revenue and service costs by level of government, median and 80% range", topic: "fiscal" },
  market: { title: "Market conditions now", what: "public national signals as published, context only", topic: "market" },
  "nh-pencils": { title: "Small buildings permitted", what: "buildings of two to four homes permitted over the last five years (observed)", topic: "nh" },
  "combined-bills": { title: "Bills combined", what: "each bill alone, the bills together and their interaction, median and 80% range over five years", topic: "combined" },
};

/**
 * One panel's sources, in the shared readable view. `figure` (the figure in plain words), `what` and `topic` override
 * the panel's defaults; `runIds` names runs the lines do not; `steps` and `assumptions` add the calculation chain and the
 * assumption rows when the panel shows a figure that has them.
 */
export function PanelSources({ panel, lines, codes = [], figure, what, title, topic, runIds, steps, assumptions }: {
  panel: string; lines: (string | null | undefined)[]; codes?: string[];
  figure?: string; what?: string; title?: string; topic?: MethodTopic; runIds?: string[];
  steps?: MathStep[]; assumptions?: AssumptionRow[];
}) {
  const { all } = useContext(SourcesContext);
  const [own, setOwn] = useState(() => openedAt(panel));
  const id = useId();
  const open = all || own;
  const shown = lines.filter((l): l is string => !!l);
  const d = PANELS[panel] ?? { title: "This panel", what: "the figures in this panel", topic: "reform" as MethodTopic };
  const key = `${shown.join("\n")}|${codes.join(",")}|${figure}|${what}|${title}|${topic}|${runIds?.join(",")}`;
  const meta: FigureMeta = useMemo(() => ({
    id: panel, lines: shown, codes, title: title ?? d.title, figure: figure ?? d.title, what: what ?? d.what, topic: topic ?? d.topic, runIds, steps, assumptions,
  }), [panel, key, steps, assumptions]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => {
    if (!openedAt(panel)) return;
    const t = setTimeout(() => document.getElementById(`src-${panel}`)?.scrollIntoView({ block: "start" }), 400);
    return () => clearTimeout(t);
  }, [panel]);
  return (
    <div className="ws-sources" id={`src-${panel}`} data-panel-sources={panel}>
      <button type="button" className="ws-linkish ws-src-btn" aria-expanded={open} aria-controls={id} data-sources-toggle={panel} onClick={() => setOwn(!own)} disabled={all}>
        {open ? "Hide sources" : "Show sources"}
      </button>
      <div id={id} className="ws-src ws-scope-src" hidden={!open} data-sources-body={panel}>
        {open && <ProvenanceFor meta={meta} headingLevel={3} />}
      </div>
    </div>
  );
}

/** A figure whose exact source is on hover and in the sources view. */
export function Fig({ src, children }: { src: string; children: ReactNode }) {
  return <span className="ws-fig" title={namedCodes(src)} data-src={src}>{children}</span>;
}
