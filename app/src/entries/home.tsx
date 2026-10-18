import { createRoot } from "react-dom/client";
import { GuidedAnswer } from "../components/GuidedAnswer.tsx";
import { Shell } from "../components/Shell.tsx";
import "../theme/theme.css";

createRoot(document.getElementById("root")!).render(
  <Shell>
    <GuidedAnswer />
  </Shell>,
);
