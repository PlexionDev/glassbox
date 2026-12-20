/** Translate a published selection into each page's own query vocabulary.
 * Compare and Guided show statewide figures. The state-qualified return area
 * only restores the user's place when they go back to a local view.
 * Never copy the whole address: it may contain draft text or custom settings.
 */
import type { Economy } from "../../lib/answers.ts";
import { workspaceLink, type Geo } from "../../lib/workspace.ts";

export function validReturnArea(value: string) {
  return /^PA:(?:(?:house|senate):[0-9]{1,3}|county:42[0-9]{3})$/.test(value);
}

type Selection = {
  state: string;
  policy: string;
  economy: Economy;
  geo?: Geo;
  compareWith?: string;
  canPresent?: boolean;
};

export function selectionLinks(base: string, { state, policy, economy, geo, compareWith, canPresent = true }: Selection): Record<string, string> {
  const links: Record<string, string> = {};
  const map = new URLSearchParams({ state, bill: policy, economy });
  const picks = compareWith && compareWith !== policy ? policy + "," + compareWith : policy;
  const compare = new URLSearchParams({ state, picks, economy });
  const guided = new URLSearchParams({ state, choice: policy, economy });
  const present = new URLSearchParams({ state });
  if (state === "PA" && economy !== "typical") present.set("economy", economy);
  if (canPresent) present.set("results", policy);
  const ws = workspaceLink(state, policy, economy);
  const workspace = ws?.carried ? new URLSearchParams(ws.query) : null;
  if (geo?.id && geo.kind !== "state") {
    const area = geo.kind + ":" + geo.id;
    map.set("level", geo.kind === "county" ? "counties" : geo.kind);
    map.set("area", geo.id);
    compare.set("returnArea", state + ":" + area);
    guided.set("returnArea", state + ":" + area);
    if (geo.kind === "house" || geo.kind === "senate") {
      present.set("chamber", geo.kind);
      present.set("district", geo.id);
    }
    if (state === "PA" || geo.kind !== "county") workspace?.set("geo", area);
  }
  if (state === "PA" && /^(hb2186|sb1346|hb2185|hb2155|middle|tod|fees|fees_documented)$/.test(policy)) {
    const lab = new URLSearchParams({ state, policy, economy });
    const area = compare.get("returnArea");
    if (area && validReturnArea(area)) lab.set("returnArea", area);
    links["methods/"] = base + "methods/?" + lab + "#lab";
  }
  links[""] = base + "?" + map;
  links["compare/"] = base + "compare/?" + compare;
  links["guided/"] = base + "guided/?" + guided;
  links["present/"] = base + "present/?" + present;
  if (workspace) {
    links["workspace/"] = base + "workspace/?" + workspace;
    if (state === "PA") links["outputs/"] = base + "outputs/?" + workspace + "&doc=report";
  }
  return links;
}

/** Use the first remaining comparison pick if the original was deselected.
 * The current page keeps its own full selection, including all comparison rows. */
export function returnLinks(base: string, path: string, search: string): Record<string, string> {
  if (path === "methods/") {
    const params = new URLSearchParams(search);
    const policy = params.get("policy");
    const e = params.get("economy");
    if (params.get("state") !== "PA" || !policy || !/^[a-z0-9_]+$/.test(policy)) return {};
    const area = params.get("returnArea") ?? "";
    const [,kind,id] = area.split(":");
    const geo = validReturnArea(area) && id && (kind === "county" || kind === "house" || kind === "senate")
      ? { kind, id } as Geo : undefined;
    const links = selectionLinks(base, { state: "PA", policy, geo, economy: e === "expansion" || e === "downturn" ? e : "typical" });
    return links["methods/"] ? links : {};
  }
  if (path !== "compare/" && path !== "guided/") return {};
  const params = new URLSearchParams(search);
  const state = params.get("state")?.toUpperCase();
  const ids = (params.get(path === "compare/" ? "picks" : "choice") ?? "").split(",").filter(s => /^[a-z0-9_-]+$/.test(s)).slice(0, 4);
  const policy = ids[0];
  if (!state || !/^[A-Z]{2}$/.test(state) || !policy) return {};
  const econ = params.get("economy");
  const economy = econ === "expansion" || econ === "downturn" ? econ : "typical";
  const [areaState, kind, id] = (params.get("returnArea") ?? "").split(":");
  const geo: Geo | undefined = state === areaState && (kind === "county" || kind === "house" || kind === "senate") &&
    id && /^[a-z0-9_-]+$/i.test(id) ? { kind, id } : undefined;
  const links = selectionLinks(base, { state, policy, economy, geo });
  if (path === "compare/") {
    const compare = new URLSearchParams(links["compare/"]!.split("?")[1]);
    compare.set("picks", ids.join(","));
    links[path] = base + path + "?" + compare;
  }
  return links;
}
