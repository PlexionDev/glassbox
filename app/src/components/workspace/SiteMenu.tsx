/**
 * The workspace's way back to the rest of the site (D-436): the logo goes home, and a "Site menu" disclosure beside it
 * lists the same pages as every other page's menu (siteLinks.ts), carrying the state. A plain <details>: it opens with
 * a click, Enter or Space; Escape or a click elsewhere closes it.
 */
import { useEffect, useRef } from "react";
import { SITE_LINKS } from "../siteLinks.ts";
import { stateQuery } from "../url.ts";

const BASE = import.meta.env.BASE_URL;

export function SiteMenu({ state }: { state: string }) {
  const ref = useRef<HTMLDetailsElement>(null);
  useEffect(() => {
    const close = (e: Event) => {
      const d = ref.current;
      if (!d?.open) return;
      if (e instanceof KeyboardEvent) {
        if (e.key !== "Escape") return;
        d.open = false;
        d.querySelector("summary")?.focus();
      } else if (!d.contains(e.target as Node)) d.open = false;
    };
    document.addEventListener("keydown", close);
    document.addEventListener("pointerdown", close);
    return () => { document.removeEventListener("keydown", close); document.removeEventListener("pointerdown", close); };
  }, []);
  const q = stateQuery(state);
  return (
    <>
      <a className="ws-logo" href={`${BASE}${q}`} aria-label="Glassbox Housing home" />
      <details className="ws-menu" ref={ref}>
        <summary className="ws-menu-button">Site menu</summary>
        <nav className="ws-menu-list" aria-label="Main">
          <ul>
            {SITE_LINKS.map(([path, label]) => (
              <li key={path}><a href={`${BASE}${path}${q}`} aria-current={path === "workspace/" ? "page" : undefined}>{label}</a></li>
            ))}
          </ul>
        </nav>
      </details>
    </>
  );
}
