/** The guided answer at /guided/ (D-437), kept so links from then still open it; the same page as the home page, / (D-453). */
import { createRoot } from "react-dom/client";
import { GuidedAnswer } from "../components/GuidedAnswer.tsx";
import { Shell } from "../components/Shell.tsx";
import "../theme/theme.css";
import "../theme/site.css";

createRoot(document.getElementById("root")!).render(
  <Shell>
    <GuidedAnswer />
  </Shell>,
);
