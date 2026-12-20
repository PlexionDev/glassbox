import type { ReactNode } from "react";
import { freezeLabel } from "../../lib/freeze.ts";
import { OfflineStatus } from "./OfflineStatus.tsx";

export function Shell({ children }: { children: ReactNode }) {
  return (
    <>
      <main id="main" className="page-main">{children}</main>
      <footer className="site-footer">
        <p>Glassbox Housing. An open, glass-box model of housing legislation. Every number traceable. No tracking: this page sends nothing anywhere and loads only its own files.</p>
        <p className="site-footer-version" data-freeze="footer">{freezeLabel()}</p>
        <OfflineStatus compact />
      </footer>
    </>
  );
}
