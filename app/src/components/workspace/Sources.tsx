/**
 * Sources behind a toggle (Phase F staffer readability): every panel keeps the exact file, JSON Pointer, run ID and the
 * internal codes behind its figures, hidden by default and one click away. Each panel has its own "Show sources" button;
 * the question bar has one for all panels. Hidden is not removed: every figure also carries its exact source on hover
 * (its title), and the sources view lists the codes the panel's plain words replaced (lib/plain.ts CODE_GLOSSARY).
 */
import { createContext, useContext, useId, useState, type ReactNode } from "react";
import { CODE_GLOSSARY, codesIn } from "../../../lib/plain.ts";

export const SourcesContext = createContext<{ all: boolean; setAll: (v: boolean) => void }>({ all: false, setAll: () => {} });

export function GlobalSourcesToggle() {
  const { all, setAll } = useContext(SourcesContext);
  return <button type="button" className="ws-share ws-src-all" aria-pressed={all} data-sources-toggle="all" onClick={() => setAll(!all)}>{all ? "Hide all sources" : "Show all sources"}</button>;
}

/** One panel's sources: lines are the exact sources; codes found in them (and in `codes`) are listed with plain meanings. */
export function PanelSources({ panel, lines, codes = [] }: { panel: string; lines: (string | null | undefined)[]; codes?: string[] }) {
  const { all } = useContext(SourcesContext);
  const [own, setOwn] = useState(false);
  const id = useId();
  const open = all || own;
  const shown = lines.filter((l): l is string => !!l);
  const used = [...new Set([...codes, ...shown.flatMap(codesIn)])].sort();
  return (
    <div className="ws-sources" data-panel-sources={panel}>
      <button type="button" className="ws-linkish ws-src-btn" aria-expanded={open} aria-controls={id} data-sources-toggle={panel} onClick={() => setOwn(!own)} disabled={all}>
        {open ? "Hide sources" : "Show sources"}
      </button>
      <div id={id} className="ws-src ws-scope-src" hidden={!open} data-sources-body={panel}>
        {shown.map((l) => <p key={l} className="mono">{l}</p>)}
        {used.length > 0 && <p>Codes used: {used.map((c) => `${c} (${CODE_GLOSSARY[c] ?? "see docs/DECISIONS.md"})`).join("; ")}.</p>}
      </div>
    </div>
  );
}

/** A figure whose exact source is on hover and in the sources view. */
export function Fig({ src, children }: { src: string; children: ReactNode }) {
  return <span className="ws-fig" title={src} data-src={src}>{children}</span>;
}
