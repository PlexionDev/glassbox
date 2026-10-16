import type { Metadata } from "next";
import type { ReactNode } from "react";
import { Nav } from "../components/Nav.tsx";
import "./globals.css";

export const metadata: Metadata = {
  title: "Glassbox Housing: chamber view and district map",
  description: "An open, glass-box model of housing legislation. Every number traceable.",
};

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="en">
      <body>
        <a className="skip" href="#main">Skip to content</a>
        <Nav />
        <main id="main">{children}</main>
        <footer>
          <p>Glassbox Housing. An open, glass-box model of housing legislation. Every number traceable.</p>
        </footer>
      </body>
    </html>
  );
}
