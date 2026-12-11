/**
 * Loads the frozen-run bundle in the browser and passes it to children.
 * Shows the fixture label above anything built from a fixture bundle, and the
 * reproduce details (run ID, model version, freeze tag) for every bundle.
 */
import { Fragment, useEffect, useState, type ReactNode } from "react";
import type { Bundle } from "../../lib/contract.ts";
import { BundleError, fetchReader, loadBundle } from "../../lib/loader.ts";
import { readParam, stateFolder } from "./url.ts";
import { tagFor } from "../../lib/freeze.ts";
import { NotCovered, askedState, type Covered } from "./NotCovered.tsx";
import { useStateIndex } from "./useAnswers.ts";

/** D-460 (states lane): why the named state has no district bundle (no districts, held back, or not built), or null. */
export function noDistrictsReason(index: import("../../lib/coverage.ts").CoverageIndex | null, abbr: string): string | null {
  if (!index) return null;
  const s = index.states.find((x) => x.abbr === abbr);
  if (s) return s.districts ? null : s.coverage?.districts_note ?? `${s.name} has no district figures on this site yet.`;
  const n = index.not_covered?.find((x) => x.abbr === abbr);
  return n ? `${n.name}: ${n.reason}` : null;
}

/** D-271: the district bundle of the state named in the page address (?state=NH), Pennsylvania when none is named
 *  (built by app/scripts/build-bundles.ts); the synthetic fixture stays for tests. */
export const BUNDLE_URL = `${import.meta.env.BASE_URL}bundles/${stateFolder(readParam("state"))}/districts`;

/** D-271: the district pages' heading and opening line, from the bundle (state and bills), not fixed to Pennsylvania. */
export function districtIntro(b: Bundle): string {
  const bills = b.manifest.scenarios.map((s) => s.bill);
  const named = bills.length > 1 ? `${bills.slice(0, -1).join(", ")} and ${bills[bills.length - 1]}` : bills[0] ?? "";
  return `Added homes likely to be permitted over 2027 to 2031 under ${named}, by legislative district, relative to current law. Homes likely permitted are shown by district, never by party or vote; how county figures are shared out to districts is in the note below the table.`;
}

/**
 * Front lane: before loading, the state is looked up in the site's index (bundles/index.json); a state without
 * district pages, or whose district files are not on the site, gets the calm availability panel. The red box is only
 * for a covered state whose files fail their checks, a real integrity failure.
 */
export function BundleGate({ children, url = BUNDLE_URL, page = "The district map", stateAbbr }: { children: (b: Bundle) => ReactNode; url?: string; page?: string; stateAbbr?: string }) {
  const abbr = stateAbbr ?? askedState(readParam("state")) ?? "PA";
  const { index, error: indexError } = useStateIndex();
  const covered: Covered[] = (index?.states ?? []).filter((s) => s.districts).map((s) => ({ abbr: s.abbr, name: s.name }));
  // without the index (it failed to load) the bundle is still tried: a missing one then shows the panel below
  const known = index ? covered.some((c) => c.abbr === abbr) : indexError ? true : null;
  const [bundle, setBundle] = useState<Bundle | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [missing, setMissing] = useState(false);

  useEffect(() => {
    if (known !== true) return;
    let live = true;
    loadBundle(fetchReader(url))
      .then((b) => live && setBundle(b))
      .catch((e: unknown) => {
        if (!live) return;
        if (e instanceof BundleError && e.code === "not_found") setMissing(true);
        else setError(e instanceof BundleError ? `${e.code}: ${e.message}` : String(e));
      });
    return () => {
      live = false;
    };
  }, [url, known]);

  if (known === false || missing) {
    const here = typeof window === "undefined" ? "" : window.location.pathname;
    const why = noDistrictsReason(index, abbr);
    return <NotCovered abbr={abbr} page={page} covered={covered.filter((c) => c.abbr !== abbr)} hrefFor={(a) => `${here}?state=${a}`} h1={!stateAbbr}>{why && <p data-no-districts={abbr}>{why}</p>}</NotCovered>;
  }
  if (error) {
    return (
      <div role="alert" className="panel panel-error">
        <h2>This run bundle could not be used</h2>
        <p>The numbers were not shown because the bundle failed its checks.</p>
        <pre>{error}</pre>
      </div>
    );
  }
  if (!bundle) return <p aria-live="polite">Loading the figures.</p>;
  const m = bundle.manifest;
  return (
    <>
      {m.fixture && (
        <div className="notice" role="note">
          <strong>Fixture, not model output.</strong> The numbers and shapes on this page are synthetic and exist only to build and test the screens. Final numbers will come from a frozen run.
        </div>
      )}
      {children(bundle)}
      <details className="panel reproduce">
        <summary>Reproduce: which run these numbers come from</summary>
        <dl>
          <dt>Run ID</dt><dd>{m.run_id}</dd>
          <dt>Model code</dt><dd>{m.model_version}</dd>
          <dt>Model version</dt><dd>{tagFor(m.model_version) ?? m.freeze_tag}</dd>
          {m.scenarios.filter((s) => s.run_id).map((s) => (
            <Fragment key={s.id}><dt>{s.bill}</dt><dd>run {s.run_id}: <span className="mono">{s.command}</span></dd></Fragment>
          ))}
          <dt>Draws per series</dt><dd>{m.draws ?? "summaries only"}</dd>
          <dt>Checks on load</dt>
          <dd>
            {bundle.draws.mode === "draws"
              ? "District numbers add to the state total in every draw, for each chamber and each bill."
              : "Summaries only: the draw-by-draw check against the state total did not run."}
          </dd>
        </dl>
        {bundle.warnings.length > 0 && (
          <>
            <h3>Notes from loading</h3>
            <ul>{bundle.warnings.map((w) => <li key={w}>{w}</li>)}</ul>
          </>
        )}
      </details>
    </>
  );
}
