import { createRoot } from "react-dom/client";
import { Shell } from "../components/Shell.tsx";
import { Scorecard } from "../components/Scorecard.tsx";
import "../theme/theme.css";
import "../theme/site.css";

createRoot(document.getElementById("root")!).render(
  <Shell>
    <Scorecard />
  </Shell>,
);
