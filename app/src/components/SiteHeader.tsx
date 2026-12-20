import { createContext, useContext, useEffect, useRef, useSyncExternalStore } from "react";
import { SITE_LINKS } from "./siteLinks.ts";
import { TAGLINE } from "./tagline.ts";
import { returnLinks } from "./selectionLinks.ts";
import { subscribeToParams } from "./url.ts";

const BASE = import.meta.env.BASE_URL;
const primary = ["", "workspace/", "compare/", "methods/"];
const groups: [string, string[]][] = [
  ["Explore", ["", "guided/", "town/", "map/", "national/", "chamber/"]],
  ["Policy", ["workspace/", "compare/", "bill/", "new-bills/", "check/", "present/", "outputs/"]],
  ["Evidence", ["methods/", "bill-check/", "states/", "data-value/", "scorecard/", "record/", "forecasts/"]],
];
const names = new Map<string, string>(SITE_LINKS);
names.set("bill/", "Bill reader");
names.set("bill-check/", "Bill record");
names.set("forecasts/", "Forecast log");
names.set("data-value/", "What better data would buy");
names.set("outputs/", "Reports and downloads");
const shortNames = new Map([["", "Map explorer"], ["compare/", "Compare"], ["methods/", "Evidence"]]);

/** Keep links as ordinary anchors, including in the compact layout and when opened in a new tab. */
export const PageLinks = createContext<Record<string, string>>({});
const currentSearch = () => window.location.search;
export function SiteHeader({ query, onOpen }: { query: string; onOpen?: () => void }) {
  const search = useSyncExternalStore(subscribeToParams, currentSearch, () => "");
  const destinations = { ...returnLinks(BASE, window.location.pathname.slice(BASE.length), search), ...useContext(PageLinks) };
  const menu = useRef<HTMLDetailsElement>(null);
  useEffect(() => {
    const close = (event: Event) => {
      const el = menu.current;
      if (!el?.open) return;
      if (event instanceof KeyboardEvent) {
        if (event.key !== "Escape") return;
        el.open = false;
        el.querySelector("summary")?.focus();
      } else if (event.target instanceof Node && !el.contains(event.target)) el.open = false;
    };
    document.addEventListener("pointerdown", close);
    document.addEventListener("focusin", close);
    document.addEventListener("keydown", close);
    return () => {
      document.removeEventListener("pointerdown", close);
      document.removeEventListener("focusin", close);
      document.removeEventListener("keydown", close);
    };
  }, []);
  const link = (path: string, compact = false) => (
    <a key={path} href={path === "methods/" ? (compact ? destinations[path] ??
      BASE + path + query + (!query || query === "?state=PA" ? "#lab" : "#national-results") : BASE + path + query)
      : destinations[path] ?? BASE + path + query} aria-current={window.location.pathname === BASE + path ? "page" : undefined}>
      {(compact && shortNames.get(path)) || names.get(path)}
    </a>
  );
  return (
    <header className="site-nav atlas-nav">
      <a href={BASE + query} className="site-brand atlas-brand" aria-label="Glassbox Housing, home">
        <span>Glassbox <span className="atlas-product">Housing</span></span>
        <span className="atlas-tagline">{TAGLINE}</span>
      </a>
      <nav aria-label="Main" className="site-nav-links atlas-primary">{primary.map((path) => link(path, true))}</nav>
      <div className="atlas-tools">
        <a className="atlas-check" href={BASE + "check/" + query}>
          <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" aria-hidden="true"><circle cx="10" cy="10" r="7.5"/><path d="m15.5 15.5 6 6M6 10l3 3 5-6"/></svg>
          Check a number
        </a>
        <details ref={menu} className="atlas-more" onToggle={e => { if (e.currentTarget.open) onOpen?.(); }}>
          <summary>More</summary>
          <nav className="atlas-directory" aria-label="All pages">
            {groups.map(([title, paths]) => <div key={title}><strong>{title}</strong>{paths.map(path => link(path))}</div>)}
          </nav>
        </details>
      </div>
    </header>
  );
}
