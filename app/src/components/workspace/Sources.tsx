/**
 * Sources behind a toggle (Phase F staffer readability): every panel keeps the exact file, JSON Pointer, run ID and the
 * internal codes behind its figures, hidden by default and one click away. Each panel has its own "Show sources" button;
 * the question bar has one for all panels. Hidden is not removed: every figure also carries its exact source on hover
 * (its title), and the sources view names the records behind the panel's plain words. D-433: no code is shown, there
 * either: each line is shown with every code replaced by the plain name of the record it points to and that record's
 * file (lib/plain.ts RECORD_NAMES, namedCodes); the lines themselves stay verbatim in the bundles.
 */
import { createContext, useContext, useId, useState, type ReactNode } from "react";
import { codesIn, namedCodes, recordLabel } from "../../../lib/plain.ts";

export const SourcesContext = createContext<{ all: boolean; setAll: (v: boolean) => void }>({ all: false, setAll: () => {} });

export function GlobalSourcesToggle() {
  const { all, setAll } = useContext(SourcesContext);
  return <button type="button" className="ws-share ws-src-all" aria-pressed={all} data-sources-toggle="all" onClick={() => setAll(!all)}>{all ? "Hide all sources" : "Show all sources"}</button>;
}

/** One panel's sources: the exact source lines with their codes named; the records behind the panel (codes found in the lines and in `codes`) are listed by name. */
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
        {shown.map((l) => <p key={l} className="mono">{namedCodes(l)}</p>)}
        {used.length > 0 && <p>Records behind this panel: {used.map(recordLabel).join("; ")}.</p>}
      </div>
    </div>
  );
}

/** A figure whose exact source is on hover and in the sources view. */
export function Fig({ src, children }: { src: string; children: ReactNode }) {
  return <span className="ws-fig" title={namedCodes(src)} data-src={src}>{children}</span>;
}
