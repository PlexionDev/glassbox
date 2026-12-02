/** The guided answer (/guided/, D-437): state, bill or reform, economy, in three steps; the home page before the front door. */
import { createRoot } from "react-dom/client";
import { GuidedAnswer } from "../components/GuidedAnswer.tsx";
import { Shell } from "../components/Shell.tsx";
import "../theme/theme.css";

createRoot(document.getElementById("root")!).render(
  <Shell>
    <GuidedAnswer />
  </Shell>,
);
