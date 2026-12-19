import { useSyncExternalStore, type ReactNode } from "react";
import { readParam, stateQuery, subscribeToParams } from "./url.ts";
import { freezeLabel } from "../../lib/freeze.ts";
import { SiteHeader } from "./SiteHeader.tsx";
import { OfflineStatus } from "./OfflineStatus.tsx";

// Carry only the jurisdiction between pages. Do not forward draft settings or unrelated filters.
const currentStateQuery = () => stateQuery(readParam("state"));

/** The explorer includes the same header inside its measured map controls. */
export function Shell({ children, siteNav = true }: { children: ReactNode; siteNav?: boolean }) {
  // D-271: keep the state named in the address on every page link, so New Hampshire pages link to New Hampshire
  const q = useSyncExternalStore(subscribeToParams, currentStateQuery, () => "");
  return (
    <>
      <a className="skip-link" href="#main">Skip to content</a>
      {siteNav && <SiteHeader query={q} />}
      <main id="main" className="page-main">{children}</main>
      <footer className="site-footer">
        <p>Glassbox Housing. An open, glass-box model of housing legislation. Every number traceable. No tracking: this page sends nothing anywhere and loads only its own files.</p>
        <p className="site-footer-version" data-freeze="footer">{freezeLabel()}</p>
        <OfflineStatus compact />
      </footer>
    </>
  );
}
