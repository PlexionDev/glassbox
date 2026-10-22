import { createRoot } from "react-dom/client";
import { BundleGate } from "../components/BundleGate.tsx";
import { ChamberView } from "../components/ChamberView.tsx";
import { Shell } from "../components/Shell.tsx";
import "../theme/theme.css";

createRoot(document.getElementById("root")!).render(
  <Shell>
    <h1>Chamber view: Pennsylvania House and Senate</h1>
    <p>Added homes likely to be permitted over 2027–2031 under HB 2186 and SB 1346, by legislative district, relative to current law. Homes likely permitted are shown by district, never by party or vote; district figures are county figures shared out within each county by where homes were built in recent years, not placed where eligible lots or transit stops are.</p>
    <BundleGate>{(b) => <ChamberView bundle={b} />}</BundleGate>
  </Shell>,
);
