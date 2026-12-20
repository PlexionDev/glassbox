/** Keep one navigation landmark across the static site's pages. Every link still works
 * on its own, including offline, in another tab and with the browser's history controls. */
import { useEffect, useLayoutEffect, useState, useSyncExternalStore, type ReactElement } from "react";
import { createRoot } from "react-dom/client";
import { PageLinks, SiteHeader, type PageNavigation } from "./SiteHeader.tsx";
import { readParam, stateQuery, subscribeToParams } from "./url.ts";

type Page = { page: ReactElement; styles?: string };
type Route = Page & { path: string; hash: string; initial?: boolean };
declare const __GLASSBOX_PAGES__: Record<string, { module: string; title: string; description?: string; noindex: boolean }>;
const modules = import.meta.glob<Page>(["../entries/*.tsx", "!../entries/outputs.tsx", "!../entries/map3d.tsx"]);
const base = import.meta.env.BASE_URL;
const currentState = () => stateQuery(readParam("state"));
const empty: PageNavigation = { destinations: {} };

function setMeta(name: string, value?: string) {
  const el = document.head.querySelector<HTMLMetaElement>(`meta[name="${name}"]`);
  if (!value) { el?.remove(); return; }
  const meta = el ?? document.createElement("meta");
  meta.name = name;
  meta.content = value;
  if (!el) document.head.append(meta);
}

function SiteFrame({ first }: { first: Page }) {
  const [route, setRoute] = useState<Route>(() => ({ ...first, path: location.pathname, hash: location.hash, initial: true }));
  const [links, setLinks] = useState<PageNavigation>(empty);
  const query = useSyncExternalStore(subscribeToParams, currentState, () => "");
  useEffect(() => {
    let ticket = 0;
    function change(to: URL, back: boolean) {
      const id = ++ticket;
      const path = to.pathname;
      if (path === route.path) return false;
      const meta = __GLASSBOX_PAGES__[path.slice(base.length)];
      const load = meta && modules[`../entries/${meta.module}.tsx`];
      // The document reader, legacy redirects and deep source links have their own lifecycle.
      if (!path.startsWith(base) || !load || /^#src-/.test(to.hash) ||
          (path === base && to.searchParams.has("choice"))) {
        if (back) location.reload();
        return false;
      }
      void load().then(({ page, styles }) => {
        if (id !== ticket) return;
        if (!page) throw new Error("Missing page");
        if (!back) history.pushState(null, "", to.href);
        document.title = meta.title;
        setMeta("description", meta.description);
        setMeta("robots", meta.noindex ? "noindex" : undefined);
        setLinks(empty);
        setRoute({ page, styles, path, hash: to.hash });
      }).catch(() => {
        if (id !== ticket) return;
        if (back) location.reload();
        else location.assign(to.href);
      });
      return true;
    }
    function follow(event: MouseEvent) {
      if (event.defaultPrevented || event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
      const a = event.target instanceof Element ? event.target.closest("a[href]") : null;
      if (!(a instanceof HTMLAnchorElement) || a.target || a.hasAttribute("download") || a.origin !== location.origin) return;
      if (!a.closest(".atlas-nav, .hero-topbar-actions")) return;
      const menu = a.closest("details");
      if (menu) menu.open = false;
      if (a.href === location.href) { ++ticket; event.preventDefault(); window.scrollTo(0, 0); return; }
      if (change(new URL(a.href), false)) event.preventDefault();
    }
    const back = () => { change(new URL(location.href), true); };
    document.addEventListener("click", follow);
    window.addEventListener("popstate", back);
    return () => {
      ++ticket;
      document.removeEventListener("click", follow);
      window.removeEventListener("popstate", back);
    };
  }, [route.path]);
  useLayoutEffect(() => {
    if (route.initial) return;
    const main = document.getElementById("main");
    if (main) {
      main.tabIndex = -1;
      main.focus({ preventScroll: true });
    }
    window.scrollTo(0, 0);
    if (route.hash) document.getElementById(route.hash.slice(1))?.scrollIntoView();
  }, [route]);

  return <>
    {route.styles && <style>{route.styles}</style>}
    <a className="skip-link" href="#main">Skip to content</a>
    <SiteHeader query={links.query ?? query} destinations={links.destinations} onOpen={links.onOpen} />
    <PageLinks.Provider key={route.path} value={setLinks}>{route.page}</PageLinks.Provider>
  </>;
}

// Entry modules both boot direct visits and export their page for subsequent navigation.
let started = false;
export function startSite(page: ReactElement, styles?: string) {
  if (started) return;
  started = true;
  createRoot(document.getElementById("root")!).render(<SiteFrame first={{ page, styles }} />);
}
