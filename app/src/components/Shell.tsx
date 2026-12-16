import type { ReactNode } from "react";
import { readParam, stateQuery } from "./url.ts";
import { freezeLabel } from "../../lib/freeze.ts";
import { SITE_LINKS } from "./siteLinks.ts";
import { OfflineStatus } from "./OfflineStatus.tsx";

const BASE = import.meta.env.BASE_URL;

/** siteNav={false}: no site header (the home map, front lane D-4xx: Paul asked for the top bar gone; its links are under
 *  More in the map's control card). The skip link, the main landmark and the footer stay. */
export function Shell({ children, siteNav = true }: { children: ReactNode; siteNav?: boolean }) {
  // D-271: keep the state named in the address on every page link, so New Hampshire pages link to New Hampshire
  const q = stateQuery(readParam("state"));
  return (
    <>
      <a className="skip-link" href="#main">Skip to content</a>
      {siteNav && <header className="site-nav">
        <a href={BASE} className="site-brand">Glassbox Housing</a>
        <nav aria-label="Main" className="site-nav-links">
          {SITE_LINKS.map(([path, label]) => (
            <a key={path} href={`${BASE}${path}${q}`} aria-current={window.location.pathname === `${BASE}${path}` ? "page" : undefined}>{label}</a>
          ))}
        </nav>
      </header>}
      <main id="main" className="page-main">{children}</main>
      <footer className="site-footer">
        <p>Glassbox Housing. An open, glass-box model of housing legislation. Every number traceable. No tracking: this page sends nothing anywhere and loads only its own files.</p>
        <p className="site-footer-version" data-freeze="footer">{freezeLabel()}</p>
        <OfflineStatus compact />
      </footer>
    </>
  );
}
