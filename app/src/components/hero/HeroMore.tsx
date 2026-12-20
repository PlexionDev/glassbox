/**
 * The front door's scoped details (D-437): the Five Lenses and the public budgets for the state or for the county or
 * district picked on the map, read from the same files the workspace reads.
 *
 * Lenses: Pennsylvania's lens files (bundles/pa/lenses/<state|county|house|senate>/<id>.json, lib/funnel.ts lensView,
 *   official settings); where an area has no lens result for the choice, it says so and shows the statewide lenses,
 *   labelled. Other states: the published statewide lens result in the answers bundle (choice.lenses), labelled.
 * Public budgets: the state's fiscal bundle (bundles/<state>/fiscal.json, about 1 MB, so it loads only when the
 *   section is opened) through the workspace's FiscalPanel, scoped to the same area; FiscalPanel says plainly where no
 *   figures exist for the area or the choice.
 */
import { useEffect, useState } from "react";
import type { Choice, Economy } from "../../../lib/answers.ts";
import { lensView, type LensArea, type LensIndex, type LensPick } from "../../../lib/funnel.ts";
import { decodeLensArea } from "../../../lib/lensFormat.ts";
import { FISCAL_STATES, parseFiscal, type FiscalBundle } from "../../../lib/fiscal.ts";
import type { PolicyId } from "../../../lib/workspace.ts";
import { fetchReader } from "../../../lib/loader.ts";
import { plain } from "../../../lib/hero.ts";
import { FiscalPanel } from "../FiscalPanel.tsx";

const BUNDLES = `${import.meta.env.BASE_URL}bundles`;
export type Scope = { kind: "state" | "county" | "house" | "senate"; id: string; name: string };

function useLens(state: string, scope: Scope, policy: string): { pick: LensPick | null; at: Scope | null } {
  const [out, setOut] = useState<{ key: string; pick: LensPick | null; at: Scope | null }>({ key: "", pick: null, at: null });
  const key = `${state}|${scope.kind}|${scope.id}|${policy}`;
  useEffect(() => {
    if (state !== "PA") return;
    let live = true;
    const r = fetchReader(`${BUNDLES}/pa`);
    const read = (s: Scope) => r.json(`lenses/${s.kind}/${s.kind === "state" ? "42" : s.id}.json`).then((la) => ({ la, s }));
    const stateScope: Scope = { kind: "state", id: "42", name: "Pennsylvania" };
    Promise.all([r.json("lenses/index.json"), read(scope).catch(() => null)])
      .then(async ([li, got]) => {
        let pick = got ? lensView({ area: decodeLensArea<LensArea>(got.la), index: li as LensIndex, policy: policy as PolicyId, settingKey: "official", path: `bundles/pa/lenses/${scope.kind}/${scope.id}.json` }) : null;
        let at: Scope | null = got && pick?.ok ? scope : null;
        if ((!pick || !pick.ok) && scope.kind !== "state") {
          const st = await read(stateScope).catch(() => null);
          const sp = st ? lensView({ area: decodeLensArea<LensArea>(st.la), index: li as LensIndex, policy: policy as PolicyId, settingKey: "official", path: "bundles/pa/lenses/state/42.json" }) : null;
          if (sp?.ok) { pick = sp; at = stateScope; }
        }
        if (live) setOut({ key, pick, at });
      })
      .catch(() => { if (live) setOut({ key, pick: null, at: null }); });
    return () => { live = false; };
  }, [key]); // eslint-disable-line react-hooks/exhaustive-deps
  return out.key === key ? out : { pick: null, at: null };
}

export function Lenses({ state, scope, choice }: { state: string; scope: Scope; choice: Choice }) {
  const { pick, at } = useLens(state, scope, choice.id);
  const intro = "Is it allowed (Rules), can the site handle it (Site), does the market want it (Market), can it be funded (Money), will anyone build it (Builder)";
  if (state !== "PA") {
    if (!choice.lenses) return <p>No Five Lenses result for {choice.label} in the committed outputs.</p>;
    return <>
      <p>{scope.kind !== "state" ? `Five Lenses are worked out statewide for this state, not for ${scope.name}; statewide: ` : `${intro}: `}{plain(choice.lenses.strip)}.</p>
      <p><strong>{plain(choice.lenses.bottleneck)}</strong></p>
    </>;
  }
  if (!pick) return <p>Reading the Five Lenses.</p>;
  if (!pick.ok) return <p>{plain(pick.message)}</p>;
  return <>
    {at && at.kind !== scope.kind && <p>No Five Lenses result for {choice.label} in {scope.name}; the statewide lenses are shown.</p>}
    <p>{intro}{at && at.kind !== "state" ? `, in ${at.name}` : ""}: {pick.lenses.map((l) => `${l.name}: ${plain(l.text)}`).join("; ")}.</p>
    <p><strong>{plain(pick.bottleneck)}</strong></p>
  </>;
}

/** Public budgets for the scope, loaded when the section is first opened. */
export function Budgets({ state, stateName, scope, choice, economy, fiscalFolder }: { state: string; stateName: string; scope: Scope; choice: Choice; economy: Economy; fiscalFolder?: string | null }) {
  const [open, setOpen] = useState(false);
  const [b, setB] = useState<{ state: string; bundle: FiscalBundle | null; error: string | null } | null>(null);
  // front lane: the folder comes from the site index (fiscalFolderOf); the fixed list only before the index is read
  const folder = fiscalFolder !== undefined ? fiscalFolder : FISCAL_STATES[state];
  useEffect(() => {
    if (!open || !folder || b?.state === state) return;
    let live = true;
    fetchReader(BUNDLES).json(`${folder}/fiscal.json`).then((x) => live && setB({ state, bundle: parseFiscal(x), error: null })).catch((e: unknown) => live && setB({ state, bundle: null, error: String(e) }));
    return () => { live = false; };
  }, [open, folder, state, b?.state]);
  if (!folder) return null;
  const mine = b?.state === state ? b : null;
  return (
    <details className="hero-more hero-budgets" onToggle={(e) => setOpen((e.target as HTMLDetailsElement).open)}>
      <summary>Taxes and public budgets for {scope.name}</summary>
      {open && !mine && <p role="status">Loading tax revenue and service costs.</p>}
      {open && mine && <FiscalPanel b={mine.bundle} file={`app/public/bundles/${folder}/fiscal.json`} stateName={stateName} policy={choice.id}
        geo={{ kind: scope.kind, id: scope.kind === "state" ? null : scope.id }} yours={false} economy={economy} loadError={mine.error} areaName={scope.name} />}
    </details>
  );
}
