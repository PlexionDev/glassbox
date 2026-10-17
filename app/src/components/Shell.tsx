import type { ReactNode } from "react";

const BASE = import.meta.env.BASE_URL;

export function Shell({ children }: { children: ReactNode }) {
  return (
    <>
      <a className="skip" href="#main">Skip to content</a>
      <header className="nav">
        <a href={BASE} className="brand">Glassbox Housing</a>
        <nav aria-label="Main">
          <a href={`${BASE}chamber/`}>Chamber view</a>
          <a href={`${BASE}map/`}>District map</a>
        </nav>
      </header>
      <main id="main">{children}</main>
      <footer>
        <p>Glassbox Housing. An open, glass-box model of housing legislation. Every number traceable.</p>
      </footer>
    </>
  );
}
