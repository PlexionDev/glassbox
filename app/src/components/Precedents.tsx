/**
 * "Who already did this" (f7/record): under a bill or reform card, the places that passed a reform like it, each with
 * the law (linked), the permits counted before and after, and Glassbox's forecast beside the outcome from the test
 * record. Reads app/public/bundles/precedents.json (lib/precedents.ts); every figure names its record file and JSON
 * Pointer on hover. A kind of reform with no place on the record says so in one plain sentence; so does a law whose kind
 * has no place at all, when the caller gives that sentence (noneText).
 */
import { useEffect, useState } from "react";
import { fetchReader } from "../../lib/loader.ts";
import { kindOf, parsePrecedents, precedentsFor, rowText, type Precedent, type PrecedentsFile } from "../../lib/precedents.ts";

const reader = fetchReader(`${import.meta.env.BASE_URL}bundles`);
let cache: Promise<PrecedentsFile | null> | null = null;
/** The precedents file, loaded once per page; null when it cannot be read (the block is then left out). */
export function usePrecedents(): PrecedentsFile | null {
  const [f, setF] = useState<PrecedentsFile | null>(null);
  useEffect(() => {
    cache ??= reader.json("precedents.json").then(parsePrecedents).catch(() => null);
    let live = true;
    cache.then((x) => { if (live) setF(x); });
    return () => { live = false; };
  }, []);
  return f;
}

const srcOf = (f: PrecedentsFile, a: { src: string; ptr: string }) => `${f.sources[a.src]?.path ?? a.src}#${a.ptr}`;

function Row({ f, p, kind }: { f: PrecedentsFile; p: Precedent; kind: string }) {
  const t = rowText(p);
  const part = p.kinds[kind as keyof Precedent["kinds"]];
  const fsrc = [p.forecast.p10, p.forecast.p50, p.forecast.p90].map((a) => srcOf(f, a)).join(" ");
  return (
    <li className="pc-place" data-precedent={p.id}>
      <details>
        <summary><strong>{p.place}</strong>, {p.year}: {p.law}</summary>
        <dl className="pc-facts">
          <dt>How it is alike</dt><dd>{p.like}</dd>
          <dt>How it differs</dt><dd>{p.unlike}{part ? ` ${part}` : ""}</dd>
          <dt>The law</dt>
          <dd>
            {p.links.length > 0
              ? <ul className="pc-links">{p.links.map((l) => <li key={l.url}><a href={l.url} rel="noopener noreferrer" target="_blank">{l.label}</a> <span className="text-small">({l.note})</span></li>)}</ul>
              : <span>{p.links_note}</span>}
          </dd>
          <dt>What was counted</dt><dd>{p.quantity}</dd>
          <dt>Before</dt><dd data-src={p.before ? p.before.anchors.map((a) => srcOf(f, a)).join(" ") : undefined}>{t.before}</dd>
          <dt>After</dt><dd data-src={srcOf(f, p.after.total)}>{t.after}</dd>
          <dt>Glassbox's forecast beside it</dt><dd data-src={fsrc}>{t.forecast} {t.verdict}</dd>
          <dt>What kind of test</dt><dd>{p.test}</dd>
        </dl>
      </details>
    </li>
  );
}

/** The block for one card. `mechanism` is the card's kind of reform (Choice.mechanism) or a law's lever. */
export function Precedents({ mechanism, compact = false, noneText }: { mechanism: string | null | undefined; compact?: boolean; noneText?: string }) {
  const f = usePrecedents();
  const kind = kindOf(mechanism);
  if (f && !kind && noneText) return <section className="precedents panel" aria-label="Who already did this" data-precedents="none"><h3>Who already did this</h3><p className="text-small">{noneText}</p></section>;
  if (!f || !kind) return null;
  const rows = precedentsFor(f, kind);
  const body = (
    <>
      {rows.length === 0
        ? <p className="text-small" data-precedents="none">{f.none_note[kind]}</p>
        : <>
          <p className="text-small">Places that passed a reform like this one ({f.kinds[kind]}), with the permits counted before and after and the forecast Glassbox made for the place, as it stands on the <a href={`${import.meta.env.BASE_URL}scorecard/`}>test record</a>. Nothing here is a new score.</p>
          <ul className="pc-list">{rows.map((p) => <Row key={p.id} f={f} p={p} kind={kind} />)}</ul>
        </>}
    </>
  );
  return compact
    ? <details className="precedents precedents-compact text-small" data-precedents={kind}><summary>Who already did this</summary>{body}</details>
    : <section className="precedents panel" aria-labelledby={`pc-${kind}`} data-precedents={kind}><h3 id={`pc-${kind}`}>Who already did this</h3>{body}</section>;
}
