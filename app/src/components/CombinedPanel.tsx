/**
 * Combined bills on the compare page (D-367; win plan W7, N2). When two or more of the four Pennsylvania bills are
 * picked: each bill alone, the bills combined (each lot counted once) and the interaction (combined minus the sum of
 * the alone effects, draw by draw, with its own 80% range), with where the interaction comes from in plain words, the
 * reach rule, SB 1346's clock as its own line, county figures one click away, and sources behind the toggle. Every
 * figure is read from app/public/bundles/pa/combos.json (lib/combos.ts), whose cites the Rules Gate checks.
 */
import { useEffect, useState } from "react";
import type { Economy } from "../../lib/answers.ts";
import { COMBO_LIMITS, explain, fmt, interactionIsMinusSb1346, mediansAdd, rangeText, reachLine, type Combo, type ComboCite, type CombosFile, type Q } from "../../lib/combos.ts";
import { fetchReader } from "../../lib/loader.ts";
import { BUNDLES_URL } from "./useAnswers.ts";
import { RangeBar } from "./RangeBar.tsx";
import { PanelSources } from "./workspace/Sources.tsx";
import { namedCodes } from "../../lib/plain.ts";

const reader = fetchReader(BUNDLES_URL);

export function useCombos(folder: string | null): CombosFile | null {
  const [f, setF] = useState<CombosFile | null>(null);
  useEffect(() => {
    if (folder !== "pa") { setF(null); return; }
    let live = true;
    reader.json("pa/combos.json").then((x) => live && setF(x as CombosFile)).catch(() => live && setF(null));
    return () => { live = false; };
  }, [folder]);
  return f;
}

const src = (f: CombosFile, c: ComboCite) => c.run === "combos" ? `${f.results.path}#${c.ptr}` : `run ${f.runs[c.run]?.run_id ?? c.run} (${c.run}) #${c.ptr}`;

function Row({ label, q, max, title }: { label: string; q: Q; max: number; title: string }) {
  return (
    <tr>
      <th scope="row">{label}</th>
      <td title={title} data-src={title}>{rangeText(q)}</td>
      <td className="combo-bar"><RangeBar lo={q[0]} mid={q[1]} hi={q[2]} max={max} /></td>
    </tr>
  );
}

export function CombinedPanel({ f, combo, economy }: { f: CombosFile; combo: Combo; economy: Economy }) {
  const e = combo.economies[economy] ?? combo.economies.typical!;
  const max = Math.max(1, e.combined.q[2], ...Object.values(e.alone).map((c) => c!.q[2]));
  const [counties, setCounties] = useState(false);
  const names = combo.bills.map((b) => f.bills[b].label);
  return (
    <section className="panel combo-panel" aria-labelledby="combo-title" data-combo={combo.id}>
      <h2 id="combo-title">{names.join(" + ")} combined</h2>
      <p>Added homes likely to be permitted over five years relative to current law, each bill alone and the bills together, from the same simulated futures. Together, a lot is counted once.</p>
      <table className="combo-table">
        <caption className="text-small">Median with its 80% range{economy !== "typical" && !combo.economies[economy] ? " (typical economy)" : ""}</caption>
        <tbody>
          {combo.bills.map((b) => <Row key={b} label={`${f.bills[b].label} alone`} q={e.alone[b]!.q} max={max} title={namedCodes(src(f, e.alone[b]!))} />)}
          <Row label="Combined" q={e.combined.q} max={max} title={namedCodes(src(f, e.combined))} />
          <tr>
            <th scope="row">Interaction</th>
            <td title={namedCodes(src(f, e.interaction))} data-src={src(f, e.interaction)}>{rangeText(e.interaction.q)}</td>
            <td className="text-small">combined minus the sum of the bills alone, draw by draw</td>
          </tr>
          {e.clock && <Row label={`SB 1346 14-day approval clock (own line, not added${economy !== "typical" ? "; typical economy" : ""})`} q={e.clock.q} max={max} title={namedCodes(src(f, e.clock))} />}
        </tbody>
      </table>
      <h3>Where the interaction comes from</h3>
      <ul>{explain(f, combo).map((t) => <li key={t}>{t}</li>)}</ul>
      <p className="text-small">{reachLine(combo)}</p>
      {interactionIsMinusSb1346(e)
        ? <p className="text-small">In the model the interaction equals minus SB 1346 alone, draw by draw: SB 1346 adds no ADU that HB 2186 does not already add.</p>
        : !mediansAdd(combo, e) && <p className="text-small">The interaction's median ({fmt(e.interaction.q[1])}) is not the combined median minus the medians alone: medians do not add.</p>}
      <details open={counties} onToggle={(ev) => setCounties((ev.target as HTMLDetailsElement).open)}>
        <summary>By county (typical economy)</summary>
        {counties && (
          <table className="combo-table text-small">
            <thead><tr><th scope="col">County</th>{combo.bills.map((b) => <th key={b} scope="col">{f.bills[b].label} alone</th>)}<th scope="col">Combined</th><th scope="col">Interaction</th></tr></thead>
            <tbody>{combo.counties.map((c) => (
              <tr key={c.geoid}><th scope="row">{c.name}</th>{combo.bills.map((b) => <td key={b} title={namedCodes(src(f, c.alone[b]!))}>{rangeText(c.alone[b]!.q)}</td>)}
                <td title={namedCodes(src(f, c.combined))}>{rangeText(c.combined.q)}</td><td title={namedCodes(src(f, c.interaction))}>{rangeText(c.interaction.q)}</td></tr>
            ))}</tbody>
          </table>
        )}
      </details>
      <details className="text-small">
        <summary>Limits of combined results</summary>
        <ul>{COMBO_LIMITS.map((l) => <li key={l}>{l}</li>)}</ul>
      </details>
      <PanelSources panel="combined-bills" lines={[
        `Bundle: bundles/pa/combos.json (${f.decision}); figures from ${f.results.path}, SHA-256 ${f.results.sha256 ?? "not recorded"}`,
        ...combo.bills.map((b) => `${f.bills[b].label} alone: ${src(f, e.alone[b]!)}`),
        `Combined: ${src(f, e.combined)}; interaction: ${src(f, e.interaction)}`,
        ...Object.entries(f.runs).map(([k, r]) => `Run ${k}: ${r.run_id}, ${r.command}, file SHA-256 ${r.sha256}`),
        "The alone figures cite the lever grid's runs, whose figures equal the published runs'; their run IDs differ because their command states the draw count.",
        `Shared lots: ${combo.shared_lots ? "yes, ADUs and missing middle on one lot ledger per county and draw (cli/bill-package.ts)" : "no lot shared between levers in this combination"}; checks: validation/combos/checks.json`,
      ]} codes={["D-288", "D-367"]} />
    </section>
  );
}
