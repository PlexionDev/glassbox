/** Shareable links: the page's choices live in the query string (no server, no storage). */
export function readParam(name: string): string | null {
  return new URLSearchParams(window.location.search).get(name);
}

/** D-443: an address opened at a figure's sources (#src-<id>) keeps that hash when the page rewrites its query. */
export function sourcesHash(): string {
  return /^#src-[\w-]+$/.test(window.location.hash) ? window.location.hash : "";
}

const PARAMS_CHANGED = "glassbox:params-changed";

/** replaceState does not fire popstate. Some pages also write their own share URL
 * directly, so observe currententrychange where the Navigation API is available. */
export function subscribeToParams(notify: () => void): () => void {
  const navigation = (window as Window & { navigation?: EventTarget }).navigation;
  navigation?.addEventListener("currententrychange", notify);
  window.addEventListener("popstate", notify);
  window.addEventListener(PARAMS_CHANGED, notify);
  return () => {
    navigation?.removeEventListener("currententrychange", notify);
    window.removeEventListener("popstate", notify);
    window.removeEventListener(PARAMS_CHANGED, notify);
  };
}

export function writeParams(values: Record<string, string | null>): void {
  const p = new URLSearchParams(window.location.search);
  for (const [k, v] of Object.entries(values)) {
    if (v === null || v === "") p.delete(k);
    else p.set(k, v);
  }
  const q = p.toString();
  window.history.replaceState(null, "", `${window.location.pathname}${q ? `?${q}` : ""}${sourcesHash()}`);
  window.dispatchEvent(new Event(PARAMS_CHANGED));
}

/** D-271: the bundle folder for a state named in the address (?state=NH -> "nh"); Pennsylvania when none or not a
 *  two-letter code. */
export function stateFolder(state: string | null): string {
  return (state && /^[A-Za-z]{2}$/.test(state) ? state : "PA").toLowerCase();
}

/** D-271: the query string that carries the state to another page ("" when none is named). */
export function stateQuery(state: string | null): string {
  return state && /^[A-Za-z]{2}$/.test(state) ? `?state=${state.toUpperCase()}` : "";
}
