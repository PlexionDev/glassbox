import { createContext, useContext, useEffect, useLayoutEffect, useRef, useSyncExternalStore } from "react";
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
export type PageNavigation = { destinations: Record<string, string>; onOpen?: () => void; query?: string };
export const PageLinks = createContext<(links: PageNavigation) => void>(() => {});
/** The active page supplies live links without owning or remounting the navigation bar. */
export function HeaderLinks({ destinations, onOpen, query }: PageNavigation) {
  const update = useContext(PageLinks);
  useLayoutEffect(() => { update({ destinations, onOpen, query }); }, [destinations, onOpen, query, update]);
  return null;
}
const currentSearch = () => window.location.search;
export function SiteHeader({ query, onOpen, destinations: overrides }: PageNavigation & { query: string }) {
  const search = useSyncExternalStore(subscribeToParams, currentSearch, () => "");
  const destinations = { ...returnLinks(BASE, window.location.pathname.slice(BASE.length), search), ...overrides };
  const menu = useRef<HTMLDetailsElement>(null);
  const header = useRef<HTMLElement>(null);
  // The compact header and larger browser text can both change the space needed by sticky controls.
  useLayoutEffect(() => {
    const bar = header.current;
    if (!bar) return;
    const style = document.documentElement.style;
    const measure = () => style.setProperty("--site-nav-height", `${bar.offsetHeight}px`);
    measure();
    const observer = typeof ResizeObserver === "undefined" ? null : new ResizeObserver(measure);
    observer?.observe(bar);
    return () => {
      observer?.disconnect();
      style.removeProperty("--site-nav-height");
    };
  }, []);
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
    <a key={path} aria-label={compact ? shortNames.get(path) ?? names.get(path) : undefined} data-label={compact ? shortNames.get(path) ?? names.get(path) : undefined} href={path === "methods/" ? (compact ? destinations[path] ??
      BASE + path + query + (!query || query === "?state=PA" ? "#lab" : "#national-results") : BASE + path + query)
      : destinations[path] ?? BASE + path + query} aria-current={window.location.pathname === BASE + path ? "page" : undefined}>
      <span>{(compact && shortNames.get(path)) || names.get(path)}</span>
    </a>
  );
  return (
    <header className="site-nav atlas-nav" ref={header}>
      <a href={BASE + query} className="site-brand atlas-brand" aria-label="Glassbox, home">
        <span>Glassbox</span>
        <span className="atlas-tagline">{TAGLINE}</span>
      </a>
      <nav aria-label="Main" className="site-nav-links atlas-primary">{primary.map((path) => link(path, true))}</nav>
      <div className="atlas-tools">
        <a className="atlas-check" href={BASE + "check/" + query} aria-current={window.location.pathname === BASE + "check/" ? "page" : undefined} title="Compare a housing claim with a published Glassbox estimate">
          <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" aria-hidden="true"><circle cx="10" cy="10" r="7.5"/><path d="m15.5 15.5 6 6M6 10l3 3 5-6"/></svg>
          Verify a claim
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
