/**
 * The one readable sources view (D-443), shared by every place a figure's sources open: the workspace panels
 * (PanelSources), Show the math (ShowMath), the state pages, the test record, the national map and the outputs page.
 *
 * What: ProvenanceBody renders a lib/provenance.ts ProvenanceView: the figure in plain words and what it is; each input
 *       with its value, how it is known (measured, estimated, borrowed, assumed, set by rule) and its source (publisher,
 *       dataset, table, vintage, retrieval date, licence, official link); the data the run read, grouped by publisher; the
 *       method in a few sentences with a link to the Overview's section; the run; and, one click further, "Reproduce
 *       this" (the offline command with its measured result where the committed extracts cover the state, the check
 *       command, the live command, run ID, model code, run file and SHA-256, the records and JSON Pointers), "Cite this"
 *       (plain text and BibTeX, each with a copy button, and a stable link) and "Raw data" (the bundle value at each
 *       pointer, pretty-printed, fetched only when opened). FigureSources is the button and panel for pages that had no
 *       sources view of their own. useProvenance loads app/public/bundles/provenance.json once per page.
 * Why:  the sources view used to show paths, pointers and JSON; a staffer or an economist needs the agency, the table
 *       and the vintage in words, and a citation they can paste.
 */
import { useEffect, useId, useMemo, useState, type ReactNode } from "react";
import { fetchReader } from "../../lib/loader.ts";
import { atPointer, readableDeep, KIND_WORDS, NOT_RECORDED, provenanceView, type InputKind, type InputRow, type MethodTopic, type ProvenanceFile, type ProvenanceView, type ViewInput } from "../../lib/provenance.ts";

/** The app's own same-origin bundle reader (lib/loader.ts): the only way the view reads records. */
const reader = fetchReader(`${import.meta.env.BASE_URL}bundles`);

let loading: Promise<ProvenanceFile> | null = null;
function loadProvenance(): Promise<ProvenanceFile> {
  loading ??= reader.json("provenance.json") as Promise<ProvenanceFile>;
  return loading;
}

/** The provenance bundle, once loaded (null while loading; the error text if it failed). */
export function useProvenance(): { p: ProvenanceFile | null; error: string | null } {
  const [p, setP] = useState<ProvenanceFile | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    let live = true;
    loadProvenance().then((x) => live && setP(x), (e: unknown) => live && setError(String(e)));
    return () => { live = false; };
  }, []);
  return { p, error };
}

/** The address of this page with the figure's sources open (#src-<id>), for the citation. */
export function figureLink(id: string): string {
  if (typeof window === "undefined") return `#src-${id}`;
  const { origin, pathname, search } = window.location;
  return `${origin}${pathname}${search}#src-${id}`;
}

const today = () => new Date().toISOString().slice(0, 10);

/** The hash the page was opened with, read once (the pages rewrite their address as they load). */
const OPENED_HASH = typeof window !== "undefined" ? window.location.hash : "";

/** True when the page was opened at this figure's sources (#src-<id>). */
export function openedAt(id: string): boolean {
  return OPENED_HASH === `#src-${id}`;
}

function Copy({ text, label }: { text: string; label: string }) {
  const [done, setDone] = useState(false);
  const copy = async () => {
    try { await navigator.clipboard.writeText(text); setDone(true); setTimeout(() => setDone(false), 2000); } catch { setDone(false); }
  };
  return (
    <button type="button" className="pv-copy" onClick={copy} aria-label={`${label}: copy`}>
      {done ? "Copied" : "Copy"}
      <span className="pv-sr" role="status" aria-live="polite">{done ? `${label} copied` : ""}</span>
    </button>
  );
}

function Kind({ kind }: { kind: InputKind }) {
  return <span className={`pv-kind pv-kind-${kind}`} title={KIND_WORDS[kind].plain}>{KIND_WORDS[kind].label}</span>;
}

function SourceLine({ row }: { row: InputRow }) {
  const s = row.source;
  if (!s) return row.note ? <p className="pv-in-note">Source: {row.note}</p> : null;
  return (
    <dl className="pv-src">
      <div><dt>Published by</dt><dd>{s.agency}</dd></div>
      <div><dt>Dataset</dt><dd>{s.dataset}</dd></div>
      <div><dt>Table or file</dt><dd>{s.table}</dd></div>
      <div><dt>Vintage</dt><dd>{s.vintage}</dd></div>
      <div><dt>Retrieved</dt><dd>{s.retrieved}</dd></div>
      <div><dt>Licence</dt><dd>{s.licence}</dd></div>
      <div><dt>Official link</dt><dd>{s.link ? <a href={s.link} rel="noreferrer noopener" target="_blank">{hostOf(s.link)}</a> : NOT_RECORDED}</dd></div>
    </dl>
  );
}

/** "4.3 The added homes from a reform" -> "Read section 4.3, "The added homes from a reform", in the Model and Assumptions Overview". */
function sectionLink(section: string): string {
  const m = /^(\d+(?:\.\d+)?)\.?\s+(.*)$/.exec(section);
  return m ? `Read section ${m[1]}, \u201c${m[2]}\u201d, in the Model and Assumptions Overview` : `Read \u201c${section}\u201d in the Model and Assumptions Overview`;
}

const hostOf = (u: string) => { try { const x = new URL(u); return `${x.host}${x.pathname.length > 1 ? x.pathname.replace(/\/$/, "") : ""}`; } catch { return u; } };

function Inputs({ rows }: { rows: InputRow[] }) {
  return (
    <ol className="pv-inputs">
      {rows.map((r, i) => (
        <li key={`${r.name}-${i}`} className="pv-input" data-kind={r.kind}>
          <div className="pv-in-head">
            <span className="pv-in-name">{r.name}</span>
            <Kind kind={r.kind} />
          </div>
          <p className="pv-in-value">{r.value}</p>
          <SourceLine row={r} />
        </li>
      ))}
    </ol>
  );
}

function DataByPublisher({ rows, open }: { rows: InputRow[]; open: boolean }) {
  const groups = useMemo(() => {
    const m = new Map<string, InputRow[]>();
    for (const r of rows) { const k = r.source?.agency ?? NOT_RECORDED; m.set(k, [...(m.get(k) ?? []), r]); }
    return [...m.entries()].sort((a, b) => b[1].length - a[1].length || a[0].localeCompare(b[0]));
  }, [rows]);
  return (
    <details className="pv-data" open={open}>
      <summary><span className="pv-sum-title">Data the run read</span> <span className="pv-sum-meta">{rows.length} public {rows.length === 1 ? "table" : "tables"}, all measured, from {groups.length === 1 ? (groups[0]![0] === NOT_RECORDED ? "a publisher the source registry does not list" : groups[0]![0]) : `${groups.length} publishers: ${groups.filter(([a]) => a !== NOT_RECORDED).slice(0, 3).map(([a]) => a).join(", ")}${groups.length > 3 ? " and others" : ""}`}</span></summary>
      {groups.map(([agency, rs]) => (
        <section key={agency} className="pv-pub" aria-label={agency}>
          <h5 className="pv-pub-name">{agency === NOT_RECORDED ? "Publisher not recorded" : agency}</h5>
          <ul className="pv-pub-rows">
            {rs.map((r, i) => (
              <li key={`${r.source?.id}-${i}`}>
                <span className="pv-pub-dataset">{r.name}</span>
                <span className="pv-pub-meta">
                  <span><span className="pv-k">Vintage</span> {r.value}</span>
                  <span><span className="pv-k">Table or file</span> {r.source?.table ?? NOT_RECORDED}</span>
                  <span><span className="pv-k">Retrieved</span> {r.source?.retrieved ?? NOT_RECORDED}</span>
                  <span><span className="pv-k">Licence</span> {r.source?.licence ?? NOT_RECORDED}</span>
                  <span>{r.source?.link ? <a href={r.source.link} rel="noreferrer noopener" target="_blank">Official link<span className="pv-sr">: {r.name}</span></a> : <><span className="pv-k">Official link</span> {NOT_RECORDED}</>}</span>
                </span>
              </li>
            ))}
          </ul>
        </section>
      ))}
    </details>
  );
}

function RawData({ v }: { v: ProvenanceView }) {
  const [open, setOpen] = useState(false);
  const [vals, setVals] = useState<Record<string, string>>({});
  useEffect(() => {
    if (!open) return;
    let live = true;
    for (const r of v.refs.filter((x) => x.served)) {
      const key = `${r.file}#${r.pointer ?? ""}`;
      if (vals[key]) continue;
      reader.json(r.file.replace(/^bundles\//, "")).then((doc: unknown) => {
        const x = atPointer(doc, r.pointer ?? "");
        const text = x === undefined ? "Nothing is stored at this pointer." : JSON.stringify(readableDeep(x), null, 2);
        if (live) setVals((o) => ({ ...o, [key]: text.length > 20000 ? `${text.slice(0, 20000)}\n… (shortened; the full record is in the file)` : text }));
      }, () => live && setVals((o) => ({ ...o, [key]: "This record could not be read." })));
    }
    return () => { live = false; };
  }, [open, v.refs]); // eslint-disable-line react-hooks/exhaustive-deps
  if (!v.refs.length) return null;
  return (
    <details className="pv-raw" onToggle={(e) => setOpen((e.target as HTMLDetailsElement).open)} data-raw-toggle>
      <summary>Raw data</summary>
      {v.refs.map((r) => {
        const key = `${r.file}#${r.pointer ?? ""}`;
        return (
          <figure key={key} className="pv-raw-item">
            <figcaption>{r.record}: <span className="pv-mono">{r.file}{r.pointer ? `#${r.pointer}` : ""}</span></figcaption>
            {r.served
              ? open && <pre className="pv-json" tabIndex={0} aria-label={`Raw value from ${r.record}`}>{vals[key] ?? "Reading…"}</pre>
              : <p className="pv-in-note">{r.file.startsWith("outputs/") ? "Not committed: the command under Reproduce this rebuilds it." : "Kept in the repository at this path; not served with this page."}</p>}
          </figure>
        );
      })}
    </details>
  );
}

/** Inputs shown before "more inputs": the calculation chain and the first assumptions. */
const FIRST_INPUTS = 12;

/** The sources view's body, from a built view. */
export function ProvenanceBody({ v, headingLevel = 3 }: { v: ProvenanceView; headingLevel?: 2 | 3 | 4 }) {
  const H = `h${headingLevel}` as "h3";
  const S = `h${Math.min(headingLevel + 1, 6)}` as "h4";
  const run = v.runs[0];
  return (
    <div className="pv" data-provenance>
      <header className="pv-head">
        <p className="pv-eyebrow">Where this figure comes from</p>
        <H className="pv-figure">{v.figure}</H>
        <p className="pv-what">{v.what.charAt(0).toUpperCase() + v.what.slice(1)}.</p>
      </header>

      {v.inputs.length > 0 && (
        <section className="pv-block" aria-label="Inputs">
          <S className="pv-h">Inputs</S>
          <Inputs rows={v.inputs.slice(0, FIRST_INPUTS)} />
          {v.inputs.length > FIRST_INPUTS && (
            <details className="pv-fold pv-more">
              <summary>{v.inputs.length - FIRST_INPUTS} more inputs <span className="pv-sum-meta">the remaining assumptions, in order of how much they move the result</span></summary>
              <Inputs rows={v.inputs.slice(FIRST_INPUTS)} />
            </details>
          )}
        </section>
      )}
      {v.data.length > 0 && <DataByPublisher rows={v.data} open={false} />}
      {v.inputs.length === 0 && v.data.length === 0 && (
        <section className="pv-block" aria-label="Records">
          <S className="pv-h">Read from</S>
          {v.refs.length
            ? <ul className="pv-refs pv-refs-open">{[...new Set(v.refs.filter((r) => !r.served).concat(v.refs.filter((r) => r.served)).map((r) => r.record))].map((name) => <li key={name}>{name}</li>)}</ul>
            : <p className="pv-in-note">{NOT_RECORDED}</p>}
        </section>
      )}

      <section className="pv-block pv-method" aria-label="Method">
        <S className="pv-h">How it is worked out</S>
        <p>{v.method.text}</p>
        <p><a href={v.method.href} rel="noreferrer noopener" target="_blank">{sectionLink(v.method.section)}</a></p>
      </section>

      {run && (
        <section className="pv-block" aria-label="Run">
          <S className="pv-h">Run</S>
          <dl className="pv-run">
            <div><dt>Run</dt><dd>{run.name}</dd></div>
            <div><dt>Model version</dt><dd>{run.modelVersion}</dd></div>
            <div><dt>Data as of</dt><dd>{run.dataAsOf}</dd></div>
            {v.runs.length > 1 && <div><dt>Also reads</dt><dd>{v.runs.slice(1).map((r) => r.name).join("; ")}</dd></div>}
          </dl>
        </section>
      )}

      <details className="pv-fold" data-reproduce>
        <summary>Reproduce this</summary>
        {v.runs.map((r) => (
          <div key={r.runId} className="pv-repro">
            <p className="pv-repro-name">{r.name}</p>
            {r.offlineCommand ? (
              <>
                <p className="pv-k">From the repository, offline (minutes)</p>
                <div className="pv-cmd"><code>{r.offlineCommand}</code><Copy text={r.offlineCommand} label="Offline command" /></div>
                {r.expected && <p className="pv-in-note">Expected result: {r.expected}</p>}
              </>
            ) : r.route && <p className="pv-in-note">No offline route for this run: {r.route.other_states}</p>}
            {r.check && (
              <>
                <p className="pv-k">Check your run against the published one</p>
                <div className="pv-cmd"><code>{r.check}</code><Copy text={r.check} label="Check command" /></div>
              </>
            )}
            <p className="pv-k">{r.offlineCommand ? "Live refresh (hours; refreshes the data, does not remake the published figures)" : "Published command (live tables)"}</p>
            <div className="pv-cmd"><code>{r.command}</code>{r.command !== NOT_RECORDED && <Copy text={r.command} label="Command" />}</div>
            <dl className="pv-run pv-run-tight">
              <div><dt>Run ID</dt><dd className="pv-mono">{r.runId}</dd></div>
              <div><dt>Model code</dt><dd className="pv-mono">{r.modelCode}</dd></div>
              <div><dt>Run file</dt><dd className="pv-mono">{r.file}{r.file.startsWith("outputs/") ? " (not committed; the command rebuilds it)" : ""}</dd></div>
              <div><dt>Run file SHA-256</dt><dd className="pv-mono pv-wrap">{r.fileSha256}</dd></div>
              <div><dt>Assumption versions</dt><dd>{r.assumptions}</dd></div>
              {r.quantiles && <div><dt>Every figure's quantiles</dt><dd className="pv-mono pv-wrap">{r.quantiles}</dd></div>}
              {r.committedCopy && <div><dt>Committed copy of its figures</dt><dd><span className="pv-mono pv-wrap">{r.committedCopy.file}</span> (its own ID {r.committedCopy.runId}). {r.committedCopy.note}</dd></div>}
            </dl>
          </div>
        ))}
        {v.runs[0]?.route && (
          <>
            {v.runs.some((r) => r.offlineCommand) && <p className="pv-in-note">Why reform figures differ offline: {v.runs[0].route.reason}</p>}
            <p className="pv-in-note">The live command: {v.runs[0].route.live_refresh}</p>
          </>
        )}
        {v.refs.length > 0 && (
          <>
            <p className="pv-k pv-refs-title">Records this figure is read from</p>
            <ul className="pv-refs">{v.refs.map((r) => <li key={`${r.file}#${r.pointer}`}>{r.record}: <span className="pv-mono pv-wrap">{r.file}{r.pointer ? `, at ${r.pointer}` : ""}</span></li>)}</ul>
          </>
        )}
        {v.rawSources.length > 0 && (
          <>
            <p className="pv-k pv-refs-title">Exact source, as the record states it</p>
            <ul className="pv-refs">{v.rawSources.map((r) => <li key={r}><span className="pv-mono pv-wrap">{r}</span></li>)}</ul>
          </>
        )}
        {v.records.length > 0 && <p className="pv-in-note">Decisions and tests behind it: {v.records.join("; ")}.</p>}
      </details>

      <details className="pv-fold pv-cite" data-cite>
        <summary>Cite this</summary>
        <p className="pv-k">Plain text</p>
        <div className="pv-cite-box"><p className="pv-cite-text">{v.citation.text}</p><Copy text={v.citation.text} label="Citation" /></div>
        <p className="pv-k">BibTeX</p>
        <div className="pv-cite-box"><pre className="pv-bib">{v.citation.bibtex}</pre><Copy text={v.citation.bibtex} label="BibTeX citation" /></div>
        <p className="pv-k">Stable link</p>
        <div className="pv-cite-box"><a className="pv-wrap" href={v.citation.link}>{v.citation.link}</a><Copy text={v.citation.link} label="Link" /></div>
      </details>

      <RawData v={v} />
    </div>
  );
}

export type FigureMeta = Omit<ViewInput, "p" | "link" | "accessed"> & { id: string };

/** A built view for a figure, once the provenance bundle has loaded. */
export function ProvenanceFor({ meta, headingLevel }: { meta: FigureMeta; headingLevel?: 2 | 3 | 4 }) {
  const { p, error } = useProvenance();
  const v = useMemo(() => (p ? provenanceView({ ...meta, p, link: figureLink(meta.id), accessed: today() }) : null), [p, meta]);
  if (error) return <p className="pv-in-note">The sources records could not be read ({error}).</p>;
  if (!v) return <p className="pv-in-note" role="status">Reading the sources records…</p>;
  return <ProvenanceBody v={v} headingLevel={headingLevel} />;
}

/** A "Sources" button with its panel, for a figure on a page that had no sources view (state pages, test record, national map, outputs). */
export function FigureSources({ meta, label = "Sources", children }: { meta: FigureMeta; label?: string; children?: ReactNode }) {
  const [open, setOpen] = useState(() => openedAt(meta.id));
  const id = useId();
  useEffect(() => {
    if (!openedAt(meta.id)) return;
    const t = setTimeout(() => document.getElementById(`src-${meta.id}`)?.scrollIntoView({ block: "start" }), 400);
    return () => clearTimeout(t);
  }, [meta.id]);
  return (
    <div className="pv-wrapper" id={`src-${meta.id}`} data-figure-sources={meta.id}>
      <button type="button" className="pv-toggle" aria-expanded={open} aria-controls={id} onClick={() => setOpen(!open)}>
        {open ? (/^Show\b/.test(label) ? label.replace(/^Show\b/, "Hide") : `Hide ${label.toLowerCase()}`) : label}
      </button>
      {children}
      <div id={id} hidden={!open} className="pv-panel">{open && <ProvenanceFor meta={meta} />}</div>
    </div>
  );
}

export type { MethodTopic };
