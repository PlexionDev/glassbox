/** Shareable links: the page's choices live in the query string (no server, no storage). */
export function readParam(name: string): string | null {
  return new URLSearchParams(window.location.search).get(name);
}

export function writeParams(values: Record<string, string | null>): void {
  const p = new URLSearchParams(window.location.search);
  for (const [k, v] of Object.entries(values)) {
    if (v === null || v === "") p.delete(k);
    else p.set(k, v);
  }
  const q = p.toString();
  window.history.replaceState(null, "", `${window.location.pathname}${q ? `?${q}` : ""}`);
}
