import { createRoot } from "react-dom/client";
import { MarketPulse } from "../components/MarketPulse.tsx";
import { Shell } from "../components/Shell.tsx";
import "../theme/theme.css";

createRoot(document.getElementById("root")!).render(
  <Shell>
    <MarketPulse />
  </Shell>,
);
