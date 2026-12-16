import { createRoot } from "react-dom/client";
import { Shell } from "../components/Shell.tsx";
import { PromisePage } from "../components/PromisePage.tsx";
import "../theme/theme.css";
import "../theme/site.css";

createRoot(document.getElementById("root")!).render(
  <Shell>
    <PromisePage />
  </Shell>,
);
