import { createRoot } from "react-dom/client";
import { Shell } from "../components/Shell.tsx";
import { StatePanels } from "../components/StatePanels.tsx";
import "../theme/theme.css";
import "../theme/map.css";

createRoot(document.getElementById("root")!).render(
  <Shell>
    <StatePanels />
  </Shell>,
);
